# 스케줄러 전환 계획 (2026-12-03)

이 문서는 **4개 저장소(AutoShorts / IR-Auto / AShorts / AutoBlog) 공통 작업 계획**과 완료 상태를 기록합니다.
작업 내용 자체는 각 저장소의 문서에 기록하고, 이 문서는 전체 진행 상황만 관리합니다.

## 1. 목표

GitHub Actions `schedule`의 6~15시간 지연을 제거하고, Cloudflare Worker가 정시에 `workflow_dispatch`를 호출하도록 전환한다.

```
[Cloudflare Worker 크론] --(정시 POST)--> [GitHub API] --> [GitHub Actions]
                                                          └ 기존 워크플로 그대로 실행
```

## 2. 확정 사항

| 항목 | 결정 |
|---|---|
| AutoShorts 공개 여부 | **퍼블릭 유지** (Actions 무료 무제한) |
| 인증 | 무기한 Fine-grained PAT 1개 (4개 저장소, Actions: Read and write) |
| 입력 주입 수정(1단계) | **포함** |
| GitHub cron | **전부 제거** (외부 트리거만 사용) |
| 테스트 | `ping=true`로 본 작업 skip, Gemini/Pexels/YouTube 호출 **0회** |

## 3. 최종 스케줄 (KST)

| 저장소 | 워크플로 | 시작(KST) | UTC cron | 상태 |
|---|---|---|---|---|
| AutoShorts | `daily-short-ko.yml` | 매일 09:00 | `0 0 * * *` | 활성 |
| IR-Auto | `daily-short-ko.yml` | 매일 09:30 | `30 0 * * *` | 활성 |
| AutoShorts | `performance-monthly.yml` | 토 11:00 | `0 2 * * SAT` | 활성 |
| AutoBlog | `daily-publish.yml` | 매일 08:30 | `30 23 * * *` | 활성 (2026-12-23 추가) |
| AShorts | `daily-short-en.yml` | (10:00) | — | **중지** (2026-12-03) |

- 무료 크론 5개 중 **4개 사용** (AShorts 중지로 1개 회수, AutoBlog 추가).
- **Cloudflare 요일 표기 주의**: `1`=일요일 … `7`=토요일. 일반 크론의 `6`(토요일)은 Cloudflare에서 **금요일**이다. 그래서 통계는 `SAT` 표기를 쓴다.
- AShorts 중지 사유: 조회수 저조. 크론만 제거하고 워크플로/수동 실행은 유지한다.

## 4. 전체 계획 및 완료 상태

> 배포(`wrangler deploy`)와 Secret 등록은 **사용자만** 수행합니다.
> Worker는 저장소에 코드만 올리고, 시크릿은 절대 커밋하지 않습니다.

### 0단계 — GitHub cron 제거
- [x] AutoShorts `daily-short-ko.yml` (기존 `27 16 * * *` 제거)
- [x] AutoShorts `performance-monthly.yml` (기존 `0 20 * * 5` 제거)
- [x] IR-Auto `daily-short-ko.yml` (기존 `0 17 * * *` 제거)
- [x] AShorts `daily-short-en.yml` (기존 `12 17 * * *` 제거)
- [x] AutoBlog `daily-publish.yml` (기존 `0 20 * * *` 제거, 2026-12-23. 외부 호출은 KST 08:30 = UTC `30 23 * * *`)

### 1단계 — 입력 주입 수정 (보안)
`${{ github.event.inputs.* }}`를 `run:` 셸에 직접 넣지 않고 `env:`를 거치도록 변경한다.
입력이 없는 워크플로는 수정 대상이 없으며, 무API 테스트(`ping`)는 3단계에서 추가한다.

- [x] AutoShorts `daily-short-ko.yml`
- [x] AutoShorts `manual-trigger.yml`
- [x] AutoShorts `resend-video.yml` (`run_id` 숫자 검증, `workflow` 화이트리스트)
- [x] AutoShorts `performance-monthly.yml` — **입력 없음(N/A)**, `ping`은 3단계
- [x] IR-Auto `daily-short-ko.yml`
- [x] IR-Auto `manual-trigger.yml`
- [x] IR-Auto `resend-video.yml` — 파일 없음(N/A)
- [x] AShorts `daily-short-en.yml`
- [x] AShorts `manual-trigger.yml`
- [x] AShorts `resend-video.yml`

