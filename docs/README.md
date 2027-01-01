# StartFit 13회차 산출물

[통합 설계서 PDF](06_submission/광주2반_8조_StartFit.pdf) · [Word](06_submission/광주2반_8조_StartFit.docx) · [WBS 및 간트차트](06_submission/광주2반_8조_StartFit_간트차트.xlsx) · [발표 자료 PDF 보기](07_presentation/261224_16기_광주_2반_관통PJT_구소현_문경준.pdf) · [PPTX 다운로드](07_presentation/261224_16기_광주_2반_관통PJT_구소현_문경준.pptx?raw=true) · [실행 및 데이터](../data/README.md)

| 분류 | 내용 |
| --- | --- |
| [기획](01_planning/) | 서비스 목표, 역할, 요구사항 |
| [설계](02_design/) | 데이터, 시스템 구조, ERD, API, 추천, 보안, AI, 화면 |
| [판단 기준](policies/) | 분석·추천 연동, 리스크, 대화형 입력 |
| [관리](04_management/) | 공통 지침, WBS, Git·Jira, 검증 과제 |
| [개발 기록](05_development/) | 설계 결정과 문제 해결 기록 |
| [서비스 화면](assets/screenshots/README.md) | 촬영용 DB로 실행한 화면 25장 |
| [그림](assets/diagrams/) | 통합 문서에 삽입한 그림 10개 |
| [편집 원본](source/diagrams/) | draw.io의 두 페이지와 Mermaid 9개. [ERD 원본](source/erd.dbml)은 DBML 형식 |
| [12회차 보관본](archive/12-pjt/) | 기획 단계 문서 및 이전 이미지 |

아래에는 12회차 산출물과 요구사항의 대응 관계를 보존했다. 당시 목표와 13회차 구현 범위는 [프로젝트 README](../README.md)에서 구분한다.

## 기획 단계 문서 인덱스

- **서비스명**: StartFit (스타트핏) — AI 기반 IT 스타트업 아이디어 분석 및 사업화 지원 통합 솔루션 서비스
- **기준 문서**: `(26_1210) 관통템플릿_Python_16기_12회차.pdf`, [최종 통합 기획서](06_submission/광주2반_8조_StartFit.docx), 팀 기획서(사용자 서비스 흐름 / 추천 및 분석 결과 구성), `live-codes` 스타터 코드
- **관리 원칙**: 기존 MD 파일명을 유지하며 내용을 갱신하고, 변경 이력은 [CHANGELOG.md](CHANGELOG.md)에 누적한다.
- [현행 역할과 팀 공유 요약](01_planning/09_팀구성_역할분담.md) · [공통 지침](04_management/00_프로젝트_공통지침.md) · [WBS](04_management/14_WBS_일정관리.md) · [분석 연동](policies/17_분석_추천_연동_가이드.md). 개발 담당은 12/18 재배분을 적용하며 기획서·간트차트의 담당은 과거 기록이다.

## 1. 문서 목록 및 명세서 요구사항 매핑

**항목별 기준 문서**

