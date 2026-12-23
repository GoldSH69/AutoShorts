# Cloudflare Worker 스케줄러

GitHub Actions의 `schedule`(6~15시간 지연) 대신, Cloudflare Cron이 정시에
`workflow_dispatch`를 호출합니다. 실제 영상 생성·업로드는 기존 워크플로가 그대로 수행합니다.

```
Cloudflare Cron (UTC)
      │  정시
      ▼
[이 Worker] ──POST /dispatches──▶ GitHub Actions ──▶ 기존 워크플로 실행
```

## 1. 스케줄

| 저장소 | 워크플로 | 시작(KST) | UTC cron | 상태 |
|---|---|---|---|---|
| `GoldSH69/AutoShorts` | `daily-short-ko.yml` | 매일 09:00 | `0 0 * * *` | 활성 |
| `GoldSH69/IR-Auto` | `daily-short-ko.yml` | 매일 09:30 | `30 0 * * *` | 활성 |
| `GoldSH69/AutoShorts` | `performance-monthly.yml` | 토 11:00 | `0 2 * * SAT` | 활성 |
| `GoldSH69/autoblog` | `daily-publish.yml` | 매일 08:30 | `30 23 * * *` | 활성 |
| `GoldSH69/AShorts` | `daily-short-en.yml` | (10:00) | — | **중지** (2026-12-03, 조회수 저조) |

- Cloudflare 무료 플랜 크론 트리거는 계정당 5개이며, 현재 **4개 사용**합니다.
- Cloudflare 크론은 **UTC** 기준입니다. 위 표의 UTC 값은 `wrangler.toml`에 그대로 등록되어 있습니다.
- AShorts는 크론만 제거했고 워크플로는 유지합니다. 필요할 때 `/run?target=ashorts` 또는 GitHub에서 수동 실행할 수 있습니다.

### ⚠️ Cloudflare 요일 표기 주의

Cloudflare 크론은 **`1`=일요일 … `7`=토요일**입니다. 일반 크론(`0`=일요일 … `6`=토요일)과 다릅니다.
혼동을 막기 위해 요일은 **`SAT`, `MON` 같은 3글자 표기**를 사용합니다.

| 의도 | 일반 크론 | Cloudflare |
|---|---|---|
| 토요일 | `6` | **`7` 또는 `SAT`** (← `6`은 금요일!) |
| 금요일 | `5` | `6` 또는 `FRI` |

## 2. 준비물

| 항목 | 내용 |
|---|---|
| `GITHUB_PAT` (Secret) | Fine-grained PAT · **4개 저장소**(AutoShorts, IR-Auto, AShorts, autoblog) · 권한 **Actions: Read and write** (Metadata: Read는 자동 포함) |
| `TEST_TOKEN` (Secret) | `/test`, `/run` 수동 엔드포인트 인증용 임의의 긴 문자열 (예: 32자 이상) |

- PAT은 **무기한(no expiration)** 으로 발급하되, 절대 저장소에 커밋하지 않습니다.
- Worker에는 `GITHUB_PAT`만 있으면 되고, Gemini/Pexels/YouTube 키는 Worker에 두지 않습니다.
  (키는 기존처럼 GitHub Secrets에만 존재합니다.)

## 3. 배포

```bash
cd infra/cloudflare-worker
npm install

npx wrangler login                    # 최초 1회
npx wrangler secret put GITHUB_PAT    # 붙여넣기 후 Enter
npx wrangler secret put TEST_TOKEN    # 임의의 긴 문자열

npx wrangler deploy
```

배포 후 Cloudflare 대시보드 → Workers & Pages → `autoshorts-scheduler` → **Settings → Triggers**에서
크론 4개가 등록됐는지 확인합니다. (`wrangler deploy`가 `[triggers]`를 자동 반영)

> 대시보드 목록은 **UTC**로 표시됩니다. 예: `At 12:00 AM` = 00:00 UTC = **09:00 KST**.
> Cloudflare 크론에는 설명(라벨) 필드가 없으므로, 어떤 크론이 어떤 작업인지는
> `/health` 응답(`label`, `kst`, `scheduled`)이나 아래 표로 확인하세요.

## 4. 검증 (외부 API 호출 0회)

> ⚠️ `/test`는 **각 워크플로에 `ping` 입력과 `ping` 잡이 추가된 뒤에만** 사용하세요.
> `ping` 입력이 없으면 GitHub이 422를 반환하거나 실제 작업이 실행될 수 있습니다.
> (`ping` 잡 추가는 `PLAN_SCHEDULER.md` 3단계)

```bash
# 1) 설정 상태 + 크론↔대상 매핑 (시크릿 값은 노출되지 않음)
curl https://<worker>.workers.dev/health

# 2) ping 테스트 — 본 작업 job은 skipped 되어야 함
curl -H "x-test-token: <TEST_TOKEN>" \
  "https://<worker>.workers.dev/test?target=autoshorts"
curl -H "x-test-token: <TEST_TOKEN>" \
  "https://<worker>.workers.dev/test?target=ir-auto"
curl -H "x-test-token: <TEST_TOKEN>" \
  "https://<worker>.workers.dev/test?target=performance"
curl -H "x-test-token: <TEST_TOKEN>" \
  "https://<worker>.workers.dev/test?target=autoblog"
# AShorts는 자동 중지(수동 전용) — 필요할 때만 확인
# curl -H "x-test-token: <TEST_TOKEN>" \
#   "https://<worker>.workers.dev/test?target=ashorts"
```

확인 항목:

- 응답 `ok: true`, `status: 204`
- GitHub Actions 실행 기록에 새 run 생성
- **ping 잡 성공 + 본 작업 job `skipped`** (Gemini/Pexels/YouTube 호출 없음)

실제 실행이 필요할 때(수동):

```bash
curl -H "x-test-token: <TEST_TOKEN>" \
  "https://<worker>.workers.dev/run?target=autoshorts"
curl -H "x-test-token: <TEST_TOKEN>" \
  "https://<worker>.workers.dev/run?target=autoblog"
```

## 5. 로그

```bash
npx wrangler tail            # 실시간 로그 (JSON 라인)
```

Cloudflare 대시보드 → Worker → **Logs**에서도 확인할 수 있습니다.

## 6. 동작 규칙

- dispatch 성공 응답은 **204 No Content**입니다.
- 재시도: 네트워크 오류 / `5xx` / `429`만 최대 3회(1.5s, 3s 간격). `4xx`는 즉시 중단하고 로그를 남깁니다.
- `WORKFLOW_REF`(기본 `main`) 브랜치로 dispatch합니다.
- 실패해도 자동 대체 실행은 없습니다. 다음 수단으로 수동 실행하세요.
  - GitHub Actions → 해당 워크플로 → **Run workflow**
  - `curl .../run?target=<key>`

## 7. 롤백

Worker를 잠시 멈추려면 Cloudflare 대시보드에서 크론 트리거를 삭제하거나 Worker를 삭제합니다.
GitHub `schedule`은 4개 저장소에서 모두 제거됐으므로, Worker를 끄면 **자동 실행은 멈추고 수동 실행만** 남습니다.
(지연 실행 문제로 되돌리는 경우가 아니라면 `schedule`을 다시 넣지 마세요.)
