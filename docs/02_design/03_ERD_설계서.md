# ERD 설계서 (F1205)

[13회차 모델 요약](../assets/diagrams/erd.png) · [DBML 원본](../source/erd.dbml)

- **프로젝트명**: StartFit (스타트핏) (`AI 기반 IT 스타트업 아이디어 분석 및 사업화 지원 통합 솔루션 서비스`)
- **관련 요구사항**: `F1205` (ERD — 각 모델의 필드명, 자료형, 제약 조건 및 1:N / M:N 관계 정의, User 모델과의 관계 및 추천·커뮤니티 데이터 포함)
- **연계 파일**: [erd.dbml](../source/erd.dbml) (`dbdiagram.io` 바로 붙여넣기용 DBML) · [02_프로젝트_구조_설계서.md](02_프로젝트_구조_설계서.md) · [04_API_명세서.md](04_API_명세서.md)

---

## 1. 데이터베이스 설계 원칙

1. **버전 기반 아이디어 개선 추적 (Step 01, 02, 08)**:
   - `StartupIdea`는 아이디어의 메타데이터(소유자, 제목, 최신 버전 번호)를 관리하고, 실제 수정 내용과 AI 구조화 결과는 `IdeaVersion`에 스냅샷(`version_no`)으로 누적 저장하여 개선 전후(`v1` vs `v2`) 비교가 가능하다.
2. **확인된 사실(Fact) vs 해석·가설(Hypothesis) 구조적 분리**:
   - 외부 공공·특허·뉴스 API에서 수집한 원천 사실은 `datasets_*` (`StartupCompany`, `CompanySignal`, `SupportProgram`, `PatentRecord`)에 저장하고, AI가 도출한 비교·진단·가설은 `analyses_*` (`SimilarCompanyMatch.hypothesis_json`, `IdeaRiskGap`, `AnalysisReport`)에 분리 저장한다.
3. **아이디어·보고서 100% 비공개 및 독립 창업 커뮤니티 분리**:
   - `StartupIdea`와 `AnalysisReport`는 커뮤니티와 연동하지 않고 항상 작성자 본인만 열람하는 비공개 자산으로 관리한다.
   - `CommunityPost`는 IT 창업자 간의 자유 소통, Q&A, 지원사업/개발 팁 공유, 팀원 모집을 다루는 독립 게시판으로 설계한다.
4. **User 모델 중심 관계 포함**:
   - 작성자(1:N: 아이디어, 게시글, 댓글), 좋아요(M:N), 북마크(M:N), 팔로우(자기참조 M:N) 관계를 모두 포함한다.

---

## 2. 전체 ERD 다이어그램

> [PNG 전체 보기](../archive/12-pjt/erd.png) · [SVG 확대 보기](../archive/12-pjt/erd.svg) · [DBML 원본](../source/erd.dbml). 분석 작업은 analyses/0004와 아래 Mermaid·DBML을 기준으로 하며 정적 그림은 작업 테이블 추가 전이다. 보라색으로 강조한 대화 초안과 분석 전 편집은 ideas/0003에 반영됐다. 개별 버전 삭제와 번호 발급 관리는 ideas/0004에 반영됐으며 공고·Track B 결과·과제는 datasets/0003과 analyses/0003에 반영됐다.

```mermaid
%%{init: {'themeVariables': {'fontFamily': 'Malgun Gothic, Apple SD Gothic Neo, sans-serif', 'fontSize': '12px'}, 'er': {'entityPadding': 16, 'minEntityWidth': 120}}}%%
erDiagram
    accounts_user ||--o{ accounts_user_following : "follows (from_user)"
    accounts_user ||--o{ accounts_user_following : "followed_by (to_user)"
    accounts_user ||--o{ ideas_startupidea : "owns"
    accounts_user ||--o{ ideas_ideadraft : "owns_drafts"
    accounts_user ||--o{ community_post : "authors"
    accounts_user ||--o{ community_comment : "writes"
    accounts_user ||--o{ community_post_likes : "likes"
    accounts_user ||--o{ community_post_bookmarks : "bookmarks"

    ideas_startupidea ||--o{ ideas_ideaversion : "has_versions"

    ideas_ideaversion ||--o| analyses_analysisjob : "latest_job"
    analyses_analysisreport |o--o{ analyses_analysisjob : "result"
    analyses_analysisjob {
        bigint id PK
        bigint version_id FK,UK
        int revision
        bool force_refresh
        string status
        string stage
        bigint report_id FK
        datetime updated_at
    }
    ideas_ideaversion ||--o{ analyses_analysisreport : "analyzed_by"

    datasets_startupcompany ||--o{ datasets_companysignal : "has_signals"
    datasets_startupcompany ||--o{ analyses_similarcompanymatch : "matched_in"

    analyses_analysisreport ||--o{ analyses_similarcompanymatch : "contains_companies"
    analyses_analysisreport ||--o{ analyses_ideariskgap : "identifies_risks"
    analyses_analysisreport ||--o{ analyses_actionrecommendation : "recommends_actions"

    analyses_ideariskgap |o--o{ analyses_actionrecommendation : "triggers"
    datasets_supportprogram |o--o{ analyses_actionrecommendation : "target_program"
    datasets_patentrecord |o--o{ analyses_actionrecommendation : "target_patent"
    datasets_patentsearchcache ||--o{ datasets_patentsearchcache_patents : "caches"
    datasets_patentrecord ||--o{ datasets_patentsearchcache_patents : "cached_in"

    community_post ||--o{ community_comment : "has_comments"
    community_post ||--o{ community_post_likes : "liked_by"
    community_post ||--o{ community_post_bookmarks : "bookmarked_by"
    community_comment |o--o{ community_comment : "parent_reply"

    accounts_user {
        bigint id PK
        varchar username UK
        varchar email UK
        varchar password
        varchar nickname
        varchar startup_stage
        json interest_fields
        text bio
        boolean is_active
        boolean is_staff
        datetime date_joined
    }

    accounts_user_following {
        bigint id PK
        bigint from_user_id FK
        bigint to_user_id FK
        datetime created_at
    }

    ideas_ideadraft {
        uuid id PK
        bigint user_id FK
        varchar title
        json conversation
        json inputs
        int revision
        datetime created_at
        datetime updated_at
    }

    ideas_startupidea {
        bigint id PK
        bigint user_id FK
        varchar title
        int latest_version_no
        int last_issued_version_no
        datetime created_at
        datetime updated_at
    }

    ideas_ideaversion {
        bigint id PK
        bigint idea_id FK
        int version_no
        int revision
        datetime analysis_started_at
        json conversation
        uuid source_draft_id UK
        text problem_statement
        text solution_summary
        varchar target_customer
        varchar core_technology
        varchar revenue_model
        varchar preparation_stage
        boolean has_funding_need
        boolean has_mvp
        json supplemental_inputs
        json applicant_context
        json structured_keywords
        json search_queries
        json missing_fields
        json embedding_vector
        datetime created_at
    }

    datasets_startupcompany {
        bigint id PK
        varchar source_name
        varchar external_id
        varchar business_reg_no
        varchar company_name
        varchar one_liner
        text summary_ko
        text description
        varchar homepage_url
        varchar country
        int founded_year
        varchar operating_status
        datetime status_verified_at
        json industry_tags
        varchar target_customer_type
        varchar revenue_model
        varchar structured_customer
        text structured_problem
        varchar structured_tech
        varchar structured_bm
        json extracted_keywords
        int embedding_index
        json embedding_vector
        int team_size
        boolean is_ai_augmented
        varchar source_url
        datetime collected_at
    }

    datasets_companysignal {
        bigint id PK
        bigint company_id FK
        varchar signal_type
        varchar title
        text summary
        json raw_payload
        varchar source_name
        varchar source_url
        date published_at
        datetime collected_at
    }

    datasets_supportprogram {
        bigint id PK
        varchar source_name
        varchar external_id
        varchar title
        varchar organization_name
        varchar program_category
        varchar target_stage
        text eligibility_summary
        date apply_start_date
        date apply_end_date
        boolean is_always_open
        varchar detail_url
        json hashtags
        json embedding_vector
        json source_payload
        datetime collected_at
    }

    datasets_patentrecord {
        bigint id PK
        varchar source_name
        varchar application_no UK
        varchar title
        text abstract
        varchar ipc_code
        varchar applicant_name
        date application_date
        varchar legal_status
        varchar detail_url
        datetime updated_at
    }

    datasets_patentsearchcache {
        bigint id PK
        varchar query_keyword UK
        int total_count
        datetime cached_at
        datetime expires_at
    }

    datasets_patentsearchcache_patents {
        bigint id PK
        bigint cache_id FK
        bigint patent_id FK
        int rank_order
    }

    analyses_analysisreport {
        bigint id PK
        bigint idea_version_id FK
        varchar status
        varchar track_b_status
        json track_a_handoff
        json track_b_result
        int overall_score
        json score_breakdown
        text executive_summary
        json market_tech_analysis
        json evaluation_rationale
        json trend_snapshot
        json external_api_status
        json roadmap_summary
        json data_sources_used
        text analysis_limitations
        varchar ai_model_used
        boolean is_fallback
        datetime created_at
    }

    analyses_similarcompanymatch {
        bigint id PK
        bigint report_id FK
        bigint company_id FK
        float similarity_score
        json score_breakdown
        varchar case_category
        text recommendation_reason
        json fact_summary_json
        json comparison_json
        json hypothesis_json
        int rank_order
    }

    analyses_ideariskgap {
        bigint id PK
        bigint report_id FK
        varchar risk_type
        varchar severity
        varchar title
        text evidence_fact
        text hypothesis_detail
        int priority_rank
    }

    analyses_actionrecommendation {
        bigint id PK
        bigint report_id FK
        bigint risk_gap_id FK
        bigint support_program_id FK
        bigint patent_id FK
        varchar task_key
        varchar task_fingerprint
        json details
        boolean is_active
        varchar action_type
        varchar title
        text description
        text match_reason
        float relevance_score
        int priority_rank
        boolean is_completed
        datetime completed_at
    }

    community_post {
        bigint id PK
        bigint author_id FK
        varchar category
        varchar title
        text content
        json tags
        int view_count
        datetime created_at
        datetime updated_at
    }

    community_post_likes {
        bigint id PK
        bigint post_id FK
        bigint user_id FK
        datetime created_at
    }

    community_post_bookmarks {
        bigint id PK
        bigint post_id FK
        bigint user_id FK
        datetime created_at
    }

    community_comment {
        bigint id PK
        bigint post_id FK
        bigint author_id FK
        bigint parent_id FK
        text content
        datetime created_at
        datetime updated_at
    }
```

