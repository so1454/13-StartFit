# StartFit Django 백엔드

Django 5.2, Django REST Framework, SQLite를 사용합니다. 기본 인증은 JWT입니다. 기업·지원사업 목록과 상세, 공개 사용자 프로필은 로그인 없이 조회할 수 있습니다. 특허 검색과 커뮤니티 조회는 로그인이 필요합니다.

## GMS 모델 설정

루트 `.env`에 아래 항목이 없거나 비어 있으면 표의 기본값을 사용합니다. 값을 바꾸면 Django와 분석 작업 프로세스를 다시 시작합니다.

| 환경변수 | 기본값 | 적용 범위 |
| --- | --- | --- |
| `AI_MODEL_BASIC` | `gpt-6-luna` | 아이디어 구조화, 보완 질문, 기업 데이터 보강 |
| `AI_MODEL_ANALYSIS` | `gpt-4o` | 유사 기업 비교, 특허 초록 검토 |
| `AI_MODEL_REPORT` | `gpt-6.1-sol` | 최종 보고서 요약과 해석 |

GPT-6 계열(`gpt-6-luna`, `gpt-6.1-sol`)은 `reasoning_effort`와 `max_completion_tokens`를 사용하며(Luna는 추론을 끄고 Sol은 낮은 추론 강도), `gpt-4o`는 `max_tokens`와 `temperature`를 사용합니다. 모두 Chat Completions의 JSON 모드로 호출합니다. Astra는 허용하지 않습니다. 임베딩은 기존 `text-embedding-3-small` 512차원을 유지합니다. 설정 변경으로 저장된 보고서나 특허 검토 결과가 자동 재생성되지는 않습니다.

## 로컬에서 시작하기

저장소 루트에서 PowerShell로 실행합니다. 팀 개발 환경 통일을 위해 **Python 3.11**을 사용하며, `backend/requirements.txt`에 공통 백엔드 패키지 버전을 고정해 두었습니다. 기존 환경변수 파일은 그대로 사용합니다.

```powershell
py -3.11 -m venv .venv
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
.\.venv\Scripts\python.exe backend/manage.py migrate
.\.venv\Scripts\python.exe backend/manage.py check
.\.venv\Scripts\python.exe backend/manage.py test datasets
.\.venv\Scripts\python.exe backend/manage.py runserver
```

SQLite 기본 경로는 `backend/db.sqlite3`입니다. 별도 DB 파일을 쓸 때는 `DJANGO_SQLITE_PATH`를 설정합니다. 임베딩 파일은 기본적으로 `backend/.runtime/embeddings/`에 저장하며, `STARTFIT_EMBEDDINGS_DIR`로 변경할 수 있습니다.

## 기업 데이터 적재와 조회

```powershell
.\.venv\Scripts\python.exe backend/manage.py import_startups
```

인자 없이 실행하면 기본 경로(`data/processed/startups/`)에서 `startups.json`과 `company_embeddings.npz`를 읽습니다. 필요 시 `import_startups '<폴더 또는 ZIP 경로>'`처럼 경로를 직접 지정하거나 `STARTFIT_STARTUP_BUNDLE_PATH`로 기본 경로를 변경할 수 있습니다. 적재 전에 벡터 차원·값·기업 ID·행 번호를 대조합니다. 다시 적재하면 `source_name`과 `external_id`로 기존 기업을 찾아 원본 소개와 임베딩 연결을 갱신합니다. 적재 파일에서 근거가 채워진 4축 필드는 함께 갱신합니다. 근거가 비어 있는 경우 DB의 기존 4축 값을 보존하며, 별도로 기록한 운영 상태, 산업 분류와 한국어 요약도 보존합니다.

- 기업 목록은 `GET /api/v1/datasets/startups/`에서 조회합니다. `q`, `source`, `status`, `industry`, `page`, `page_size`를 지원합니다. 기본 페이지 크기는 12입니다.
- 기업 상세는 `GET /api/v1/datasets/startups/{company_id}/`에서 조회합니다. 연결된 공개 근거는 `signals`에 포함됩니다.
- 기업 벡터가 필요한 서비스 코드는 `datasets.embeddings.load_company_embedding`으로 해당 기업의 벡터를 읽을 수 있습니다.

<a id="support-program-collection"></a>

## 지원사업 공고 수집·정제 · SCRUM-24

