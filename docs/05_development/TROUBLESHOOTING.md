# 스타트핏(StartFit) — 백엔드 트러블슈팅 및 품질 검증 기록

백엔드 5개 앱(`accounts`, `datasets`, `ideas`, `analyses`, `community`) 구축 및 코드 리뷰·예외 재현 과정에서 발견한 주요 버그, 원인, 해결 방법과 회귀 검증 결과를 정리한 문서입니다.

---

## 1. 추천·AI 분석 정확도 및 데이터 일관성 (`analyses` · `ideas`)

| 구분 | 증상 및 재현 결과 | 원인 | 해결 방법 | 대상 파일 |
| --- | --- | --- | --- | --- |
| 산업 태그 부분 문자열 오분류 | `retail` → `AI/ML`(`ai` 포함), `analytics` → `Commerce/Platform`(`cs` 포함)으로 오분류되어 `industry_jaccard` 및 추천 순위 왜곡 | `infer_canonical_tags()`와 `expand_bilingual_tokens()`가 영문 키워드도 단순 `kw in haystack` 부분 일치로 매칭 | `_keyword_matches_text()` 추가: 영문/ASCII 키워드는 단어 경계 정규식(`(?<![a-z0-9])...(?![a-z0-9])`) 적용, 한글만 부분 일치 유지 | [recommender.py](../../backend/analyses/services/recommender.py) |
| `AI-01` 응답 자료형 예외 및 `B2B2C` 오분류 | AI JSON에 `target_customer_type: ["B2B"]` 등 비정상 자료형 반환 시 fallback 대신 `TypeError: unhashable type: 'list'` 500 오류 발생. 규칙 기반 `_infer_customer_type("B2B2C 플랫폼")`이 `B2B`로 분류 | `cust_type not in ALLOWED_CUSTOMER_TYPES` 전에 `str` 타입 검사 누락, `B2B2C` 판별 시 `환자`/`소비자` 동시 포함을 요구 | `str`/`list`/`dict` 타입 가드 추가 및 `_clean_noun_queries()` 비리스트 입력 방어, `"b2b2c"` 포함 시 즉시 `B2B2C` 반환 | [structurer.py](../../backend/analyses/services/structurer.py) |
| 재구조화·제목 변경 후 구 임베딩/구 보고서 캐시 반환 | `AI-01` 재실행으로 키워드가 바뀌거나 아이디어 제목을 수정해도 `force_refresh=false` 요청 시 과거 보고서(`cached: true`)와 구 임베딩을 그대로 반환 | 구조화 변경 시 `embedding_vector`를 비우지 않았고, `orchestrator` 캐시 조회가 `COMPLETED` 여부만 확인함. 제목 변경도 버전에 반영 안 됨 | 제목 변경 시 전 버전 `structured_keywords`·`search_queries`·`missing_fields`·`embedding_vector` 초기화. `get_reusable_report()`에서 스냅샷의 `title`·`structured_keywords`·`search_queries`·`missing_fields`·임베딩 유효성 대조 후 불일치 시 신규 분석 실행 (기존 보고서 이력·당시 제목 보존) | [ideas/serializers.py](../../backend/ideas/serializers.py), [structurer.py](../../backend/analyses/services/structurer.py), [orchestrator.py](../../backend/analyses/services/orchestrator.py), [analyses/serializers.py](../../backend/analyses/serializers.py) |
| 아이디어 `PATCH` 본문 덮어쓰기로 보고서 불일치 | `PATCH /api/v1/ideas/{id}/`로 `target_customer` 등을 덮어쓰면 기존 버전 입력은 바뀌고 기존 `AnalysisReport`·`structured_keywords`는 과거 내용으로 남음 | `IdeaUpdateSerializer`가 `IdeaVersion` 본문 필드까지 직접 수정 허용 | [04_API_명세서.md](../02_design/04_API_명세서.md) 기준으로 `PATCH /ideas/{id}/`는 **제목(`title`) 수정 전용**으로 제한하고 본문 필드 전송 시 `400` 거절(새 버전 `POST /versions/` 안내) | [ideas/serializers.py](../../backend/ideas/serializers.py) |
| `AI-05` 버전 비교 리스크 누락·기준 오류·미분석 버전 오판 | 초기 구현에 `high_risk_count`/`resolved_risks` 누락, 제목 문구 변경 시 같은 `FUNDING_GAP`을 해결됨으로 오판, 미분석 버전 비교 시 `high_risk_count=0`으로 리스크 해소 오판 및 AI 호출 | `title` 우선 추출, 미분석 보고서(`report_id=None`)일 때도 비교 로직과 AI 호출을 그대로 실행 | [ERD 설계서의 IdeaRiskGap 정의](../02_design/03_ERD_설계서.md)에 맞춰 **`risk_type` 최우선** 비교. 두 버전 모두 최신 완료 보고서가 있을 때만 `comparison_available=true` 반환, 미분석 버전이 있으면 `score_delta`·카운트를 `null`로 두고 AI 호출·Throttle 차감 생략 | [ideas/services.py](../../backend/ideas/services.py), [ideas/views.py](../../backend/ideas/views.py) |
| 폐업 근거(`discontinuation_reason`) 오탐 & `status_verified_at` 오류 | `CLOSED` 기업에 일반 투자 뉴스, `"폐업 예방 솔루션"`, `"폐업 루머 사실무근"` 기사가 붙어도 `documented`로 오분류. `NAVER_NEWS` 수집 시각이 `status_verified_at`에 들어가고 N+1 쿼리 발생 | `NAVER_NEWS` 존재만으로 또는 단순 `"폐업"` 키워드 포함만으로 `documented` 판정 및 `signals.first()` 실행 | 보수적 규칙 적용: 부정/예방/철회/미확정 문맥(`_UNCERTAIN_CLOSURE_RE`) 제외 후 확정 폐업·중단 패턴(`_EXPLICIT_CLOSURE_RE`) 또는 국세청 `b_stt_cd`(`02`/`03`)일 때만 `documented`. `status_verified_at`은 프리페치된 `NTS_STATUS`/`DART_FINANCE` 시그널 기준으로만 계산 | [recommender.py](../../backend/analyses/services/recommender.py), [handoff.py](../../backend/analyses/services/handoff.py) |
| `AI-03` 일괄 비교 간헐적 타임아웃 | Top-5 기업 일괄 비교 호출 시 15초 타임아웃으로 `partial` Fallback 발생 | `chat_json` 기본 `timeout=15.0`이 5개 기업 동시 JSON 생성에 빠듯함 | `enrich_company_comparisons()`의 `chat_json` 타임아웃을 `25.0`초로 상향 | [comparator.py](../../backend/analyses/services/comparator.py) |