---

## 3. 모델 간 관계 요약 (1:N / 1:1 / M:N)

| 관계 유형 | 부모 모델 | 자식 / 연결 모델 | 설명 및 삭제 정책 (`on_delete`) |
| --- | --- | --- | --- |
| **M:N (자기참조)** | `User` | `UserFollowing` (`from_user`, `to_user`) | 사용자 간 팔로우 관계 (`UNIQUE(from_user_id, to_user_id)`, `CASCADE`) |
| **1:N** | `User` | `StartupIdea` | 한 사용자가 여러 창업 아이디어를 등록·관리 (`CASCADE`) |
| **1:N** | `User` | `IdeaDraft` | 소유자별 비공개 초안. 회원 삭제 시 CASCADE. 등록 성공 시 해당 초안만 제거 |
| **1:N** | `StartupIdea` | `IdeaVersion` | 하나의 아이디어에 대해 개선 버전(`v1, v2, ...`) 누적 관리 (`CASCADE`) |
| **1:N** | `IdeaVersion` | `AnalysisReport` | 특정 아이디어 버전에 대해 생성된 종합 분석 보고서 (`CASCADE`) |
| **1:N** | `StartupCompany` | `CompanySignal` | 한 스타트업에 연결된 국세청 상태·OpenDART 공시·네이버 뉴스 Fact (`CASCADE`) |
| **1:N** | `AnalysisReport` | `SimilarCompanyMatch` | 보고서 1건에 매칭된 유사 기업 Top-5 사례 및 비교 분석 (`CASCADE`) |
| **1:N** | `StartupCompany` | `SimilarCompanyMatch` | 수집된 실데이터 기업이 여러 분석 보고서에서 유사 기업으로 참조 (`PROTECT` 또는 `CASCADE`) |
| **1:N** | `AnalysisReport` | `IdeaRiskGap` | 보고서에서 진단된 5대 리스크·공백 목록 (`CASCADE`) |
| **1:N** | `AnalysisReport` / `IdeaRiskGap` | `ActionRecommendation` | 보고서 및 각 리스크에 연결된 맞춤 실행 과제 (`CASCADE` / `SET_NULL`) |
| **1:N** | `SupportProgram` / `PatentRecord` | `ActionRecommendation` | 추천된 실행 과제에 실제 지원사업 공고 또는 선행 특허 연결 (`SET_NULL`) |
| **M:N (연결)** | `PatentSearchCache` ↔ `PatentRecord` | `PatentSearchCacheItem` (`datasets_patentsearchcache_patents`) | 검색어별 캐시 TTL 관리 및 동일 특허 다중 검색어 재사용 (`UNIQUE(cache_id, patent_id)`, `CASCADE`) |
| **1:N** | `User` | `CommunityPost`, `Comment` | 창업 커뮤니티 게시글(자유·Q&A·팁·팀모집) 및 댓글 작성자 (`CASCADE`) |
| **M:N** | `User` ↔ `CommunityPost` | `community_post_likes`, `community_post_bookmarks` | 게시글 좋아요 및 북마크 토글 (`UNIQUE(post_id, user_id)`) |

---

## 4. 테이블별 상세 명세 (업무 테이블 20개)