공식 [K-Startup v02 조회서비스](https://www.data.go.kr/data/15125364/openapi.do)의 공고를 수집하고 정제 JSON 스냅샷을 만듭니다. **수집 명령 자체는 DB 적재·임베딩·추천을 실행하지 않습니다.** SCRUM-25 DB 적재와 조회는 아래 절을 따릅니다. 공통 모델/마이그레이션/Track A 계약을 변경하지 않습니다.

기존 백엔드 가상환경 준비 후 프로젝트 루트에서 실행합니다. 서버 환경변수 또는 루트 `.env`의 `DATA_GO_KR_API_KEY`를 사용하며, 키를 명령 인자나 출력에 넣지 않습니다.

```powershell
.\.venv\Scripts\python.exe backend/manage.py collect_support_programs
```

기본값은 모집 표시 `Y`, 페이지당 100건, 최대 10페이지입니다. API 모집 표시는 신청자 자격 충족을 뜻하지 않습니다. 마감 공고를 수집할 때는 `--recruiting N`을 사용합니다.

```powershell
.\.venv\Scripts\python.exe backend/manage.py collect_support_programs --per-page 100 --max-pages 10 --recruiting Y
.\.venv\Scripts\python.exe backend/manage.py collect_support_programs --input "공고_원본.json" --as-of 2026-12-18 --output "backend/.runtime/kstartup/offline-check.json"
```

오프라인 입력은 원본 레코드 배열 또는 API 응답의 `data` 배열입니다. 수집 산출물 자체는 입력용 원본 형식이나 Django fixture가 아니므로 `loaddata`하지 않습니다. 실패 후에는 원인을 확인하고 명령을 다시 실행합니다. 자동 네트워크 재시도는 하지 않습니다.

산출물은 기본적으로 Git에서 제외된 `backend/.runtime/kstartup/announcements-시각.json`에 저장됩니다. 매번 새 파일을 생성하고 기존 경로를 덮어쓰지 않습니다. 실패 응답을 정상 0건 JSON으로 저장하지 않습니다.

- `collection`: 조회 페이지·예상 건수·필터·수집 완전성. 페이지 제한/수집 중 건수 변경이면 `is_complete=false`, 오프라인 파일이면 완전성은 미확인입니다.
- `programs`: 출처/공고 ID, 이름·기관, 정제한 설명·신청/제외 조건, 접수기간·모집 상태, 검증한 HTTP(S) 링크, 키워드.
- `source_payload`: 자격·분류·기간 등 공고 원천 필드. 전화·이메일 등 개별 연락처 필드는 별도로 수집하지 않습니다. 인증정보를 포함한 링크는 보존하지 않습니다.
- `needs_review`: 모호한 대상 단계·지원 유형·날짜·링크 등의 확인 사항. 모르는 값을 `ALL`이나 특정 유형으로 추정하지 않습니다. staging JSON의 null은 DB 계약 변경이 아닙니다.
- `rejected` / `duplicate_ids`: 필수 ID·제목 오류 및 중복 집계. 내용이 다른 중복은 최초 값을 유지하고 확인 표시를 남깁니다.
- `application_status`: 기간·모집 표시의 상태이며 사용자 자격 판정이나 추천 결과가 아닙니다. 날짜 누락을 상시 모집으로 처리하지 않습니다.

DB 적재 단계에서는 기존 SupportProgram 필드와 staging의 추가 정보/미확인 값 대응을 먼저 맞춰야 합니다. 분류·창업단계·지역·제외 조건을 잃거나 미확인을 `ALL`로 바꾸지 않습니다. IT 대상 선별·공고 자격·추천 순위는 후속 판단 단계에서 처리합니다.

### 검증

```powershell
.\.venv\Scripts\python.exe backend/manage.py test datasets.test_kstartup_collection --noinput
.\.venv\Scripts\python.exe backend/manage.py test datasets --noinput
```

2026-12-18 확인: 신규 수집 테스트 16건과 기존 데이터 기능을 포함한 datasets 31건 통과. 실제 모집 표시 Y 공고 114건을 2페이지에서 수집·정제했고 제외/중복 0건, 건수 변동 없이 전체 조회를 마쳤습니다. 대상 단계 확인 필요 112건, 지원 유형 확인 필요 50건을 원문과 함께 보존했습니다(중복 포함 총 112건). 이 표시는 해당 공고가 오류이거나 사용자가 부적격이라는 뜻이 아닙니다.

<a id="support-program-import"></a>

## 지원사업 DB 적재·갱신·지난 공고 조회 · SCRUM-25

프로젝트 루트에서 백엔드 가상환경으로 실행합니다.

```powershell
.\.venv\Scripts\python.exe backend/manage.py migrate
.\.venv\Scripts\python.exe backend/manage.py import_support_programs "backend/.runtime/kstartup/수집파일.json" --dry-run
.\.venv\Scripts\python.exe backend/manage.py import_support_programs "backend/.runtime/kstartup/수집파일.json"
```

입력은 앞 절의 collect_support_programs가 만든 스냅샷입니다. --dry-run은 형식·변경 건수만 확인하고 DB를 변경하지 않습니다. 같은 원천/공고 ID는 같은 행으로 갱신합니다. 최신 수집 시각보다 오래된 스냅샷은 건너뛰고, 같은 시각에 내용이 다르면 충돌로 중단합니다. 잘못된 항목이나 DB 오류가 있으면 이번 적재 전체를 취소합니다.

마감 공고도 동일하게 수집·적재할 수 있습니다. 아래 명령은 **검증용 최대 20건의 부분 수집**이며 전체 과거 이력이 아닙니다.

```powershell
.\.venv\Scripts\python.exe backend/manage.py collect_support_programs --recruiting N --per-page 20 --max-pages 1
# 출력된 JSON 파일 경로를 import_support_programs에 전달합니다.
```

- 마감 공고와 다른 연도 공고는 원천 ID별로 보관합니다. 빈 결과·부분 수집·목록 누락으로 기존 공고를 삭제하거나 임의 마감 처리하지 않습니다.
- 같은 공고의 내용은 최신 값으로 갱신하며 전체 수정 이력을 별도 테이블로 쌓지는 않습니다. 원천 스냅샷 JSON은 로컬에 남습니다.
- 모호한 분류·창업단계·기관·상세 링크는 NULL로 보존합니다. ALL은 실제로 전체 단계라고 확인한 값에만 사용합니다.
- source_payload.raw에는 허용한 원천 공고 필드, normalization에는 정제한 설명·확인 사항·기간 검증 결과를 저장합니다. 수집 범위는 입력 스냅샷의 collection에서 확인합니다.
- collected_at은 해당 행의 최근 수집 시각입니다. 재적재 자체로 새 원천 수집이 일어난 것처럼 바꾸지 않습니다.
- 비교 텍스트가 바뀌면 기존 임베딩을 비워 재생성이 필요함을 표시합니다. 날짜만 바뀌면 기존 임베딩을 유지합니다. 실제 생성은 아래 SCRUM-26 명령으로 실행합니다.

공개 **읽기 전용** API도 연결했습니다. 백엔드 서버를 실행한 후 조회합니다.

- GET /api/v1/datasets/programs/ : 전체 목록, 지난 공고 포함
- GET /api/v1/datasets/programs/?active_only=true : 날짜와 모집 표시 기준으로 접수 중인 목록
- GET /api/v1/datasets/programs/{id}/ : 상세
- q, category, stage, page, page_size 필터. 잘못된 분류·단계·불리언은 400 응답
- category는 FUNDING/RND/PROTOTYPE/MENTORING/GLOBAL, stage는 PRE_STARTUP/EARLY/GROWTH/ALL입니다. 단계 필터는 해당 단계 또는 확인된 ALL만 포함하고 미확인을 적격으로 추정하지 않습니다.
- 응답의 application_status는 OPEN/CLOSED/SCHEDULED/UNKNOWN입니다. 마감일은 한국 날짜 기준 당일까지 포함하며 상세 마감 시각은 원문 확인이 필요합니다. 신청자 적격 판단과는 구별합니다.
- 마감 공고는 reference_note에 **지난 모집 참고 · 다음 일정 미확인**을 표시합니다. 모집 시기 예측·연도별 자동 사업 연결·알림은 없습니다.

자동 수집 예약은 아직 없으며 오전 9시 등 고정 시간 정책을 확정하지 않았습니다. 사용자가 페이지를 열 때마다 원천 API를 호출하지 않습니다. 조회 시 기간 상태는 현재 날짜로 계산하므로 날짜가 지나면 재적재 없이도 접수 중 목록에서 빠집니다. 원천의 철회·연장 등 변경은 새 수집이 반영돼야 합니다.

검증(2026-12-18): datasets 49건 통과, 마이그레이션 누락 없음. 로컬 DB에 모집 표시 Y 공고 114건과 마감 공고 20건을 적재해 총 134건을 조회했습니다. 같은 파일 재적재 시 신규/변경 0건·동일 114건을 확인했습니다. 마감 20건은 일부 표본입니다. 사용자 DB를 공유하거나 실제 .env 값을 저장소에 포함하지 않습니다.


<a id="support-program-embeddings"></a>

## 공고·기존 임베딩 공유 번들 · SCRUM-26

새 PC나 팀원 환경에서는 저장소의 data/processed/support_programs/programs.json을 먼저 적재할 수 있습니다. SQLite나 .runtime을 Git에 포함할 필요가 없습니다.

프로젝트 최상위에서 가상환경을 준비한 뒤 실행합니다. 아래 경로는 Windows PowerShell과 Git Bash 모두 사용할 수 있습니다.

~~~shell
./.venv/Scripts/python.exe backend/manage.py migrate
./.venv/Scripts/python.exe backend/manage.py import_startups
./.venv/Scripts/python.exe backend/manage.py import_support_program_bundle --dry-run
./.venv/Scripts/python.exe backend/manage.py import_support_program_bundle
./.venv/Scripts/python.exe backend/manage.py embed_support_programs --dry-run --limit 1000
~~~

- 번들은 사용자가 보관한 공고 DB에서 공개 공고 필드·정제 정보·공식 신청조건 출처·기존 벡터만 추출한 자료입니다. K-Startup 134건이며 수집 당시 모집 표시 Y 114건과 마감 표본 N 20건을 포함합니다. 수집 시각은 2026-12-18 13:50:27 및 14:43:33(KST)입니다. 현재 모집 상태는 실행 날짜와 공고 기간으로 다시 계산합니다.
- 벡터는 text-embedding-3-small, 512차원, program-v1-1800입니다. 원문 해시·전송문 해시·생성 시각을 보존하며 적재 전에 유한·비영 벡터와 현재 원문 대응을 검증합니다. 134건을 빈 DB에 적재한 뒤 위 임베딩 미리 확인은 기존 유효 134건·재생성 계획 0건이어야 합니다.
- 이 적재 과정은 원천 API·GMS를 호출하지 않습니다. 임베딩을 재생성하지 않고 재사용합니다. 새 공고 수집이나 본문 변경 후에는 기존 수집·임베딩 명령의 갱신 규칙을 따릅니다.
- source_name/external_id로 합치며 기존 계정·아이디어·보고서·다른 공고를 삭제하지 않습니다. 더 최신인 기존 공고의 내용을 보존하고, 현재 원문에 유효한 벡터는 교체하지 않습니다. 원문이 같은데 벡터만 없으면 번들의 기존 벡터를 복원할 수 있습니다. 같은 수집 시각에 공개 내용이 다르면 전체 적재를 취소하므로 차이를 먼저 확인해야 합니다.
- .runtime의 백업 DB·검수 HTML/이미지/PDF·중간 검수 파일은 포함하지 않습니다. 기업 1,091건의 사용 중인 NPZ는 이미 data/processed/startups/company_embeddings.npz에 같은 파일이 있으므로 중복 추가하지 않습니다. DB에서 참조하지 않는 별도 NPZ로 기존 기업 번들을 임의 교체하지 않습니다.

--dry-run은 파일 검증과 변경 건수만 확인하며 DB에 쓰지 않습니다. 다시 실행하면 이미 같은 항목은 동일 건수로 표시합니다. 임베딩이 없거나 해시/차원이 맞지 않는 파일은 부분 적재하지 않고 거절합니다.

## 지원사업 임베딩 · SCRUM-26

공용 GMS 클라이언트의 text-embedding-3-small/512차원을 재사용합니다. 기존 SupportProgram.embedding_vector와 source_payload.normalization.embedding에 저장하므로 추가 패키지·벡터 DB·테이블은 없습니다. 서버 GMS_API_KEY가 필요합니다.

프로젝트 루트에서 실행합니다. dry-run은 외부 호출이나 DB 변경을 하지 않습니다. 기본 한도는 20건이며 기존 유효 벡터는 호출 없이 건너뜁니다.

```powershell
.\.venv\Scripts\python.exe backend/manage.py embed_support_programs --dry-run
.\.venv\Scripts\python.exe backend/manage.py embed_support_programs --limit 20
.\.venv\Scripts\python.exe backend/manage.py embed_support_programs --active-only --limit 20
.\.venv\Scripts\python.exe backend/manage.py embed_support_programs 1 2 --limit 2
```

한도 도달 후 같은 명령을 반복하면 남은 대상을 처리합니다. --limit은 1~1000, --force는 기존 유효 벡터도 재생성하므로 의도한 경우만 사용합니다. 기본값은 지난 공고도 처리하되 벡터가 있다는 이유로 현재 신청 후보나 적격 추천으로 승격하지 않습니다.

공고명·지원 유형·지원 내용·사업개요·키워드·신청조건의 정제 텍스트를 최대 1,800자로 제한합니다. 계정 정보·원천 개별 연락처·키·URL은 입력에 추가하지 않습니다. 모델/차원/텍스트 구성 버전/원문 및 전송문 해시/생성 시각을 보존합니다. 본문 변경은 벡터와 메타데이터를 무효화하고, 날짜만 변경하거나 같은 스냅샷을 재적재하면 유지합니다. 수집 시각 collected_at은 임베딩 생성으로 변경하지 않습니다.

원문이 외부 호출 중 바뀌면 이전 벡터를 저장하지 않습니다. 실패·잘못된 차원·NaN·영벡터는 저장하지 않고 재실행 대상으로 남깁니다. 연속 3건 실패하면 중단하고 명령을 실패 상태로 종료합니다. 강제 재생성이 실패해도 현재 텍스트에 유효한 기존 벡터는 보존합니다. 외부 호출 동안 DB 트랜잭션을 잡지 않고 저장할 때만 짧게 잠급니다.

이 명령은 수동 실행입니다. 자동 수집 예약·9시 정책·예측·자격 판단·추천 순위는 추가하지 않습니다. 기업 분석용 공용 클라이언트 구현과 공개 조회 응답은 변경하지 않습니다.

검증(2026-12-18): 신규 13건을 포함한 datasets 62건 통과, 마이그레이션 추가 변경 없음. 실제 공고 134건의 GMS 512차원 벡터 저장·유효성 확인. 재실행은 생성 0건/기존 유효 134건, 같은 모집/마감 스냅샷 재적재도 변경 0건이며 벡터를 보존했습니다.


<a id="track-b-risk-engine"></a>

## 독립 리스크 진단 · WBS 2.10 / F18

소현 담당의 새 analyses/track_b 모듈입니다. 승인된 18번 리스크 정책을 규칙으로 구현하며 DB·AI·HTTP 호출 없이 작동합니다. accounts/ideas/기존 analyses 실행·저장·serializer·모델·마이그레이션과 Track A 스키마는 수정하지 않았습니다. 아직 공개 API나 최종 보고서에 자동 연결되지 않습니다.

프로젝트 루트에서 준비한 백엔드 가상환경으로 실행합니다.

```powershell
$env:PYTHONIOENCODING = "utf-8"
.\.venv\Scripts\python.exe backend/analyses/track_b/demo.py
.\.venv\Scripts\python.exe backend/manage.py test analyses.test_track_b_risks --noinput
```

demo는 기존 docs/source/track-a-handoff.example.json의 **가상 자료만** 읽습니다. 사용자 DB나 .env를 읽거나 저장하지 않고 키도 필요하지 않습니다. 예시에서 미확인 항목이 나오는 것은 진단 상태를 보여주는 것이며 실제 사용자 평가가 아닙니다.

호출: analyses.track_b.risks.diagnose_risks(track_a, version_input, patent_relevance=None, generated_at=None).

- track_a는 공유 스키마의 1.0/1.1·유한 JSON 값·출처 참조·기업/특허 ID·범위 건수를 검증합니다. 저장소의 docs/source/track-a-handoff.schema.json을 읽으므로 backend만 분리 배포할 때도 해당 자원을 포함해야 합니다. 미지원 버전과 1.0에 null을 끼워 넣은 입력은 거부합니다.
- version_input은 idea_id/idea_version_id/version_no와 저장 당시 idea 본문, 선택 supplemental_inputs를 받는 **전용 개발 어댑터 형식**입니다. 기존 생성/버전 API에 바로 보낼 새 계약이 아닙니다. 같은 ID라도 본문이 다르면 중단합니다.
- 호출하는 소유자 전용 서버가 권한·저장된 버전·직접 응답의 출처를 먼저 검증해야 합니다. 이 순수 함수가 인증이나 객체 권한 검사를 대신하지 않습니다.
- idea는 title/problem_statement/solution_summary/target_customer/core_technology/revenue_model/preparation_stage/has_mvp/has_funding_need를 Track A와 대조합니다. 빈 기술/BM은 기존 전달 형식의 null로 정규화한 동일 스냅샷을 제공합니다.
- 저장 기본값만 있는 has_mvp/has_funding_need는 직접 답변으로 믿지 않습니다. supplemental_inputs.confirmed_fields 또는 답변 envelope를 확인합니다. 단, 1.1 API는 기본값이 null이므로 저장된 명시적 불리언은 직접 응답으로 사용합니다. 미확인은 결과의 입력 스냅샷에서 null입니다.

### 내부 보완 응답 어댑터

아래 키는 화면/저장 API와 맞출 **내부 개발용 대응표**이며 현재 공통 API·DB의 구현 완료를 뜻하지 않습니다. 실제 질문은 19번 정책의 목적 설명형 문구를 사용하고, 이 내부 이름을 사용자에게 노출하지 않습니다. 어댑터는 이미 받은 본문·시험·비용 답변을 해당 필드에 재사용해야 하며, 같은 사실을 새 질문으로 반복해서 수집하지 않습니다.

각 값은 {"answer_status": "ANSWERED", "value": 값}이며 NONE/UNKNOWN/UNANSWERED도 구별합니다. UNKNOWN/UNANSWERED의 값은 null입니다. NONE은 직접 없음이며 가용 예산에만 확인된 0원으로 사용하고, 시험/고객 반응 없음은 미실시로 해석합니다. 미검토 항목을 0으로 만들지 않습니다. UNKNOWN/NONE으로 답한 동일 항목을 반복 질문하지 않습니다.

| 묶음 | 내부 필드·의미 |
| --- | --- |
| funding | step/period/purpose: 같은 다음 준비·기간·용도, currency: KRW, expected_cost/available_budget: 0 이상 원화 정수. blocking_next_step=true는 부족으로 필수 단계 중단, false는 범위·순서 조정으로 진행 가능이라는 직접 답변 |
| technical_validation | tested/core_function, data_source/method/success_criterion/result/scope, blocking_next_step/test_path_ready, remaining_gap |
| market_validation | validated/first_customer/problem/access_path, data_source/method/success_criterion/result/scope, blocking_next_step, price_is_core/price_validated, remaining_gap |
| confirmed_fields | 기본값이 아닌 사용자가 직접 확인한 idea 필드 경로 목록. AI·기본값만으로 채우지 않음 |
| has_mvp/has_funding_need | 원래 선택 상태를 별도 envelope로 전달할 수 있음. 확인 값은 저장 본문과 일치해야 함 |
| program_opt_in | 지원사업 보기 선택. 미응답일 때만 안내 제안, 거절/모름/이미 응답이면 반복 안내하지 않음 |

기술 remaining_gap은 CORE_UNTESTED/REQUIRED_CONDITIONS/LIMITED_CHECKS/NONE, 시장은 REQUIRED_VALIDATION/LIMITED_CHECKS/NONE입니다. 여기서 NONE은 "남은 필수 검증 없음"이라는 ANSWERED 값이며 응답 상태 NONE과 다릅니다. 검증 범위·남은 제약을 직접 확인해 매핑해야 하며, AI가 자동으로 검증 완료를 확정해서는 안 됩니다. 날짜·통화·금액을 추정하거나 서로 다른 기간의 비용·예산을 하나의 묶음으로 합치지 않습니다.

patent_relevance는 items 배열을 받습니다. 각 검토는 application_no, status(CONFIRMED_RELATED/NOT_RELATED/UNREVIEWED), core_function, evidence_quote, comparison_basis, source_refs로 대응 기능·비교 설명·원문 인용을 남깁니다. **신뢰할 수 있는 검토 결과를 소비하는 집계기**이며 의미상 관련성을 자동 판정한 기능은 아닙니다. 입력 어댑터가 단어 일치·AI 추론만으로 CONFIRMED_RELATED를 채워서는 안 됩니다. 전달된 특허의 제목/초록에 실제로 있는 인용과 같은 특허의 출처가 없으면 UNREVIEWED로 취급합니다. 이 엔진에서 원천에 없는 특허나 근거 없는 전체 관련 건수를 추가하지 않습니다.

### 결과와 연결 한계

항상 5개 risk_assessments를 반환하고 CONFIRMED_GAP에만 HIGH/MEDIUM/LOW를 붙입니다. NEEDS_REVIEW/NO_GAP_FOUND는 severity=null이며 확정 위험 행으로 만들지 않습니다. risk_gaps는 확인된 항목의 기존 저장 필드 6개를 준비하지만 DB에 저장하지 않습니다. 실행 과제 추천·자격·완료 체크·AI-04 종합 점수도 이 단계에서는 실행하지 않습니다.

출력은 17번의 내부 검토 구조를 따른 1.0-proposal이며 engine_version/policy_version/버전 식별자/입력 해시/입력 스냅샷/출처와 수집 시각을 포함합니다. component_status는 risk_diagnosis=COMPLETED, program_recommendations 및 final_report=NOT_RUN을 명시합니다. 이 값을 기존 AnalysisReport.status의 새 공개 enum으로 사용하지 않습니다.

SCRUM-51 입력/상태/1.1 변경을 수신하고 저장 입력 어댑터를 연결했습니다. 실제 저장·최종 평가·공개 라우트 연결은 후속입니다. 새 공통 계약을 여기서 임의 확정하지 않았으며 기존 Track A 파일과 테스트 예시는 보존합니다.

검증(2026-12-18): 신규 진단 43건 및 기존 기능 포함 백엔드 130건 통과. 독립 demo 실행, 경준 담당 기존 파일 변경 없음, 추가 마이그레이션 없음 확인. R01~R13/R15~R18의 진단 경계를 검증했으며 R14 공고 시간/자격 판단은 다음 추천 구현 범위입니다.


<a id="track-b-program-planner"></a>

## 지원사업 자격·맞춤 추천·실행 계획의 독립 로직 · WBS 2.11

신규 analyses/track_b/programs.py, recommendations.py, program_data.py에서 자격·기간 검토 → 점수 계산 → 실행 과제 계획을 분리했습니다. 기존 models/serializers/urls·Track A·종합 실행은 변경하지 않았고 원격 pull도 하지 않았습니다. 팀원의 입력 정책/Track A 1.1 병합 완료 후 실제 계약을 확인해 연결합니다.

```powershell
$env:PYTHONIOENCODING = "utf-8"
.\.venv\Scripts\python.exe backend/analyses/track_b/program_demo.py
.\.venv\Scripts\python.exe backend/manage.py test analyses.test_track_b_programs --noinput
```

demo의 공고·신청자·진단은 전부 가상 자료입니다. DB·.env·네트워크를 사용하지 않으며 적격/부적격/추가 확인/지난 공고와 선행 과제 순서를 검수할 수 있습니다.

### 자격과 점수 계산

check_program은 한국 시각을 기준으로 MATCHED/NEEDS_REVIEW/INELIGIBLE/NOT_OPEN/REFERENCE_ONLY를 구분합니다. 날짜만 있는 마감은 당일까지 포함하면서 상세 시각 원문 확인을 표시하고, 명시한 공식 deadline_at이 있으면 해당 시각도 검사합니다. 마감·모집 전·기간 미확인 공고는 현재 신청 순위에 넣지 않습니다. 지난 공고에는 '지난 모집 참고 · 다음 일정 미확인'을 유지하고 다음 모집을 예측하지 않습니다.

신청 자격은 실제 원문에 연결한 조건과 같은 버전의 사용자 응답으로 비교합니다. 확인된 불충족은 다른 정보 부족보다 먼저 제외하며, 모르는 지역·설립일·인원 등을 임의로 통과시키지 않습니다. UNKNOWN/NONE 응답을 반복 질문하지 않고, 필요한 미응답에만 공식 조건을 인용한 목적 설명형 질문을 제공합니다.

MATCHED 중 분류·창업 단계·비교 문구가 확인된 공고만 다음 기존 식으로 정렬합니다.

- 0.45 × TextSim + 0.35 × StageFit + 0.20 × DeadlineScore
- StageFit: 완전 일치 1.0 / 확인된 ALL 0.8 / 인접 0.5 / 불일치 0.1
- DeadlineScore: 7~30일 1.0 / 7일 미만 0.85 / 상시 0.70 / 30일 초과 0.60
- 유효하고 현재인 동일 모델·512차원 벡터가 있으면 코사인, 그 외에는 기존 의존성의 단어 TF-IDF 코사인으로 문구를 비교합니다. 외부 임베딩 호출·가짜 벡터·가중치 재조정은 없습니다.
- 분류·단계·문구가 미확인이면 score를 0으로 대체하지 않고 unranked_programs로 보냅니다. 높은 점수로 부적격을 뒤집지 않으며 동점은 원천명/원천 공고 ID 순서입니다.

### 연결용 내부 입력

build_recommendations(risk_result, applicant_snapshot, programs, programs_requested=..., idea_text=..., condition_reviews=..., idea_embedding=..., now=..., limit=5)는 저장/공개 API가 아닌 내부 개발 어댑터입니다.

- risk_result: 같은 버전의 5대 risk_assessments와 risk_diagnosis 완료 상태. 미실행이나 리스크 목록 누락을 0건으로 처리하지 않습니다.
- applicant_snapshot: idea_id/idea_version_id/version_no와 facts. facts의 값은 answer_status/value이며 창업 단계·사업장·실제 설립일·인원·분야와 공고가 요구한 requirement_* 값만 사용합니다. 현재 프로필을 몰래 끼워 넣지 않고 다른 버전은 거부합니다.
- programs: 기존 SupportProgram에서 program_data.program_snapshot으로 읽는 스냅샷입니다. DB 필드나 임베딩을 수정하지 않습니다. 날짜/출처/미확인 분류·단계 및 현재 유효한 벡터를 보존합니다.
- condition_reviews: DB 공고 ID별 content_fingerprint/status/scope_quote/conditions. COMPLETE는 신뢰한 서버에서 필수·제외 조건을 실제로 전부 검토했다는 뜻이며 사용자 화면의 임의 체크값으로 받지 않습니다.
- 각 condition은 field/op/value/label/evidence_quote입니다. 현재 지원은 EQ/IN/NOT_IN/GTE/LTE이며 모두 충족해야 합니다. 지역·단계는 확인된 명칭을 정확히 비교하고 설립일은 원문에서 확인한 실제 기준일로 비교합니다. 보편적인 업력·지역 법칙을 새로 하드코딩하지 않습니다. 복합 예외/미지원 조건이 남으면 PARTIAL로 두어야 합니다.
- 검토 원문 인용이 없거나 공고 내용 해시가 바뀌면 추가 확인으로 돌립니다. 관측 시각·벡터만 갱신된 경우에는 조건 해시를 바꾸지 않습니다.
- programs_requested는 호출자가 사용자 선택과 정책에 맞춰 정합니다. false이면 공고·자격 질문을 생성하지 않고 직접 실행 과제는 유지합니다. 자금 공백이 없어도 명시적으로 요청한 자원은 가짜 risk_type 없이 안내할 수 있습니다.

**현재 지원 범위:** 문자 기반 조건 판독과 비강제 원문 단서 추출을 추가했습니다(아래 판독 안내 참조). 복합 의미의 전체 검토와 미확인 분류/단계의 전체 대응은 추가 확인 대상입니다. 원문 내용과 사용자 의사를 임의로 추정해 COMPLETE/MATCHED를 채우지 않습니다. 따라서 이번 로컬 실자료 검증에서 조건 검토가 없는 114건은 추가 확인, 마감 20건은 참고용이며 실제 적격 추천 완료가 아닙니다.

### 실행 과제와 저장 경계

적격 공고가 없어도 비용·예산 정리, 남은 기능 시험, 기업 비교, 특허 대조, 고객 반응 검증 과제를 제공합니다. 기존 5개 action_type을 유지하고 일반 준비 과제는 BENCHMARK_TASK, 고객 검증은 MARKET_VALIDATION으로 구분합니다. 별도 벤치마킹 제출물을 추가한 것이 아닙니다.

동일 task_key의 작업/공고를 합치고 관련 리스크와 이유를 함께 남깁니다. 선행 과제 → 직접 확인한 다음 단계 중단 → 공식 마감 임박 → 심각도 → 코드/자원 순으로 정렬하며 순환 선행 관계는 거부합니다. 자금 공고 신청 준비 전에 필요한 비용·예산 정리 과제를 연결합니다. 완료 조건을 제공하되 수행 완료를 추정하지 않습니다.

출력은 program_checks/program_recommendations/unranked_programs/recommendations와 사용 입력·출처·시각·버전/해시입니다. 일반 과제 relevance_score는 근거 없는 수치를 넣지 않고 null로 둡니다. 이는 기존 ERD의 NOT NULL 필드로 바로 저장할 유효 계약이 아니며 실제 저장 시 표현을 조율해야 합니다.

과제의 is_completed=false/completed_at=null은 새 계획의 초기값입니다. 사용자 완료 체크 저장·소유자 권한·기존 완료 상태 보존·실제 FK 매핑·원자적 보고서 저장 API는 후속입니다. component_status의 persistence/final_report=NOT_RUN을 전체 보고서 완료로 표시하지 않습니다.

검증(2026-12-18): 신규 34건 포함 백엔드 164건 통과, 추가 마이그레이션 없음. 독립 가상 demo 확인. 로컬 공고 134건 읽기 검증(추가 확인 114/지난 공고 20), 유효 벡터 134건·DB 값 보존 확인. 실제 사용자에 대한 적격 판정·신청이나 완료 체크 E2E는 실행하지 않았습니다.


<a id="saved-track-b-integration"></a>

## SCRUM-51 수신과 저장 버전 연동 · SCRUM-48~50

develop 7268b10(SCRUM-51)을 fast-forward로 수신했습니다. 우리 미커밋 파일 36개는 복구 백업 후 해시로 보존 확인했고 API 명세서는 양쪽 내용을 3-way로 합쳤습니다. 새 커밋·push는 하지 않았습니다. 아이디어/분석 마이그레이션 2개는 로컬 DB 백업 후 적용했으며 공고 134건과 벡터를 보존했습니다.

추가한 saved_inputs.py와 service.py는 받은 공통 모델·API·orchestrator를 바꾸지 않고 저장된 버전으로 계산합니다.

```python
from analyses.track_b.service import calculate_saved_report

# 서버에서 기존 권한 조회로 얻은 report와 인증된 사용자 식별자를 사용합니다.
result = calculate_saved_report(
    report,
    requester_id=authenticated_user.pk,
    # 선택값을 생략하면 저장된 program_opt_in을 우선하고,
    # 그 외에는 확인된 자금 공백이 있을 때만 공고를 계산합니다.
    # programs_requested=True/False는 실제 사용자 요청을 처리할 때 명시합니다.
)
```

- 현재 Track A 1.1의 null과 저장된 명시적 false를 보존합니다. 1.0의 불리언 검증·출처 없는 기본값 처리는 유지합니다. 저장 보고서 연동은 1.1만 사용하며 과거 1.0을 1.1로 바꿔 꾸미지 않습니다.
- API 저장 형식 supplemental_inputs.responses의 평면 경로를 내부 묶음으로 변환합니다. funding.estimated_cost는 내부 funding.expected_cost로 대응합니다. 서로 다른 두 답변이 같은 경로로 충돌하면 중단합니다.
- selected_option=COST_NOT_ESTIMATED와 원래 저장 경로를 출처 메타데이터에 보존합니다. 확장된 confirmed_fields 중 비용 경로 때문에 기존 불리언 확인 규칙이 깨지지 않도록 구분합니다.
- 신청자 정보는 IdeaVersion.applicant_context와 해당 버전의 추가 답변에서만 읽습니다. 현재 프로필을 조회해 과거 버전의 창업 단계·소재지를 바꾸지 않습니다. 현행 구현의 기록 시점은 버전 생성 시점입니다.
- 같은 ID라도 본문이나 신청자 스냅샷이 Track A와 다르면 거부합니다. 제목은 공통 메타데이터이므로 과거 보고서에 보존된 제목을 사용합니다.
- API에 저장됐지만 아직 내부 진단 항목에 대응하지 않은 답은 원본에 남기고 미대응 개수만 표시합니다. 계정 정보나 미사용 답변 원문을 진단 결과에 복사하지 않습니다.
- 다른 사용자·Track A 미완료 보고서 접근을 차단합니다. 호출자는 인증된 서버 사용자 ID를 전달하며 클라이언트가 보낸 owner 값으로 대체하지 않습니다.
- 기본 입력·참조 상태가 맞는 기존 공고/임베딩을 읽으며 새 AI·외부 API 호출, 버전 수정, 보고서 상태 승격은 하지 않습니다.

이 함수는 **읽기 전용 계산 진입점**입니다. 결과의 component_status와 DB의 report.status/track_b_status는 다릅니다. source_report에 실제 저장 상태를 남기며 계산을 했다는 이유로 NOT_STARTED를 COMPLETED로 갱신하지 않습니다. 공고 조건 판독·분류/단계 대응·결과/실행 과제 저장·완료/소유자 API·최종 평가/보고서/화면 통합은 여전히 후속입니다.

검증(2026-12-18): API로 실제 버전 저장 → 실제 Track A 생성(외부 호출 비활성) → 소유자 확인 → 1.1 답변·신청자 진단/추천 계산의 연동 테스트 14건 추가. 우리 Track B 91건과 수신/기존 기능 94건, 전체 185건 통과. null/없음/0원·비용 별칭·프로필 변경과 과거 버전·다른 사용자 차단·미완료/다른 버전/본문 거부·원본/DB 상태 보존을 확인했습니다.


<a id="program-condition-reader"></a>

## 공고 조건 문자 판독 · SCRUM-49

condition_reader.read_program_conditions(program_snapshot)은 신청 대상/제외 원문과 목록 메타데이터를 구분합니다. AI·외부 API·DB 갱신 없이 실행하며 경준의 공통 API/모델/Track A 코드는 변경하지 않습니다.

```powershell
.\.venv\Scripts\python.exe backend/manage.py read_support_program_conditions --limit 200
.\.venv\Scripts\python.exe backend/manage.py read_support_program_conditions --program-id 1 --output "backend/.runtime/condition-reviews/example.json"
.\.venv\Scripts\python.exe backend/manage.py test analyses.test_condition_reader --noinput
```

기존 백엔드 가상환경에서 프로젝트 루트를 기준으로 실행합니다. 기본 출력은 Git 제외 경로 backend/.runtime/condition-reviews/review-시각.json이며 기존 파일을 덮어쓰지 않습니다. --limit은 1~1000, --program-id는 여러 번 지정할 수 있습니다. 조회 범위/처리 건수/is_complete를 기록합니다. 출력은 검수 보고서이며 DB 적재 파일이나 Django fixture가 아닙니다.

### 적용하는 조건과 보류하는 단서

- 전체 문장이 명확한 창업 단계·단계 목록, 사업장 소재지·지역 목록, 원문에 적힌 절대 설립일, 팀 인원 범위, 대표자 만 나이 범위를 지원합니다. 기존 자격 검사 EQ/IN/GTE/LTE 조건으로 연결하고 원문을 인용합니다.
- 휴·폐업/국세·지방세 체납/동일 사업 중복 수혜 제외의 명시적 문구를 조건으로 연결합니다. 실제 사용자 응답이 없으면 통과시키지 않습니다.
- 광주광역시/광주 같은 확인된 광역 명칭은 비교할 때만 통일합니다. 광주시(경기도 광주시와 혼동 가능), 거주지·본사·이전 예정지·관내 기준은 사업장과 같다고 추정하지 않습니다.
- 우대·우선선발 문구를 필수 자격으로 바꾸지 않습니다. 필수 조건이 섞이면 판독을 보류합니다. 다른 문장에 예외·대안이 있거나 미판독 문장이 남으면 그 절에서 해석한 조각도 확정 조건에 쓰지 않습니다.
- 상대 업력은 수집일/조회일로 법정 기준일을 만들지 않습니다. 7년 미만을 EARLY/GROWTH로 자동 변환하거나 혼합 단계 태그를 ALL로 저장하지 않습니다.
- 비어 있는 제외 대상은 “제외 없음”이 아닙니다. 명시된 없음과 미제공을 구별합니다. 첨부/공고문 참조, 상충 조건, 추가로 확인할 역할·날짜는 미판독 사유로 보존합니다.

review의 COMPLETE는 **제공된 대상/제외 원문을 지원하는 문자 규칙으로 모두 확인한 경우**이며 기관의 최종 심사 완료가 아닙니다. PARTIAL이면 추가 확인으로 남깁니다. review는 기존 content_fingerprint/status/scope_quote/conditions 구조이고 별도 metadata에 parser_version, 원문 미판독 사유, 우대사항, 목록 태그, 적용하지 않은 tentative_conditions를 남깁니다.

candidate_mentions는 복합 문장 속의 업력 수치·연령 범위/대상·기관 유형·지역 기준·창업 단계 표현을 원문과 함께 구조화한 **검토 단서**입니다. is_binding_condition=false이며 conditions에 합치지 않습니다. 언급 횟수는 확정 조건 수나 적격 공고 수가 아닙니다.

추천 계산은 condition_reviews를 생략하면 이 판독기를 사용합니다. 명시한 수동 검토 딕셔너리는 우선하며 빈 딕셔너리는 자동 판독을 사용하지 않습니다. 결과의 condition_parsing/program_checks.condition_extraction에 판독 근거를 보존합니다. 완전하게 확인된 단일 단계 또는 명시적 전체 단계만 NULL 단계의 내부 점수 계산에 재사용하고 DB를 수정하지 않습니다. 미확인·일부 단계 목록을 ALL로 위장하지 않습니다. 자격 불충족/미확인 제외·기존 가중치는 유지합니다.

### 실제 데이터 검증과 범위

2026-12-18: 조건 판독 테스트 39건, 전체 백엔드 기능 회귀 224건 통과. 최종 사용자 흐름·화면 통합 검증은 이번에 수행하지 않았습니다.

로컬 134건을 읽어 **단서 179회, 부분 검토 134건, 확정 적용 조건 0건**을 기록했습니다. 제외 대상 전용 원문이 134건 모두 미제공이고, 실제 대상 문장에는 기관 모집·복합 업력·거주/이전·예외가 있어 전체 자격을 확정하지 않았습니다. 데이터가 부족한 상태를 “모두 신청 가능”으로 만들지 않았습니다. 미판독 원문을 확인·보강하거나 신뢰할 수 있는 별도 검토를 제공하면 기존 자격 검사에 연결할 수 있습니다.

검수 파일: backend/.runtime/condition-reviews/review-20261218-134148-840065.json. 원천 공고 134건·원문·벡터·수집 시각을 기존 백업과 대조해 변경 없음을 확인했습니다. 추가 테이블·마이그레이션·키·예약·스크래핑·유료 AI 호출·실제 결과 저장/완료 체크는 추가하지 않았습니다.

<a id="track-b-storage-api"></a>

## Track B 결과 저장·조회와 과제 완료 API · 2026-12-19

순수 계산 calculate_saved_report는 그대로 읽기 전용입니다. 새 저장 진입점은 analyses.track_b.storage.store_saved_report(report_id, requester_id=인증사용자ID)이며 같은 버전의 Track A 1.1을 계산해 스냅샷·확정 리스크·실행 과제를 한 트랜잭션으로 저장합니다. 새 외부 API·AI 호출은 없습니다.

저장 구조를 먼저 적용합니다. analyses/0003은 수신 analyses/0002와 공고 datasets/0003에 의존합니다.

```powershell
.\.venv\Scripts\python.exe backend/manage.py migrate
.\.venv\Scripts\python.exe backend/manage.py test analyses.test_track_b_storage --noinput
```

JWT 인증 후 아래 경로를 호출합니다. 다른 소유자의 보고서/과제와 없는 ID는 404, 미인증은 401입니다.

| Method | /api/v1 아래 경로 | 용도 |
| --- | --- | --- |
| POST | /reports/{report_id}/track-b/ | 계산·저장. 기본 본문 {}, 선택 force_refresh 및 programs_requested는 실제 JSON boolean만 허용 |
| GET | /reports/{report_id}/track-b/ | 저장된 전체 Track B 결과와 현재 과제 완료 상태 |
| GET | /reports/{report_id}/risks/ | 5개 판단 상태·추가 질문과 확정 리스크 |
| GET | /reports/{report_id}/recommendations/ | 현재 실행 과제와 당시의 공고 추천. include_inactive=true로 이전 과제 내용도 조회 |
| PATCH | /recommendations/{rec_id}/ | 본문 {"is_completed": true} 또는 false만 허용 |

POST는 새 저장/재계산 시 201·cached=false, 유효한 저장본 재사용 시 200·cached=true입니다. 프로그램 선택을 명시적으로 바꾸면 초안 보고서는 재계산합니다. 생략하면 저장 때 명시한 선택을 유지하거나 버전의 응답 정책을 따릅니다. 결과·점수·소유자·FK·completed_at은 요청으로 받지 않습니다.

- result_available=false이면 risk_assessments/risk_gaps/recommendations/program_recommendations/result는 null입니다. 성공적으로 확인한 0건만 []입니다. 실패를 빈 목록으로 바꾸지 않습니다.
- result_is_current는 Track B 완료와 저장 당시의 Track A·버전 본문·보완 응답·신청자 문맥 해시가 현재 값과 일치함을 뜻합니다. 공고의 최신 재수집 여부를 뜻하지 않습니다. 공고 후보를 다시 검토하려면 초안 보고서에서 force_refresh=true를 사용합니다.
- report.track_b_status만 COMPLETED로 바뀌고 report.status는 TRACK_A_COMPLETED를 유지합니다. 종합 점수·AI-04·최종 보고서 완료는 경준의 통합 단계입니다. 기존 보고서 상세 API를 대체하거나 자동 분석 파이프라인에 끼워 넣지 않았습니다.
- 같은 report/task_key와 과제 유형·제목·설명·완료 기준·자원 ID가 같으면 ID·완료 체크/시각을 보존합니다. 근거/우선순위 변경은 체크를 지우지 않습니다. 내용이 달라지면 새 미완료 과제이며 이전 행은 inactive로 보관합니다. 새 보고서에는 완료 체크를 상속하지 않습니다.
- true를 반복 PATCH해도 처음 완료 시각은 유지되고 false면 시각을 지웁니다. 이전 inactive 과제는 409입니다. 이 체크로 리스크를 자동 해결 처리하거나 지원사업을 신청하지 않습니다.
- status=COMPLETED인 최종 보고서는 저장본 조회/재사용과 과제 체크만 가능합니다. force_refresh·선택 변경·원본 변경 재계산은 409이며 새 보고서를 생성해야 합니다.
- 새 저장 실패는 전체 롤백 후 track_b_status=FAILED로 남깁니다. 재계산 실패는 이전 성공 결과·완료 체크를 보존합니다. 입력 오류는 400, 준비 전/진행 중/최종 갱신 충돌은 409, 저장 실패는 503입니다.
- 공고 제목·원문·자격 검토·마감은 추천 당시 스냅샷을 사용합니다. 저장된 마감일이 지났다면 deadline_note로 최신 원문 확인을 안내합니다. 현재 접수 가능 여부를 과거 스냅샷으로 확정하지 않습니다.
- 기존 버전 비교도 실제 결과가 저장되고 유효한 경우에만 HIGH 리스크 수를 셉니다. 테이블이 생겼다는 이유로 미실행을 0건으로 바꾸지 않습니다.

리스크/과제 모델과 라우터 등록 및 비교의 유효 결과 확인만 공통 파일에 추가했습니다. 회원·입력 저장·Track A·평가/종합 실행·프론트는 변경하지 않았습니다. 개별 특허 자원 연결, 복합 공고 조건 보강, 최종 평가·화면 연결과 최종 사용자 시나리오 통합 검증은 남아 있습니다.

검증: 신규 저장/API 37건 포함 전체 백엔드 261건 통과(2026-12-19). 로컬 DB 백업 후 analyses/0003 적용, 기존 26개 테이블의 원래 행과 공고 134건/벡터 보존을 확인했다. 최종 사용자 흐름·화면 통합 검증은 아직 수행하지 않았다.

<a id="patent-review-tasks"></a>

## 개별 특허·검토 과제 연결 · SCRUM-50 · 2026-12-19

Track B 계산/저장 진입점에 patents의 개별 특허 계획을 연결했습니다. 기존 ActionRecommendation.patent와 details를 재사용하며 새 테이블·마이그레이션·외부 조회·AI 호출은 없습니다.

```powershell
.\.venv\Scripts\python.exe backend/manage.py test analyses.test_track_b_patents --noinput
```

- 서버는 같은 보고서의 Track A patent_search.items와 sources를 읽고, 전달된 patent_id의 실제 PatentRecord.id/application_no/source_name만 대조합니다. 제목·초록·출처 URL·검색어·수집 시각은 보고서 당시 스냅샷을 씁니다. 제목 검색이나 다른 ID의 같은 출원번호로 임의 재연결하지 않습니다.
- ID·출원번호·KIPRIS_PLUS 출처가 맞는 후보는 PATENT_REVIEW 과제와 실제 patent FK로 저장합니다. 미검토는 UNREVIEWED/‘특허 관련성 확인’이고 관련 건수에 넣지 않습니다. DB 연결 성공이 관련성 확인을 의미하지 않습니다.
- 기존의 근거 있는 서버 검토 CONFIRMED_RELATED/NOT_RELATED만 인정합니다. 대응 핵심 기능·원문 인용·비교 근거·해당 source_refs가 없으면 UNREVIEWED입니다. 원본 식별이 맞지 않거나 중복 전달 내용이 충돌하는 검토도 미확인으로 내려 관련 건수에 넣지 않습니다. 새로운 자동 의미 판정/문자 유사도 임계값은 추가하지 않았습니다.
- 관련 1~2건도 참고 과제를 제공하며 risk_gap_id는 null입니다. 기술 차별화 공백이 실제 확정된 경우에만 같은 보고서의 TECH_DIFF_REVIEW 리스크에 연결합니다. 기존 3~9/10+ 판단 구간은 변경하지 않습니다.
- 같은 출원번호의 동일 원본은 검색어를 합쳐 한 번만 제공합니다. 서로 다른 ID/내용이나 같은 ID의 다른 출원번호는 SOURCE_CONFLICT입니다. MISSING_RECORD/IDENTITY_MISMATCH도 연결 보류이며 patent_checks에 사유를 보존합니다.
- 관련성이 확인된 참고 특허를 먼저, 그다음 미검토 후보를 출원번호 순으로 최대 5개 과제에 연결합니다. 관련 고유 특허 집계는 이 제한 이전의 전체 검토를 사용합니다. 남은 건은 deferred_task_count와 검토 목록에 기록합니다.
- 개별 과제가 전달 범위를 모두 다루면 중복된 일반 특허 과제를 대체합니다. 부분 조회·누락·연결 보류·5개 초과가 있으면 검색 범위/남은 근거 확인 과제를 유지합니다.
- 동일 사실/검토 근거의 재계산은 과제 ID·체크를 유지합니다. 원문/관련성 검토가 바뀌면 새 미완료 과제이며 이전 체크는 이력으로 보존합니다. 특허 삭제는 FK만 null이고 과거 원문/체크는 남습니다.
- 저장 전에도 동일 특허 계획을 재검증합니다. 클라이언트가 patent_id·원문·관련 판정·완료 시각을 제출할 수 없습니다. 기존 소유자 조회·완료 권한을 그대로 적용합니다.

기존 GET /reports/{id}/track-b/의 result에 patent_plan_version, patent_checks, patent_recommendations, patent_review_summary가 추가됩니다. GET /reports/{id}/recommendations/는 특허 추천/요약을 별도 필드로도 제공합니다. 각 과제의 patent_snapshot/patent_review/patent_review_status로 근거를 확인합니다. 일반 과제처럼 relevance_score는 null이며 별도 의미 유사도 점수를 만들지 않습니다.

patent_review_summary의 source_coverage_status는 COMPLETE/PARTIAL/UNAVAILABLE/NOT_REQUESTED, relevance_review_status는 COMPLETE/PARTIAL/NOT_STARTED입니다. 검색 실패의 search_unique_count=null을 0으로 바꾸지 않으며 로컬 fallback을 전체 검색 완료로 표시하지 않습니다. 제목·법적 상태·원문은 분석 당시 정보이며 최신 확인이 필요합니다.

종합 실행은 [특허 검토 서비스](analyses/services/patent_review.py)에서 수집 후보의 초록과 핵심 기능을 비교합니다. GMS가 선택한 구절 번호를 서버에서 원문에 연결합니다. 핵심 기능·근거가 없거나 외부 호출이 실패하면 미검토로 유지합니다. [판정 범위](../docs/policies/18_리스크_진단_정책.md#patent-scope)는 수집한 후보에 한정합니다. 검토 근거가 있다면 store_saved_report(report_id, requester_id=사용자ID, patent_relevance=검토객체)를 서버 내부에서 호출합니다. 검토객체는 기존 items[{application_no,status,core_function,evidence_quote,comparison_basis,source_refs}] 형식입니다. 공개 POST 본문에는 추가하지 않습니다. 같은 원본/버전의 재계산에서는 저장한 검토를 재사용하고, 원본/버전 해시가 달라지면 이전 판정을 자동 상속하지 않습니다.

기존 초안 저장본은 다음 POST에서 새 계획 형식으로 보완하며, GET만으로 DB를 바꾸지 않습니다. 최종 COMPLETED 보고서는 자동 보완하지 않고 당시 저장본을 유지합니다. 옛 저장본에 특허 필드가 없다면 null로 내려 정상 0건으로 가장하지 않습니다.

검증(2026-12-19): 신규 특허 35건·기존 저장 37건의 연결 검사와 전체 백엔드 296건 통과. makemigrations --check --dry-run 변경 없음. 실제 DB의 원래 26개 테이블 행과 공고 134건/벡터를 기존 백업 해시와 읽기 전용으로 대조해 보존을 확인했다. 최종 사용자 흐름·화면 통합 검증은 별도다.

<a id="condition-source-review"></a>

## 복합 공고 조건·공식 원문 보완 및 검수 · 2026-12-19

기존 raw/normalization을 보존하면서 source_payload.eligibility_source에 공식 대상·제외 본문, 문서 해시·조회 시각, 첨부 목록을 저장합니다. 분석 중에는 외부 페이지를 호출하지 않습니다.

```powershell
.\.venv\Scripts\python.exe backend/manage.py enrich_support_program_sources --limit 200
.\.venv\Scripts\python.exe backend/manage.py enrich_support_program_sources --limit 200 --apply
.\.venv\Scripts\python.exe backend/manage.py read_support_program_conditions --limit 200
```

기본은 원문 검수 보고서만 만들며 --apply가 출처 메타데이터를 저장합니다. --program-id로 범위를 지정하고 --refresh로 24시간 중복 조회 캐시를 우회합니다. 이 캐시는 실행 주기가 아니며 예약 수집은 추가하지 않았습니다. 원천 API와 벡터·collected_at은 유지합니다.

- HTTPS K-Startup의 정해진 상세 경로·같은 pbancSn과 제목을 대조합니다. 공식 result_url이 같은 ID의 마감 공고를 안내할 때만 한 번 이동합니다. 임의 외부 주소·로그인 주소·HTTP redirect를 따라가지 않습니다.
- 크기·문서 구조·본문/첨부 메타데이터를 검증하고, 실패하면 기존 성공 자료를 보존합니다. 연속 전송 장애는 중단하고 내용 보류는 항목별로 기록합니다.
- 원천 데이터 해시가 바뀌면 옛 보완 본문을 분석에 쓰지 않습니다. 같은 수집 자료 재적재는 보완 자료를 유지하고 실제 원천 내용 변경은 보완 자료를 제거합니다.
- 출처가 연결된 명시적 ALL/ANY·괄호·조건 목록을 지원합니다. 참/거짓/미확인을 구분하며 OR의 한 갈래가 충족되면 다른 갈래의 불필요한 답을 요구하지 않습니다.
- ‘A 또는 B에 해당하면 제외’는 A/B 양쪽에 해당하지 않아야 한다는 조건으로 처리합니다. 전역 예외·불명확한 연결 관계를 임의 AND로 바꾸지 않습니다.
- 완전히 독립된 제외 항목 목록은 읽을 수 있는 필수 확인만 적용하고 나머지는 보류합니다. 모호한 예외·공동 요건이 있으면 조각을 적용하지 않습니다.
- 사업장·거주·본사 기준을 나누고 엄격한 미만/초과를 보존합니다. 명시된 날짜 기준의 업력만 계산하며 공고일·수집일·접수 시작일을 서로 대신 쓰지 않습니다.
- 원문에서 확인되지 않은 제외대상을 없음으로 채우지 않습니다. 법령 참조·기관 재량·첨부 내용·미확인 기준은 추가 확인으로 표시합니다. 첨부 목록 수집과 첨부 본문 전체 검토는 구별합니다.

검수 결과(실자료 134건):
공식 원문 연결 134/134, 실패 0. API에서 비어 있던 제외대상 66건 보완, 68건은 공식 화면에서도 제외 원문을 확보하지 못해 미제공으로 유지했습니다. 자동으로 원문 전체를 판독 완료한 공고는 **0건**, 추가 확인 134건입니다. 4개 공고의 확인 가능한 개별 조건 5개를 적용했고, 나머지 복합/정성/첨부 요건을 임의 확정하지 않았습니다. 이 결과를 ‘실자료 자동 자격 추천 완성’으로 표시하지 않습니다.

검증: 백엔드 352건, 프론트 빌드, 개발 화면 8건·배포 화면 3건 통과. 전환 환경별 비해당 테스트는 의도적으로 skip했습니다. 수정 Python 50개 구문·알려진 키 형식 및 Git 제외 상태를 점검했습니다. 기존 28개 다른 테이블, 공고의 원래 원문/정제 정보·비출처 필드·임베딩 134개가 보존됐습니다. 사용자 데이터/가상 분석 결과는 생성하지 않았습니다.

직접 확인할 파일은 backend/.runtime/track-b-review/index.html입니다. 브라우저에서 열면 API/공식 원문·적용 조건·보류 이유·확인 질문을 비교할 수 있습니다. review.json에 전체 구조화 결과가 있습니다. 최종 평가/보고서·전체 화면 연결과 실제 AI 포함 사용자 흐름 검증은 팀원 연결 뒤 별도로 수행합니다.

검수용 명령: `start .\backend\.runtime\track-b-review\index.html`

자료/DB/HTML은 Git 제외이며 검수 승인 전 commit/push하지 않습니다. 현재 변경은 검수 대기입니다.

<a id="program-discovery"></a>

### 관련 공고 우선 추천과 선택 후 조건 확인 · 2026-12-19

사용자가 승인한 현재 정책은 **아이디어에 도움이 될 공고를 먼저 추천하고 신청 조건은 별도로 확인**하는 방식입니다. 위 원문 검수의 PARTIAL 134건은 추천 0건이라는 뜻이 아닙니다. 기존 MATCHED 전용 추천 정책은 이 절로 대체합니다.

- program_recommendations는 RECOMMENDED 후보이며 eligibility_status는 MATCHED/NEEDS_REVIEW를 그대로 유지합니다. 명확한 부적격·마감과 주관/운영기관 모집은 현재 추천에서 제외합니다. 단계/분류/기간이 미확인이어도 관련성이 있으면 조건 안내와 함께 노출합니다.
- 기존 512차원 벡터를 재사용하고 없으면 한글 조사·붙여쓰기를 다루는 문자 2~4그램 TF-IDF를 사용합니다. 새 AI 호출·임베딩 생성은 없습니다. 추천 점수는 선정 확률이 아닙니다.
- discovery-1.0 순위 기본값: 문구 .40, 키워드 .25, 지원 유형 .20, 단계 .10, 마감 .05. 미확인 특성은 0으로 채우지 않고 가용 가중치로 정규화합니다. 제목의 키워드는 1, 소개 문구만의 키워드는 .35이며 제목에 명시된 특화 분야가 다르면 .35배로 낮춥니다. 이는 추천용 구현 기본값이며 신청 자격 규칙·리스크 임계값을 바꾸지 않습니다.
- 지원 유형이 미분류이면 임의 FUNDING으로 채우지 않습니다. 교육 공고를 고객 검증 지원이라고 일괄 설명하지 않습니다. 아이디어 문구/키워드/지원 유형의 관련 근거가 없으면 개수를 채우지 않습니다.
- 지난 모집은 reference_programs, 공식 시작일 전 공고는 upcoming_programs로 분리하며 신청 준비 과제를 만들지 않습니다. 지난 공고의 차기 일정을 예측하지 않습니다.

카드에는 추천 이유·지원 소개·공식 링크·접수 상태와 짧은 condition_summary만 표시합니다. 질문 목록과 원문 해석 문제를 첫 카드에서 모두 펼치지 않습니다. 관심 공고 선택 시 다음 소유자 전용 경로를 호출합니다.

```text
GET /api/v1/reports/{report_id}/programs/{program_id}/
```

해당 보고서에 저장된 추천/지난 모집/예정 공고만 상세 조회할 수 있습니다. 선택 자체를 DB에 쓰는 찜 기능은 아닙니다. questions는 사용자에게 물을 항목, source_items_to_verify는 공식 원문에서 확인할 항목입니다. source_items를 사용자 정보 부족으로 표시하지 않습니다. 이미 UNKNOWN/NONE으로 응답했거나 충족된 OR의 다른 갈래는 반복 질문하지 않습니다.

기존 POST /ideas/{id}/versions/를 사용해 답변을 저장합니다. questions[].response_key를 supplemental_inputs.responses의 **단일 키**로 사용하고 {answer_status,value}를 넣습니다. business_region/founded_on/team_size는 save_path가 가리키는 applicant_context 값도 함께 맞춥니다. requirement_*와 industry는 response만 저장하며, 허용되지 않는 applicant_context 필드를 추가하지 않습니다. 창업 단계는 기존 가입/프로필 스냅샷 정책을 따릅니다. 새 버전 분석으로 답을 재사용하고 이전 보고서는 유지합니다.

초안의 구형 추천 스냅샷은 다음 POST track-b에서 새 정책으로 계산합니다. 최종 완료 보고서는 자동 변경하지 않습니다. 같은 과제 내용의 완료 체크는 유지하며, 조건 미확인 공고의 과제는 ‘지원 내용 살펴보기’로 구분합니다.

검수 HTML은 backend/.runtime/track-b-review/index.html입니다. 실제 공고에 가상 아이디어 입력 3가지를 적용한 개발 검수 자료이며 실제 사용자/아이디어/보고서를 DB에 만들지 않습니다. 제품 P07/P10의 화면 연결과 실제 AI 포함 전체 흐름 검증은 경준 담당의 후속 연결입니다. 사용자 검수 승인 전 commit/push하지 않습니다.

검증: 백엔드 전체 회귀 376건 및 최종 추천·선택·버전 응답 26건 통과. 기존 전체 검사 이후 보완한 AI 붙여쓰기·구형 신규 필드 null·새 버전 응답 경로를 최종 26건으로 확인했다. 개발 검수 HTML의 데스크톱/모바일·3개 입력·상세·지난 모집/예정 구분을 브라우저에서 확인했다. 실제 DB의 다른 28개 테이블·원래 공고 payload/비출처 필드·벡터 134개 보존을 대조했다.

<a id="track-b-handoff"></a>

## 사용자 검수 승인 후 개발 공유·인수 · 2026-12-19

사용자가 로컬 결과를 검수하고 기능 브랜치 게시·develop 반영을 승인했습니다. 공유 브랜치는 feature/SCRUM-48-track-b-support-programs이며 GitLab MR로 develop에 반영합니다. 앞 절의 ‘검수 승인 전 보류’는 당시 이력이고 이번 공유 승인이 현재 상태입니다. master 직접 반영·Jira 상태 변경은 하지 않습니다.

구현 범위는 SCRUM-24~26의 공고 데이터 처리와 SCRUM-48~50의 Track B 서버입니다. 공고 관련도 추천·선택 후 조건 질문·5개 진단·개별 특허 과제·원자적 저장·소유자 조회/완료 체크를 포함합니다. 서버 진입점과 API·예시는 위 각 절과 연동 가이드 19~22절에 있습니다.

받는 환경의 적용 순서:

1. SCRUM-51이 포함된 develop과 Python 의존성을 준비하고 backend/manage.py migrate를 실행합니다. datasets/0003 다음 analyses/0003이며 analyses/0002도 선행합니다.
2. 로컬 DB·.runtime 검수 파일은 Git 제외입니다. 새 환경은 위 공유 번들의 import_support_program_bundle로 공고와 기존 벡터를 먼저 복원할 수 있습니다. 새 원천 데이터가 필요할 때 collect_support_programs → 출력 JSON을 import_support_programs 순으로 갱신합니다.
3. 공유 번들의 공식 원문 출처와 유효 벡터는 그대로 사용합니다. 추가 원문이 필요하면 enrich_support_program_sources --limit 200 --apply를 수동 실행합니다. 임베딩은 embed_support_programs --dry-run으로 범위를 확인하고 새로 생겼거나 변경된 항목만 필요할 때 생성합니다. 임베딩 미준비 시 로컬 TF-IDF로 추천합니다.
4. 경준의 종합 실행에서 Track A 1.1 완료 후 store_saved_report를 호출합니다. Track B 완료 후 최종 평가·보고서 완료는 기존 통합 담당 흐름으로 연결합니다.
5. P07/P10에서 추천 목록·선택 상세·기존 versions 응답 저장/재분석·완료 체크 API를 연결합니다.

최종 게시 전 같은 코드의 전체 백엔드 378건 통과(추천/선택/응답 회귀 26건 포함), 마이그레이션 추가 변경 없음. 원래 DB의 다른 28개 테이블과 공고/벡터 134개 보존, 검수 HTML의 데스크톱/모바일 및 예시 3개를 확인했습니다. 프론트 소스는 이번 공유 범위에 변경이 없습니다. 실제 AI·최종 보고서·화면까지 포함한 제품 통합 검증은 경준의 연결 이후 공동 수행합니다.

### 백그라운드 분석 사용

`python manage.py migrate`로 analyses.0004를 적용한 뒤 Django 서버를 실행한다. 별도 큐 설치는 필요 없다. P06은 `Prefer: respond-async`로 분석을 요청하고 사용자별 `GET /api/v1/analysis-jobs/`를 조회한다. 서버가 구조화·Track A·Track B 저장·시범 채점·AI-04를 수행한다. 서버 프로세스 중단 시 실행 중이던 작업은 15분간 갱신이 없으면 상태 조회에서 실패로 전환된다. 재시도는 사용자 확인 후 진행한다. 외부 서비스가 없는 로컬 검증에서는 근거가 부족한 영역과 종합점수가 보류될 수 있다.
