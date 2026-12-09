# 세션·기기를 바꿔도 작업 이어가기

장기 기록은 개인/업무 각각의 Git 저장소에 둔다. 임시 인계 파일이나 모델 내부 기억을 정본으로 삼지 않는다.
이 기능은 팀의 세션 인계 패턴에서 문제를 참고했으며 독립적으로 구현했다. 특정 AI 훅 설치는 필요하지 않다.

## 시작·compact 후 조회

1. 설치된 second-brain-sync의 route.py를 실행한다. checkout.canonical_root/head와 현재 worktree의 차이를 확인한다.
2. read_canonical이 true이면 현재 폴더만 보고 최신 상태라고 답하지 않는다. 정본 MEMORY → INDEX → 관련 프로젝트와 pending을 읽는다.
3. 아래 resume 명령으로 기준일·snapshot 버전·미통합 경로·인계 후보를 확인한다. ID를 지정하지 않으면 인계 내용은 자동 선택되지 않는다.
4. 이번 작업에 맞는 인계 ID를 명시해 상세 조건을 읽는다. 여러 기록의 충돌은 최신 날짜만으로 확정하지 않는다.

```bash
python3 scripts/continuity.py --root /path/to/brain --scope personal resume --project example-app
python3 scripts/continuity.py --root /path/to/brain --scope personal resume --project example-app --event <64자리-ID>
```

scope는 선택한 저장소의 system/scope.json과 일치해야 한다. 업무는 work다. 다른 브레인을 함께 읽거나 경로를 자동 교체하지 않는다.
관련 프로젝트·pending 본문은 출력된 경로에서 별도 조회한다. 인계 선택 시 제약은 전체 반환하며 --max-chars 한도 초과는 실패한다.
기본 24,000자, 최대 100,000자다. 잘린 결과를 완전한 제약으로 전달하지 않는다.
조회는 snapshot 잠금 파일을 열 수 있으나 기록 본문·Git 이력·예약을 변경하지 않는다.

## 인계 저장

사용자가 저장을 요청했거나 이미 승인된 추적 범위에서만 수행한다. 대화 전문과 최근 지시 원문을 자동 수집하지 않는다.
현재 초점, 완료·남은 일, 정확한 경계 조건, 결정, 미확인, 참조를 JSON으로 전달한다.

```json
{"focus":"예제 앱의 시간 제한 구현 재개","done":["기존 동작 확인"],"remaining":["구현과 검증"],"constraints":["timeout < 2000ms","기준값 > 261에서만 알림"],"decisions":["기존 경계 보존"],"uncertainties":["배포 미확인"],"references":["projects/example-app.md"]}
```

```bash
python3 /path/to/brain/scripts/continuity.py --root /path/to/brain --scope personal handoff \
  --project example-app --session unique-session --source '사용자 요청과 검증 결과' --observed 2026-12-01 --risk routine
```

위 JSON을 표준 입력으로 전달한다. 먼저 해당 프로젝트가 등록돼 있어야 한다. 명령은 기존 sync_workflow.py record만 호출한다.
기본 risk는 review이며, routine은 해당 저장소의 기존 승인·Git 규칙에 따라 선택한다. 기존 원격이 있으면 기존 원격 절차도 실행된다.
저장소를 새로 연결하거나 기존 인계를 덮어쓰지 않는다. 세션 불변성·중복 검사·linked worktree·회사 로컬/개인 PR 경계를 유지한다.
인계는 프로젝트 세션 요약이며 프로젝트 정본 통합은 별도다. 통합 후에도 인계 원문을 ID로 조회할 수 있다.
비밀 패턴 검사는 민감정보 전체를 판별하지 못하므로 입력 전에 보관 범위를 검토한다. 회사 기록을 개인·공개 킷에 전달하지 않는다.

## 실제 건강 점검

```bash
python3 scripts/continuity.py --root /path/to/brain --scope work doctor
```

정본·현재 checkout 차이, 문서·색인 검사, Git 작업 상태, 기존 자동화 상태 도구의 실제 결과·대기 주기를 확인한다.
자동화가 없으면 not_configured, 실패/미실행/보류나 대기 주기가 있으면 attention으로 표시한다. 프롬프트·로그 원문·인증값은 출력하지 않는다.
환경 검사나 login status만으로 모델 호출 성공을 판정하지 않는다. 실패의 상세 원인은 해당 결과 파일과 로그를 별도로 확인한다.
읽기 전용이며 작업 재실행·로그인·예약 설치·자동 수정·push는 하지 않는다. 이전 기기와 전체 자료 무손실 비교를 대신하지 않는다.
