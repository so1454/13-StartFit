# API 명세서 (F1208)

- **프로젝트명**: StartFit (스타트핏) (`AI 기반 IT 스타트업 아이디어 분석 및 사업화 지원 통합 솔루션 서비스`)
- **관련 요구사항**: `F1208` (API 설계 — Endpoint별 Method, URL, 설명, 요청/응답 구조, 인증 필요 여부 및 RESTful 원칙 검토)
- **연계 문서**: [02_프로젝트_구조_설계서.md](02_프로젝트_구조_설계서.md) · [03_ERD_설계서.md](03_ERD_설계서.md) · [06_보안_설계서.md](06_보안_설계서.md)

---

## 1. RESTful API 설계 원칙 및 공통 규격

1. **자원(Resource) 중심 URI 설계**:
   - 모든 API는 `/api/v1/` 접두사를 사용하며, 명사형 복수 자원명(`ideas`, `reports`, `startups`, `programs`, `posts`)을 사용한다.
   - 상태 전환/분석 실행 등 행위가 명확한 경우 하위 액션 엔드포인트(`/structure/`, `/analyze/`, `/like/`, `/bookmark/`, `/follow/`)로 표현한다.
2. **HTTP Method 및 상태 코드 표준**:

| HTTP Method | 용도 | 주요 성공 상태 코드 |
| --- | --- | --- |
| `GET` | 자원 목록 또는 상세 조회 | `200 OK` |
| `POST` | 자원 생성, AI 분석 실행, 토글 액션 | `202 Accepted` (분석 접수), `201 Created` (생성), `200 OK` (조회성 실행/토글) |
| `PATCH` | 자원의 일부 필드 수정 | `200 OK` |
| `DELETE` | 자원 삭제 | `204 No Content` |

| 에러 상태 코드 | 의미 | 발생 상황 예시 |
| --- | --- | --- |
| `400 Bad Request` | 요청 유효성 검증 실패 | 필수 필드 누락, 잘못된 파라미터 형식 |
| `401 Unauthorized` | 인증 실패 또는 토큰 만료 | JWT 누락, 만료된 Access Token |
| `403 Forbidden` | 접근 권한 없음 | 타인의 비공개 아이디어/보고서 조회 또는 타인 글 수정 시도 |
| `404 Not Found` | 대상 자원 없음 | 존재하지 않는 `idea_id`, `report_id`, `post_id` |
| `409 Conflict` | 저장 및 분석 상태 충돌 | 오래된 저장본, 이미 시작된 분석, 마지막 버전 삭제 등 |
| `429 Too Many Requests` | 요청 한도 초과 | 사용자별 AI 호출 한도 또는 특허 검색 한도 초과 |
| `502 Bad Gateway` | 외부 API 장애 (Fallback 미보유 시) | 외부 공공/AI 게이트웨이 타임아웃 |

**사용자별 호출 한도**

| 구분 | 기본 한도 | 차감 기준 | 설정 환경 변수 |
| --- | --- | --- | --- |
| AI (`ai_analysis`) | 등록 질문 생성·구조화·종합 분석·버전 비교 합산 시간당 30회 | 권한·입력·대상 검증을 통과한 뒤 차감한다. 기존 보고서 재사용과 입력 항목만 비교하는 요청은 제외한다. | `THROTTLE_RATE_AI_ANALYSIS` |
| 특허 검색 (`patent_proxy`) | AI와 별도로 시간당 30회 | 인증 후 검색 조건을 검증하기 전에 차감한다. 잘못된 `q`·`limit`으로 인한 `400`과 캐시 적중도 포함한다. | `THROTTLE_RATE_PATENT_PROXY` |

3. **인증 헤더 규격**: 인증이 필요한 API는 요청 헤더에 `Authorization: Bearer <access_token>`을 포함한다.
4. **공통 에러 응답 포맷**:
```json
{
  "error": {
    "code": "PERMISSION_DENIED",
    "message": "비공개 아이디어 보고서는 작성자만 조회할 수 있습니다.",
    "details": {}
  }
}
```
5. **페이지네이션 규격**: 목록 조회 API는 `?page=1&page_size=12` 쿼리를 지원하며 `{ count, next, previous, results }` 형태로 반환한다.

---

## 2. 전체 Endpoint 요약표 (Method + URL 기준 53개)