- 입력과 화면은 [19 초안·버전 정책](policies/19_창업자_아이디어_입력_정책.md#version-boundary)과 [13 화면 경로](02_design/13_화면설계.md#screen-map)를 따른다.
- 분석은 [17 실행 순서](policies/17_분석_추천_연동_가이드.md#analysis-flow)를 중심으로 [02 실행 구조](02_design/02_프로젝트_구조_설계서.md#analysis-runtime), [03 저장 구조](02_design/03_ERD_설계서.md), [04 API 계약](02_design/04_API_명세서.md#analysis-contract)을 참조한다.
- [05 기업 선정](02_design/05_추천_기능_설계서.md#company-selection)과 [시범 채점](02_design/05_추천_기능_설계서.md#evaluation-policy), [07 AI 해석](02_design/07_AI_기능_설계서.md#ai04), [18 리스크 판정](policies/18_리스크_진단_정책.md), [17 공고 추천](policies/17_분석_추천_연동_가이드.md#program-discovery)은 각 링크에서 관리한다.
- 검증 결과는 [변경 이력](CHANGELOG.md), 추천안 채택 배경과 추후 협의 사항은 [분석 설계 결정 기록](05_development/분석_설계_결정기록.md)에서 확인한다.

| 순번 | 문서 파일 | 대응 요구사항 | 핵심 내용 |
| :---: | --- | --- | --- |
| 00 | [00_프로젝트_공통지침.md](04_management/00_프로젝트_공통지침.md) | 공통 | 서비스명, AI 작업 및 문서 관리 원칙 |
| 01 | [01_데이터_탐색_및_수집_계획서.md](02_design/01_데이터_탐색_및_수집_계획서.md) | `F1204` | KDB 원본 1,817행 확보 + 6종 API `200 OK` 실호출 검증 근거, IT 선별 500건+(목표 1,750~2,000건) 적재 계획, 4축 ETL+`.npz` 512d 임베딩 |
| 02 | [02_프로젝트_구조_설계서.md](02_design/02_프로젝트_구조_설계서.md) | `F1203` | IT 스타트업 특화 시스템 아키텍처, `ThreadPoolExecutor` 병렬 API & 부분 Fallback, Django `startfit` 5개 앱, Vue 3 라우터 구조, 광주 2반 8조 2인 역할. 화면 구성은 13번 문서의 15개 화면·17개 경로를 기준으로 정합성 확인 |
| 03 | [03_ERD_설계서.md](02_design/03_ERD_설계서.md) / [erd.dbml](source/erd.dbml) | `F1205` | 업무 테이블 20개(대화 초안·분석 작업 포함), [모델 요약](assets/diagrams/erd.png), IT 10대 태그·4축 ETL·`search_queries`·`trend_snapshot`, `dbdiagram.io` DBML |
| 04 | [04_API_명세서.md](02_design/04_API_명세서.md) | `F1208` | RESTful 설계 원칙, Method+URL 기준 53개 Endpoint 일람, `/analyze/` 비동기 `202`·동기 `201`·`200` 캐시 분기 및 IT SaaS 예시 |
| 05 | [05_추천_기능_설계서.md](02_design/05_추천_기능_설계서.md) | `F1209` | Track A(`.npz` 512d 코사인 + 4축 비교 + 생존 편향 방지) & Track B(단일 점수식 `0.45/0.35/0.20` + Query Relaxation + `Precision@5 >= 0.70` 검증 기준) |
| 06 | [06_보안_설계서.md](02_design/06_보안_설계서.md) | `NF1202` | 루트 `.env` 격리, NAVER API HUB 헤더·Decoding 키, JWT 회전, `IsIdeaOwner` FK 체인 및 Admin 예외 명시, Throttle & 프롬프트 인젝션 방어 |
| 07 | [07_AI_기능_설계서.md](02_design/07_AI_기능_설계서.md) | `F1211` | GMS 모델 라우팅, `AI-04` Fact(`source_ref`) vs `AI03_HYPOTHESIS` 입력 분리 및 서버 검증, 크레딧 절감 5원칙, `AI-01`~`AI-05` 프롬프트 |
| 08 | [08_프로젝트_개요.md](01_planning/08_프로젝트_개요.md) | `F1201` | 기획 의도, 해결 문제, 차별성, 서비스 흐름 |
| 09 | [09_팀구성_역할분담.md](01_planning/09_팀구성_역할분담.md) | `F1203` | 구소현·문경준 기획 및 기능별 개발 역할 |
| 10 | [10_기능_요구사항.md](01_planning/10_기능_요구사항.md) | `F1202` | 기능 요구사항 F01~F36 |
| 11 | [11_비기능_요구사항.md](01_planning/11_비기능_요구사항.md) | `F1202` | 비기능 요구사항 NF01~NF13 |
| 12 | [12_UseCase.md](02_design/12_UseCase.md) | `F1206` | 전체 사용자 및 분석·추천 Use Case |
| 13 | [13_화면설계.md](02_design/13_화면설계.md) | `F1207` | 15개 화면, 17개 라우터 경로 및 UI 구성 |
| 14 | [14_WBS_일정관리.md](04_management/14_WBS_일정관리.md) | `F1210` | 3개 스프린트 실제 개발 담당·작업·일정, 12/21 마무리 목표 |
| 15 | [15_Git_Jira_협업.md](04_management/15_Git_Jira_협업.md) | `NF1201` | Git 브랜치·커밋·MR 및 Jira 프로젝트 관리 |
| 16 | [16_추가_해결과제.md](04_management/16_추가_해결과제.md) | 추가 | 개발 및 검증 단계의 해결 과제 |
| 17 | [17_분석_추천_연동_가이드.md](policies/17_분석_추천_연동_가이드.md) | F04, F07~F28 | 기업·시장·특허 자료 수집, Track A/B 데이터 계약, 지원사업 추천·보고서 통합 및 인수인계 목표 |
| 18 | [18_리스크_진단_정책.md](policies/18_리스크_진단_정책.md) | F18~F23 | 5대 리스크 판단·추천 기준, P07·P10 반영, 구현 검증 사례와 팀 협의 항목 |
| 19 | [19_창업자_아이디어_입력_정책.md](policies/19_창업자_아이디어_입력_정책.md) | F01, F03~F04, F18, F20~F21, F27~F28 | 입력 정책·전체 목적 설명형 UX 최종안: 이유·질문·선택지·보완 분기·오류·상태·기술 매핑 |
| — | [TROUBLESHOOTING.md](05_development/TROUBLESHOOTING.md) | 공통 | 백엔드 5개 앱 구축·검증 과정의 버그 수정 및 트러블슈팅 기록 |
| — | [분석 설계 결정 기록](05_development/분석_설계_결정기록.md) | 팀 협의 | 추천안 채택 이유, 기존 기준과 차이, 시범 배점 및 협의 결과 기록 |
| — | [CHANGELOG.md](CHANGELOG.md) | 공통 | 통합 변경 이력 |

벤치마킹(`F1212`)은 선택 과제로 이번 기획 제출에서는 생략한다.

## 2. `(템플릿)지역n반_n조_프로젝트명.docx` 제출 양식 반영 가이드

| 제출 양식 장(Section) | 참조할 설계서 | 반영 방법 |
| --- | --- | --- |
| 팀 구성 및 역할 | 09, 02 | 팀원 및 담당 범위 |
| **1. 프로젝트 개요** | 08, 10, 11, 02, 07 | 서비스명(`StartFit / 스타트핏`), 기획 의도, 주요 기능, 요구사항 및 AI 기능 요약 |
| **2. 작업 분해 및 일정** | 14, 15 | WBS, 간트차트, Git·Jira 협업 계획 |
| **3. 데이터 탐색** | 01, 05 | 원본 1,817행 확보 현황·실호출 검증표 및 적재 목표(1,750~2,000건), 추천 기능 설계 |
| **4. 프로젝트 구조** | 02, 03, 12, [erd.dbml](source/erd.dbml) | 시스템 아키텍처, 앱/컴포넌트 구조, ERD와 Use Case |
| **5. 화면 설계** | 13, 02 | 최종 기획 기준 15개 화면 및 17개 라우터 경로, Figma 와이어프레임 보완 |
| **6. API 명세** | 04, 06 | Endpoint별 상세 표 및 보안/인증/API Key 관리 방안 |
| 추가 해결 과제 | 16 | 구현 및 검증 시 해결할 과제 |

## 3. 제출 파일 및 설계 리소스

| 구분 | 파일 |
| --- | --- |
| 최종 통합 기획서 | [광주2반_8조_StartFit.docx](06_submission/광주2반_8조_StartFit.docx) |
| 최종 간트차트 | [광주2반_8조_StartFit_간트차트.xlsx](06_submission/광주2반_8조_StartFit_간트차트.xlsx) |
| 기획서 원본 | [구소현](archive/구소현_기획서_원본.docx) · [문경준](archive/문경준_기획서_원본.docx) |
| ERD | [모델 요약](assets/diagrams/erd.png) · [DBML](source/erd.dbml) |
| 전체 사용자 Use Case | [PNG](assets/diagrams/usecase-user.png) · [draw.io 첫 페이지](source/diagrams/StartFit_유스케이스.drawio) |
| 핵심 분석 Use Case | [PNG](assets/diagrams/usecase-analysis.png) · [draw.io 두 번째 페이지](source/diagrams/StartFit_유스케이스.drawio) |
| 간트차트 이미지 | [PNG](assets/diagrams/gantt.png) |
| 원천 데이터 | [KDB 참여기업 목록](../data/raw/한국산업은행_넥스트라운드참여기업목록_20251106.csv) |

## 4. 폴더 관리

- `docs/assets/`: 문서에서 참조하는 이미지
- `docs/source/`: 편집 가능한 다이어그램 원본
- `docs/policies/`: 기능별 판단 기준과 연동 가이드
- `docs/archive/`: 팀원별 기획서 원본
- `data/raw/`: 원천 데이터
- 저장소 최상위 `README.md`: 프로젝트 소개 및 실행 안내
- docs/06_submission/에서 최종 Word, PDF 및 Excel을 관리한다.
- `backend/`, `frontend/`: Django API와 Vue 3 화면 소스 및 각 환경의 README

문서에서 설계 수치나 정책이 서로 다를 경우 최종 통합 기획서와 해당 상세 설계서를 대조하고, 팀 합의 후 관련 MD를 함께 갱신한다.