계정 2개, 아이디어 3개, 데이터셋 6개, 분석 5개, 커뮤니티 4개다. 초안과 버전별 최근 분석 작업을 포함하며 Django 내부 테이블은 제외한다. 아래 식별자와 [DBML](../source/erd.dbml)은 설계용 이름이다. `db_table`을 따로 지정하지 않은 모델의 실제 테이블명은 앱 이름과 소문자 모델명을 조합한다. 예를 들어 `CommunityPost`는 `community_communitypost`에 대응한다.

### 4.1 `accounts` 앱

#### ① `accounts_user` (`User` — `AbstractUser` 확장)
| 필드명 | Django 필드 / DB 자료형 | 제약 조건 | 설명 |
| --- | --- | --- | --- |
| `id` | `BigAutoField` / `BIGINT` | `PK`, `AUTO_INCREMENT` | 사용자 고유 ID |
| `username` | `CharField(150)` / `VARCHAR(150)` | `NOT NULL`, `UNIQUE` | 로그인 아이디 |
| `email` | `EmailField(254)` / `VARCHAR(254)` | `NOT NULL`, `UNIQUE` | 이메일 주소 |
| `password` | `CharField(128)` / `VARCHAR(128)` | `NOT NULL` | PBKDF2 해시 비밀번호 |
| `nickname` | `CharField(50)` / `VARCHAR(50)` | `NOT NULL` | 서비스 내 표시 닉네임 |
| `startup_stage` | `CharField(20)` / `VARCHAR(20)` | `NOT NULL`, `DEFAULT 'PRE_STARTUP'` | 가입 API에서 직접 선택 필수. DB 기본값은 가입 시 누락을 허용하지 않는다. 창업 준비 단계 (`PRE_STARTUP`, `EARLY`, `GROWTH`, `ETC`) |
| `interest_fields` | `JSONField` / `JSON` | `NOT NULL`, `DEFAULT []` | 관심 IT 산업 태그 목록 (예: `["AI/ML", "SaaS/Cloud"]`) |
| `bio` | `TextField` / `TEXT` | `NULL`, `BLANK` | 한 줄 소개 및 창업 경력 |
| `is_active` | `BooleanField` / `BOOLEAN` | `NOT NULL`, `DEFAULT TRUE` | 계정 활성 여부 |
| `is_staff` | `BooleanField` / `BOOLEAN` | `NOT NULL`, `DEFAULT FALSE` | 관리자 권한 여부 |
| `date_joined` | `DateTimeField` / `DATETIME` | `NOT NULL` | 가입 일시 |

#### ② `accounts_user_following` (`UserFollowing`)
| 필드명 | Django 필드 / DB 자료형 | 제약 조건 | 설명 |
| --- | --- | --- | --- |
| `id` | `BigAutoField` / `BIGINT` | `PK` | 팔로우 관계 ID |
| `from_user_id` | `ForeignKey(User)` / `BIGINT` | `FK -> accounts_user.id`, `NOT NULL` | 팔로우를 요청한 사용자 |
| `to_user_id` | `ForeignKey(User)` / `BIGINT` | `FK -> accounts_user.id`, `NOT NULL` | 팔로우 대상 사용자 |
| `created_at` | `DateTimeField` / `DATETIME` | `NOT NULL` | 팔로우 일시 (`UNIQUE(from_user_id, to_user_id)`) |

---

### 4.2 `ideas` 앱

#### `ideas_ideadraft` (`IdeaDraft`, ideas/0003)

| 필드 | 타입 | 제약 | 의미 |
| --- | --- | --- | --- |
| `id` | UUID | PK | 초안별 식별자. 첫 저장 재전송 시 동일 UUID 사용 |
| `user_id` | BIGINT | FK, NOT NULL | 인증 사용자로 고정. 사용자와 수정 시각 복합 인덱스 |
| `title` | VARCHAR(150) | 빈 문자열 허용 | 작성 중 제목 |
| `conversation` | JSON | NOT NULL | messages에 원문, summary에 AI 정리 내용 저장 |
| `inputs` | JSON | NOT NULL | 부분 입력·선택 상태·보완 응답·신청자 입력. 등록 전 필수값 누락 허용 |
| `revision` | INT | 1부터 증가 | 자동저장 충돌 확인용. 정식 버전 번호와 독립 |
| `created_at`, `updated_at` | DATETIME | NOT NULL | 서버 생성·최종 수정 시각 |

등록 전에는 정식 아이디어 FK가 없다. 등록 시 초안과 v1이 동시에 남지 않도록 단일 트랜잭션에서 전환한다.


#### ③ `ideas_startupidea` (`StartupIdea`)
| 필드명 | Django 필드 / DB 자료형 | 제약 조건 | 설명 |
| --- | --- | --- | --- |
| `id` | `BigAutoField` / `BIGINT` | `PK` | 아이디어 고유 ID |
| `user_id` | `ForeignKey(User)` / `BIGINT` | `FK -> accounts_user.id`, `NOT NULL`, `INDEX` | 아이디어 작성자 |
| `title` | `CharField(150)` / `VARCHAR(150)` | `NOT NULL` | 창업 아이디어 제목 |
| `latest_version_no` | `PositiveIntegerField` / `INT` | `NOT NULL`, `DEFAULT 1` | 현재 남아 있는 최대 버전 번호 |
| `last_issued_version_no` | INT | NOT NULL, 기본 1 | ideas/0004. 마지막 발급 번호이며 삭제해도 감소하지 않음 |
| `created_at` | `DateTimeField` / `DATETIME` | `NOT NULL` | 최초 등록 일시 |
| `updated_at` | `DateTimeField` / `DATETIME` | `NOT NULL` | 최종 수정 일시 |