---

## 2. 외부 API 연동·캐시·데이터셋 정합성 (`datasets`)

| 구분 | 증상 및 재현 결과 | 원인 | 해결 방법 | 대상 파일 |
| --- | --- | --- | --- | --- |
| 기업 데이터 재적재(`import_startups`) 갱신 누락 | 최신 번들에서 `operating_status`가 `CLOSED`로 바뀌어도 재적재 후 `ACTIVE` 유지 | `bulk_create(..., update_fields=[...])`에 `operating_status`, `industry_tags`, `summary_ko`, `country`가 빠져 있음 | 구버전 번들 재적재 시 기존 보강 데이터를 보존하면서도, 번들에 유효 값(`operating_status != "UNKNOWN"`, 비어 있지 않은 태그·요약·국가)이 있으면 조건부 갱신 | [import_startups.py](../../backend/datasets/management/commands/import_startups.py) |
| KIPRIS 14일 캐시 건수 부족 반환 | `limit=1`(전체 10건) 조회 후 `limit=10`으로 재조회 시 14일간 1건만 반환 | `PatentSearchCache`가 요청한 개수 검증 없이 캐시 히트 처리 | `len(cached_items) >= min(limit, total_count)` 확인 후 부족하면 캐시 미스로 보고 `max(limit, cached_count)` 건 재조회해 캐시 확장 | [kipris_client.py](../../backend/datasets/services/kipris_client.py) |
| KIPRIS DB 저장 롤백 시 유령 데이터 반환 | DB 저장 트랜잭션이 실패·롤백됐는데 `status="ok"`와 롤백된 메모리 특허 객체(ID `1`)를 반환 | `transaction.atomic()` 예외를 로깅만 하고 아래 `return "ok"`로 계속 진행 | 저장 예외 발생 시 커밋된 `local_fallback` 또는 `status="error"`, `patents=[]` 즉시 반환 | [kipris_client.py](../../backend/datasets/services/kipris_client.py) |
| 네이버 트렌드 조회 기간 계산 오류 | `2026-12-17` 기준 최근 3개월 조회 시 `2026-10-01` 대신 `2026-09-01`(4개월)로 조회 | `timedelta(days=31 * (months - 1))` 단순 일수 차감 | 연·월 정수 연산(`divmod`)으로 정확한 달력 월 시작일(`YYYY-MM-01`) 산출 | [naver_hub_client.py](../../backend/datasets/services/naver_hub_client.py) |
| 네이버 트렌드 복합 구문 0건 응답 | `"이커머스 트렌드"` 같은 복합 구문 질의 시 데이터랩 API가 빈 배열 반환 | 데이터랩 검색어 매칭 특성상 다단어 구문 검색량이 0으로 떨어짐 | 빈 결과 시 불용어·공백을 분리한 핵심 단어로 `_relax_trend_keywords()` 재질의 및 `AI-01` 프롬프트 보강 | [naver_hub_client.py](../../backend/datasets/services/naver_hub_client.py) |

---

## 3. 인증·권한·무결성·동시성·성능 (`accounts` · `community` · `startfit`)

