# 스타트핏(StartFit) — Git 및 Jira 협업 (NF1201)

### 2.3 Git 협업 및 Jira 프로젝트 관리 (NF1201)

코드 형상관리는 GitLab, 일정·업무·진척 관리는 Jira로 분리한다. GitLab은 소스 코드 및 실행에 필요한 설정 예시·의존성·README를 관리하며, 일정·진척 및 작업 이슈는 Jira에서 관리하며 기획·설계 문서는 Jira 이슈에 연결한다. 단, SSAFY 과제 제출 시 요구되는 기획서와 설계 산출물은 제출 규정에 따라 지정 저장소에 업로드한다.

| 구분 | 협업 원칙 |
| --- | --- |
| Jira | Epic(기획·개발·테스트·발표)과 Story/Task를 생성하고 요구사항 ID, 담당자, 시작·종료일, 선행 작업 및 완료 기준을 등록한다. To Do → In Progress → Review → Done으로 상태를 관리한다. |
| GitLab | master는 안정 버전, develop은 개발 통합 브랜치로 유지한다. 개인별 기능 브랜치에서 작업한 후 Merge Request(MR)로 병합한다. 일정·이슈 관리는 Jira에서 수행하고 GitLab Issue를 중복 운영하지 않는다. |
| 브랜치 | `feature/<Jira키>-<기능명>`, `fix/<Jira키>-<버그명>`을 사용한다. 예: feature/SCRUM-22-idea-crud. develop 최신 상태에서 분기하고 완료 후 MR을 생성한다. |
| 커밋 | 기능 단위로 동작 확인 후 커밋한다. 메시지: [Jira키] type: 변경 내용. 예: [SCRUM-22] feat: 아이디어 등록 API 구현. type은 feat, fix, refactor, test, docs, chore를 사용한다. |
| 병합·충돌 | master/develop에 직접 push하지 않는다. MR에서 변경 사항, 테스트 결과, Jira 이슈를 확인하고 상대 팀원의 리뷰 후 병합한다. 충돌 시 원인을 확인하고 공동 수정·재테스트 후 병합한다. |
| 보안 및 종료 점검 | .env, 인증키, 개인정보, 로컬 DB, 불필요한 생성 파일은 .gitignore로 제외한다. 종료 시 브랜치·커밋 기록, MR 이력 및 Jira 완료 상태를 점검하고 README에 협업 원칙·브랜치 용도·GitLab 커밋 캡처를 포함한다. |

현재 Jira 이슈 키는 SCRUM을 사용한다. 데이터 Fixture의 저장소 포함 범위는 개인정보 및 이용 조건을 확인하여 결정한다.
