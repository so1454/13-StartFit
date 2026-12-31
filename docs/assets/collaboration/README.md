# StartFit 협업 기록

[프로젝트 README](../../../README.md) · [Git과 Jira 운영 방식](../../04_management/15_Git_Jira_협업.md)

## Jira 업무가 GitLab 병합으로 이어진 사례

구소현이 담당한 SCRUM-24~26은 지원사업 수집·적재·임베딩, SCRUM-48~50은 리스크 진단·맞춤 추천·실행 과제 관리다. Jira의 완료 목록과 12-pjt의 MR !13에서 같은 여섯 이슈를 확인할 수 있다.

![Jira 완료 업무와 담당자](jira.png)

### 병합 완료 · 구소현

MR !13은 `feature/SCRUM-48-track-b-support-programs`에서 `develop`으로 병합됐다. 상세 설명에는 공고의 추천 관련도와 실제 신청 자격을 분리한 이유가 담겨 있다.

![Track B 구현 범위와 Merged 상태](track-b-merged.png)

### 병합 없이 종료 · 문경준

유사 기업 추천과 AI 구조화 작업을 담은 요청의 대상은 `master`였고 본문에는 `develop` 통합 계획이 적혀 있다. 화면의 상태는 Closed다. 종료 사유는 화면에서 확인할 수 없다. 문경준의 병합 완료 사례는 아래 목록의 !16(아이디어 관리), !17(버전 비교), !26(입력 검증)에서 확인할 수 있다.

![Track A 요청의 대상 브랜치와 Closed 상태](track-a-closed.png)

## 12-pjt 병합 기록

캡처 시점에 열린 요청은 0건, 병합 24건, 미병합 종료 2건이다. 두 화면의 목록은 일부 겹친다.

![MR 상태별 집계와 최근 병합 목록](mr-overview.png)

![초기 정책 문서와 API부터 기능 통합까지의 병합 목록](mr-earlier.png)

## 브랜치와 충돌 해결

기능 작업은 develop에 통합하고 촬영용 데이터는 movie에서 따로 관리했다.

![movie와 develop의 분리](active-branches.png)

SCRUM-63 보고서 개편 브랜치의 커밋 `0b678a8`에는 SCRUM-26 변경을 가져오며 CHANGELOG 충돌을 해결한 기록이 있다.

![기능별 브랜치와 최종 커밋](branches.png)

![develop에 기능 브랜치를 병합한 그래프](graph.png)

## 13-pjt 제출 이력

[12월 17~18일 커밋](commits-dec18.png) · [12월 23~24일 커밋](commits-dec24.png)

아래는 제출 자료를 정리한 커밋 `910cd3b` 시점의 master 화면이다.

![13-pjt 제출 저장소의 파일 구성](submission.png)