| 구분 | 증상 및 재현 결과 | 원인 | 해결 방법 | 대상 파일 |
| --- | --- | --- | --- | --- |
| 회원가입 전각 유니코드 중복 `500` 오류 | `alice` 가입 상태에서 전각 `ａlice` 가입 시 `validate_username` 통과 후 `create_user()`에서 `IntegrityError` 500 발생 | 유니코드 정규화(`NFKC`) 전에 중복 체크 실행 | `User.normalize_username()`·`User.username_validator` 선적용 후 중복 체크 + `create()` 내 `IntegrityError` `400` 변환 | [accounts/serializers.py](../../backend/accounts/serializers.py) |
| 로그아웃 타인 토큰 무효화 가능 | `alice`가 `bob`의 Refresh Token을 `/accounts/logout/`에 제출해도 `200 OK`로 블랙리스트 처리 | 토큰 `user_id`와 `request.user.pk` 일치 검증 누락 | `str(token.payload.get("user_id")) != str(request.user.pk)` 시 `403 PermissionDenied` 반환 | [accounts/views.py](../../backend/accounts/views.py) |
| 댓글 수정 시 부모 변경·순환 참조 | `PATCH /community/comments/{id}/`로 자기 자신이나 타 게시글 댓글 ID를 `parent_id`로 저장 가능 (`200 OK`) | `CommunityCommentDetailView`에 `post` 컨텍스트 미전달 및 수정 시 `parent_id` 불변성 미검증 | 수정(`self.instance is not None`) 시 `parent_id` 변경 `400` 차단 및 `update()`에서 `parent_id` 제거 | [community/serializers.py](../../backend/community/serializers.py) |
| `version_no` `bool`/`float` 허용 | `/structure/`에 `{"version_no": true}` 또는 `1.7` 전송 시 `int()` 변환되어 `200 OK` 처리 | 수동 `int(raw_version)` 파싱 사용 | `StrictIntegerField`로 `bool`/`float`/비정수 문자열 `400` 거절 | [analyses/serializers.py](../../backend/analyses/serializers.py), [analyses/views.py](../../backend/analyses/views.py) |
| SQLite 동시 좋아요·북마크·팔로우 500 오류 | 동시 요청 시 `OperationalError: database is locked` 또는 중복 삽입 경합 발생 | SQLite 기본 `DEFERRED` 트랜잭션 락 승격 충돌 및 `exists()`→`create()` 비원자적 흐름 | SQLite `OPTIONS`에 `timeout: 20`, `transaction_mode: "IMMEDIATE"` 적용 + `toggle_unique_relation()`으로 `atomic` `get_or_create` 및 `IntegrityError`/`locked` 짧은 재시도 적용 | [settings.py](../../backend/startfit/settings.py), [db_utils.py](../../backend/startfit/db_utils.py), [community/views.py](../../backend/community/views.py), [accounts/views.py](../../backend/accounts/views.py) |
| AI·특허 API 호출 한도 | AI 분석에서 입력 오류와 보고서 재조회도 한도를 소모 | 요청을 검증하고 캐시를 확인하기 전에 한도를 차감 | 사용자별 기본 한도는 AI 3개 API 합산 시간당 30회, 특허 검색은 별도로 시간당 30회다. AI는 검증 단계에서 거절된 요청(`400`·`403`·`404`), 보고서 재사용, 입력만 비교하는 요청을 제외한다. 특허 검색은 입력 검증 전에 차감하므로 잘못된 검색 조건과 캐시 적중도 포함한다. | [settings.py](../../backend/startfit/settings.py), [analyses/views.py](../../backend/analyses/views.py), [ideas/views.py](../../backend/ideas/views.py), [datasets/views.py](../../backend/datasets/views.py) |
| 목록·상세 조회 N+1 쿼리 | 아이디어 목록, 게시글 목록, 보고서 요약 직렬화 시 행마다 추가 `COUNT`/`EXISTS`/`SELECT` 실행 | 직렬화기 메서드의 개별 쿼리 실행 | `Count`, `Exists`, `Subquery`, `Prefetch` 어노테이션 및 프리페치 캐시 재사용으로 N+1 제거 | [ideas/views.py](../../backend/ideas/views.py), [community/views.py](../../backend/community/views.py), [analyses/serializers.py](../../backend/analyses/serializers.py) |

---

## 4. 테스트 환경 및 최종 검증 요약

- **테스트 실행 격리 주의사항**: `ScopedRateThrottle`은 기본 `LocMemCache`를 사용하므로 테스트 간 Throttle 카운터 오염을 막기 위해 관련 `TestCase.setUp()`에서 `cache.clear()`를 호출합니다.
- **최종 검증 결과** (`2026-12-17`, Python 3.11.9 / Django 5.2.20):
  - `python backend/manage.py check`: `0 issues`
  - `python backend/manage.py makemigrations --check --dry-run`: `No changes detected`
  - `python backend/manage.py test accounts datasets ideas analyses community -v 2`: **40/40 테스트 통과**