#### ④ `ideas_ideaversion` (`IdeaVersion`)
| 필드명 | Django 필드 / DB 자료형 | 제약 조건 | 설명 |
| --- | --- | --- | --- |
| `id` | `BigAutoField` / `BIGINT` | `PK` | 버전 고유 ID |
| `idea_id` | `ForeignKey(StartupIdea)` / `BIGINT` | `FK -> ideas_startupidea.id`, `NOT NULL` | 상위 아이디어 (`UNIQUE(idea_id, version_no)`) |
| `version_no` | `PositiveIntegerField` / `INT` | `NOT NULL` | 버전 번호 (`v1`, `v2`, ...) |
| `revision` | INT | NOT NULL, 기본 1 | ideas/0003. 본문 편집 시 증가하는 충돌 검사용 값 |
| `analysis_started_at` | DATETIME | NULL | ideas/0003. 최초 분석 실행을 확정한 시각. 실행 후 실패해도 유지 |
| `conversation` | JSON | NOT NULL, 기존 행 기본 {} | ideas/0003. 해당 버전의 대화 원문·AI 정리 내용 |
| `source_draft_id` | UUID | NULL, UNIQUE | ideas/0003. 최초 등록된 v1에서만 원본 초안 식별자를 보관. 초안 제거 후에도 조회하므로 FK는 두지 않음 |
| `problem_statement` | `TextField` / `TEXT` | `NOT NULL` | 해결하려는 고객 문제 및 배경 |
| `solution_summary` | `TextField` / `TEXT` | `NOT NULL` | 제안 솔루션 및 핵심 기능 |
| `target_customer` | `CharField(200)` / `VARCHAR(200)` | `NOT NULL` | 목표 고객 및 세그먼트 (예: B2B 초기 스타트업) |
| `core_technology` | `CharField(200)` / `VARCHAR(200)` | `NULL`, `BLANK` | 핵심 기술 스택 / 특허성 기술 |
| `revenue_model` | `CharField(100)` / `VARCHAR(100)` | `NULL`, `BLANK` | 수익 모델 (예: 구독형 SaaS, 수수료) |
| `preparation_stage` | `CharField(30)` / `VARCHAR(30)` | `NOT NULL`, `DEFAULT 'IDEA'` | 준비 현황 (`IDEA`, `PROTOTYPE`, `MVP`, `REVENUE`) |
| `has_funding_need` | `BooleanField` / `BOOLEAN` | `NULL` | 지원 필요 여부. 비용 미산정이면 null이며 선택 근거를 보완 응답에 기록 |
| `has_mvp` | `BooleanField` / `BOOLEAN` | `NULL` | 보유 true, 미보유 false, 미확인 null |
| `supplemental_inputs` | `JSONField` / `JSON` | `NOT NULL`, 기본 {} | 버전별 responses와 confirmed_fields. Track A 본문과 별도 전달 |
| `applicant_context` | `JSONField` / `JSON` | `NOT NULL`, 기본 {} | 버전 생성 시 창업 단계·사업장 지역·설립일·팀 규모 저장. 과거 값 유지 |
| `structured_keywords` | `JSONField` / `JSON` | `NOT NULL`, `DEFAULT {}` | AI 구조화 결과 (핵심 키워드, 산업 태그, 고객유형) |
| `search_queries` | `JSONField` / `JSON` | `NOT NULL`, `DEFAULT {}` | LLM 추출 외부 API 질의용 핵심 명사 키워드 (`{"patent_queries": [...], "trend_queries": [...]}`) |
| `missing_fields` | `JSONField` / `JSON` | `NOT NULL`, `DEFAULT []` | AI가 탐지한 누락·보완 필요 항목 목록 |
| `embedding_vector` | `JSONField` / `JSON` | `NULL` | `text-embedding-3-small` 임베딩 벡터(512차원) |
| `created_at` | `DateTimeField` / `DATETIME` | `NOT NULL` | 버전 생성 일시 |

---

### 4.3 `datasets` 앱

#### ⑤ `datasets_startupcompany` (`StartupCompany`)
| 필드명 | Django 필드 / DB 자료형 | 제약 조건 | 설명 |
| --- | --- | --- | --- |
| `id` | `BigAutoField` / `BIGINT` | `PK` | 스타트업 레코드 ID |
| `source_name` | `CharField(30)` / `VARCHAR(30)` | `NOT NULL`, `INDEX` | 데이터 출처 (`KDB_NEXTROUND`, `YC_OSS`, `KSTARTUP_CERT`, `VENTURE_API`, `FSC_CORP`) |
| `external_id` | `CharField(100)` / `VARCHAR(100)` | `NOT NULL` | 원천 데이터셋 고유 ID (`UNIQUE(source_name, external_id)`) |
| `business_reg_no` | `CharField(20)` / `VARCHAR(20)` | `NULL`, `INDEX` | 국내 사업자등록번호 (10자리 숫자, 하이픈 제거) |
| `company_name` | `CharField(200)` / `VARCHAR(200)` | `NOT NULL`, `INDEX` | 기업명 (`대표자명` 등 개인정보는 적재 제외) |
| `one_liner` | `CharField(300)` / `VARCHAR(300)` | `NULL`, `BLANK` | 원문 한 줄 소개 |
| `summary_ko` | `TextField` / `TEXT` | `NULL`, `BLANK` | 한국어 정제 요약문 (영문 데이터의 경우 AI 보조 요약) |
| `description` | `TextField` / `TEXT` | `NOT NULL` | 원천 기업·서비스 상세 설명 |
| `homepage_url` | `URLField(500)` / `VARCHAR(500)` | `NULL`, `BLANK` | 정제된 공식 홈페이지 URL (`https://` 보정, 결측 시 `NULL`) |
| `country` | `CharField(10)` / `VARCHAR(10)` | `NOT NULL`, `DEFAULT 'KR'` | 국가 코드 (`KR`, `US` 등) |
| `founded_year` | `PositiveIntegerField` / `INT` | `NULL` | 설립/배치 연도 |
| `operating_status` | `CharField(20)` / `VARCHAR(20)` | `NOT NULL`, `INDEX` | 표준 운영 상태 (`ACTIVE`, `INACTIVE`, `CLOSED`, `ACQUIRED`, `PUBLIC`, `PAUSED`, `UNKNOWN`) |
| `status_verified_at` | `DateTimeField` / `DATETIME` | `NULL` | 국세청 등 상태 최종 확인 일시 |
| `industry_tags` | `JSONField` / `JSON` | `NOT NULL`, `DEFAULT []` | IT 10대 표준 산업 태그 배열 (`["AI/ML", "SaaS/Cloud", "Commerce/Platform", ...]`) |
| `target_customer_type` | `CharField(20)` / `VARCHAR(20)` | `NOT NULL`, `DEFAULT 'UNKNOWN'` | 목표 고객 유형 (`B2B`, `B2C`, `B2B2C`, `B2G`, `UNKNOWN`) |
| `revenue_model` | `CharField(50)` / `VARCHAR(50)` | `NULL`, `BLANK` | 추정/확인 수익 모델 |
| `structured_customer` | `CharField(200)` / `VARCHAR(200)` | `NULL`, `BLANK` | 오프라인 4축 ETL: 핵심 목표 고객군 (원문에 없으면 `NULL`) |
| `structured_problem` | `TextField` / `TEXT` | `NULL`, `BLANK` | 오프라인 4축 ETL: 해결하려는 고객 문제 (원문에 없으면 `NULL`) |
| `structured_tech` | `CharField(200)` / `VARCHAR(200)` | `NULL`, `BLANK` | 오프라인 4축 ETL: 핵심 기술·제품 (원문에 없으면 `NULL`) |
| `structured_bm` | `CharField(100)` / `VARCHAR(100)` | `NULL`, `BLANK` | 오프라인 4축 ETL: 수익모델·BM (원문에 없으면 `NULL`) |
| `extracted_keywords` | `JSONField` / `JSON` | `NOT NULL`, `DEFAULT []` | 추천용 추출 키워드 배열 |
| `embedding_index` | `PositiveIntegerField` / `INT` | `NULL`, `INDEX` | `company_embeddings.npz` 행렬 행 인덱스 (런타임 고속 코사인 매핑) |
| `embedding_vector` | `JSONField` / `JSON` | `NULL` | (선택) 소규모 DB 테스트용 인라인 벡터 |
| `team_size` | `PositiveIntegerField` / `INT` | `NULL` | 확인된 팀 규모 |
| `is_ai_augmented` | `BooleanField` / `BOOLEAN` | `NOT NULL`, `DEFAULT FALSE` | `summary_ko`/`extracted_keywords` AI 보조 생성 여부 |
| `source_url` | `URLField(500)` / `VARCHAR(500)` | `NOT NULL` | 원천 데이터 출처 URL |
| `collected_at` | `DateTimeField` / `DATETIME` | `NOT NULL` | 수집 일시 |