### 2단계 — Cloudflare Worker
- [x] `infra/cloudflare-worker/src/index.js` (cron 매핑, 재시도 3회, `/health`·`/test`·`/run`)
- [x] `infra/cloudflare-worker/wrangler.toml` (크론 4개 정의: AutoShorts·IR-Auto·통계·AutoBlog, AShorts 주석 처리, 통계 `SAT`)
- [x] `infra/cloudflare-worker/README.md` (배포·시크릿·검증·롤백, Cloudflare 요일 표기 주의)
- [x] 오프라인 단위 테스트 15개 통과 (fetch 스텁, 외부 API 호출 0회)
- [x] `wrangler secret put GITHUB_PAT` — 무기한, 4개 저장소(AutoBlog 포함), Actions: Read and write (AutoBlog 권한은 2026-12-23 사용자 추가 필요)
- [x] `wrangler secret put TEST_TOKEN` — `/test`·`/run` 인증용 (2026-12-03 사용자 등록)
- [x] `wrangler deploy` — Worker `autoshorts-scheduler` 배포 완료 (2026-12-03 사용자 실행)
- [ ] **(사용자 실행)** 크론 정리 재배포 — AShorts 제거 + 통계 `SAT` 반영 (`npx wrangler deploy`)

### 3단계 — 테스트 (외부 API 0회)
- [x] 5개 워크플로에 `ping` 입력/잡 추가 (AutoShorts daily, IR-Auto daily, AShorts daily, performance-monthly, AutoBlog daily)
- [x] `/test?target=autoshorts` → `ok: true`, `status: 204`, `attempts: 1` (2026-12-03)
- [ ] `/test?target=ir-auto`·`performance` — 미실시, 첫 자동 실행 결과로 확인 예정 (AShorts는 자동 중지)
- [ ] Actions 실행 기록 + ping 잡 성공 + 본 작업 skipped 화면 확인 (사용자)

### 4단계 — 문서/푸시
- [x] AutoShorts `WORK_LOG.md` + 이 문서
- [x] IR-Auto `p-book/project_261203.md`
- [x] AShorts `WORK_LOG.md`

### 5단계 — AShorts 자동 실행 중지 (2026-12-03)
- [x] `wrangler.toml`에서 `0 1 * * *` 주석 처리 (재배포 시 부활 방지)
- [x] 통계 크론 `0 2 * * 6` → `0 2 * * SAT` 수정 (Cloudflare는 6=금요일)
- [x] `index.js`에 수동 전용 대상(`ashorts`) 분리 + 구표기(`6`/`7`) 별칭 허용
- [x] `/health`에 `label`·`kst`·`scheduled` 필드 추가 (대시보드에 설명이 없어서 대체)
- [x] AShorts 워크플로는 유지 → 수동 실행(`/run?target=ashorts`) 가능

## 5. 저장소별 작업 기록 위치

| 저장소 | 기록 위치 |
|---|---|
| AutoShorts | `WORK_LOG.md`, `PLAN_SCHEDULER.md`(이 문서) |
| IR-Auto | `p-book/project_YYMMDD.md` |
| AShorts | `WORK_LOG.md` |

## 6. 검증 원칙

- 실제 Gemini/Pexels/YouTube API 호출 금지.
- `py_compile`, YAML/JSON 파싱, 오프라인 검증만 수행.
- 테스트는 `ping=true`로 본 작업을 job 단위로 skip.

## 7. 배포 기록 (2026-12-03)

| 항목 | 값 |
|---|---|
| Worker 이름 | `autoshorts-scheduler` |
| 배포 위치 | Cloudflare 계정 (Free 플랜) |
| 크론 트리거 | 3개 / 무료 한도 5개 (초기 4개 → AShorts 중지) |
| 시크릿 | `GITHUB_PAT`, `TEST_TOKEN` 등록 완료 |
| 검증 | `/test?target=autoshorts` → `ok: true`, `status: 204` |
| 최종 확인 | `/health` → `GITHUB_PAT`·`TEST_TOKEN` true, 활성 크론 3개(`autoshorts`·`ir-auto`·`performance`), `ashorts`는 `scheduled: false`(수동 전용) |
| 요일 표기 | 통계는 `0 2 * * SAT` (Cloudflare는 1=일 … 7=토) |

- Worker 주소(`https://autoshorts-scheduler.<서브도메인>.workers.dev`)는 대시보드 **Workers & Pages → autoshorts-scheduler → Domains & Routes**에서 확인.
- 대시보드 크론 목록은 **UTC** 표시다. `At 12:00 AM` = 09:00 KST.
- 크론 변경은 전파에 최대 15분 걸릴 수 있다.
- 첫 자동 실행: 2026-12-04 09:00 KST (AutoShorts) → 09:30 IR-Auto. 통계는 **토요일** 11:00 KST.
- 참고: 무료 한도는 **크론 5개/계정**, **Worker 100개/계정**이다. Worker 개수 때문에 기존 Worker를 삭제할 필요는 없다.