> 기존 43개와 대화 입력 해석 1개, 분석 작업 조회 1개, [초안·버전 계약](#draft-version-contract)의 초안 6개 및 버전 PATCH·DELETE를 포함한다. Track B 저장·조회와 분석 중 자동 호출·최종 평가는 구분한다.

| 도메인 | # | Method | Endpoint | 설명 | 인증 필요 |
| --- | --- | --- | --- | --- | :---: |
| **Auth/Accounts** | 1 | `POST` | `/api/v1/accounts/signup/` | 회원가입 | 불필요 |
| | 2 | `POST` | `/api/v1/accounts/login/` | 로그인 및 JWT 발급 | 불필요 |
| | 3 | `POST` | `/api/v1/accounts/logout/` | 로그아웃 및 Refresh Token 블랙리스트 | 필요 |
| | 4 | `POST` | `/api/v1/accounts/token/refresh/` | Access Token 재발급 | 불필요(Refresh) |
| | 5 | `GET` | `/api/v1/accounts/me/` | 내 프로필 및 창업 현황 조회 | 필요 |
| | 6 | `PATCH` | `/api/v1/accounts/me/` | 내 프로필 수정 | 필요 |
| | 7 | `GET` | `/api/v1/accounts/users/{username}/` | 특정 사용자 공개 프로필 조회 | 선택 |
| | 8 | `POST` | `/api/v1/accounts/users/{username}/follow/` | 사용자 팔로우/언팔로우 토글 | 필요 |
| **Ideas** | 9 | `GET` | `/api/v1/ideas/` | 내 창업 아이디어 목록 조회 | 필요 |
| | 9a | `POST` | `/api/v1/ideas/draft-questions/` | 등록 전 설명으로 대화형 질문 생성 | 필요 |
| | 44 | `GET` | `/api/v1/ideas/drafts/` | 내 초안 목록 | 필요(본인) |
| | 45 | `POST` | `/api/v1/ideas/drafts/` | 초안 생성 | 필요(본인) |
| | 46 | `GET` | `/api/v1/ideas/drafts/{draft_id}/` | 초안 조회 | 필요(본인) |
| | 47 | `PATCH` | `/api/v1/ideas/drafts/{draft_id}/` | 초안 수정 | 필요(본인) |
| | 48 | `DELETE` | `/api/v1/ideas/drafts/{draft_id}/` | 초안 삭제 | 필요(본인) |
| | 49 | `POST` | `/api/v1/ideas/drafts/{draft_id}/submit/` | v1 등록 | 필요(본인) |
| | 50 | `PATCH` | `/api/v1/ideas/{idea_id}/versions/{version_no}/` | 분석 전 본문 수정 | 필요(본인) |
| | 51 | `DELETE` | `/api/v1/ideas/{idea_id}/versions/{version_no}/` | 선택 버전 삭제 | 필요(본인) |
| | 53 | `POST` | `/api/v1/ideas/interview-turn/` | 대화 맥락 해석 | 필요 |
| | 10 | `POST` | `/api/v1/ideas/` | 창업 아이디어 최초 등록 (`v1`) | 필요 |
| | 11 | `GET` | `/api/v1/ideas/{idea_id}/` | 아이디어 상세 및 버전 목록 조회 | 필요(소유자) |
| | 12 | `PATCH` | `/api/v1/ideas/{idea_id}/` | 아이디어 제목 수정 | 필요(소유자) |
| | 13 | `DELETE` | `/api/v1/ideas/{idea_id}/` | 아이디어 삭제 | 필요(소유자) |
| | 14 | `POST` | `/api/v1/ideas/{idea_id}/structure/` | AI 기반 아이디어 구조화 및 누락 항목 진단 | 필요(소유자) |
| | 15 | `POST` | `/api/v1/ideas/{idea_id}/versions/` | 아이디어 개선 버전(`v2+`) 등록 | 필요(소유자) |
| | 16 | `GET` | `/api/v1/ideas/{idea_id}/compare/` | 두 버전(`v1` vs `v2`) 전후 비교 분석 조회 | 필요(소유자) |
| **Analyses** | 17 | `POST` | `/api/v1/ideas/{idea_id}/analyze/` | 종합 분석 실행 (`202` 비동기 접수 / `201` 동기 생성 / `200` 캐시 재사용) | 필요(소유자) |
| | 52 | `GET` | `/api/v1/analysis-jobs/` | 버전별 최근 분석 작업 상태 | 필요(소유자) |
| | 18 | `GET` | `/api/v1/ideas/{idea_id}/reports/` | 아이디어별 생성 보고서 이력 조회 | 필요(소유자) |
| | 19 | `GET` | `/api/v1/reports/{report_id}/` | 종합 분석 보고서 전체 상세 조회 | 필요(소유자) |
| | 20 | `GET` | `/api/v1/reports/{report_id}/companies/` | 유사 스타트업 4단 사례 비교 목록 조회 | 필요(소유자) |
| | 20a | `POST` | `/api/v1/reports/{report_id}/track-b/` | Track B 계산·저장 또는 재사용 | 필요(소유자) |
| | 20b | `GET` | `/api/v1/reports/{report_id}/track-b/` | 저장 결과와 최신 여부 | 필요(소유자) |
| | 20c | `GET` | `/api/v1/reports/{report_id}/programs/{program_id}/` | 선택한 공고의 저장 당시 조건·질문 | 필요(소유자) |
| | 21 | `GET` | `/api/v1/reports/{report_id}/risks/` | 5대 리스크·공백 목록 조회 | 필요(소유자) |
| | 22 | `GET` | `/api/v1/reports/{report_id}/recommendations/` | 맞춤 지원사업·특허·실행과제 목록 조회 | 필요(소유자) |
| | 23 | `PATCH` | `/api/v1/recommendations/{rec_id}/` | 실행 과제 완료 체크 상태 변경 | 필요(소유자) |
| **Datasets** | 24 | `GET` | `/api/v1/datasets/startups/` | 수집된 스타트업 사례 목록 검색/필터 | 불필요 |
| | 25 | `GET` | `/api/v1/datasets/startups/{company_id}/` | 스타트업 상세 및 Fact 시그널 조회 | 불필요 |
| | 26 | `GET` | `/api/v1/datasets/programs/` | 정부 창업·R&D 지원사업 목록 검색/필터 | 불필요 |
| | 27 | `GET` | `/api/v1/datasets/programs/{program_id}/` | 지원사업 공고 상세 조회 | 불필요 |
| | 28 | `GET` | `/api/v1/datasets/patents/search/` | 선행 특허 검색 (검색어별 캐시 + KIPRIS Proxy) | 필요 |
| **Community** | 29 | `GET` | `/api/v1/community/posts/` | 창업 커뮤니티 게시판 목록 조회 | 필요 |
| | 30 | `POST` | `/api/v1/community/posts/` | 창업 커뮤니티 게시글 작성 | 필요 |
| | 31 | `GET` | `/api/v1/community/posts/{post_id}/` | 커뮤니티 게시글 상세 조회 | 필요 |
| | 32 | `PATCH` | `/api/v1/community/posts/{post_id}/` | 커뮤니티 게시글 수정 | 필요(작성자) |
| | 33 | `DELETE` | `/api/v1/community/posts/{post_id}/` | 커뮤니티 게시글 삭제 | 필요(작성자) |
| | 34 | `POST` | `/api/v1/community/posts/{post_id}/like/` | 게시글 좋아요 토글 | 필요 |
| | 35 | `POST` | `/api/v1/community/posts/{post_id}/bookmark/` | 게시글 북마크 토글 | 필요 |
| | 36 | `GET` | `/api/v1/community/posts/{post_id}/comments/` | 게시글 댓글 목록 조회 | 필요 |
| | 37 | `POST` | `/api/v1/community/posts/{post_id}/comments/` | 게시글 댓글/대댓글 작성 | 필요 |
| | 38 | `PATCH` | `/api/v1/community/comments/{comment_id}/` | 댓글 수정 | 필요(작성자) |
| | 39 | `DELETE` | `/api/v1/community/comments/{comment_id}/` | 댓글 삭제 | 필요(작성자) |

---

## 3. 도메인별 상세 API 명세

### 3.1 Auth & Accounts (`/api/v1/accounts/`)

#### 1. 회원가입 API
| 항목 | 내용 |
| --- | --- |
| **Method** | `POST` |
| **Endpoint** | `/api/v1/accounts/signup/` |
| **설명** | 신규 사용자 계정을 생성하고 기본 창업 준비 단계 및 관심 산업을 등록한다. |
| **Request** | JSON Body (`username`, `email`, `password1`, `password2`, `nickname`, `startup_stage`, `interest_fields`). `startup_stage`는 직접 선택 필수이며 누락하면 400을 반환한다. |
| **Response** | `201 Created` (`user` 객체 + `access`, `refresh` JWT 토큰) |
| **인증 필요 여부** | 불필요 (공개 API) |

Request 예시:
```json
{
  "username": "founder_kim",
  "email": "kim@example.com",
  "password1": "Startup!2026",
  "password2": "Startup!2026",
  "nickname": "김창업",
  "startup_stage": "PRE_STARTUP",
  "interest_fields": ["AI/ML", "SaaS/Cloud"]
}
```
Response 예시 (`201 Created`):
```json
{
  "user": {
    "id": 1,
    "username": "founder_kim",
    "email": "kim@example.com",
    "nickname": "김창업",
    "startup_stage": "PRE_STARTUP",
    "interest_fields": ["AI/ML", "SaaS/Cloud"]
  },
  "access": "<jwt_access_token>",
  "refresh": "<jwt_refresh_token>"
}
```

#### 2. 로그인 API
| 항목 | 내용 |
| --- | --- |
| **Method** | `POST` |
| **Endpoint** | `/api/v1/accounts/login/` |
| **설명** | 아이디/비밀번호를 검증하고 JWT Access/Refresh 토큰과 사용자 기본 정보를 반환한다. |
| **Request** | JSON Body (`username`, `password`) |
| **Response** | `200 OK` (`access`, `refresh`, `user` 객체) |
| **인증 필요 여부** | 불필요 (공개 API) |

Request 예시:
```json
{
  "username": "founder_kim",
  "password": "Startup!2026"
}
```
Response 예시 (`200 OK`):
```json
{
  "access": "<jwt_access_token>",
  "refresh": "<jwt_refresh_token>",
  "user": {
    "id": 1,
    "username": "founder_kim",
    "nickname": "김창업",
    "startup_stage": "PRE_STARTUP"
  }
}
```

#### 3. 토큰 갱신 및 로그아웃 API
| 항목 | 내용 |
| --- | --- |
| **Method** | `POST` |
| **Endpoint** | `/api/v1/accounts/token/refresh/` (갱신) · `/api/v1/accounts/logout/` (로그아웃) |
| **설명** | 만료된 Access Token을 Refresh Token으로 재발급하거나, 로그아웃 시 Refresh Token을 블랙리스트에 등록한다. |
| **Request** | JSON Body (`{ "refresh": "<jwt_refresh_token>" }`) |
| **Response** | `200 OK` (`access`/`rotated refresh` 또는 `{"detail": "로그아웃되었습니다."}`) |
| **인증 필요 여부** | 갱신: Refresh Token 보유 시 / 로그아웃: 필요 (`Bearer <access_token>`) |

#### 4. 내 프로필 조회 / 수정 및 타 사용자 팔로우 토글 API
| 항목 | 내용 |
| --- | --- |
| **Method** | `GET`, `PATCH` (프로필) / `POST` (팔로우 토글) |
| **Endpoint** | `/api/v1/accounts/me/` · `/api/v1/accounts/users/{username}/` · `/api/v1/accounts/users/{username}/follow/` |
| **설명** | 내 프로필 조회 및 부분 수정. 아이디·이메일·가입일·통계는 읽기 전용. 닉네임·창업 단계·관심 분야·소개만 수정 가능. 관심 분야는 빈 배열, 소개는 빈 문자열로 지울 수 있다. 타 사용자 공개 프로필 조회 및 팔로우 토글 지원. |
| **Request** | `PATCH /me/`: `{"nickname": "김대표", "startup_stage": "EARLY", "bio": "B2B AI SaaS 준비 중"}` |
| **Response** | `200 OK` (팔로우 토글 시 `{"target_username": "founder_lee", "is_following": true, "follower_count": 14}`) |
| **인증 필요 여부** | 필요 (`/me/`, `/follow/`), 선택 (`/users/{username}/`) |

---

### 3.2 Ideas (`/api/v1/ideas/`)

#### 5. 창업 아이디어 등록 API (Step 01)
| 항목 | 내용 |
| --- | --- |
| **Method** | `POST` |
| **Endpoint** | `/api/v1/ideas/` |
| **설명** | 새 창업 아이디어와 초기 버전(`version_no=1`)을 소유자 전용 비공개로 생성한다. |
| **Request** | JSON Body (아이디어 제목, 해결 문제, 솔루션, 목표 고객, 핵심 기술, 수익 모델, 준비 단계 등) |
| **Response** | `201 Created` (생성된 `StartupIdea` + `current_version` 객체) |
| **인증 필요 여부** | 필요 (`Bearer <access_token>`) |

Request 예시:
```json
{
  "title": "중소 이커머스 셀러용 AI 리뷰·CS 자동 분석 SaaS",
  "problem_statement": "초기 쇼핑몰 운영자는 다채널 리뷰와 반복 고객문의를 수작업으로 응대하느라 운영 비용이 크다.",
  "solution_summary": "오픈마켓·자사몰 API를 연동해 리뷰 감성분석과 CS 자동 응답 초안을 제공하는 웹 SaaS",
  "target_customer": "국내 월 거래액 5천만 원 이하 중소 이커머스 셀러(B2B)",
  "core_technology": "LLM RAG 기반 고객문의 분류 및 감성분석 파이프라인",
  "revenue_model": "월간 연동 쇼핑몰·티켓 수 기반 구독(SaaS)",
  "preparation_stage": "IDEA",
  "has_funding_need": null,
  "has_mvp": null,
  "applicant_context": {"business_region": "광주", "founded_on": null, "team_size": 2},
  "supplemental_inputs": {
    "responses": {
      "has_funding_need": {"answer_status": "UNKNOWN", "value": null, "selected_option": "COST_NOT_ESTIMATED"},
      "has_mvp": {"answer_status": "UNANSWERED", "value": null},
      "funding.available_budget": {"answer_status": "ANSWERED", "value": 0}
    },
    "confirmed_fields": ["funding.available_budget"]
  }
}
```
**등록 전 대화형 질문 생성** — `POST /api/v1/ideas/draft-questions/`에 `solution_summary`(1~10,000자)를 전송한다. 선택값 `extract: true`를 추가하면 응답에 원문과 대조한 `inputs`(제목·고객·문제·기술·수익모델), `summary`, 선택적 `examples`(같은 항목별 작성 예시)가 추가된다. 예시는 확정 사실과 분리한다. 생성 예시 중 원문에서 직접 대조되는 문구만 응답에 포함하며, 검증하지 못한 제안은 화면의 사용자 맥락·빈칸 형식으로 대체한다. 사용자 인증이 필요하며 유효한 요청은 AI 호출 한도에 포함한다. 질문 생성 시 이메일·전화번호·주민번호·URL 형식을 마스킹한다. 원문 전체의 비식별화를 보장하지 않는다. 이 요청 자체는 저장하지 않는다. 응답의 `questions` 객체에는 `target_customer`, `problem_statement`, `core_technology`, `revenue_model`별 질문이 포함될 수 있다. 누락되거나 생성에 실패한 질문은 화면에서 기본 문구로 대체한다. title은 이름을 명시한 구절이 원문에 있을 때만 추출한다. 단순 설명을 이름으로 간주하거나 다른 항목에 생성한 이름 질문은 제외한다.

**아이디어 등록과 새 버전 생성에 같은 입력 규칙을 적용한다.**

- 제품 준비 단계 `preparation_stage`는 직접 선택한다. `has_mvp`는 생략할 수 있으며 생략과 `null`은 미확인, `false`는 미보유다. `IDEA`와 보유(`true`), `MVP`와 미보유(`false`) 조합은 `400`을 반환한다. 화면에서 두 값을 다시 확인하도록 안내한다.
- 자금 지원 필요 여부는 세 선택지 중 하나를 받는다. 지원 필요와 현재 예산으로 진행은 `has_funding_need`에 각각 `true`, `false`를 보내거나 보완 답변에 `ANSWERED`와 불리언 값을 보낸다. 기본 입력과 보완 답변을 함께 보내면 두 값이 일치해야 한다.
- 비용 미산정 선택 시 위 예시처럼 `supplemental_inputs.responses.has_funding_need`에 `answer_status=UNKNOWN`, `selected_option=COST_NOT_ESTIMATED`를 함께 보낸다. 이 경우 최상위 `has_funding_need`는 생략하거나 `null`로 보낸다. 선택 정보 없이 `null`만 보내거나 자금 질문을 건너뛰면 `400`을 반환한다.
- 기존 버전의 구조화·분석 요청도 위 두 기준을 먼저 확인한다. 오류 시 `error.details.has_mvp` 또는 `error.details.has_funding_need`로 안내하며 AI 한도를 차감하지 않는다. 과거 버전이나 보고서는 수정하지 않고, 확인한 답변으로 새 버전을 등록해 분석한다.
- `applicant_context`는 선택이다. 사업장 지역, 설립일(YYYY-MM-DD), 팀 규모(1 이상 정수)는 미확인 시 `null`이다. 서버가 버전 생성 당시 프로필의 창업 단계를 추가한다. 기존 버전과 보고서는 프로필 변경의 영향을 받지 않는다.
- `supplemental_inputs.responses`는 질문별 객체다. `ANSWERED`에는 실제 값을 넣고 `NONE`(없음), `UNKNOWN`(모름), `UNANSWERED`(미응답)에는 `null`을 쓴다. `funding.estimated_cost`와 `funding.available_budget`은 0 이상 정수(원)다. 원래 선택은 `selected_option`, 직접 확인한 경로는 `confirmed_fields`에 담을 수 있다.
- 현행 버전 생성 API는 입력 전체를 전송한다. 보완 답변을 자동으로 복사하지 않는다. 기존 DB에서 응답 출처가 불명확한 종전 기본값은 `null`로 변환하고 원래 값은 조회용 `supplemental_inputs.legacy_unverified`에 보관한다. 새 버전에 이 키를 보내지 않는다.
- Track A 1.1은 MVP와 자금 키를 모두 포함하며 값으로 `null`을 허용한다. 기존 1.0은 불리언만 허용한다. 보완 입력은 동일 버전에서 별도로 조회하며 Track A JSON에 추가하지 않는다.

Response 예시 (`201 Created`):
```json
{
  "id": 12,
  "title": "중소 이커머스 셀러용 AI 리뷰·CS 자동 분석 SaaS",
  "latest_version_no": 1,
  "current_version": {
    "id": 21,
    "version_no": 1,
    "preparation_stage": "IDEA",
    "structured_keywords": {},
    "missing_fields": []
  },
  "created_at": "2026-12-10T10:15:00Z"
}
```

#### 6. 내 아이디어 목록 및 상세 조회 / 수정 / 삭제 API
| 항목 | 내용 |
| --- | --- |
| **Method** | `GET`, `PATCH`, `DELETE` |
| **Endpoint** | `/api/v1/ideas/` (목록) · `/api/v1/ideas/{idea_id}/` (상세/수정/삭제) |
| **설명** | 로그인 사용자가 소유한 아이디어 목록과 버전 이력(`versions`)을 조회하거나, 제목 수정 및 삭제한다. |
| **Request** | `PATCH`: `{"title": "수정된 아이디어 제목"}` |
| **제목 변경** | 제목이 바뀌면 모든 버전의 구조화 결과와 임베딩을 초기화한다. 다음 분석에서 새 제목으로 다시 계산한다. 기존 보고서는 이력으로 보존하며, 보고서 상세에는 분석 당시 저장한 제목을 표시한다. |
| **Response** | `200 OK` (상세 조회 시 `versions` 배열 + 최근 최종 보고서의 `latest_report_id` 반환) / `204 No Content` (`DELETE`) |
| **인증 필요 여부** | 필요 (소유자 본인만 접근 가능) |

#### 7. AI 기반 아이디어 구조화 API (Step 02)
| 항목 | 내용 |
| --- | --- |
| **Method** | `POST` |
| **Endpoint** | `/api/v1/ideas/{idea_id}/structure/` |
| **설명** | 최신(또는 지정) `IdeaVersion`을 AI로 분석하여 핵심 키워드, 표준 산업 태그, 고객 유형과 외부 API 질의용 핵심 명사 키워드(`search_queries`) 및 누락·모호 정보를 추출한다. |
| **Request** | JSON Body (`{ "version_no": 1 }`) |
| **Response** | `200 OK` (`structured_keywords`, `search_queries`, `missing_fields` 목록) |
| **인증 필요 여부** | 필요 (소유자 전용, `ai_analysis` Throttle 적용) |

Response 예시 (`200 OK`):
```json
{
  "idea_id": 12,
  "version_no": 1,
  "structured_keywords": {
    "core_keywords": ["리뷰분석", "CS자동화", "이커머스", "RAG챗봇", "B2B SaaS"],
    "industry_tags": ["AI/ML", "SaaS/Cloud", "Commerce/Platform"],
    "target_customer_type": "B2B",
    "revenue_model": "SUBSCRIPTION"
  },
  "search_queries": {
    "patent_queries": ["리뷰 감성분석", "고객문의 자동응답", "자연어처리 챗봇"],
    "trend_queries": ["AI CS 자동화", "이커머스 SaaS", "리뷰 분석"]
  },
  "missing_fields": [
    {
      "field": "core_technology",
      "question": "오픈마켓(스마트스토어·쿠팡 등) API 연동 범위와 오답률(환각) 검증 기준이 구체화되지 않았습니다."
    },
    {
      "field": "market_validation",
      "question": "초기 베타 테스트 대상 셀러 확보 여부 및 월 구독료 지불 의향 가격대가 누락되었습니다."
    }
  ]
}
```

<a id="risk-comparison"></a>

#### 8. 아이디어 개선 버전 생성 및 전후 비교 API (Step 08)
| 항목 | 내용 |
| --- | --- |
| **Method** | `POST` (새 버전 등록) / `GET` (전후 비교) |
| **Endpoint** | `/api/v1/ideas/{idea_id}/versions/` · `/api/v1/ideas/{idea_id}/compare/?base=1&target=2` |
| **설명** | 분석 보고서 피드백을 반영해 개선 버전(`v2`)을 생성하고, 두 버전 간 점수·리스크·유사기업 변화를 비교한다. |
| **Request** | `POST /versions/`: 아이디어 입력 필드 전체 (`problem_statement`, `solution_summary`, `has_mvp`, `core_technology` 등) |
| **Response** | `201 Created` (`POST`) / `200 OK` (`GET /compare/`) |
| **비교 가능 여부** | 두 버전 모두 현재 입력과 일치하는 최종 보고서가 있을 때만 `comparison_available=true`다. 그 외에는 AI 호출 없이 `changed_fields`와 분석이 필요한 버전을 안내하는 `next_focus`를 반환한다. 이때 `score_delta`와 미분석 버전의 `high_risk_count`, `similar_company_count`는 `null`이며 기업 및 리스크 변화 목록은 빈 배열이다. 리스크 조회가 불가능하면 건수는 `null`이다. 정상 조회 후 고위험이 없을 때만 0이다. |
| **리스크 변화** | `risk_changes`는 같은 리스크 코드의 이전·현재 판정(`before`, `after`)과 변화(`change`) 목록이다. 비교 자료가 없으면 `null`이다. 양쪽 모두 판정 가능할 때만 해소(RESOLVED)·완화(IMPROVED)·악화(WORSENED)·유지(UNCHANGED)를 구분한다. 한쪽이 누락 또는 미확인이면 NEEDS_REVIEW다. 기존 `resolved_risks`는 HIGH에서 NO_GAP_FOUND로 바뀐 항목만, `remaining_risks`는 비교 버전의 HIGH 항목을 담는다. |
| **추천 과제 변화** | 두 최종 보고서의 Track B 결과가 유효하면 `recommendation_changes`에 활성 과제의 추가·제외·변경 제목 목록(`added`, `removed`, `updated`)을 반환한다. 과제 키로 대조하고 제목 또는 지문이 바뀐 항목을 변경으로 분류한다. 자료가 부족하면 `null`이다. |
| **인증 필요 여부** | 필요 (소유자 전용). AI 요약을 요청할 때만 `ai_analysis` 한도를 차감한다. |

Response 예시 (`GET /compare/`, `200 OK`):
```json
{
  "idea_id": 12,
  "comparison_available": true,
  "base_version": { "version_no": 1, "overall_score": 62, "high_risk_count": 3 },
  "target_version": { "version_no": 2, "overall_score": 78, "high_risk_count": 1 },
  "score_delta": 16,
  "risk_changes": [
    {"risk_type":"TECH_VALIDATION_GAP","before":"HIGH","after":"NO_GAP_FOUND","change":"RESOLVED"},
    {"risk_type":"MARKET_VALIDATION_GAP","before":"HIGH","after":"MEDIUM","change":"IMPROVED"},
    {"risk_type":"FUNDING_GAP","before":"HIGH","after":"HIGH","change":"UNCHANGED"},
    {"risk_type":"COMPETITION_OVERLAP","before":"LOW","after":"LOW","change":"UNCHANGED"},
    {"risk_type":"TECH_DIFF_REVIEW","before":"LOW","after":"LOW","change":"UNCHANGED"}
  ],
  "resolved_risks": ["TECH_VALIDATION_GAP"],
  "remaining_risks": ["FUNDING_GAP"],
  "ai_diff_summary": "기술 검증 공백은 확인한 범위에서 해소됐고, 고객 검증 리스크는 중간으로 완화됐어요. 자금 부족은 여전히 높아요."
}
```

---

### 3.3 Analyses & Recommendations (`/api/v1/ideas/{id}/analyze/`, `/api/v1/reports/`)
<a id="analysis-contract"></a>

#### 9. 종합 분석 실행 API (Step 03~07 일괄 파이프라인)
| 항목 | 내용 |
| --- | --- |
| **Method** | `POST` |
| **Endpoint** | `/api/v1/ideas/{idea_id}/analyze/` |
| **설명** | Track A 1.1 → 같은 버전의 Track B 저장 → 평가·AI-04 → 최종 저장을 순서대로 실행한다. `force_refresh=false`이면 유효한 최종 보고서는 재사용하고 중간 보고서는 같은 ID로 이어서 처리한다. 강제 재분석은 기존 보고서를 유지하고 새 보고서를 생성한다. |
| **상태** | 분석 실행·목록·상세의 `status=TRACK_A_COMPLETED`는 중간 결과다. `track_b_status`는 `NOT_STARTED`, `PENDING`, `FAILED`, `COMPLETED` 중 하나다. `status=COMPLETED`는 Track B까지 마친 최종 보고서에만 사용한다. 점수와 캐시 적중 여부로 완료를 판단하지 않는다. |
| **Request** | JSON Body (`{ "version_no": 1, "force_refresh": false }`) |
| **Response** | **비동기 접수 `202 Accepted`** / **동기 신규 분석 생성 `201 Created`** (`cached: false`) / **기존 보고서 캐시 재사용: `200 OK`** (`cached: true`) |
| **인증 필요 여부** | 필요 (소유자 전용, `ai_analysis` 적용. `cached=true`이면 한도를 차감하지 않음) |

##### 백그라운드 분석 계약

- P06은 `POST /api/v1/ideas/{idea_id}/analyze/`에 `Prefer: respond-async` 헤더와 `version_no`, `revision`, `force_refresh`를 전달한다. 구조화도 서버 작업에 포함한다. 기존 동기 요청은 헤더 없이 유지한다.
- 202는 작업 접수 또는 같은 버전의 진행 중인 작업 반환이다. 중복 접수와 최종 캐시 적중(200)은 한도를 추가 차감하지 않는다. 분석 접수 시 원본을 잠근다. 진행 중 재구조화·제목 변경·대상 삭제는 409다.
- `GET /api/v1/analysis-jobs/`는 로그인한 소유자의 버전별 최신 작업 배열을 반환한다. 202 응답은 아래 객체 한 개다. 완료 시에만 보고서 ID가 있다. 중간 단계와 작업 실패는 보고서 완료와 구분한다.
- 작업 상태는 QUEUED → RUNNING → COMPLETED 또는 FAILED, 단계는 STRUCTURE → COMPANIES → MARKET → RISKS → REPORT다. 동일 버전 재시도는 저장된 유효 근거를 재사용한다. 강제 재분석 시 기존 이력을 보존한다.

```json
{"job_id":7,"idea_id":12,"title":"문의 도우미","version_no":2,"status":"RUNNING","stage":"MARKET","report_id":null,"updated_at":"2026-12-20T01:00:00+00:00"}
```

영역별 점수는 [시범 평가 기준](05_추천_기능_설계서.md)을 따른다. 근거가 부족한 영역과 종합점수는 null이다.

Response 예시 (`201 Created` 신규 생성 / `200 OK` 캐시 재사용 시 `"cached": true`):
```json
{
  "report_id": 45,
  "idea_id": 12,
  "version_no": 1,
  "status": "COMPLETED",
  "track_b_status": "COMPLETED",
  "cached": false,
  "overall_score": null,
  "external_api_status": {
    "naver_trend": "ok",
    "naver_news": "ok",
    "kipris": "cache_hit"
  },
  "is_fallback": false,
  "created_at": "2026-12-10T10:20:11Z"
}
```

동기 호출의 Track B 입력 오류는 400, 갱신 충돌은 409, 저장 실패는 503이다. 비동기 접수 후 발생한 오류는 작업 조회의 `FAILED`와 `stage`로 확인한다. AI-04만 실패하면 서버 근거로 요약·로드맵을 구성하고 `is_fallback=true`, `market_tech_analysis.ai04_status=fallback`을 표시한다. 이미 저장된 Track B 결과와 과제 완료 기록은 유지한다.

#### 10. 종합 분석 보고서 상세 조회 API (Step 07)

P07의 `risk_assessments`는 경쟁 근거와 일부 특허 한계를 사용자 표현으로 변환한다. 원본 분석 기록과 수치, API 필드 구조는 유지한다. 신규 보고서의 `analysis_limitations`에는 비교 범위와 점수 보류 사유를 담고, 지원사업이 있으면 자격·업종·지역·업력·신청 기간 확인을 안내한다. P10의 추천 항목과 순서를 유지한다.

F34는 이 상세 응답의 `status`와 `track_b_status`가 모두 `COMPLETED`일 때 클라이언트에서 PDF를 생성한다. `overall_score: null`은 출력 가능한 보류 상태로 유지한다. 다운로드 전용 API를 추가하지 않으며 출력 시 재분석이나 점수 재계산을 수행하지 않는다.


> 종합 상세에는 같은 보고서의 `risk_assessments`, `risk_gaps`, `recommendations`와 공고·특허 추천, 최신 과제 체크 상태가 포함된다. [하위 API](#track-b-storage-api)도 유지한다. track_b_status가 COMPLETED여도 전체 status가 TRACK_A_COMPLETED이면 중간 결과다. Track B 하위 경로의 비소유자 응답은 404다.
| 항목 | 내용 |
| --- | --- |
| **Method** | `GET` |
| **Endpoint** | `/api/v1/reports/{report_id}/` |
| **설명** | 종합 보고서의 7대 섹션(개요, 유사기업, 시장·기술 분석, 평가 근거, 리스크·공백, 맞춤 추천 및 실행 로드맵, 데이터 출처·분석 한계)을 반환한다. |
| **Request** | 없음 (`Path: report_id`) |
| **Response** | `200 OK` (종합 분석 보고서 JSON 전체) |
| **인증 필요 여부** | 필요 (소유자 본인만 조회 가능) |

Response 예시 (`200 OK`):
```json
{
  "id": 45,
  "status": "COMPLETED",
  "track_b_status": "COMPLETED",
  "idea_title": "중소 이커머스 셀러용 AI 리뷰·CS 자동 분석 SaaS",
  "version_no": 1,
  "overall_score": 74,
  "score_breakdown": {
    "market": 100,
    "differentiation": 62.5,
    "tech_readiness": 75,
    "business_model": 50,
    "execution_readiness": 75
  },
  "executive_summary": "이커머스 셀러용 AI CS 자동화 수요는 높으나, 기존 유사 B2B SaaS 대비 마켓플레이스 연동 차별화와 정확도 실증 근거 보강이 필요합니다.",
  "market_tech_analysis": {
    "verified_facts": ["KDB·YC IT 스타트업 데이터셋 내 이커머스·AI CS 관련 유사 기업 18건 확인"],
    "analytical_hypotheses": ["초기 도입 장벽 완화를 위해 카페24·스마트스토어 원클릭 앱스토어 배포 전략이 유리할 것으로 추정"]
  },
  "evaluation_rationale": [
    { "criterion": "차별화", "fact": "유사 B2B SaaS 기업 5건 중 3건이 활성 운영 중", "impact": "중립" }
  ],
  "trend_snapshot": {
    "source": "NAVER_DATALAB",
    "note": "절대 검색량이 아닌 기간 내 최댓값=100 기준 상대 검색 관심도 지수",
    "keywords": ["AI CS 자동화", "이커머스 SaaS"],
    "series": [
      { "period": "2026-09-01", "ratio": 74.2 },
      { "period": "2026-10-01", "ratio": 86.5 },
      { "period": "2026-11-01", "ratio": 100.0 }
    ]
  },
  "external_api_status": {
    "naver_trend": "ok",
    "naver_news": "ok",
    "kipris": "cache_hit"
  },
  "similar_companies": [],
  "risk_gaps": [],
  "recommendations": [],
  "roadmap_summary": [
    { "phase": "1~2주", "task": "유사 중단 사례 2건 분석 및 차별화 가설 재정의" },
    { "phase": "1개월", "task": "예비창업패키지 지원서 작성 및 KIPRIS 선행특허 3건 회피설계 검토" }
  ],
  "data_sources_used": ["한국산업은행 KDB 넥스트라운드 CSV", "yc-oss/api", "창업진흥원 K-Startup v02", "NAVER API HUB", "KIPRIS Plus"],
  "analysis_limitations": "기업 소개 및 공개 공시·뉴스·검색 트렌드 지수만으로는 개별 기업의 내부 실패 원인을 단정할 수 없으며, 가설은 고객 인터뷰로 검증해야 합니다."
}
```

신규 보고서의 `roadmap_summary[]`는 `task_key`로 저장된 과제와 연결한다. 선택 필드 `ai_suggestion`의 `method`는 수행 방법, `observe`는 기록할 결과다. 둘 중 하나라도 유효하지 않으면 제안 객체를 생략한다. 과제 제목·순위·완료 기준은 기존 추천 결과를 따른다. `market_tech_analysis.ai04_status`는 요약의 출처를 판별하며, 과제별 제안 유무는 각 과제에서 확인한다.

보고서의 선택 항목 `market_tech_analysis.related_examples`는 직접 선정된 기업이 없을 때 제시하는 참고 사례 목록이다. 각 사례에 `company_id`, `name`, `reason`, `source_name`, `source_url`, `collected_at`을 저장한다. 기존 보고서에서 항목이 없으면 빈 목록으로 처리한다. 보고서의 유사 기업 상세 경로는 직접 선정 기업에만 사용한다.

**SCRUM-63 추가 보고서 필드** (`GET /api/v1/reports/{report_id}/`, 기존 보고서 호환)
- 최상위 읽기 전용 `author_nickname`: 보고서 표지용 작성자 닉네임(없으면 `username` 또는 빈 문자열)
- `market_tech_analysis.positioning`: 1,091개 스타트업 임베딩 기반 4사분면 좌표(`x`, `y`, `mean_x`, `mean_y`, `delta_x`, `delta_y`, `sample_count`, `archetype`, `archetype_desc`, `source`)
- `market_tech_analysis.answer_fidelity`: 5파트 사용자 답변 성실도(`score`, `threshold`, `low_confidence`, `parts[]`)
- `market_tech_analysis.bm_summary`: 02장 사업모델·수요 진단 요약 문자열
- `market_tech_analysis.bm_metrics`: 02장 구어체 확인 지표(`solution`, `target_customer`, `problem`, `revenue_model`)
- `market_tech_analysis.page_summaries`: 02~05장 하단 페이지별 분석 요약(`market`, `landscape`, `risks`, `programs`)
- `positioning`/`answer_fidelity`가 없는 과거 보고서는 클라이언트가 저장된 스냅샷으로 동일한 구조의 대체 값을 계산한다.

**기업 비교 응답과 점수 해석**

- `similar_companies`는 직접 선정된 기업이다. `market_tech_analysis.related_examples`는 별도 참고 사례로, 직접 선정 수와 경쟁 중복 판정에서 제외한다.
- 외부 기업 보완 검색 결과를 담는 `company_discovery`는 제공하지 않는다. 네이버 뉴스 조회 상태로 기업 선정 성공 여부를 판단하지 않는다.
- 직접 선정 수가 0이어도 `score_breakdown.differentiation`과 `overall_score`는 숫자일 수 있다. [선정 및 평가 기준](05_추천_기능_설계서.md#company-discovery)에 따라 응답에 저장된 점수와 근거를 사용한다.


#### 11. 보고서 하위 리소스 및 실행 과제 완료 체크 API

아래 응답은 주요 필드 발췌다. 실제 [Track B 저장·조회](#track-b-storage-api)와 [관심 공고 선택](#program-discovery) 계약을 함께 적용한다.

| 항목 | 내용 |
| --- | --- |
| **Method** | `GET` (하위 조회) / `PATCH` (체크 상태 변경) |
| **Endpoint** | `/api/v1/reports/{report_id}/companies/` · `/api/v1/reports/{report_id}/risks/` · `/api/v1/reports/{report_id}/recommendations/` · `/api/v1/recommendations/{rec_id}/` |
| **설명** | 유사 기업 4단 카드(`fact_summary_json`, `comparison_json`, `hypothesis_json`) 분리 조회, 리스크 목록 조회, 추천 실행 과제 조회 및 사용자의 실행 완료(`is_completed`) 체크 업데이트. |
| **Request** | `PATCH /recommendations/{rec_id}/`: `{"is_completed": true}` |
| **Response** | `200 OK` (`{"id": 103, "is_completed": true, "completed_at": "2026-12-10T11:05:00Z"}`) |
| **인증 필요 여부** | 필요 (`GET`·`PATCH` 모두 해당 보고서가 연결된 아이디어의 소유자 전용) |

---

### 3.4 Datasets (`/api/v1/datasets/`)

#### 12. 스타트업 사례 목록 및 상세 조회 API
| 항목 | 내용 |
| --- | --- |
| **Method** | `GET` |
| **Endpoint** | `/api/v1/datasets/startups/` (목록) · `/api/v1/datasets/startups/{company_id}/` (상세) |
| **설명** | 수집된 1,550건+ IT 스타트업 데이터(KDB IT + YC IT)를 검색어(`q`), 상태(`status=ACTIVE,INACTIVE,CLOSED,UNKNOWN`), 산업(`industry`), 출처(`source=KDB_NEXTROUND,YC_OSS`) 기준으로 필터링하고, 상세 조회 시 연결된 `CompanySignal` Fact를 함께 반환한다. |
| **Request** | Query: `?q=AI&source=KDB_NEXTROUND&industry=AI/ML&page=1` |
| **Response** | `200 OK` (페이지네이션된 스타트업 목록 또는 상세 + `signals` 배열) |
| **인증 필요 여부** | 불필요 (공개 API) |

Response 예시 (`200 OK`):
```json
{
  "count": 980,
  "results": [
    {
      "id": 102,
      "company_name": "주식회사 라이너",
      "summary_ko": "신뢰할 수 있는 AI를 통해 정보 탐색을 혁신하는 AI 검색 에이전트",
      "structured_customer": "글로벌 지식 근로자 및 연구자",
      "structured_tech": "출처 검증 기반 AI 검색 에이전트",
      "operating_status": "UNKNOWN",
      "industry_tags": ["AI/ML", "SaaS/Cloud"],
      "country": "KR",
      "source_name": "KDB_NEXTROUND",
      "collected_at": "2026-12-10T09:00:00Z"
    }
  ]
}
```

#### 13. 정부 지원사업 공고 목록 및 상세 조회 API
| 항목 | 내용 |
| --- | --- |
| **Method** | `GET` |
| **Endpoint** | `/api/v1/datasets/programs/` · `/api/v1/datasets/programs/{program_id}/` |
| **설명** | K-Startup v02에서 수집된 지원사업을 분야(`category=FUNDING,RND,PROTOTYPE,MENTORING`), 창업단계(`stage`), 접수중 여부(`active_only=true`)로 필터 조회한다. |
| **Request** | Query: `?category=RND&stage=PRE_STARTUP&active_only=true&q=시제품` |
| **Response** | `200 OK` (공고명, 주관기관, 접수 시작/마감일, 대상 단계, `detail_url` 및 출처 표기 반환) |
| **인증 필요 여부** | 불필요 (공개 API) |

구현 범위(SCRUM-25, 2026-12-18): 공개 읽기 전용 목록/상세이며 POST/PATCH는 제공하지 않는다. 목록 기본값은 전체(마감 공고 포함), active_only=true/1일 때 접수 중만 조회한다. false/0도 허용하며 다른 불리언 값·잘못된 category/stage는 400이다. category에 GLOBAL도 포함하고, stage는 해당 단계와 명시된 ALL을 포함한다. NULL 단계는 적격/ALL로 추정하지 않는다. page/page_size로 페이지 조회한다(기본 12, 최대 100).

응답은 source_name, external_id, title, organization_name, program_category, target_stage, eligibility_summary, apply_start_date, apply_end_date, is_always_open, detail_url, hashtags, collected_at, source_url, description, support_summary와 application_status, reference_note, needs_review를 포함한다. 기관·분류·단계·원문 URL 미확인은 NULL이다. source_payload 원문 JSON과 embedding_vector는 공개 응답에 포함하지 않는다.

application_status는 OPEN/CLOSED/SCHEDULED/UNKNOWN이며 현재 한국 날짜와 저장한 공식 기간·모집 표시로 계산한다. 날짜만 있을 때 마감 당일은 포함하되 실제 마감 시각은 원문 확인 대상이다. CLOSED의 reference_note는 '지난 모집 참고 · 다음 일정 미확인'이다. SCHEDULED는 공식 미래 접수일이며 예측이 아니다. 접수 상태와 신청자 자격 판정은 구분한다. 자동 수집 예약과 모집 시기 예측은 구현하지 않았다.

#### 14. 선행 특허 검색 API (DB 캐시 + KIPRIS Plus Proxy)
| 항목 | 내용 |
| --- | --- |
| **Method** | `GET` |
| **Endpoint** | `/api/v1/datasets/patents/search/` |
| **설명** | 키워드(`q`)로 선행 특허를 조회한다. 14일 이내 로컬 `PatentRecord` 캐시가 있으면 즉시 반환하고, 없을 경우에만 서버 측 `KIPRIS_API_KEY`로 KIPRIS Plus를 호출 후 캐싱한다. |
| **Request** | Query: `?q=리뷰 감성분석&limit=10` |
| **Response** | `200 OK` (`query`, `cache_hit`, `source`, `results` 특허 목록) |
| **인증 필요 여부** | 필요 (무단 외부 API 쿼터 소진 방지용 인증 + `patent_proxy` Throttle 적용) |

Response 예시 (`200 OK`):
```json
{
  "query": "리뷰 감성분석",
  "cache_hit": true,
  "source": "KIPRIS_PLUS",
  "results": [
    {
      "id": 18,
      "application_no": "1020230041234",
      "title": "자연어처리 기반 전자상거래 상품 리뷰 감성분석 및 자동 응대 시스템",
      "ipc_code": "G06Q 30/02",
      "applicant_name": "(주)커머스랩",
      "application_date": "2023-03-29",
      "legal_status": "공개"
    }
  ]
}
```

---

### 3.5 Community (`/api/v1/community/`)

#### 15. 창업 커뮤니티 게시글 목록 및 글 작성 API
| 항목 | 내용 |
| --- | --- |
| **Method** | `GET` (목록) / `POST` (작성) |
| **Endpoint** | `/api/v1/community/posts/` |
| **설명** | IT 창업자 커뮤니티 게시글 목록을 카테고리(`category=FREE,QNA,TIP,TEAM`), 태그(`tag`), 검색어(`q`)로 필터 조회하거나 새 게시글을 작성한다. |
| **Request** | `GET` Query: `?category=QNA&tag=AI/ML&sort=latest` / `POST`: JSON Body (`category`, `title`, `content`, `tags`, 선택 `public_summary`) |
| **Response** | `200 OK` (`GET`) / `201 Created` (`POST`: 생성된 게시글 상세) |
| **인증 필요 여부** | 목록 조회·글 작성 모두 필요 (`Bearer <access_token>`). 비로그인 요청은 `401 Unauthorized`. |

Request 예시 (`POST`):
```json
{
  "category": "QNA",
  "title": "예비창업패키지 지원할 때 MVP 수준이 어느 정도여야 유리할까요?",
  "content": "B2B SaaS 준비 중인데 피그마 프로토타입만으로 충분한지, 실제 작동하는 데모까지 만들어야 하는지 선배 창업자분들 경험 궁금합니다.",
  "tags": ["AI/ML", "SaaS/Cloud", "지원사업"]
}
```

목록은 `page` 기준 기본 12건이며 `count`, `next`, `previous`, `results`를 반환한다. `mine=true`, `bookmarked=true`, `sort=latest|likes`를 조합할 수 있다.

P15 내 활동은 기존 `GET /ideas/`와 `GET /ideas/{id}/reports/`로 본인의 등록 아이디어와 아이디어별 분석 이력을 조회한다. 게시글 목록의 `mine=true`는 본인 작성 글 전체를 반환한다. `shared=true`는 `mine` 지정 여부와 관계없이 본인 글 중 `public_summary`가 비어 있지 않은 글만 페이지 분할 전에 선별한다. 공유 해제 시 다음 조회부터 제외한다.

`public_summary`는 작성자가 직접 입력해 회원에게 공개하는 문자열이다. 비공개 아이디어·보고서 원문은 자동으로 가져오지 않는다. 생성 시 생략하면 빈 문자열, 수정 시 생략하면 기존 값 유지, 공유 해제 시 빈 문자열로 PATCH한다.

#### 16. 게시글 상세·수정·삭제 / 좋아요·북마크 토글 / 댓글 API
| 항목 | 내용 |
| --- | --- |
| **Method** | `GET`, `PATCH`, `DELETE`, `POST` |
| **Endpoint** | `/api/v1/community/posts/{post_id}/` · `/like/` · `/bookmark/` · `/comments/` · `/api/v1/community/comments/{comment_id}/` |
| **설명** | 게시글 상세 열람(조회수 +1), 작성자 수정/삭제, 좋아요/북마크 토글, 댓글 및 대댓글 CRUD. |
| **Request** | `POST /comments/`: `{"content": "초기 실증은 테크노파크 연계 과제를 먼저 노려보시는 걸 추천합니다.", "parent_id": null}` |
| **Response** | `200 OK` / `201 Created` (토글 시 `{"liked": true, "like_count": 7}`) / 삭제 시 `204 No Content`. 댓글 삭제 시 하위 답글도 삭제된다. |
| **인증 필요 여부** | 게시글·댓글 조회, 좋아요·북마크 토글, 댓글 작성 및 게시글·댓글 수정·삭제 모두 필요 (`Bearer <access_token>`). 수정·삭제는 작성자만 가능하다. 비로그인 요청은 `401 Unauthorized`, 로그인 사용자의 타인 글·댓글 수정·삭제 요청은 `403 Forbidden`. |

<a id="track-b-storage-api"></a>

### Track B 결과 저장·하위 조회·완료 체크 구현 계약 · 2026-12-19

3.3절의 리스크·추천·완료 경로를 구현했다. 종합 실행에서도 같은 저장 함수를 사용하며 전용 경로에서 세부 결과를 조회할 수 있다. 모든 경로는 JWT 인증·아이디어 소유자 전용이다. 비소유자/없는 ID는 404, 미인증은 401이다.

| Method | Endpoint | 요청 및 응답 |
| --- | --- | --- |
| POST | /api/v1/reports/{report_id}/track-b/ | 본문 {} 또는 {"force_refresh":true,"programs_requested":false}. 두 옵션은 선택 boolean. 새 저장/재계산 201, 저장본 재사용 200·cached=true |
| GET | /api/v1/reports/{report_id}/track-b/ | report_id/status/track_b_status/result_available/result_is_current/result, risk_assessments/risk_gaps/recommendations/program_recommendations |
| GET | /api/v1/reports/{report_id}/risks/ | 공통 상태 필드 및 risk_assessments/risk_gaps. 확인된 리스크 행에 실제 id/report_id 포함 |
| GET | /api/v1/reports/{report_id}/recommendations/ | 공통 상태 필드 및 recommendations/program_recommendations. 기본 현재 과제, ?include_inactive=true로 이전 과제도 포함 |
| PATCH | /api/v1/recommendations/{rec_id}/ | 정확히 {"is_completed":true} 또는 false. 현재 과제 정보와 서버가 기록한 completed_at 반환 |

POST는 저장 1.1 보고서와 버전 응답을 서버에서 읽고 계산한다. 클라이언트가 계산한 결과·점수·소유자·자원 FK·완료 시각 등 다른 키는 400이다. 직접 전달하는 공고 조건 검토/특허 관련성 검토는 이 공개 요청에 포함하지 않는다.

미실행/최초 저장 실패의 목록과 result는 null이고 result_available=false이다. 계산이 정상 완료된 실제 0건만 []이다. risk_assessments는 5개 상태와 질문/부족 근거를 유지하고 risk_gaps에는 CONFIRMED_GAP만 저장한다. 일반 자원은 risk_gap_id=null, 적합도를 계산하지 않은 일반 과제는 relevance_score=null이다.

result_is_current는 저장 당시의 Track A와 버전 입력 해시 일치 및 Track B 완료 여부이며, 공고가 지금도 접수 중이라는 뜻은 아니다. 공고 검토 시각·원문·마감은 저장 스냅샷으로 제공하고 과거 마감 경과는 deadline_note로 안내한다. 최종 완료 전에는 Track B 재계산을 요청할 수 있다. 완료된 보고서에서 공고를 다시 검토하려면 analyze에 force_refresh=true를 보내 새 보고서를 생성한다.

같은 내용의 과제는 재계산 후 id와 is_completed/completed_at을 유지한다. 완료 기준·설명 등 작업 내용이 바뀌면 새 미완료 행이며 이전 행은 is_active=false로 보존한다. 근거·순위만 바뀌어도 체크는 유지한다. 이전 과제 체크는 409, true 반복은 시각 보존, false는 시각 null이다. 별도 보고서/버전에 완료 체크를 복사하지 않는다.

저장은 원자적이며 실패 시 부분 결과를 남기지 않는다. 최초 실패의 track_b_status는 FAILED, 기존 성공본의 재계산 실패는 기존 성공본/체크를 보존한다. 검증 오류 400, Track A 미완료·진행 중·최종 갱신 충돌 409, 저장 실패 503이다.

Track B 저장은 track_b_status=COMPLETED까지만 갱신한다. status=TRACK_A_COMPLETED와 overall_score는 유지한다. 최종 status=COMPLETED인 보고서는 저장본 조회/캐시 재사용·과제 체크만 가능하며 강제 재계산/선택 변경은 새 분석 보고서가 필요하다. 종합 평가/AI-04/화면 연결 완료를 뜻하지 않는다.

[결과 저장 검증 기록 · 2026-12-19](../CHANGELOG.md#track-b-validation)

### 개별 특허 추천·검토 과제 응답 확장 · 2026-12-19

기존 Track B 저장/조회/완료 경로를 재사용한다. 새 공개 입력·경로·모델 필드는 추가하지 않는다. GET /reports/{id}/track-b/의 result에 아래 필드를 보관하고, GET /reports/{id}/recommendations/에도 patent_recommendations/patent_review_summary를 반환한다.

| 필드 | 의미 |
| --- | --- |
| patent_plan_version | 개별 과제 계획 구현 형식. 현재 patent-tasks-0.1 |
| patent_checks | 전달된 출원번호별 식별 대조, LINKED/MISSING_RECORD/IDENTITY_MISMATCH/SOURCE_CONFLICT, 관련 검토 상태·스냅샷·과제 포함/보류 사유 |
| patent_recommendations | 최대 5개 참고/검토 후보. patent_id/application_no/task_key/review_status/risk_type/match_reason/patent_snapshot/review/근거 해시 |
| patent_review_summary | 조회 상태, source_coverage_status, relevance_review_status, 검색/전달/검토/관련/DB 연결 건수, task_count/deferred_task_count |
| recommendations[].patent_id | 같은 보고서의 전달 ID·출원번호·KIPRIS_PLUS 출처를 대조한 실제 FK. 삭제 시 null |
| recommendations[].patent_snapshot | 제목·초록·IPC·출원인·출원일·법적 상태·출처 URL/시각·검색어의 당시 스냅샷 |
| recommendations[].patent_review | 기존 근거 있는 서버 검토. 미확인 상태를 관련 확정으로 승격하지 않음 |

미검토 후보는 UNREVIEWED로 표시하고 관련 건수나 확정 리스크에 넣지 않는다. CONFIRMED_RELATED도 기술 차별화 리스크가 확정되지 않았다면 risk_gap_id=null이다. NOT_RELATED는 참고 과제를 만들지 않는다. 과제 수 제한과 전체 관련 고유 특허 집계는 별개다.

source_coverage_status는 COMPLETE/PARTIAL/UNAVAILABLE/NOT_REQUESTED, relevance_review_status는 COMPLETE/PARTIAL/NOT_STARTED다. 검색 실패의 전체 건수 null과 정상 0건을 구별한다. 미실행/구형 저장본의 신규 필드도 null이며, 기록된 공고/특허 스냅샷은 현재 원본의 접수·법적 상태를 확정하지 않는다.

동일 원문/검토 근거면 완료 체크를 유지하고, 실제 과제 내용/판정 근거가 바뀌면 새 과제를 만든다. 이전 과제는 비활성 이력으로 남긴다. FK 삭제 후에도 스냅샷과 과거 체크를 보관한다. 본문으로 patent_id/patent_relevance/원문/완료 시각을 보내면 400이다.

서버 통합 전용 store_saved_report의 선택 인자 patent_relevance만 기존 검토 객체를 받는다. 원본/버전이 바뀌면 기존 판정 자동 상속을 하지 않으며 최종 보고서는 새 검토 반영을 위해 새 분석이 필요하다. [종합 분석 서버](07_AI_기능_설계서.md#patent-review)가 같은 버전의 수집 후보를 검토한다. 공개 요청 필드 추가 없이 기존 `analysis_limitations`에 검토 범위를 표시한다.

[개별 특허 검증 기록 · 2026-12-19](../CHANGELOG.md#track-b-validation)

### 복합 공고 조건과 보완 출처 응답 · 2026-12-19

기존 Track B 경로/공개 요청을 유지한다. source_payload.eligibility_source는 수집 서버 전용이며 공개 datasets 응답에 원천 payload를 노출하지 않는다. Track B는 검증된 공식 본문을 포함한 스냅샷으로 판단하고 보완 후 실제 문서 URL을 사용한다.

review.conditions는 기존 leaf({field,op,value,label,evidence_quote})와 group({join:ALL/ANY,conditions,label,evidence_quote})를 지원한다. 중첩·노드 수를 제한하고 인용은 공고/부모 그룹 원문 안에 있어야 한다. GT/LT는 미만/초과를 보존한다. 불명확한 혼합 연결·모순·기준일은 보류한다.

program_checks.condition_results는 leaf의 field/matched/evidence_quote와 그룹 경로를 유지하며 condition_groups에 ALL/ANY의 판정을 기록한다. 미확인 갈래를 false로 바꾸지 않고, 이미 충족된 OR의 다른 갈래를 추가 질문하지 않는다. 독립된 제외 목록의 명확한 필요 조건만 부분 적용하고 나머지는 program.remaining_conditions로 남긴다.

condition_parsing.source_provenance는 공식 문서 URL·조회 시각·해시·누락 본문을 제공한다. 원문/첨부의 추가 검토가 필요한 상태를 자격 일치로 승격하지 않는다. 현재 추천 목록은 아래 관련 공고 우선 추천 절을 따른다. PARTIAL을 MATCHED로 바꾸지는 않는다.

검수 시 실자료 전체 판독 완료 0/134, 추가 확인 134임을 구별한다. 확보한 공식 원문 134건·보완한 제외대상 66건과 자격 확정 건수는 다르다. 기존 저장·권한·완료 API 검증 포함 백엔드 352건 통과. [원문 보완/검수 안내](../../backend/README.md#condition-source-review).

<a id="program-discovery"></a>

### 관련 공고 추천·선택 상세 응답 · 2026-12-19

발견 순위는 [연동 가이드 22절](../policies/17_분석_추천_연동_가이드.md#program-discovery)을 따른다. 기존 POST track-b 요청 본문은 그대로 유지하며 소유자 전용 GET을 추가한다.

| Method | Endpoint | 계약 |
| --- | --- | --- |
| GET | /api/v1/reports/{report_id}/programs/{program_id}/ | 저장된 추천/지난 모집/공식 예정 공고의 상세와 조건 확인 질문. 소유자 전용, 미인증 401·비소유자/미저장 공고/미실행 404. 읽기 전용 |

Track B/추천 목록 응답에 reference_programs/upcoming_programs/program_discovery_summary를 추가한다. 새 실행 전/구형 스냅샷은 null이며 새 정책으로 정상 계산한 실제 0건은 []다. result에 program_discovery_version=program-discovery-1.0을 보관한다.

program_recommendations는 relevance_score로 정렬한 RECOMMENDED 공고다. eligibility_status가 NEEDS_REVIEW여도 관련성이 있으면 포함되며, 이는 신청 자격 확정이 아니다. INELIGIBLE/CLOSED와 주관기관 모집은 현재 추천에서 제외한다. category/단계/기간 미확인 값을 임의 확정하지 않는다. 카드의 condition_summary는 짧은 안내·사용자 확인 필드·원문 확인 필드·질문 수를 제공하며 전체 질문은 선택 상세에서 표시한다.

선택 상세 응답: program/eligibility_status/condition_summary/questions/question_messages/source_items_to_verify/source_note/condition_results/answer_flow와 report_id/result_is_current/detail_note다. 저장 당시 원문과 판정을 사용하므로 result_is_current가 현재 접수/자격을 보증하지 않는다.

questions 항목은 field/label/why_needed/evidence_quote/input_type/options/answer_statuses/response_key/response_path/save_path를 제공한다. 원문에서 확인된 조건의 필요한 미응답만 질문하며 UNKNOWN/NONE과 충족된 OR의 다른 갈래는 다시 묻지 않는다. 공고 원문 문제는 source_items_to_verify로 별도 표시한다. 추가 개인정보를 필수로 받는 새 회원/입력 계약은 없다.

기존 POST /ideas/{id}/versions/에서 supplemental_inputs.responses[response_key]={answer_status,value}로 저장한다. response_key의 점은 JSON 키의 일부다. save_path가 있는 기본 context 필드는 같은 값으로 맞춘다. save_path=null인 requirement_*/industry는 보완 응답만 저장하고 허용되지 않는 applicant_context 필드를 만들지 않는다. 창업 단계는 기존 가입/프로필 스냅샷을 따른다. 새 버전 분석으로 재검토하며 이전 결과는 보존한다.

공고 조건 결과에 label/op/expected를 추가해 질문 유형과 원문 근거를 연결한다. 조건 미확인 추천의 실행 과제는 ‘지원 내용 살펴보기’이고 MATCHED 과제는 ‘신청 준비’다. 기존 완료 체크·이력/권한·원자적 저장·최종 보고서 불변 계약은 유지한다.

[공고 추천 검증 기록 · 2026-12-19](../CHANGELOG.md#track-b-validation)

## 전화 합의에 따른 대화형 입력 및 버전 관리

사용자 동작은 [화면설계 5.8~5.9절](13_화면설계.md#version-actions), 버전 보존과 수정 범위는 [입력 정책 4절](../policies/19_창업자_아이디어_입력_정책.md#version-boundary)을 따른다. 아래는 요청·응답과 오류 처리 계약이다.

<a id="draft-version-contract"></a>

### 초안·버전 API 계약 · SCRUM-22·23에서 8개 메서드 구현

[보완 질문](../policies/19_창업자_아이디어_입력_정책.md#evidence-interview)의 답변은 `supplemental_inputs.responses`의 경로별 객체로 저장한다. 예를 들어 `"market_validation.price_validated": {"answer_status":"ANSWERED","value":false}`는 가격 검증을 하지 않았다는 명시적 응답이다. 미응답은 UNANSWERED, 모름은 UNKNOWN으로 구분하고 두 경우 모두 값은 null이다. 직접 확인한 항목은 `confirmed_fields`에 기록한다.

아래 표는 초안과 버전 관리의 8개 메서드다. 분석 요청과 제목 수정은 기존 호출과의 호환을 위해 revision 생략을 허용하며 새 화면은 조회한 revision을 보낸다. 모든 경로는 `/api/v1/` 기준이며 JWT와 소유권을 확인한다. 기존 아이디어 등록·버전 생성·분석·전체 삭제 API는 유지한다.

| 메서드 | 상대 경로 | 요청 | 성공 응답 |
| --- | --- | --- | --- |
| POST | `ideas/drafts/` | 최초 초안 본문과 클라이언트가 생성한 UUID | 201 초안 상세. 동일 소유자의 같은 UUID 재전송은 덮어쓰기 없이 200 현재 상세 |
| GET | `ideas/drafts/` | page, page_size | 200 공통 페이지네이션. 내 초안의 id, title, revision, updated_at만 최신 수정순 반환 |
| GET | `ideas/drafts/{draft_id}/` | 없음 | 200 초안 상세 |
| PATCH | `ideas/drafts/{draft_id}/` | revision과 변경한 title, conversation, inputs | 200 갱신된 초안 상세 |
| DELETE | `ideas/drafts/{draft_id}/` | 마지막으로 읽은 revision을 쿼리에 지정 | 204 선택 초안만 삭제 |
| POST | `ideas/drafts/{draft_id}/submit/` | revision | 201 아이디어와 v1 저장. 완료된 동일 초안 재요청은 200 기존 식별자 |
| PATCH | `ideas/{idea_id}/versions/{version_no}/` | revision, 변경된 입력·대화 | 200 갱신된 버전 상세와 새 revision |
| DELETE | `ideas/{idea_id}/versions/{version_no}/` | revision 쿼리, 화면에서 삭제 범위 확인 후 호출 | 204 해당 버전 및 연결 보고서 삭제 |

#### 맥락 기반 입력 해석 · POST ideas/interview-turn/

JWT 인증 후 현재 항목 field, 원문 utterance(최대 10,000자), 이미 받은 context(허용 항목→문자열), 최근 messages(role/content, 최대 24개)를 보낸다. 전체 텍스트는 최대 80,000자이며 실제 모델에는 최근 20개 메시지를 사용한다. 계정 정보·키는 요청에 포함하지 않고 서버가 연락처를 마스킹한다.

200 응답은 intent(ANSWER/QUESTION/UNCERTAIN/CLARIFY/OUT_OF_SCOPE/DEFER), reply, candidate, optional이다. ANSWER만 candidate에 value/quote/confirmation을 포함한다. 선택적 candidate.answer_status(ANSWERED 또는 NONE)는 선택 자유 입력의 사실·계획 부재를 구분하며, 생략되면 ANSWERED로 읽는다. NONE은 모름·보류를 의미하지 않는다. 자유 입력을 ANSWER로 분류했으나 candidate가 누락되거나 형식·사용자 인용 검증에 실패한 경우 길이·마스킹 검증 후 현재 원문을 값과 근거로 보존한다. ANSWER의 보조 reply가 없어도 이 수신을 막지 않는다. 질문·모름에는 이 보완을 적용하지 않는다. 후보는 현재 항목의 허용 값과 현재 사용자 발화의 인용 근거를 검증한다. 다른 항목의 과거 인용을 현재 답으로 쓰지 않는다. 현재 원문을 그대로 보존하는 값과 명확한 부재는 재확인을 요구하지 않고, 그 밖의 의역·해석만 확인한다. title의 ANSWER는 현재 발화에서 확인한 이름을 사용하고 confirmation=false로 반환한다. 원문 밖으로 이름을 바꾸지 않으며 화면도 이름 재확인을 생략한다. 질문·모름·명시적 미정은 후보 값이 아니다. AI 합계는 허용하지 않고 비용은 현재 사용자 발화 원문으로 반환한다. 모델이 원화 숫자로 정규화했더라도 원문을 기존 계산기에 전달한다. 화면에서 이미 계산 가능한 명확한 금액은 이 해석 API를 거치지 않는다. 실제 저장은 기존 초안·버전 API에서 수행한다.

잘못된 입력은 400, 인증 없음은 401, 사용자당 기본 120회/시간 초과는 429, 모델 장애·잘못된 출력·근거 검증 실패는 503 INTERVIEW_UNAVAILABLE이다. error.reason은 AI_UNAVAILABLE(모델 응답 미수신) 또는 INVALID_RESPONSE(원문으로 보완하지 못한 응답 검증 실패)이며 사용자 내용이나 외부 서비스의 원문 오류는 노출하지 않는다. 호출 한도는 THROTTLE_RATE_INTERVIEW_TURN으로 설정하며 기존 분석 한도는 유지한다. 이 API는 DB에 아이디어·보고서·확정 답변을 생성하지 않는다.

입력 보호 보완: 제로폭·제어 문자만 있는 발화는 400으로 모델 호출 전에 거절한다. 목표 고객 후보가 단순 동의뿐이면 QUESTION으로 돌려 필요한 대상 정보를 확인한다. 명시적 COST_NOT_ESTIMATED는 허용 선택이며, 필수 항목의 DEFER 및 잘못된 사용자 말투 안내는 작성 도움으로 보완한다. 추출한 최종 값의 길이 초과는 CLARIFY로 안내하며 발화 자체의 10,000자 한도는 유지한다.

화면은 모델 전달용 요청을 76,000자 이내로 구성한다. 확정 맥락이 매우 크면 전달용 발췌를 사용하고 최근 대화를 우선한다. 원문·초안의 전체 대화와 현재 발화는 보존한다. 긴 설명의 항목 추출은 정리 전 원문을 사용한다. 새 DB 모델·마이그레이션은 없다.

#### 대화 입력 UI 상태 · 2026-12-21

기존 conversation.messages(role/content)와 summary를 유지하며 선택 필드 input_state를 추가한다. DB 모델·마이그레이션 변경은 없다. 초안·버전의 기존 비공개 접근 및 revision 규칙을 그대로 적용한다.

- raw_answers: 질문 키별 사용자 원문 문자열. 최대 100개, 항목당 10,000자. 정리된 평가 입력과 원문을 구분한다.
- manual_fields: 최종 확인에서 사용자가 직접 편집한 질문 키 목록. 최대 100개, 키당 150자. 자동 문장 정리로 덮어쓰지 않는다.
- absent_fields: 명시적 부재로 기록한 자유 입력 키 목록. 최대 100개·키당 150자이며, 본문 null인 선택 항목의 부재를 초안 재개 시 구분한다. 평가 근거의 NONE은 기존 responses에 저장한다.
- pending_costs: funding.expected_cost 또는 funding.available_budget별 미확정 입력. 각 값은 raw(최대 2,000자)와 editing(boolean)이다. 계산 제안을 재개하기 위한 화면 상태이며 평가 금액으로 사용하지 않는다.
- interview: 항목별 intent/reply/value/original/confirming/defer. AI 후속 질문과 확인 전 후보의 화면 복원 상태이며 평가 입력으로 사용하지 않는다.
- input_state는 화면 복원용이며 평가 판정·확인된 근거를 대체하지 않는다. 확인된 금액은 기존 supplemental_inputs.responses에 원화 정수로 저장한다. 원문·이 UI 상태는 다른 사용자나 외부 AI에 자동 전달하지 않는다. 기존 input_state 없는 대화도 읽을 수 있다.

#### 초안 자동저장과 이어쓰기

첫 메시지부터 저장한다. 새로 시작할 때는 새 UUID를 사용한다. 같은 초안의 자동저장은 순서대로 보내고, 저장이 끝난 뒤 받은 revision으로 다음 요청을 보낸다. 아래는 생성 요청 예시다.

```json
{
  "id": "b53fbb29-3351-4388-a69d-19627193550f",
  "title": "교환 요청 정리",
  "conversation": {
    "messages": [
      {"role": "user", "content": "교환 요청을 한곳에 모으고 싶어요."},
      {"role": "assistant", "content": "누가 가장 먼저 사용하게 될까요?"}
    ],
    "summary": "여러 채널의 교환 요청을 한곳에 모아 확인"
  },
  "inputs": {"solution_summary": "교환 요청 통합 관리"}
}
```

- 상세 응답은 위 본문에 revision(최초 1), created_at, updated_at(ISO 8601)을 포함한다. 작성자는 인증 정보로 결정한다. 최초 revision은 서버가 지정한다. 초안에서는 빈 제목과 부분 입력을 허용한다. messages는 시간순 user·assistant 메시지이며 summary는 문자열이다. inputs는 최초 등록의 제목 외 입력 필드를 사용한다.
- PATCH에서 생략한 필드는 유지한다. 보낸 JSON 필드는 각 객체 전체를 교체한다. 답변 수정·삭제 시 대화 원문, 요약 및 연관 입력을 한 요청에 담아 예전 답이 남지 않게 한다. revision이 일치하는 경우에만 저장하고 1 증가시킨다. 삭제된 초안에 대한 늦은 PATCH는 재생성하지 않는다.
- 등록 전 질문 생성(9a)과 자동저장은 별개다. 자동저장만으로 외부 AI 호출이나 분석 한도 차감이 발생하지 않는다. 대화와 신청자 정보는 목록·공개 요약·Track A 원문에 자동으로 추가하지 않는다. Track A는 기존 1.1 계약에서 허용한 입력만 받는다.

#### 등록과 재시도

1. ‘저장하고 분석 시작’에서 마지막 자동저장을 마친 후 submit에 `{"revision": 7}`처럼 최신 번호를 보낸다. 서버가 저장된 제목과 inputs를 기존 등록 규칙으로 검증하고 프로필 창업 단계를 복사한다. 검증 오류는 400으로 안내하고 초안을 유지한다.
2. 아이디어·v1 저장, 원문·요약 이관, 해당 초안 제거를 한 트랜잭션에서 처리한다. 응답 예시는 `{"idea_id": 12, "version_no": 1, "revision": 1}`이다. 응답이 유실되면 같은 UUID로 submit을 재시도한다. 서버는 소유자와 source_draft_id로 이미 생성한 v1을 확인해 재사용한다. 다른 사용자에게 식별자를 반환하지 않는다. 이미 전환된 UUID로 초안을 다시 만들려 하면 409 DRAFT_SUBMITTED를 반환한다.
3. 저장 성공 후 P06에서 같은 버전으로 [백그라운드 분석](#analysis-contract)을 접수한다. 필요한 구조화는 서버 작업에 포함되므로 별도의 `structure/` 선행 호출은 필요 없다. 분석이 실패해도 초안 등록을 반복하지 않는다.

#### 저장된 버전 편집과 삭제

- 아이디어 상세의 각 버전에 revision과 analysis_started_at을 추가한다. 대화 원문과 요약은 소유자 전용 GET ideas/{idea_id}/ 응답의 versions 항목에서만 제공한다. 목록과 공개 요약에서는 제외한다. 편집 요청 예시는 `{"revision": 2, "target_customer": "온라인 판매자"}`이다. 변경된 답변에 연결된 conversation과 supplemental_inputs도 함께 갱신한다. 제목은 기존 아이디어 PATCH를 사용한다. 소유자·번호·분석 상태·서버 파생 데이터는 입력으로 받지 않는다.
- 분석 전 변경분을 기존 입력과 합쳐 전체를 검증한다. 같은 버전 번호를 유지하면서 revision을 증가시키고 구조화 결과와 임베딩을 초기화한다. 오래된 revision으로 시작한 구조화 결과는 반영하지 않는다. structure 요청에도 version_no와 revision을 포함한다. 제목이 바뀌면 각 버전의 revision을 증가시켜 이전 제목으로 진행 중인 요청과 구별한다. 편집과 분석 실행이 겹치면 서버가 시작 여부와 revision을 한 트랜잭션 안에서 검사한다.
- analyze의 후속 요청에는 version_no, revision, force_refresh를 보낸다. 권한·입력·요청 한도 검사에서 거절되면 처음부터 실행되지 않은 버전은 계속 편집할 수 있다. 분석 접수를 확정할 때 analysis_started_at을 기록한다. 이후 결과가 하나도 저장되지 않은 채 실패해도 본문 PATCH는 409 ANALYSIS_STARTED다.
- **같은 입력으로 재시도**하면 같은 버전으로 analyze만 다시 부른다. **답변을 변경**하면 원본 보존을 안내하고 확인받은 뒤 기존 POST ideas/{idea_id}/versions/에 변경을 반영한 전체 입력과 새 대화 내용을 보낸다. conversation은 선택 입력이다. source_version_no와 source_revision을 함께 보내면 복사할 원본과 수정 번호를 검사한다. 필수값을 지웠다면 해당 값만 보완한 뒤 저장한다. 취소하면 호출하지 않는다. 새 버전은 revision 1, analysis_started_at null로 시작한다.
- 버전 생성은 해당 아이디어의 마지막 발급 번호에서 1을 더한다. v3 삭제 후 v2가 최신이면 다음 번호는 v4다. 삭제 시 남은 버전을 다시 번호 매기지 않는다. 남은 버전이 하나면 개별 DELETE는 409 LAST_VERSION을 반환한다. 전체 삭제를 다시 확인한 경우에만 기존 DELETE ideas/{idea_id}/를 호출한다. 이 흐름에서는 확인한 마지막 버전 번호를 expected_last_version_no 쿼리로, 수정 번호를 revision 쿼리로 보내 서버가 버전 수와 번호를 재확인한다. 도중에 다른 버전이 생기면 409 VERSION_SET_CHANGED로 중단한다.

#### 오류 처리

인증 누락 401, 타인 소유 403, 없는 대상 404에는 공통 오류 형식을 적용한다. 상태 충돌 시 입력을 유지하고 최신 상태를 다시 조회한다. 재조회 없이 오래된 내용으로 덮어쓰거나 자동으로 새 버전을 만들지 않는다.

```json
{
  "error": {
    "code": "REVISION_CONFLICT",
    "message": "다른 화면에서 변경된 내용이 있어요. 최신 내용을 확인해 주세요.",
    "details": {"current_revision": 8}
  }
}
```

[ERD](03_ERD_설계서.md) · [입력 정책 4절](../policies/19_창업자_아이디어_입력_정책.md) · [화면설계 5.8절](13_화면설계.md)