#### ⑥ `datasets_companysignal` (`CompanySignal`)
| 필드명 | Django 필드 / DB 자료형 | 제약 조건 | 설명 |
| --- | --- | --- | --- |
| `id` | `BigAutoField` / `BIGINT` | `PK` | Fact 시그널 ID |
| `company_id` | `ForeignKey(StartupCompany)` / `BIGINT` | `FK -> datasets_startupcompany.id`, `NOT NULL`, `INDEX` | 대상 기업 |
| `signal_type` | `CharField(30)` / `VARCHAR(30)` | `NOT NULL` | 시그널 유형 (`NAVER_NEWS`, `NAVER_TREND`, `DART_FINANCE`, `NTS_STATUS`, `VENTURE_CERT`) |
| `title` | `CharField(300)` / `VARCHAR(300)` | `NOT NULL` | 기사 제목 / 공시명 / 상태 요약 |
| `summary` | `TextField` / `TEXT` | `NOT NULL` | 확인된 사실(Fact) 본문 요약 |
| `raw_payload` | `JSONField` / `JSON` | `NOT NULL`, `DEFAULT {}` | 외부 API 원문 응답 핵심 필드 |
| `source_name` | `CharField(50)` / `VARCHAR(50)` | `NOT NULL` | 출처명 (`국세청`, `OpenDART`, `네이버뉴스`, `중소벤처기업부`) |
| `source_url` | `URLField(500)` / `VARCHAR(500)` | `NULL`, `BLANK` | 원문 기사/공시 링크 |
| `published_at` | `DateField` / `DATE` | `NULL` | 발행/기준 일자 |
| `collected_at` | `DateTimeField` / `DATETIME` | `NOT NULL` | 수집 일시 |

#### ⑦ `datasets_supportprogram` (`SupportProgram`)
| 필드명 | Django 필드 / DB 자료형 | 제약 조건 | 설명 |
| --- | --- | --- | --- |
| `id` | `BigAutoField` / `BIGINT` | `PK` | 지원사업 공고 ID |
| `source_name` | `CharField(30)` / `VARCHAR(30)` | `NOT NULL` | 출처 (`KSTARTUP`, `BIZINFO`) |
| `external_id` | `CharField(100)` / `VARCHAR(100)` | `NOT NULL` | 공고 원천 ID (`UNIQUE(source_name, external_id)`) |
| `title` | `CharField(300)` / `VARCHAR(300)` | `NOT NULL`, `INDEX` | 지원사업 공고명 |
| `organization_name` | `CharField(150)` / `VARCHAR(150)` | `NULL`, `BLANK` | 확인 가능한 기관명. 원문 미확인은 NULL |
| `program_category` | `CharField(30)` / `VARCHAR(30)` | `NULL`, `BLANK`, `INDEX` | `FUNDING`, `RND`, `PROTOTYPE`, `MENTORING`, `GLOBAL`. 유형 미확인은 NULL |
| `target_stage` | `CharField(30)` / `VARCHAR(30)` | `NULL`, `BLANK` | `PRE_STARTUP`, `EARLY`, `GROWTH`, `ALL`. ALL은 명시적으로 전체일 때만, 미확인은 NULL |
| `eligibility_summary` | `TextField` / `TEXT` | `NOT NULL` | 지원 내용 및 신청 자격 요약 |
| `apply_start_date` | `DateField` / `DATE` | `NULL` | 접수 시작일 |
| `apply_end_date` | `DateField` / `DATE` | `NULL`, `INDEX` | 접수 마감일 |
| `is_always_open` | `BooleanField` / `BOOLEAN` | `NOT NULL`, `DEFAULT FALSE` | 상시 모집 여부 |
| `detail_url` | `URLField(500)` / `VARCHAR(500)` | `NULL`, `BLANK` | 검증한 HTTP(S) 원문 URL, 없거나 잘못된 값은 NULL |
| `hashtags` | `JSONField` / `JSON` | `NOT NULL`, `DEFAULT []` | 공고 해시태그 목록 |
| `embedding_vector` | `JSONField` / `JSON` | `NULL` | 추천 매칭용 임베딩 벡터 |
| `source_payload` | `JSONField` / `JSON` | `NOT NULL`, `DEFAULT {}` | raw 원천 필드·normalization 정제 정보·eligibility_source 공식 대상/제외 원문 근거 |
| `collected_at` | `DateTimeField` / `DATETIME` | `NOT NULL` | 수집 일시 |

#### ⑧ `datasets_patentrecord` (`PatentRecord` — 특허 본문 고유 엔티티)
| 필드명 | Django 필드 / DB 자료형 | 제약 조건 | 설명 |
| --- | --- | --- | --- |
| `id` | `BigAutoField` / `BIGINT` | `PK` | 특허 고유 레코드 ID |
| `source_name` | `CharField(30)` / `VARCHAR(30)` | `NOT NULL`, `DEFAULT 'KIPRIS_PLUS'` | 출처 (`KIPRIS_PLUS`) |
| `application_no` | `CharField(50)` / `VARCHAR(50)` | `NOT NULL`, `UNIQUE` | 특허 출원번호 |
| `title` | `CharField(300)` / `VARCHAR(300)` | `NOT NULL` | 발명의 명칭 |
| `abstract` | `TextField` / `TEXT` | `NOT NULL` | 특허 요약(초록) |
| `ipc_code` | `CharField(50)` / `VARCHAR(50)` | `NULL`, `BLANK` | IPC 국제특허분류 코드 (IT 특화 우선: `G06F`, `G06Q`, `G06N`, `H04L`) |
| `applicant_name` | `CharField(150)` / `VARCHAR(150)` | `NULL`, `BLANK` | 출원인 명칭 |
| `application_date` | `DateField` / `DATE` | `NULL` | 출원일자 |
| `legal_status` | `CharField(30)` / `VARCHAR(30)` | `NULL`, `BLANK` | 법적 상태 (등록, 공개, 거절, 소멸 등) |
| `detail_url` | `URLField(500)` / `VARCHAR(500)` | `NULL`, `BLANK` | KIPRIS 상세 조회 URL |
| `updated_at` | `DateTimeField` / `DATETIME` | `NOT NULL` | 특허 메타데이터 최종 갱신 일시 |

#### ⑧-1 `datasets_patentsearchcache` (`PatentSearchCache` — 검색어별 캐시 헤더)
| 필드명 | Django 필드 / DB 자료형 | 제약 조건 | 설명 |
| --- | --- | --- | --- |
| `id` | `BigAutoField` / `BIGINT` | `PK` | 검색 캐시 ID |
| `query_keyword` | `CharField(100)` / `VARCHAR(100)` | `NOT NULL`, `UNIQUE` | 정규화된 특허 검색어 (예: `"리뷰 감성분석"`) |
| `total_count` | `PositiveIntegerField` / `INT` | `NOT NULL`, `DEFAULT 0` | 해당 검색어 총 조회 건수 |
| `cached_at` | `DateTimeField` / `DATETIME` | `NOT NULL`, `INDEX` | KIPRIS 검색 실행 일시 |
| `expires_at` | `DateTimeField` / `DATETIME` | `NOT NULL`, `INDEX` | 캐시 만료 일시 (`cached_at + 14일`) |

#### ⑧-2 `datasets_patentsearchcache_patents` (`PatentSearchCacheItem` — 검색어-특허 M:N 매핑)
| 필드명 | Django 필드 / DB 자료형 | 제약 조건 | 설명 |
| --- | --- | --- | --- |
| `id` | `BigAutoField` / `BIGINT` | `PK` | 매핑 레코드 ID |
| `cache_id` | `ForeignKey(PatentSearchCache)` / `BIGINT` | `FK -> datasets_patentsearchcache.id`, `NOT NULL` | 검색어 캐시 ID (`UNIQUE(cache_id, patent_id)`) |
| `patent_id` | `ForeignKey(PatentRecord)` / `BIGINT` | `FK -> datasets_patentrecord.id`, `NOT NULL` | 연결된 특허 본문 ID |
| `rank_order` | `PositiveIntegerField` / `INT` | `NOT NULL`, `DEFAULT 1` | 해당 검색어 결과 내 정렬 순위 |

---

### 4.4 `analyses` 앱

#### 버전별 최근 분석 작업 `analyses_analysisjob` (AnalysisJob)

`id` PK, `version_id` UNIQUE FK(IdeaVersion, CASCADE), `revision`, `force_refresh`, `status`(QUEUED/RUNNING/COMPLETED/FAILED, 인덱스), `stage`(STRUCTURE/COMPANIES/MARKET/RISKS/REPORT), `report_id` nullable FK(AnalysisReport, SET_NULL), `updated_at`. 소유자는 버전의 아이디어로 확인한다. 같은 버전의 대기·실행 요청은 중복 생성하지 않고 재시도 시 종료된 작업만 교체한다. 기존 보고서 이력은 별도 보존한다.

#### ⑨ `analyses_analysisreport` (`AnalysisReport`)
| 필드명 | Django 필드 / DB 자료형 | 제약 조건 | 설명 |
| --- | --- | --- | --- |
| `id` | `BigAutoField` / `BIGINT` | `PK` | 종합 분석 보고서 ID |
| `idea_version_id` | `ForeignKey(IdeaVersion)` / `BIGINT` | `FK -> ideas_ideaversion.id`, `NOT NULL`, `INDEX` | 분석 대상 아이디어 버전 |
| `status` | `CharField(20)` / `VARCHAR(20)` | `NOT NULL`, `DEFAULT 'PENDING'` | `PENDING`·`TRACK_A_COMPLETED`·`COMPLETED`·`FAILED`. 최종 완료는 Track B 완료 필수 |
| `track_b_status` | `CharField(20)` | `NOT NULL`, `DEFAULT 'NOT_STARTED'` | Track B의 NOT_STARTED/PENDING/FAILED/COMPLETED |
| `track_a_handoff` | `JSONField` | `DEFAULT {}` | 같은 버전의 Track A 원본 |
| `track_b_result` | `JSONField` | `DEFAULT {}` | 5개 판단·공고 검토/추천·입력/출처·저장 해시 스냅샷. {}는 미저장 |
| `overall_score` | `IntegerField` / `INT` | `NULL` | 종합 사업성·준비도 점수. Track B 저장만으로 채우지 않음 |
| `score_breakdown` | `JSONField` / `JSON` | `NOT NULL`, `DEFAULT {}` | 세부 항목 점수 (`market`, `differentiation`, `tech_readiness`, `business_model`, `execution_readiness`). 영역별 근거 부족 시 null |
| `executive_summary` | `TextField` / `TEXT` | `NOT NULL` | 보고서 핵심 요약 |
| `market_tech_analysis` | `JSONField` / `JSON` | `NOT NULL`, `DEFAULT {}` | 시장·기술 분석 결과 (Fact vs Hypothesis 구조 포함) |
| `evaluation_rationale` | `JSONField` / `JSON` | `NOT NULL`, `DEFAULT []` | 평가 근거 목록 (근거 유형, 출처, 설명) |
| `trend_snapshot` | `JSONField` / `JSON` | `NULL` | 네이버 데이터랩 월별 검색 관심도 상대지수(0~100) 스냅샷 |
| `external_api_status` | `JSONField` / `JSON` | `NOT NULL`, `DEFAULT {}` | 병렬 외부 API 호출 상태 (`{"naver_trend": "ok", "naver_news": "ok", "kipris": "cache_hit"}`) |
| `roadmap_summary` | `JSONField` / `JSON` | `NOT NULL`, `DEFAULT []` | 우선 실행 로드맵 (1주차/1개월/3개월 단위) |
| `data_sources_used` | `JSONField` / `JSON` | `NOT NULL`, `DEFAULT []` | 실제 참조된 외부 데이터 출처 및 기준일 목록 |
| `analysis_limitations` | `TextField` / `TEXT` | `NOT NULL` | 분석의 데이터 한계 및 해석 유의사항 |
| `ai_model_used` | `CharField(50)` / `VARCHAR(50)` | `NOT NULL` | 사용 AI 모델명 (예: `gpt-4o`, `rule-fallback`) |
| `is_fallback` | `BooleanField` / `BOOLEAN` | `NOT NULL`, `DEFAULT FALSE` | AI 장애로 규칙 기반 대체 생성 여부 |
| `created_at` | `DateTimeField` / `DATETIME` | `NOT NULL` | 보고서 생성 일시 |

#### ⑩ `analyses_similarcompanymatch` (`SimilarCompanyMatch`)

보고서별 직접 비교 기업은 `SimilarCompanyMatch`에 저장한다. 참고 사례는 보고서의 `market_tech_analysis.related_examples`에 별도 저장하고 최종 보고서를 만들 때 유지한다. [저장 처리](../../backend/analyses/services/orchestrator.py)와 [최종 보고서 생성](../../backend/analyses/services/report_builder.py)을 따른다.

| 필드명 | Django 필드 / DB 자료형 | 제약 조건 | 설명 |
| --- | --- | --- | --- |
| `id` | `BigAutoField` / `BIGINT` | `PK` | 유사 기업 매칭 ID |
| `report_id` | `ForeignKey(AnalysisReport)` / `BIGINT` | `FK -> analyses_analysisreport.id`, `NOT NULL` | 소속 분석 보고서 (`UNIQUE(report_id, company_id)`) |
| `company_id` | `ForeignKey(StartupCompany)` / `BIGINT` | `FK -> datasets_startupcompany.id`, `NOT NULL` | 매칭된 실제 스타트업 |
| `similarity_score` | `FloatField` / `FLOAT` | `NOT NULL` | 최종 하이브리드 유사도 (0.000 ~ 1.000) |
| `score_breakdown` | `JSONField` / `JSON` | `NOT NULL`, `DEFAULT {}` | 항목별 점수 (`embedding`, `tfidf`, `industry_jaccard`, `model_stage`) |
| `case_category` | `CharField(20)` / `VARCHAR(20)` | `NOT NULL` | 사례 분류 (`GROWTH`, `DISCONTINUED`, `ACQUIRED`) |
| `recommendation_reason` | `TextField` / `TEXT` | `NOT NULL` | 유사도 기반 추천 근거 |
| `fact_summary_json` | `JSONField` / `JSON` | `NOT NULL`, `DEFAULT {}` | **확인된 사실**: 기업 개요, 상태, 연결된 `CompanySignal` 출처 요약 |
| `comparison_json` | `JSONField` / `JSON` | `NOT NULL`, `DEFAULT {}` | **비교 분석**: 사용자 아이디어와의 공통점, 차이점, 차별화 요소 |
| `hypothesis_json` | `JSONField` / `JSON` | `NOT NULL`, `DEFAULT {}` | **해석·실행 인사이트**: 참고 전략 및 추가 검증 가설 |
| `rank_order` | `PositiveIntegerField` / `INT` | `NOT NULL` | 추천 노출 순위 (1~5) |

#### ⑪ `analyses_ideariskgap` (`IdeaRiskGap`)
| 필드명 | Django 필드 / DB 자료형 | 제약 조건 | 설명 |
| --- | --- | --- | --- |
| `id` | `BigAutoField` / `BIGINT` | `PK` | 리스크·공백 ID |
| `report_id` | `ForeignKey(AnalysisReport)` / `BIGINT` | `FK -> analyses_analysisreport.id`, `NOT NULL` | 소속 보고서 |
| `risk_type` | `CharField(30)` / `VARCHAR(30)` | `NOT NULL` | 5대 리스크 코드 (`FUNDING_GAP`, `TECH_VALIDATION_GAP`, `COMPETITION_OVERLAP`, `TECH_DIFF_REVIEW`, `MARKET_VALIDATION_GAP`) |
| `severity` | `CharField(10)` / `VARCHAR(10)` | `NOT NULL` | 심각도 (`HIGH`, `MEDIUM`, `LOW`) |
| `title` | `CharField(200)` / `VARCHAR(200)` | `NOT NULL` | 리스크 요약 제목 |
| `evidence_fact` | `TextField` / `TEXT` | `NOT NULL` | 탐지 근거 Fact (입력값/유사기업 수/특허 건수 등) |
| `hypothesis_detail` | `TextField` / `TEXT` | `NOT NULL` | 리스크 영향 해석 및 보완 방향 가설 |
| `priority_rank` | `PositiveIntegerField` / `INT` | `NOT NULL` | 우선순위 순번 |

#### ⑫ `analyses_actionrecommendation` (`ActionRecommendation`)
| 필드명 | Django 필드 / DB 자료형 | 제약 조건 | 설명 |
| --- | --- | --- | --- |
| `id` | `BigAutoField` / `BIGINT` | `PK` | 맞춤 실행 과제 추천 ID |
| `report_id` | `ForeignKey(AnalysisReport)` / `BIGINT` | `FK -> analyses_analysisreport.id`, `NOT NULL` | 소속 보고서 |
| `risk_gap_id` | `ForeignKey(IdeaRiskGap)` / `BIGINT` | `FK -> analyses_ideariskgap.id`, `NULL` | 연결된 리스크 항목 |
| `support_program_id` | `ForeignKey(SupportProgram)` / `BIGINT` | `FK -> datasets_supportprogram.id`, `NULL` | 추천 정부 지원사업 (해당 시) |
| `patent_id` | `ForeignKey(PatentRecord)` / `BIGINT` | `FK -> datasets_patentrecord.id`, `NULL` | 추천 선행 특허 (해당 시) |
| `task_key` | `CharField(250)` | `NOT NULL` | 보고서 안에서 동일한 작업의 안정 키 |
| `task_fingerprint` | `CharField(64)` | `NOT NULL` | 작업 유형·제목·설명·완료 기준·자원 ID 해시 |
| `details` | `JSONField` | `DEFAULT {}` | 완료 기준·관련 리스크·선행 과제·추천 당시 공고 스냅샷 |
| `is_active` | `BooleanField` | `DEFAULT TRUE` | 현재 과제. 이전 내용은 false로 보관 |
| `action_type` | `CharField(30)` / `VARCHAR(30)` | `NOT NULL` | 과제 유형 (`SUPPORT_PROGRAM`, `RND_PROGRAM`, `PATENT_REVIEW`, `BENCHMARK_TASK`, `MARKET_VALIDATION`) |
| `title` | `CharField(250)` / `VARCHAR(250)` | `NOT NULL` | 실행 과제 제목 |
| `description` | `TextField` / `TEXT` | `NOT NULL` | 구체적 실행 가이드 |
| `match_reason` | `TextField` / `TEXT` | `NOT NULL` | 리스크-과제 매칭 근거 설명 |
| `relevance_score` | `FloatField` / `FLOAT` | `NULL` | 계산한 지원사업 적합도 0~1. 수치가 없는 일반 과제는 null |
| `priority_rank` | `PositiveIntegerField` / `INT` | `NOT NULL` | 노출 우선순위 |
| `is_completed` | `BooleanField` / `BOOLEAN` | `NOT NULL`, `DEFAULT FALSE` | 사용자의 과제 실행 완료 체크 여부 |
| `completed_at` | `DateTimeField` / `DATETIME` | `NULL` | 완료 체크 일시 |

---

### 4.5 `community` 앱

#### ⑬ `community_post` (`CommunityPost`) + M:N 테이블 (`community_post_likes`, `community_post_bookmarks`)
| 필드명 | Django 필드 / DB 자료형 | 제약 조건 | 설명 |
| --- | --- | --- | --- |
| `id` | `BigAutoField` / `BIGINT` | `PK` | 커뮤니티 게시글 ID |
| `author_id` | `ForeignKey(User)` / `BIGINT` | `FK -> accounts_user.id`, `NOT NULL`, `INDEX` | 작성자 |
| `category` | `CharField(20)` / `VARCHAR(20)` | `NOT NULL`, `DEFAULT 'FREE'`, `INDEX` | 게시판 말머리 (`FREE`, `QNA`, `TIP`, `TEAM`) |
| `title` | `CharField(200)` / `VARCHAR(200)` | `NOT NULL` | 게시글 제목 |
| `content` | `TextField` / `TEXT` | `NOT NULL` | 게시글 본문 (창업 경험, 질문, 지원사업/개발 팁, 팀빌딩 내용) |
| `public_summary` | `TextField` / `TEXT` | `NOT NULL`, 미공유 시 빈 문자열 | 작성자가 직접 입력한 공개 요약 |
| `tags` | `JSONField` / `JSON` | `NOT NULL`, `DEFAULT []` | IT 산업/관심 태그 |
| `view_count` | `PositiveIntegerField` / `INT` | `NOT NULL`, `DEFAULT 0` | 조회수 |
| `created_at` | `DateTimeField` / `DATETIME` | `NOT NULL`, `INDEX` | 게시 일시 |
| `updated_at` | `DateTimeField` / `DATETIME` | `NOT NULL` | 수정 일시 |

- **M:N 연결 테이블**:
  - `community_post_likes`: `(id PK, post_id FK, user_id FK, created_at)`, `UNIQUE(post_id, user_id)`
  - `community_post_bookmarks`: `(id PK, post_id FK, user_id FK, created_at)`, `UNIQUE(post_id, user_id)`

#### ⑭ `community_comment` (`Comment`)
| 필드명 | Django 필드 / DB 자료형 | 제약 조건 | 설명 |
| --- | --- | --- | --- |
| `id` | `BigAutoField` / `BIGINT` | `PK` | 댓글 ID |
| `post_id` | `ForeignKey(CommunityPost)` / `BIGINT` | `FK -> community_post.id`, `NOT NULL`, `INDEX` | 대상 게시글 |
| `author_id` | `ForeignKey(User)` / `BIGINT` | `FK -> accounts_user.id`, `NOT NULL` | 댓글 작성자 |
| `parent_id` | `ForeignKey('self')` / `BIGINT` | `FK -> community_comment.id`, `NULL` | 대댓글용 부모 댓글 ID |
| `content` | `TextField` / `TEXT` | `NOT NULL` | 피드백 댓글 본문 |
| `created_at` | `DateTimeField` / `DATETIME` | `NOT NULL` | 작성 일시 |
| `updated_at` | `DateTimeField` / `DATETIME` | `NOT NULL` | 수정 일시 |

## 대화형 입력 확정 정책 · 초안 이관 및 편집 보호 반영

소유자별 초안과 정식 버전을 구분하고 대화 원문과 AI 정리 내용을 해당 초안 또는 버전에 연결한다. 선택한 버전과 연결 보고서를 함께 삭제하기 전에 범위를 확인받는다. 남은 버전은 번호와 보고서를 유지한다. 삭제된 버전은 비교·목록에서 제외한다. 세부 흐름은 [입력 정책 4절](../policies/19_창업자_아이디어_입력_정책.md)을 따른다.

| 대상 | 데이터 관리 규칙 |
| --- | --- |
| 초안 | 소유자 한 명이 여러 비공개 초안을 보관한다. 초안별로 원문과 AI 정리 내용을 연결하고 선택한 초안만 삭제한다. |
| 버전 번호 | 현재 남은 최신 버전과 마지막 발급 번호를 구분한다. 번호는 아이디어 단위로 중복 없이 증가하며 삭제 후에도 재사용하지 않는다. |
| 분석 이력 | 분석을 시작한 입력의 정정·삭제는 사용자 확인 후 새 버전에 반영한다. 기존 입력과 보고서의 연결은 유지한다. |
| 마지막 버전 | 전체 삭제 재확인 후에만 아이디어와 마지막 버전, 연결 보고서를 함께 삭제한다. |

### 저장 및 이력 보존 규칙

1. **초안 전환** — 소유자와 revision을 확인하고 필수값을 검증한다. 아이디어에 제목을, v1에 입력·대화 원문·요약을 저장하고 source_draft_id를 기록한 뒤 같은 트랜잭션에서 해당 초안을 삭제한다. 실패 시 전체 롤백한다. 다른 초안은 유지한다. 분석은 커밋 후 시작하며 분석 실패로 초안을 되살리지 않는다.
2. **번호 발급** — 최초 등록 시 두 번호는 1이다. 동일 아이디어의 생성·삭제 요청은 직렬화한다. 발급 시 last_issued_version_no + 1을 사용해 버전을 저장하고 두 번호를 함께 갱신한다. (idea_id, version_no) 유일성을 유지한다. 삭제 시 해당 버전과 연결 보고서를 함께 제거하고 latest_version_no만 남은 최댓값으로 갱신한다. 마지막 하나는 전체 삭제 재확인 없이 지우지 않는다.
3. **실행 경계** — 최초 분석 접수 확정 시 `analysis_started_at`을 기록한다. 비동기 작업은 작업 등록과 같은 트랜잭션에서 기록하며, 접수 거절 시 새로 기록하지 않는다. 외부 호출 실패나 보고서 저장 실패로 이 시각을 지우지 않는다. 편집 시 같은 잠금 안에서 실행 여부와 revision을 검사한다. [입력 정책 4절](../policies/19_창업자_아이디어_입력_정책.md#version-boundary)
4. **기존 데이터 이관 설계** — 새 필드를 추가한 뒤 현재 최신 번호와 남은 버전 번호 중 최댓값 이상으로 마지막 발급 번호를 초기화한다. 과거 발급 이력이 더 크면 해당 값을 우선한다. 기존 보고서가 있는 버전은 최초 보고서 시각을 실행 시각의 대체값으로 사용한다. 결과 없이 실패한 과거 실행은 확인 가능한 기록을 대조하고 불명확한 이력은 이관 전에 검토한다. 기존 입력과 보고서는 덮어쓰지 않는다.

[초안·버전 API 명세](04_API_명세서.md#draft-version-contract)에서 요청과 오류 처리를 정의한다.

## Track B 저장 구현 제약 · 2026-12-19

analyses/0003은 기존 analyses/0002 및 datasets/0003 이후 적용한다. 확정 리스크만 IdeaRiskGap에 저장하며 (report, risk_type)은 유일하다. 보류/정상 상태와 질문은 track_b_result에 보존한다.

과제의 (report, task_key, task_fingerprint)는 유일하고, is_active=true인 (report, task_key)도 유일하다. true 완료는 completed_at 필수, false는 null이며 적합도는 null 또는 0~1이다. 같은 보고서의 리스크만 서버에서 연결한다. 일반 자원은 risk_gap=null이다.

같은 내용의 과제는 완료 체크를 유지한다. 변경/제거된 내용은 비활성으로 보관하고 새 보고서에는 체크를 상속하지 않는다. 공고/특허 삭제는 FK만 SET_NULL이고 당시 설명/공고 스냅샷은 보존한다. 개별 patent FK는 같은 Track A의 ID·출원번호·KIPRIS_PLUS 출처를 대조해 연결한다. 미검토와 관련 확정을 구별하며 당시 원문/검토 근거는 details에 보존한다. 모델·마이그레이션 추가 없이 기존 FK/JSON을 사용한다. 조회/상태/실패 계약은 [API 명세](04_API_명세서.md#track-b-storage-api)를 따른다.

### 공식 공고 원문 보완 저장 · 2026-12-19

추가 테이블 없이 SupportProgram.source_payload.eligibility_source를 사용한다. source URL/공고 ID·기준 원천 해시·조회 시각·문서 해시·대상/제외 본문·첨부 목록을 보관한다. 원천 raw/normalization과 벡터·collected_at은 유지한다. 원천 변경 시 과거 보완 자료를 검토에 재사용하지 않는다. 상세 계약은 [검수 안내](../../backend/README.md#condition-source-review)를 따른다.
