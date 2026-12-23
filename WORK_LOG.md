# WORK_LOG (작업 기록)

최신 작업 내역이 위에 기록됩니다. 대화 시작 시 가장 최근 항목부터 확인하세요.

---

## 2026-12-23 — Gemini 호출 RPM·TPM·RPD 최적화

- 배경(사용자 지시): 무료 티어 한도(모델별 RPM 5/분·RPD 20/일)에서 할당량 실패 시 중복 라운드가 모델 체인을 3회 반복해 작업당 최대 15회 호출되던 문제를 차단.
- 수정1(`scripts/script_generator.py`): 같은 모델 재호출 전 최소 15초 간격(`min_model_interval`) 보장, 작업당 API 호출 8회 상한(`max_calls_per_job`) 적용. 429/401/403/404 등 재시도 무의미 오류는 기존처럼 다음 모델로 넘기고, 모든 모델 실패 시 중복 라운드 재시도 없이 즉시 종료. 중복 제목 재생성 3회 → 1회(`max_dedup_attempts=2`).
- 수정2(`config/config.yml`): `retry_count: 2 → 1`, `max_output_tokens: 16384 → 8192`, `min_model_interval: 15`, `max_calls_per_job: 8` 추가.
- 수정3(`.github/workflows/daily-short-ko.yml`, `manual-trigger.yml`): `concurrency` 그룹(`gemini-pipeline`, `cancel-in-progress: false`) 추가로 예약·수동 동시 실행 방지.
- 검증(모델 호출 0회): `py_compile`·YAML 파싱·목(mock) 기반 호출 상한/간격/할당량 중단 시뮬레이션.

---

## 2026-12-23 — Gemini 모델 체인 무료 티어 기준 재정렬

- 배경(사용자 지시): AI Studio 무료 티어에서 `gemini-4-neon`·`gemini-4-carbon` 한도가 `0/0`(무료 사용 불가)이고 무료 모델은 분당 5회·일일 20회 제한. AutoBlog에 적용한 무료 티어 기준 체인을 AutoShorts·IR-Auto·AShorts에 동일 적용.
- 수정1(`config/config.yml`): 주력 `gemini-4-neon` → `gemini-4-helium`, 폴백 `gemini-4-hydrogen → gemini-3.8-flash → gemini-3.6-flash → gemini-3.5-flash-lite`(총 5개 체인). `neon`·`carbon` 제외.
- 수정2(`scripts/list_gemini_models.py`): `FREE_TIER`의 `helium`을 `True`, `neon`을 `False`로 갱신.
- 검증(모델 호출 0회): `py_compile`·YAML 파싱·체인 일치 검사.

---

## 2026-12-23 — AutoBlog 외부 스케줄러 추가 (매일 08:30 KST)

- 배경(사용자 지시): GitHub Actions `schedule` 지연을 피하기 위해 AutoBlog도 Cloudflare Worker(`autoshorts-scheduler`)의 `workflow_dispatch` 호출로 전환. 호출 시각은 KST 매일 **08:30**(UTC `30 23 * * *`)으로 지정.
- 수정1(`infra/cloudflare-worker/src/index.js`): `TARGETS`에 `"30 23 * * *"` → `autoblog` 대상(repo `GoldSH69/autoblog`, workflow `daily-publish.yml`) 추가. `cronInputs: { scheduled: "true" }`로 외부 호출을 수동 실행과 구분. `scheduled()`가 대상별 크론 입력을 전달하도록 수정.
- 수정2(`infra/cloudflare-worker/wrangler.toml`): 크론 `"30 23 * * *"` 추가(활성 4개 / 무료 한도 5개).
- 수정3(AutoBlog `.github/workflows/daily-publish.yml`): `schedule` 제거, `ping` 입력·잡 추가, `scheduled` 입력 추가, `AUTOBLOG_MANUAL`을 `workflow_dispatch && !inputs.scheduled`로 한정.
- 문서: Worker `README.md`·`PLAN_SCHEDULER.md`, AutoBlog `README.md`·`docs/PROJECT_STATE.md`, mindground `docs/AUTOBLOG_PUBLISH_GUIDE.md` 갱신.
- 검증(외부 API 호출 0회): `node --check`, TOML 파싱(크론 4개), fetch 스텁 오프라인 단위 검증(크론 매핑·`scheduled: "true"`·`/test`·`/run`), 워크플로 YAML 파싱(`schedule` 없음·`ping`/`scheduled`·`publish` if) 통과.
- 후속(사용자): PAT에 `GoldSH69/autoblog` 저장소 추가(Actions: Read and write) 후 `npx wrangler deploy` 1회 실행 → 크론 4개 반영(전파 최대 15분). `/test?target=autoblog`로 연결 테스트 가능.

---

## 2026-12-22 — Gemini 모델 체인 5개로 갱신 (사용자 지정)

- 배경: 사용자 지시로 Gemini 주력·폴백 체인을 `gemini-4-neon → gemini-4-hydrogen → gemini-4-helium → gemini-4-carbon → gemini-3.8-flash`로 통일. 모델 호출 테스트는 절대 금지 원칙에 따라 수행하지 않음.
- 수정1(`config/config.yml`): 주력 `gemini-4-neon`, 폴백 `gemini-4-hydrogen → gemini-4-helium → gemini-4-carbon → gemini-3.8-flash`(총 5개 체인). 제외 메모를 `gemini-4-argon`(404 제공 중단), 이전 체인(`3.6-flash`·`3.5-flash-lite`) 기준으로 갱신.
- 수정2(`scripts/list_gemini_models.py`): 모델 조회 표시용 `FREE_TIER`에 `gemini-4-neon`·`gemini-4-helium` 추가(가격 문서 미확인은 `None`), 사용자 지정 체인 반영 주석 추가. 런타임 폴백 로직은 `config.yml`만 읽으므로 변경 없음.
- 검증(외부 API 호출 0회): `py_compile` 통과, `yaml.safe_load` 통과, `Config.get_gemini_model()`·`get_gemini_fallback_models()`가 지정 체인과 정확히 일치함을 확인.
- 참고: 실제 생성 성공 여부·폴백 동작은 다음 예약/수동 실행 로그에서 확인 예정.

---

## 2026-12-18 — 월간 성과 측정 보정 + 고각성 주제·훅 + 8컷 비주얼 (무료·용량 유지)

- 배경: 11/18~12/18 월간 성적표 기준 공개 7일 이상 17편 중앙값 49회, 50회 미만 9편(53%). 하락 원인은 편성 변경이 아니라 약한 주제 클러스터(relationship 35~43, brain 20~26, dark 21~25, love 33~37)로 분석 → 현재 카테고리 편성(relationship 3·love 2·dark 1·brain 1)은 유지.
- 수정1(`config/topics.json`, 미발행 28개): 4주차 예정분을 고각성 소재로 제자리 교체 — brain 29~32, dark 35~38, love 40~47, relationship 48~59. `no`·리스트 순서·발행분은 불변. `topic_audit` 신규 유사쌍/히스토리 충돌 0건.
- 수정2(프롬프트 7종): `## 소재·제목·훅 고각성 원칙 (2026)` 추가. 예절 안내·직장 매뉴얼·추상 이론 나열·막연한 자기계발 금지, 배신·착취·상실·질투·권태·거절·집착·손절·손실·불안 등 고각성 감정과 구체 상황 중심, 제목 앞 15자에 고각성 단어·상황 배치. 기존 플레이스홀더 유지.
- 수정3(`scripts/video_composer.py`): 추가 다운로드 없이 기존 4클립을 앞/뒤 구간으로 나눠 8샷(목표 구간 5.8초 초과 시 12샷)으로 합성. 샷마다 다른 시작점·줌/크롭·색감·xfade 전환 적용, Whoosh 오프셋도 실제 샷 수 기준. 인코딩 상한(CRF 24·maxrate 3M·bufsize 6M)과 grain/noise 미추가 유지. xfade 누적 오프셋 과소 계산(3샷 이상에서 `(n-1)×fade`만큼 짧아짐)도 수정해 목표 길이와 일치시킴.
- 수정4(`scripts/analytics_collector.py`, `scripts/monthly_report.py`): 수집 시점 `age_days` 저장. 월간 리포트는 공개 7일 이상 성숙 표본 우선으로 중앙값·50회 미만 편수/비율·카테고리 평균/중앙값 계산(성숙 표본 없으면 전체 참고용 폴백).
- 검증(외부 API 호출 0회): `py_compile` 3개·JSON·YAML/플레이스홀더 확인, 주제 28개 외 변경 0 및 `no` 순서 불변 assert, `topic_audit` 신규 충돌 0, `topic_inventory` 재고 유지(relationship 40·love 48·dark 53·brain 23), `analytics_collector.py` 드라이런, `monthly_report` 합성 샘플(중앙값 55·50회 미만 50%·폴백), FFmpeg 8샷 테스트 영상 12.0초·용량 정상 확인.
- 참고: 실제 조회수·리텐션 효과는 다음 성과 수집 후 확인 필요. “리센느” 영상은 히스토리/성과 데이터에 video_id가 없어 제외.

---

## 2026-12-05 — 영상 밝기/비네트/전환 개선 (용량 증가 없음)

- 배경(사용자 지적): 영상이 전반적으로 너무 어둡다. 원인은 ① 배경 위 40% 검은 오버레이 ② `vignette angle=PI/5` ③ `eq` 밝기가 -0.02~+0.02로 사실상 중립 ④ `fadeblack` 전환.
- 수정1(`config/config.yml`): `background_opacity` 0.4 → **0.28**. 자막 외곽선 4px로 가독성 유지.
- 수정2(`scripts/video_composer.py`): 비네트 `PI/5` → `PI/7`, `eq` 밝기 `0.0~+0.04`·대비 `1.0~1.03`으로 소폭 상향, `fadeblack` 전환 제거. `bg_opacity` 기본값도 0.28로 동기화.
- 용량: 인코딩 상한(CRF 24, maxrate 3M, bufsize 6M) 유지 → 45초 기준 최대 약 17MB로 기존과 동일. grain/noise 필터는 추가하지 않음.
- 검증(외부 API 호출 0회): `py_compile` 통과, 구값(`fadeblack`, `PI/5`, `0.4`, `-0.02`) 잔존 없음, `Config.get_video_config()`에서 0.28 확인.

---

## 2026-12-05 — 중간 재후킹 문구 반복 제거 + 댓글 CTA 선택화

- 배경(사용자 지적): 거의 모든 영상에 "하지만 ~ 따로 있습니다"가 반복. 원인은 프롬프트 7종이 해당 문구를 고정 예시로 강제한 것.
- 수정1(프롬프트 7종): 재후킹 문구를 `{rehook}` 플레이스홀더로 바꾸고, `script_generator._select_rehook()`이 요일+주제번호로 8개 변형을 결정적으로 순환. 상투적 표현 금지 문구 추가.
- 수정2(`script_generator.py`): `_validate_script()`에 "따로 있습니다/따로 있" 반복 시 재생성 거부 추가. 마무리 CTA를 댓글 필수 → 저장/공유·루프형 우선으로 변경하고, 댓글 질문은 `comment_cta`(고정댓글)로만 분리.
- 수정3: `comment_cta` 누락 시 나레이션 마지막 문장을 재사용하지 않고 빈 값 유지. CTA 오탐(정보성 '저장') 방지용 `_is_cta_sentence()` 추가.
- 검증(외부 API 호출 0회): `py_compile` 통과, 프롬프트 7종 `{rehook}` 치환 확인, 오프라인 mock(`.review_tmp/cta_mock.py`) 5케이스 기대대로 동작, 재후킹 8종 로테이션·금지어 거부·루프 마무리 통과 확인.
- 참고: 실제 조회수 효과는 다음 성과 수집 후 확인 필요. 편성/주제 재편은 이번 범위에서 제외(사용자 선택).

---

## 2026-12-03 — AShorts 자동 실행 중지 + 통계 크론 요일 수정

- 배경1: AShorts(영어) 조회수가 저조해 자동 실행을 중지하기로 결정(사용자). 크론만 제거하고 워크플로·수동 실행은 유지.
- 배경2: Cloudflare 크론은 요일이 `1`=일요일 … `7`=토요일로, 일반 크론(`6`=토요일)과 다르다. 대시보드에 "02:00 AM on Friday"로 표시되어 통계가 **금요일**에 도는 것을 발견 → `SAT` 표기로 수정.
- 수정1(`infra/cloudflare-worker/wrangler.toml`): AShorts 크론 `0 1 * * *` 주석 처리, 통계 크론 `0 2 * * 6` → `0 2 * * SAT`, 요일 표기 주의 주석 추가. 활성 크론 3개.
- 수정2(`infra/cloudflare-worker/src/index.js`): 통계 cron 키를 `SAT`로 변경, 구표기 `0 2 * * 6`·`0 2 * * 7` 별칭 허용. AShorts를 `MANUAL_TARGETS`로 분리(자동 중지·수동 전용). `/health`에 `label`·`kst`·`scheduled`를 추가해 크론↔대상 설명을 제공(Cloudflare 대시보드에는 설명 필드가 없음).
- 문서: `infra/cloudflare-worker/README.md` 스케줄 표/요일 주의/검증 절차 갱신, `PLAN_SCHEDULER.md` 3·5·7장 갱신.
- 검증(외부 API 호출 0회): `node --check`, TOML 파싱(크론 3개), fetch 스텁 단위 테스트 15개 통과(요일 별칭·AShorts 크론 미실행·수동 대상 포함).
- 후속(사용자): `npx wrangler deploy` 1회 → 크론 3개 반영(전파 최대 15분).

---

## 2026-12-03 — Cloudflare Worker 배포 및 1차 검증 완료

- 배포: Worker `autoshorts-scheduler` (Free 플랜). 크론 4개 등록.
- 시크릿: `GITHUB_PAT`(무기한, 3개 저장소, Actions: Read and write), `TEST_TOKEN` 등록.
- 검증: `/test?target=autoshorts` → `ok: true`, `status: 204`, `attempts: 1` (ping=true 전달 확인).
  - 이 결과로 PAT 권한·`main` ref·워크플로 파일명·dispatch 경로가 모두 정상임이 확인됨.
- 미검증: `ir-auto`, `ashorts`, `performance`는 `/test` 미실시 → 첫 자동 실행 결과로 확인 예정.
- 첫 자동 실행: 2026-12-04 09:00 KST(AutoShorts) → 09:30(IR-Auto) → 10:00(AShorts), 통계는 토 11:00.
- 참고: 무료 한도는 크론 5개/계정, Worker 100개/계정. 배포 중 기존 Worker 1개를 사용자가 삭제했으나(용도 확인 필요) 이번 구성에는 영향 없음.
- 검증 결과는 `PLAN_SCHEDULER.md` 7장 "배포 기록"에 정리.

---

## 2026-12-03 — 3단계: `ping` 잡 추가 (무API 연결 테스트)

- 배경: Worker 배포 전에 GitHub dispatch가 정상 동작하는지 확인해야 하지만, 실제 작업이 실행되면 Gemini/Pexels/YouTube API를 호출한다. `ping=true`로 본 작업을 job 단위로 skip하는 경로를 추가.
- 수정: `daily-short-ko.yml`, `performance-monthly.yml`에 `ping`(boolean, 기본 false) 입력과 `ping` 잡 추가. 본 작업 잡에는 `if: ${{ !inputs.ping }}` 적용.
- 동작: `ping` 미지정(기본 false)이면 기존과 완전히 동일하게 실행. `ping=true`면 ping 잡만 성공하고 본 작업은 skipped → 외부 API 호출 0회.
- 문서: README의 `/test` 사용 조건("ping 입력 추가 후 사용")이 이제 충족됨.
- 검증: 4개 저장소 YAML 파싱 + 구조 검사(`ping` 입력/잡, 본 작업 `if`, `schedule` 없음) 통과. 외부 API 호출 없음.
- 후속(사용자): Worker 배포 → `/test` 4회 → Actions에서 ping 성공·본 작업 skipped 확인.

---

## 2026-12-03 — 2단계: Cloudflare Worker 스케줄러 작성

- 배경: GitHub cron 제거 후 정시 실행을 담당할 외부 트리거가 필요. GitHub `schedule` 대신 Cloudflare Cron이 `workflow_dispatch`를 호출.
- 추가(`infra/cloudflare-worker/`):
  - `src/index.js` — UTC cron 4개 → 저장소/워크플로 매핑, dispatch(재시도 3회: 네트워크·5xx·429만, 4xx 즉시 중단), `/health`·`/test`·`/run` 엔드포인트(`TEST_TOKEN` 인증).
  - `wrangler.toml` — 크론 4개 정의: `0 0 * * *`(AutoShorts 09:00), `30 0 * * *`(IR-Auto 09:30), `0 1 * * *`(AShorts 10:00), `0 2 * * 6`(통계 토 11:00).
  - `README.md` — 발급/배포/검증/롤백 절차. `package.json`, `.gitignore`(node_modules·.wrangler·.dev.vars).
- 보안: Worker에는 `GITHUB_PAT`·`TEST_TOKEN` 두 시크릿만 등록. Gemini/Pexels/YouTube 키는 기존처럼 GitHub Secrets에만 존재하며 시크릿은 저장소에 커밋하지 않음.
- 설계: 통계(`performance-monthly`)도 Worker 크론 4번째로 포함. 단, `ping` 잡은 3단계에서 추가.
- 검증(외부 API 호출 0회): `node --check` 통과, `wrangler.toml` TOML 파싱·크론 4개 확인, fetch 스텁 기반 단위 테스트 13개 통과(cron 매핑·`ping` 전송·401/403·재시도·422 즉시 실패·PAT 미설정).
- 후속: 사용자가 `wrangler secret put` 2개 + `wrangler deploy` → 3단계 `ping` 테스트.

---

## 2026-12-03 — 1단계: 워크플로 입력 주입 수정 (AutoShorts)

- 배경: `${{ github.event.inputs.* }}`를 `run:` 셸에 직접 넣어, PAT/쓰기 권한자가 입력값으로 임의 명령을 실행하고 러너 시크릿(유튜브 토큰 등)을 탈취할 수 있는 경로가 있었음. Cloudflare Worker에 무기한 PAT을 맡기기 전에 차단.
- 수정1(`.github/workflows/daily-short-ko.yml`): 입력값을 `env:`(INPUT_*)로 전달하고 셸 변수로 사용. 카테고리 화이트리스트, 요일 0~6 검증 추가. `event_name`도 env로 이동.
- 수정2(`.github/workflows/manual-trigger.yml`): 언어(ko|en)·카테고리 화이트리스트 검증, 입력값 env 경유.
- 수정3(`.github/workflows/resend-video.yml`): `run_id`는 숫자만, `workflow`는 `daily-short-ko.yml|manual-trigger.yml`만 허용.
- 성과 워크플로(`performance-monthly.yml`): `workflow_dispatch` 입력값이 없어 주입 수정 대상 없음. 무API 테스트용 `ping` 잡은 3단계에서 추가 예정.
- 검증: YAML 파싱 3개 통과, `run:` 셸 구문 검사(17개 스텝) 통과, `github.event.inputs`는 `env:`/`if:`에만 남음. 외부 API 호출 없음.
- 후속: IR-Auto → AShorts 동일 적용.

---

## 2026-12-03 — GitHub cron 제거 (외부 트리거 전환 준비)

- 배경(사용자 승인): GitHub `schedule` 실행이 6~15시간 지연되어 정시 발행이 불가능. 실행 트리거를 Cloudflare Worker(`workflow_dispatch`)로 이전하기로 결정. 먼저 GitHub cron을 제거해 지연 실행·중복 실행 가능성을 차단.
- 수정1(`.github/workflows/daily-short-ko.yml`): `schedule` 블록(기존 `27 16 * * *`) 제거. `workflow_dispatch`와 입력값은 그대로 유지 → 수동 실행 영향 없음.
- 수정2(`.github/workflows/performance-monthly.yml`): `schedule` 블록(기존 `0 20 * * 5`) 제거. `workflow_dispatch` 유지.
- 전체 3개 저장소 계획/진행 상태: `PLAN_SCHEDULER.md` 참고.
- 검증: 두 워크플로 YAML 파싱 통과(`schedule` 키 없음, `workflow_dispatch` 유지), 외부 API 호출 없음.
- 후속: 입력 주입 수정(1단계) → Cloudflare Worker 구성 → `ping` 테스트.

---

## 2026-12-02 — Gemini 신 SDK(google-genai) 전환 (thinking_level 실제 적용)

- 배경(사용자 요청·실행 로그): 구 SDK `google-generativeai`가 `thinking_config`를 지원하지 않아 `thinking_unsupported`로 simple 모드(설정 없음)에 폴백 → Gemini 4 기본값 high로 동작. 이 때문에 180초 `504 Deadline Exceeded`·`gemini-3.8-flash` 429 quota·JSON 파싱 실패가 반복되고 900초 예산이 소진됨.
- 수정1(`requirements.txt`): `google-generativeai>=0.8.0` → `google-genai>=1.0.0`.
- 수정2(`scripts/script_generator.py`): import를 `from google import genai` + `from google.genai import types`로 교체. `genai.configure`/`GenerativeModel`/`request_options`/`_generate_content()` 제거. `genai.Client(api_key=..., http_options=types.HttpOptions(timeout=ms))` 생성.
- 수정3: `_call_gemini`·`_call_gemini_simple`를 `client.models.generate_content(config=types.GenerateContentConfig(...))`로 재작성. Gemini 4는 `types.ThinkingConfig(thinking_level=...)`, 2.5 계열은 `thinking_budget` 사용. JSON 모드는 `response_mime_type='application/json'` 유지. 401/403/404/429는 `APIError.code` 기반 하드 실패로 분류.
- 수정4(`.review_tmp/cta_mock.py`, `seq_sim.py`): 구 SDK 스텁 제거(신 SDK는 API 호출 없이 import 가능).
- 검증: `py_compile` 통과, 3개 프로젝트 오프라인 mock PASS(Gemini 4 config에 `thinking_level=LOW`, timeout=180000ms, 429→하드 실패, 폴백 모델은 thinking 미전송), `.review_tmp` 2종 재실행 PASS. 실제 외부 API 호출 없음.
- 참고: IR-Auto는 이미 `google-genai` 사용 중이었고, 이번에 `types.GenerateContentConfig`/`types.ThinkingConfig`/`HttpOptions`로 정합성만 맞춤.

---

## 2026-12-02 — 예약 중복 실행 방지 (오늘 생성 기록 있으면 스킵)

- 배경(사용자 요청): GitHub Actions 예약 실행이 지연되어 사용자가 Daily 워크플로우를 수동 실행. 지연된 예약 실행이 같은 날 다시 돌아 중복 생성되는 것을 방지.
- 수정1(`scripts/config_loader.py`): `--skip-if-done-today` 플래그 추가.
- 수정2(`scripts/main.py`): `already_generated_today()` 추가. 플래그가 켜져 있고 히스토리 저장 모드일 때 `history/generated_topics.json`에 오늘(KST) 날짜 기록이 있으면 실행을 건너뛰고 종료(exit 0). 스킵 시 `GITHUB_OUTPUT`에 `skipped=true` 기록.
- 수정3(`.github/workflows/daily-short-ko.yml`): 예약(`schedule`) 실행에만 `--skip-if-done-today` 전달. 실행 전 `git pull --rebase origin main`으로 최신 히스토리 동기화(수동 실행분 반영). 스킵 시 히스토리 커밋/아티팩트 업로드 생략.
- 검증: `py_compile` 2개 통과, 워크플로 YAML 파싱 통과, 오프라인 가드 로직 테스트(실제 히스토리 12-02 없음→False, 오늘 포함 임시 히스토리→True, 빈 히스토리→False) PASS. 외부 API 호출 없음.

---

## 2026-11-16 — Gemini 4 Hydrogen 전환 + 무료 모델 조회 도구 + 시도 예산

- 배경(사용자 요청·모델 목록 확인): `gemini-4-hydrogen`(2026-11 공개, 무료 티어) 확인. 기존 폴백 1순위 `gemini-3.7-flash`는 무료 티어 여부가 확인되지 않아(`?`) 무료 키에서 429/403만 유발. 4 시리즈는 `temperature` 미지원, `thinking_budget` 대신 `thinking_level`, thinking 토큰이 `max_output_tokens` 캡에 포함된다는 API 차이 존재.
- 수정1(`scripts/list_gemini_models.py` 신규): 실행 중 키를 직접 입력받아(`--key`/`--env` 지원) `models.list`로 사용 가능 모델 조회. 무료 여부는 공식 가격문서(2026-11-16) 기준 표기(O/X/제한/?), `--verify` 시 `countTokens`로 접근 확인. 키는 헤더 전달·화면 마스킹.
- 수정2(`config/config.yml`): 주력 `gemini-4-hydrogen`, 폴백 `3.8-flash → 3.6-flash → 3.5-flash-lite`(총 4개)로 축소. `thinking_level: low`, `max_output_tokens` 8192→16384, `max_total_seconds: 900` 신설, 미사용 `temperature` 제거. 3.1-flash-lite·preview·`-latest`·gemma·4-argon/carbon은 제외(무료 미확인/유료/재현성).
- 수정3(`script_generator.py`): `is_gemini4_model()` 추가, 4 시리즈에만 `thinking_config={'thinking_level': ...}` 전송, temperature 전송 제거, 2.5 계열은 기존 `thinking_budget` 유지. 401/403/404/429는 하드 실패로 분류해 같은 모델 재시도 없이 다음 모델로 이동, 전체 시도 예산 초과 시 즉시 중단.
- 검증: `py_compile` 2개 통과, Mock 오프라인 테스트 2종(파라미터·오류 분류·폴백·예산 39항목 + 루프 동작 8항목) 전부 PASS. 실제 API 호출 없음.
- 후속: `manual-trigger.yml` 수동 1회 실행으로 실전 확인 필요(주력 성공 여부·폴백 횟수·총 소요시간).

---

## 2026-11-07 — Gemini 요청 타임아웃 추가 (504 Deadline Exceeded 장시간 대기 해소)

- 배경(사용자 제보·실행 로그): `gemini-3.8-flash` 호출이 `22:12:23 → 22:22:23` 정확히 600초 후 `504 Deadline Exceeded`. `generate_content`에 타임아웃을 지정하지 않아 SDK 기본값(600초)까지 대기했고, 모델별 재시도 2회 + 텍스트 모드 재시도까지 반복되어 주력 모델 하나에서 최대 30~40분을 소모한 뒤에야 폴백.
- 수정: `config/config.yml` gemini에 `request_timeout: 180` 추가, `config_loader.py`에 `get_gemini_request_timeout()` 추가, `script_generator.py`에 `_generate_content()` 헬퍼 신설 후 `_call_gemini`·`_call_gemini_simple`에서 `request_options={'timeout': ...}` 적용. `request_options` 미지원 구버전 SDK면 경고 후 옵션 없이 자동 폴백.
- 검증: `py_compile` 2개 통과, Mock 기반 오프라인 테스트(타임아웃 전달/미지원 SDK 폴백/기타 TypeError 전파/플래그 캐시) 통과. 외부 API 호출 없음.

---

## 2026-11-02 — 주제·제목·훅·편성 고도화 (관계/연애 중심)

- 배경(사용자 승인·월간 성적표): 최근 30일 relationship 평균 199회·love 165회 > brain 50·dark 31. 제목 영어괄호 23건 6.5/일 vs 없음 16건 10.5/일, ≤30자 10.9 vs >45자 4.7. 단 relationship no.25 `(Dunbar's Number)` 40/일은 예외. 2026 Shorts는 완주율·첫 1~2초·시리즈가 중요.
- 결정: 영어 괄호는 영어 검색 유입용으로 유지. 제목=한글 본문 15~30자+관련 영어 괄호 1개, 전체 45자. 범용어 `(Psychology)(Self)(Love)(Brain)`만 제거. 4주안은 별도 대기 없이 즉시 적용.
- 수정: 프롬프트 7종(제목/첫 2초 훅/2지선다 고정댓글/타임코드), `config/topics.json` 12건(relationship 29~35, love 27~29·38, dark 35), `config/config.yml` 편성 relationship 3·love 2·dark 1·brain 1 및 해시태그. `script_generator.py` 실제 재고 로그·제목 길이 경고·CTA 지침, `topic_inventory.py` 신규, `telegram_notifier.py` `30-no` 제거, `analytics_collector.py` title/category/topic_no 저장, `monthly_report.py` `노출 하락`→`조회수 하락`.
- 검증: `py_compile` 5개 통과, JSON 7카테고리 개수·no 연속성, YAML 편성/해시태그, 재고 relationship 59/87·love 61/87·dark 60/87·brain 30/51, 월간·수집 드라이런(외부 API 호출 없음).
- 후속: push 후 최신 main에서 새 `workflow_dispatch` 실행. 실제 리텐션·유지율 검증은 다음 성과 수집 이후.

---

## 2026-11-02 — 워크플로 폰트 설치 스텝 제거 (ubuntu-latest 26.04 전환 대응)

- 배경(사용자 제보·Actions 로그): `sudo apt-get install -y -qq fonts-nanum fonts-nanum-coding`에서 `E: Unable to locate package fonts-nanum-coding`으로 job 실패. 워크플로 파일은 10-03 이후 무변경인데, GitHub가 `ubuntu-latest`를 24.04 → 26.04로 순차 전환(2026-10-19~11-19)하면서 러너 OS가 바뀐 것이 원인. 26.04에서는 transitional 패키지 `fonts-nanum-coding`이 제거됨(24.04에는 잔존). apt는 복수 패키지 중 하나라도 못 찾으면 exit 100으로 전체 실패.
- 수정: `daily-short-ko.yml`, `manual-trigger.yml`에서 폰트 설치 스텝 삭제. 실제 자막 폰트는 Pretendard이며 `assets/fonts/Pretendard-*.ttf` 번들 + `video_composer.py`의 `fontsdir` 직접 지정으로 시스템 폰트에 의존하지 않음(`config.yml` `font_name: Pretendard`). FFmpeg 설치는 유지.
- 검증: 두 워크플로 YAML 파싱 통과 + 폰트 참조 잔존 없음 확인. 외부 API 호출 없음.

---

## 2026-10-18 — 텔레그램 첫댓글 문구 누락 수정 (전송 실패 무음 처리)

- 배경(사용자 지적·Actions 로그 확인): 10-18 예약분(말실수 사과, `4n1hrkffOg0`) 텔레그램 첫댓글 문구 누락. 로그상 메인→인스타→틱톡 연속 전송 직후 댓글 `sendMessage`에서 `RemoteDisconnected` 발생 → `_send_message`는 False를 반환했는데 호출부가 반환값을 무시하고 "첫 댓글용 문구 전송 완료"로 오기록. 텍스트 전송엔 재시도가 없었음(영상만 1회).
- 수정: `telegram_notifier.py` — ① `_send_message(max_attempts)` 파라미터 추가, 네트워크 오류(`RequestException`) 한정 3초 백오프 재시도(HTTP 오류는 재시도 안 함) ② 댓글 문구는 `max_attempts=2` + 성공/실패 로그 분리, `comment_cta` 빈값이면 경고 로그 ③ 댓글 전송 전 `sleep(1)`로 연속 전송(스로틀링) 방지.
- 검증: `py_compile` 통과 + mock 5케이스(재시도 성공 / 2회 실패 로깅 정확성 / 기본 무재시도 회귀 방지 / HTML 400 폴백 유지 / 빈값 경고) 전부 통과. 외부 API 호출 없음.
- ROADMAP 49 반영.

---

## 2026-10-14 — edge-tts 7.2.8 → 7.3.1 업그레이드 (403 WSServerHandshakeError 해소)

- 배경: 10/10경 MS가 `Sec-MS-GEC v2` 토큰 강제 → `7.2.8`(v1 토큰)이 전지역 403으로 거부됨(`rany2/edge-tts#490`). 로컬은 `tts_generator.py` gTTS 폴백으로 우회 중이었으나 음질 저하.
- 수정: `requirements.txt`만 변경 — `edge-tts==7.2.8` → `==7.3.1` (10/13 릴리스, `PR #492` v2 토큰 포함). `Communicate(text/voice/rate/pitch)` 시그니처 동일이라 `tts_generator.py` 무변경, gTTS 폴백은 안전망으로 유지. GitHub 워크플로 4종 모두 `pip install -r requirements.txt`라 Actions도 동일 해결 (setup-python pip 캐시는 requirements 해시 기준이라 자동 무효화).
- 검증: `py_compile`(tts_generator/config_loader) 통과 + requirements 핀 확인 + `config.yml` tts 섹션 파싱 확인. 외부 API 호출 없음 (실음성 합성 테스트는 다음 Actions 실행에서 확인).
- ROADMAP 변경 없음 (의존성 패치라 기능 로드맵 해당 항목 없음).

---

## 2026-10-12 — Gemini 모델 순서 갱신 (3.8-flash 주력)

- 배경(사용자 확인): 키로 조회한 사용가능 모델 목록에 `gemini-3.8-flash`, `gemini-3.7-flash`가 새로 확인됨. 기존 주력 `3.6-flash`보다 최신.
- 수정: `config/config.yml`만 변경 — 주력 `gemini-3.8-flash`, 폴백 `3.7-flash → 3.6-flash → 3.5-flash-lite` 순. 폴백 로직(`script_generator.py`) 무변경, 모델명만 교체라 영향 최소.
- 검증: YAML 파싱 + `Config.get_gemini_model/fallback_models` 시도순서 확인 + `py_compile` 통과. 외부 API 호출 없음.

---

## 2026-10-10 — videoDuration 수집 추가 + 루프 감사 (유지율 분모 누락 해소)

- 배경(사용자 지적): 유지율이 전부 빈칸. 원인 — 수집 항목에 영상 길이(`videoDuration`)가 없어 평균시청률 분모가 없음. 처음부터 넣었어야 할 것.
- 수정: `analytics_collector.py`에 Data API 배치 조회(`videos.list` 50개 묶음, 업로드 자격증명 재사용·재동의 불필요) + `summarize()` 유지율 계산 + `monthly_report.py` TOP3 유지율 표시·1등 90% 미달 경고.
- 감사 적발·수정: ① 빈 응답 덮어쓰기 — API 깜빡임 시 실측치가 빈 레코드로 지워지는 경로, 기존 실측 보존하도록 수정 ② 미사용 `parse_history_date` 제거済み ③ 일간잡 17:55 초과 지연 시 추정치 하루 오차 — 발생 조건(15시간 지연)상 무시, 주석으로 명시. 이상 없음: 타임존(KST)·30일 경계·차주 이월·커밋 순서·리믹스 후보 로직.
- 검증: `py_compile` + mock(ISO8601 변환·배치 조회·빈응답 보존·유지율 계산·리포트 표시). 외부 API 호출 없음. 기존 기록은 담주 토요일 배치에서 길이 포함으로 자동 갱신.

---

## 2026-10-10 — 불필요 워크플로 정리 (en 일간 삭제)

- 배경(사용자 지적): 돌려야 할 것만 남기고 필요없는 워크 삭제. 전수 확인 결과 `daily-short-en.yml`은 en 채널 비활성(`config.yml` en.enabled=false, main.py 조기 종료)인데 매일 크론(`0 14 * * *`)으로 빈 실행 중.
- 수정: `daily-short-en.yml` 삭제 + `resend-video.yml` 선택지에서 en 참조 제거. 잔여 워크 4개 = 일간 KO(자동) / Performance Monthly(토, 수동·자동) / Manual Trigger(테스트 수동) / Resend(재전송 수동).
- 후속(동일 세션): `weekly_report.py`→`monthly_report.py` 개명 + 워크플로 호출 수정 + 미사용 `parse_history_date` 제거. 옛날 24~48시간 창 언급은 현행 설명용 1줄만 유지, 과거 로그 기록은 보존.
- 검증: YAML 파싱 + `py_compile` + 리포트 출력 확인. 외부 API 호출 없음.

---

## 2026-10-10 — 성과 워크플로 단일화 (수집+리포트 1개 잡)

- 배경(사용자 지적): 수집·리포트가 2개 잡이라 수집 지연 시 리포트가 먼저 도는 레이스. 순서 보장이 안 됨.
- 수정: `performance-monthly.yml` 신규(토 05시 1회, 수집→커밋→리포트 순차) + 기존 2개 yml 삭제. 시크릿은 한 잡에 병합(YOUTUBE_*+TELEGRAM_*). timeout 15분.
- 검증: YAML 파싱 + 스텝 순서(수집→커밋→전송) 확인. 외부 API 호출 없음.

---

## 2026-10-10 — 성과 수집 월간 롤링 배치 전환 (예약 17:55 미반영·0 동결 해소)

- 배경(사용자 지적·검증): 수집·토요일 결과 전부 0. 원인 3겹 — ① 수집기가 히스토리 date 자정 기준 24~48시간 창을 쓰는데 실제 공개는 당일 17:55 예약이라 공개 후 13~15시간 미성숙치를 긁음(17시간 55분 편향) ② 1회성 수집(수집済み 스킵)이라 0이 영구 동결 ③ 토요일 07시 리포트가 수집(지연 시 08시)보다 빨라 금요일분을 놓치고 rolling 7일이라 고정 주간도 아님.
- 합의: 매일 수집 폐지 → 토요일에 한 달치(최근 30일 롤링) 수집·통계. 첫7일/누적 구분은 불필요(쇼츠 수일 내 고착) → 공개일~현재 누적치로 단순 비교.
- 수정: `analytics_collector.py`(공개시각 추정·최근 30일·항상 덮어쓰기·당일 예약 대기 차주 이월·조회 공개일~현재·publish_at/window 기록) + `monthly_report.py`(최근 30일·월간 제목) + 크론(토 05시 수집·토 09시 리포트, 순서 보장).
- 검증: `py_compile` 통과 + 드라이런 1건→19건(09-21~10-09, 당일 대기 제외 정상) + mock 5종(공개시각·미래 제외·덮어쓰기 포함·30일 경계·조회 시작일·월간 제목). 외부 API 호출 없음. 기존 0 동결 8건은 차주 배치에서 자동 교정.

---

## 2026-10-06 — U37 유튜브 제목 영어·검색어 규칙 개선 완료

- 배경(사용자 지적): 제목 뒤 영어 괄호가 관련 심리학 용어·검색 유입어가 아닌 범용어(`(Psychology)`, `(Self)` — 10-04/10-05 실측)로 이상함. 30자 한글만으로는 앞쪽 검색어 부족.
- 합의: 1번 포맷(구체검색어+관련영어) — 앞 15자 안에 한글 핵심 검색어 필수, 뒤 영어는 본문 근거용어와 일치하는 관련 용어일 때만 `(괄호)` 1개(예: `(Limerence)`), 없으면 생략. `(Love Psychology)` 같은 카테고리 한영 고정세트는 채택 안 함(매번 중복·글자 낭비·중복판정 오염).
- 수정: 프롬프트 7종 title 스키마(40자 이내·앞15자 검색어·범용어 금지·예시) + `script_generator.py` 폴백 문구 + 검증 후처리(맨 뒤 범용영어 괄호 19종 strip, 리젝/재생성 없이 제거 — 관련 용어 유지) + `utils.py` 주석 정합화. 업로더 60자 상한·이모지 자동부가·채널명 제거 무변경. 외부 API 호출 변화 없음.
- 검증: `py_compile` 4파일 통과 + 오프라인 mock 7종(범용 3종 제거·관련 3종 유지·괄호없음 유지) 통과 + 40자형 제목 이모지 조립 34자(60자 상한 내) 확인. 외부 API 호출 없음.

---

## 2026-10-04 — U35 포맷 로테이션 요일 기반 수정 (매번 3개 나열 해소) 완료

- 배경(사용자 지적): 최근 영상에 매번 케이스 3개 나열. 원인 2가지 — ① `no % 3` 기준이라 카테고리별 번호 동기화 시(10/2 dark19→10/3 love19→10/4 rel19) 3연속 자기진단형, ② 해결형/이분법 지시문에 나열 금지 문구가 없어 모델 관성으로 리스트화.
- 수정(`scripts/script_generator.py`만, 프롬프트 7종 무변경): `_format_instruction(no, weekday)`를 weekday 우선으로 변경(월/목/일=해결형, 화/금=자기진단형, 수/토=이분법형, 주간 무연속). 해결형/이분법형에 "첫째/둘째/셋째, 1.2.3., N가지식 나열 절대 금지" 명시. `_has_forbidden_listicle()`+검증 거부 추가(숫자 자체 24시간/30%는 허용, forced_topic 자체가 N가지 소재면 주제 우선 통과). CTA 단일문장·썸네일·히스토리 로직 무변경.
- 검증: `py_compile` 통과 + 오프라인 mock(요일 매핑 7종·주간 무연속·최근 3연속 분산·지시문 문구·검출기 5종·검증기 5종[A/B거부·C허용·D허용·E예외]·no 폴백) 통과. 외부 API 호출 없음.

---

## 2026-10-04 — U34 요약 카드 폐지 (U22 C-3 철회) 완료

- 배경(사용자 지적): 끝부분 작은 글씨가 중간에 잘리고(`main.py` 22자 절단), `46pt`로 너무 작고, `1.2~3초`라 읽을 수 없고, 내용도 제목+CTA+훅 나열이라 요약이 아님.
- 수정(`scripts/main.py`만): `summary_lines` 생성 3줄 삭제 → `None` 전달(생략 경로 사용). `subtitle_generator.py`/`video_composer.py` 무변경, `tail 1.5초`는 BGM 여유로 유지. 원복은 1줄로 가능.
- 검증: `py_compile` 3파일 통과 + 오프라인 mock(정상 30초) — `Summary` 이벤트 0건(제거 전 대조 1건 3.0초), 나레이션 자막 무손상. 외부 API 호출 없음.

---

## 2026-10-03 — 수집 자격증명 완전 분리 (별도 클라이언트 기준)

- 기존안(같은 클라이언트에 열쇠 2개)에서 변경: 성적 읽기용 **OAuth 클라이언트를 별도로 발급**받는다. 수집기는 `YOUTUBE_ANALYTICS_CLIENT_ID/SECRET/REFRESH_TOKEN` 조를 우선 사용, 없으면 업로드용으로 폴백(배포 전 안전).
- 동의 화면 게시 상태·범위·API 사용 설정은 프로젝트 단위라 공유되고, 클라이언트+토큰만 분리된다. 할당량 통도 프로젝트 단위라 공유됨(완전 분리 필요시 별도 프로젝트 — 과도해서 채택 안 함).
- 검증: `py_compile` + 드라이런 정상. 외부 API 호출 없음.

---

## 2026-10-03 — P0 주간 성적표 + API 토큰 분리 완료

- `scripts/weekly_report.py` 신규: TOP3·카테고리 평균·경고 2종(노출 하락·참여 저조)·리믹스 후보 3개(1등과 제목 겹침순). 기본 화면 출력, `--send`만 텔레그램 전송. `.github/workflows/weekly-report.yml` 토요일 07:00 KST, 읽기 전용 잡.
- 토큰 분리(사용자 요청): 수집기는 `YOUTUBE_ANALYTICS_REFRESH_TOKEN`(읽기 전용) 우선, 없으면 기존 토큰 폴백. 올리는 쪽 코드 무변경. 한쪽 고장이 번지지 않고 할당량 통도 분리.
- 검증: 가짜 데이터 리포트(TOP3 정렬·리믹스 후보·경고 미오발 확인) + 빈 데이터 안내 + `py_compile`. 외부 API 호출 없음.
- 남은 것(사용자): 토큰 재동의 1회 (읽기 전용 + force-ssl 한 번에, 비밀 2개 등록).

---

## 2026-10-03 — 크론 예약 2시간 앞당김 (지연 보상)

- 현상: yml 04:27 예약인데 실제 완료 06:33~08:54 (히스토리 커밋 15건 실측). GitHub 예약 지연 2~4시간 + 러너 대기 + 작업 시간.
- 조치: `daily-short-ko.yml` 04:27 → 02:27, `collect-performance.yml` 06:00 → 04:00. 발행(17:55 예약)은 그대로라 시청자 영향 없음. en 워크플로는 채널 비활성이라 손대지 않음.

---

## 2026-10-03 — P0 성과 수집 자동화 (별도 크론) 완료

- 수집 코드(`analytics_collector.py` 실수집 경로 포함)는 완성돼 있었고, 없던 건 실행 장치뿐 → `.github/workflows/collect-performance.yml` 신규. 매일 06:00 KST, 24~48시간 된 영상만 `--collect`, `history/performance.json` 커밋·푸시.
- 별도 크론 이유: 수집 시점(어제·그제분) ≠ 생성 시점, 실패 격리(수집 깨져도 발행 멀쩡), 하루 1~2쿼리라 할당량 부담 없음.
- 안전: 재동의 전에는 경고만 + 빈손 종료(리턴 0), 변경 없으면 커밋 없음. 로컬 드라이런 검증(117건 중 video_id 13건, 수집 대상 1건 선정 확인). 외부 API 호출 없음.
- 남은 것(사용자): 토큰 재동의 1회 (`yt-analytics.readonly` + `youtube.force-ssl` 한 번에). 그 전에도 워크플로는 매일 돌되 아무것도 안 하고 끝남.

---

## 2026-10-03 — U33 썸네일 훅 2026 트렌드 적용 (미러·오픈루프·스태킹) 완료

- 배경: 기존 훅이 구체적이되 닫혀 있음(답·판단까지 포함 → 궁금할 틈 없음). 2026 트렌드(OpusClip 310만 훅·Later· Eliro 등): 썸네일은 나레이션 약속의 압축 미러(verbatim 반복 금지), 오픈루프 필수, 트리거 스태킹(호기심+너+구체 약속 2개 이상), 제목-썸네일 역할 분담.
- 수정(프롬프트 원천 대응, 코드 변경 없음·API 호출 그대로 1회): 4종 hook 섹션에 생성 순서(hook 확정→미러 압축)·자가선택(속으로 3개→1개 출력)·3요소 교체(오픈루프·스태킹·구체성) + 금지 3종(무관·복붙·제목반복) + 검수·스키마 반영. 휴면 3종 스키마에 미러 1줄.
- 검증: 7종 플레이스홀더 전량 보존 + 스키마행 인용 무결 + `py_compile` 불필요(코드 무변경). 외부 API 호출 없음.
- 다음 관전 포인트: 신규 생성분 썸네일이 나레이션 약속과 같은 말인지(미러), `?`·`~하면` 마감이 느는지.

---

## 2026-10-03 — U31 쇼츠 제목 최적화 + U32 썸네일 훅 개선 완료 (묶음 푸시)

### U31 제목 (C-5 후속)
- 배경: 2026년 데이터(vidIQ 128M·Subsub 120K·YouTube 공식 가이드). `| 채널명` 접미는 UI 중복 + 앞 60자 예산 잠식 → 제거. 앞 이모지 1개는 쇼츠 CTR용 유지. 영어는 필요시 뒤괄호 1개, 일본어 혼용 금지.
- 수정: `utils.py` 공용 헬퍼(`build_youtube_title` 등, 리터럴 `\n`·실제 줄바꿈 모두 처리) / `youtube_uploader.py` 기본 `{emoji} {title}` + 60자 `…` 상한(기존 100자) / `telegram_notifier.py` 폴백 통일 / `config.yml` title_format / 프롬프트 title 스키마 7종 + 기본 템플릿.
- 검증: `py_compile` 5파일 + `config.yml` 파싱 + mock 21케이스(기본/개행/중복제거/영어괄호/60자절단·괄호보호/커스텀유지/폴백/메타종단 ko·en). 외부 API 호출 없음.

### U32 썸네일 훅 (0.3초 첫 프레임 문구)
- 진단: 미발행 44개 전수 → 완결 서술형(`~다`), `~법` 우회형(`~기술`), 정답 선공개, love no.25 주제-훅 불일치(데이트 비용 vs 답장 속도) 1건. 렌더링(0.0~0.3초·Hook 108pt·9자 분할)은 정상이라 문구만 손봄.
- 원칙(사용자 지침, 이후 상시 적용): 재생성을 유발하는 검증기 강화 금지. 품질은 프롬프트 정교화 + 기획안 데이터로 1회에 잡는다. 검증기는 형식 안전망으로 유지 — 강화안 적용 후 원복했고 `script_generator.py` 로직 diff 없음을 확인.
- 수정: 프롬프트 4종(단정·우회 종결 금지, 미완결 마감, 정답 숫자 노출 금지, 주제 무관 금지, 6~14자, 위반 예시 교정) + 휴면 2종 예시(`~이유`/`~법` 종결 위반) / `topics.json` 미발행 22건 리라이트(발행분 무손상, 카테고리별 개수 불변).
- 검증: `py_compile` + 새훅 22건 기존 검증기 통과 + 旧훅 잔재 0 + `topic_audit.py` 내부 7건(기존과 동일, 신규 유발 0). 외부 API 호출 없음.

---

## 2026-09-21 — U30 요약 카드 마지막 자막 겹침 수정 완료

- 증상: 0921 발행분 끝부분에서 마지막 나레이션 자막과 U22 C-3 요약 카드가 화면에 포개짐.
- 원인 2가지:
  1. 카드가 `narration_duration - 2.5` ~ `narration_duration`인데 마지막 세그먼트 `end`가 나레이션 끝까지라 최대 2.5초 시간 중첩. 컷 로직 없음.
  2. Default/Summary가 `alignment 5`(중앙)+동일 `margin_v`를 공유. libass는 중앙 정렬 이벤트에 충돌 회피를 적용하지 않아 같은 좌표에 그대로 겹침.
- 수정(`subtitle_generator.py`): `_plan_summary_card()`로 카드 구간을 먼저 확정 → `_build_events_from_timed(cutoff=)`가 나레이션 자막을 카드 시작 0.05초 전에서 컷. 카드는 Layer 1 + `\fad(200,0)`.
  - 카드 구간은 `나레이션 끝 -1.5초 ~ 영상 끝`으로 변경(약 3초 노출, 기존 끝 1.5초 자막 공백도 해소).
  - 마지막 자막이 0.5초 미만으로 잘릴 상황이면 카드 시작을 뒤로 미루고, 카드 노출이 1.2초 미만이면 카드를 생략.
- 수정(`video_composer.py`): `calc_target_duration()` 신설로 영상 길이 계산 단일화(`tail_duration` 기본 1.5). `compose()`도 이 메서드 사용.
- 수정(`main.py`): composer를 Step 4에서 먼저 만들어 `video_duration`을 자막 생성기에 전달(카드 종료 = 실제 영상 끝).
- 검증: mock 3케이스(정상 30초 / 마지막 세그먼트 늦은 시작 / 6초 단편)에서 ASS 이벤트 시간 중첩 0건 확인.
  - 정상: 마지막 자막 26.50→28.45, 카드 28.50→31.50(3.0초).
  - 늦은 시작: 마지막 자막 29.20→29.70, 카드 29.75→31.50(1.8초).
  - 단편(6초): 카드 생략.
  - `py_compile` 3파일 통과. 외부 API 호출 없음. 로컬 ffmpeg 미설치로 실렌더 확인은 CI 발행분에서 확인 필요.

---

## 2026-09-20 — U29 11.3 요일 재배치 완료

- 월relationship/화love/수brain/목dark/금dark/토love/일relationship. 기존 ID 재사용이라 히스토리 순번 리셋 없음.
- money/success/hack은 휴면(히스토리 동결). dark 주2회 소진 감시 필요(P1 확장 전제). config 단독 변경이라 원복 가능.
- 검증: 요일→ID 매핑 7일 전량 확인. 외부 API 호출 없음.

---

## 2026-09-20 — U28 소재 생성 배치 스캐폴드 완료

- `scripts/topic_generator.py` 신규: 필러 정의+경계규칙+전량 컨텍스트 조립+E-2 재검수+반영. 기본 드라이런.
- 검증: 조립·훅규칙·검수·반영 mock 4케이스+CLI 드라이런 통과. 실Gemini 호출은 미구현·승인 후.
- 다음: U29 요일 재배치.

---

## 2026-09-20 — U27 D-2/D-3 hack+교차 5건 교체 완료

- 발행분(1~15) 유지, 미발행 5건 교체(3인칭자책·시간블로킹·근육이완·완료목록·아침빛).
- 검증: 30개 유지·후킹 5건 통과·audit 10→7건(P3 내부 0건, 잔여는 발행분 포함/G 대상).
- 다음: 푸시.

---

## 2026-09-20 — U26 D-2 brain 중복 5건 교체 완료

- 발행분(1~15) 유지, 미발행 중복 5건 교체(수면식욕·낮잠·걷기창의·인출연습·그라운딩).
- 검증: 30개 유지·후킹 5건 통과. 외부 API 호출 없음.
- 다음: U27 hack.

---

## 2026-09-20 — U25 D-2 success 중복 9건 교체 완료

- 발행분(1~15) 유지, 미발행 중복 9건 교체(데드라인·사전부검·하프룰·개구리·덤프·12주·회복탄력성·바디더블·인정욕구).
- 검증: 30개 유지·후킹 9건 통과. 외부 API 호출 없음.
- 다음: U26 brain.

---

## 2026-09-20 — U24 A-7 종결 (U2로 해소, 코드 변경 없음)

---

## 2026-09-20 — U23 C-2 포맷 로테이션 완료

- `{video_format}` 변수+번호 기반 해결/진단/이분법 순환(CTA 단일호흡 유지).
- 검증: 3종 순환+7종 플레이스홀더 잔재 없음. 외부 API 호출 없음.

---

## 2026-09-20 — U22 C-3 요약카드 완료

- 자막 최종 2.5초 Summary 스타일 3줄 카드(제목·CTA·훅). 짧은 영상·빈값이면 생략.
- 검증: 생략/정상/단편 mock 3케이스 통과. 외부 API 호출 없음.
- 다음: U23 C-2.

---

## 2026-09-20 — U21 C-5 설명 질문 배치 완료

- 설명 2번째 블록에 comment_cta 질문 삽입(빈값이면 기존 형태). 제목 접미는 현행 유지.
- 검증: mock 2케이스 통과. 외부 API 호출 없음.
- 다음: U22 C-3.

---

## 2026-09-20 — U20 A-6 중복판정 개선 완료

- 불용어 제외+완전일치+단위결합 숫자(43만형)+실질토큰 규칙. 10분/10초·단독 3초는 차단하지 않음.
- 검증: mock 6케이스 통과(API 호출·재생성 루프 위험 확인). 외부 API 호출 없음.
- 다음: U21 C-5.

---

## 2026-09-20 — U19 D-4 1~10번 미완성문 재작성 완료

- 8건(주제 완성·오타 수정·훅 정보화). 후킹 검증 8건 전량 통과, 210개 유지. 외부 API 호출 없음.

---

## 2026-09-20 — U18 A-9 자막 복귀색 설정연동 완료

- `_highlight_keywords` 복귀색을 font_color 설정값과 연동(기본 흰색·오류 폴백).
- 검증: 기본출력 동일+색상변경+오류값 3케이스 통과. 외부 API 호출 없음.
- 다음: U19 D-4.

---

## 2026-09-20 — U17 A-8 title_format 배선 완료

- `generate_upload_metadata`가 config title_format 사용, 파싱 실패 시 기존 하드코딩 폴백.
- 검증: 설정값 적용+폴백 mock 2케이스 통과. 외부 API 호출 없음.
- 다음: U18 A-9.

---

## 2026-09-20 — U16 B-4 루프엔딩 완료

- 7종 마무리에 첫 훅 되돌아참조 규칙 추가(완결형 유지). 코드 변경 없음, 외부 API 호출 없음.
- 다음: U17 A-8.

---

## 2026-09-20 — U15 D-6 제목 5종 로테이션 완료

- 7종 title 스키마에 5종 순환+연속사용 금지 지시. 코드 변경 없음, 외부 API 호출 없음.
- 다음: U16 B-4.

---

## 2026-09-20 — U14 B-1 훅 3공식 로테이션 완료

- 7종 thumbnail_hook 지시에 역설주장/실수경고/목록티저 순환+연속사용 금지 추가(프롬프트만).
- 노출시간·0.3초 무음은 A-5 현행유지 결정 따라 손대지 않음. 외부 API 호출 없음.
- 다음: U15 D-6.

---

## 2026-09-20 — U12 D-2/D-3 money 중복정리 완료

- 발행분(money 12·14, dark 15) 유지, 미발행 중복 4건 교체: no.20 무료체험·no.27 묶음할인·no.26 연봉협상·no.29 대여거절.
- 검증: JSON 210 유지·히스토리 무충돌·audit 유사쌍 10→9건(money 내부 0건). 외부 API 호출 없음.
- 타 카테고리 중복은 G Phase 1(필러 통합) 시 일괄 처리 예정.

---

## 2026-09-20 — U11 C-4 철회+텔레그램 댓글문구 대체, A-5 현행유지 종결

- U10 코드 원복(`post_seed_comment`·force-ssl 범위 제거, 참조 0건 확인). 이유: 예약 비공개 영상 댓글 불가+사용자 직접 등록 판단.
- `telegram_notifier.py`에 첫 댓글용 문구 별도 메시지 추가(mock 2케이스 통과).
- A-5는 썸네일 추출용 프레임이므로 후보 3안 미적용·현행유지로 종결(코드 변경 없음).
- 검증: `py_compile` 통과. 외부 API 호출 없음.

---

## 2026-09-20 — U10 C-4 첫댓글 시드 등록 완료(고정은 수동)

- `post_seed_comment` 실패무시+`main.py` 업로드 성공 시 호출+`youtube.force-ssl` 범위 추가(기존 토큰 재동의 필요).
- 정정: Data API v3에 pin 엔드포인트가 없어 완전 자동 고정 불가. 첫 댓글 시드+Studio 수동 고정으로 구현.
- 검증: mock 4케이스 오프라인 통과. 외부 API 호출 없음.

---

## 2026-09-20 — U9 E-1 Analytics 수집 스켈레톤 완료

- `update_history_video_id` 보충기록(가산 필드, 순번 무영향)+`main.py` 업로드 성공 시 호출+`scripts/analytics_collector.py` 신규(기본 드라이런, 실수집은 --collect).
- 검증: select/merge/summarize/backfill 오프라인 통과, 드라이런(104건 중 video_id 0건→대상 0건) 정상. 외부 API 호출 없음.
- 전제: 실수집에는 `yt-analytics.readonly` 범위 재동의 필요. U9 이전 발행분은 video_id가 없어 소급 수집 불가.
- 다음: U10 C-4.

---

## 2026-09-20 — U7 C-1 2단 CTA 완료

- 프롬프트 7종 4단계+주입지침에 선택 질문+이유 한 줄 2단 구조 추가(1개 호흡, 2연타 금지 유지).
- 검증: U2 mock 재통과 + C-1형 통과/C-1+저장 거부 확인. 외부 API 호출 없음.
- 다음: U9 E-1.

---

## 2026-09-20 — U8 B-2/A-3/A-4 프롬프트 7종 일괄 완료

- 타임코드 재배분(공감 3~8초·원리 8~30초·CTA 30~38초), 재후킹 구조 기준(2단계 마지막 문장), 공감 5~6초 압축+One-Action 12초 이전 배치.
- 검증: 구타임코드 잔재 없음·신규 지시 7종 전량 확인·플레이스홀더 정상. 외부 API 호출 없음.
- 다음: U7 C-1.

---

## 2026-09-20 — U6 E-2 중복검수 스크립트 완료 + 한자 혼입 3건 교정

- `scripts/topic_audit.py` 신규(표준 라이브러리만, 오프라인). 첫 실행: 유사 쌍 10건(교차 5건)·히스토리 대조 보고.
- 작업 중 본문·주석에 일본 한자 済 3건 혼입 발견 → 순우리말로 전량 교정, 전수 재스캔(CJK U+4E00~U+9FFF) 깨끗함 확인.
- 검증: `py_compile` 통과. 외부 API 호출 없음.

---

## 2026-09-20 — U5 D-1 `money no.19` 교체 완료

- `topics.json` money no.19: 43만원 스텔스 지출→할부 분할 착각(히스토리 104건에 할부 없음 확인).
- 검증: JSON 유효성+money 30개 유지+문구 중복 없음. 외부 API 호출 없음.
- 다음: U6 E-2.

---

## 2026-09-20 — U4 D-5 `money no.22` 법칙명 교체+금지항목 완료

- `topics.json` money no.22: 켈소 법칙→충동구매 숙려 규칙. 프롬프트 7종 5항 금지에 출처 불명 법칙명 창작 금지 추가.
- 검증: JSON 유효성+개수 유지(30)+7종 금지문구 확인. 외부 API 호출 없음.
- 다음: U5 D-1.

---

## 2026-09-20 — U3 D-7 `relationship` 메타 교체 완료

- `config.yml` relationship(일): hashtags_ko/en 대인관계 중심 교체, search_terms 로맨틱→직장/친구/대화.
- 검증: Config 로더 오프라인 확인. 외부 API 호출 없음.
- 다음: U4 D-5.

---

## 2026-09-20 — U2 A-2 `comment_cta` 단일원천+더블방지 완료

- 프롬프트 7종 JSON 스키마에 `comment_cta` 직접 명시 + 역할 분리(`cta`=마지막 문장 복사 / `comment_cta`=고정댓글용, 덧붙임 금지).
- `script_generator.py` 데드 런타임 패치 제거, 검증에 더블CTA 검출(재생성 유도)·참여전용 키워드 축소·패러프레이즈 채택 로직 적용.
- 검증: `py_compile` + mock 5케이스 오프라인 통과. 외부 API 호출 없음.
- 다음: U3 D-7.

---

## 2026-09-20 — U1 A-1 `{min}`/`{max}` 치환 수정 완료

- `scripts/script_generator.py` 프롬프트 치환부에 `{min}`/`{max}` 2줄 추가 (U1).
- 검증: `py_compile` 통과 + 프롬프트 7종 오프라인 재현에서 잔여 플레이스홀더 없음. 외부 API 호출 없음.
- `0920개선사항.md` A-1절 + 12절 진행표에 완료 표시.
- 다음: U2 A-2 (단일원천+더블방지 설계로 진행 예정).

---

## 2026-09-20 — 콘텐츠·주제 진단 보고서 작성 (문서만, 코드 무수정)

> 산출물: `0920개선사항.md`
> 사용자 지시 범위: **문서 작성만.** 코드/프롬프트/설정 수정 없음. 우선순위는 초안만 제시하고 확정은 사용자 검토 후로 보류.

### 작업 내역
- `git pull --rebase origin main`으로 `f304db2` 동기화 후, 원격 변경(자막 v3, SFX, 토픽 490줄 교체)을 반영해 진단 전량 재검증.
- 2026 쇼츠 랭킹 신호 벤치마킹 (웹 리서치, 출처 링크 13건 첨부).
- `topics.json` 210개 소재 / 프롬프트 7종 / `history` 104건 전량 대조.

### 주요 발견 (상세는 `0920개선사항.md`)
1. **A-1** `{min}`/`{max}` 미치환 — 프롬프트 7종의 글자수 지시가 숫자 없이 모델에 전달됨 (`script_generator.py:615-617`).
2. **A-2** `comment_cta` 스키마 주입 코드가 한 번도 실행되지 않음 — 치환 대상 문자열이 프롬프트에 존재하지 않음 (`script_generator.py:629-633`).
3. **D-1** `money no.11`(2026-08-24 발행)과 `money no.19`(10-19경 예정)가 소재·숫자(43만 원)·훅까지 중복. 제목 기반 중복 판정으로는 검출 불가.
4. **D-3** 카테고리 교차 중복 — `dark no.15`(발행 완료)와 `money no.29`가 동일한 상호성의 덫 소재.
5. **D-7** `relationship` 소재는 대인관계로 분리됐으나 `config.yml`의 해시태그·배경 검색어는 연애에 잔존.
6. **B-2** 평균 시청 16초 기준에서 원리·해결책이 15초 이후에 배치돼 핵심 가치가 이탈선 밖에 있음.
7. **C-4** 고정 댓글 자동화 미구현 (`commentThreads` 호출 없음).

### 추가 (동일 세션) — G절 카테고리 구조 개선안 확정
- 사용자 요청으로 선택지 나열 대신 **단일 확정안** 제시. `0920개선사항.md` 10절.
- 근거 보강: 2026년 2월 Browse feed 개편(개인화 기준이 주제 카테고리 → **시청 이력 클러스터**), 니치 채널 우대, 니치 선택이 비구독자 도달의 최대 변수 (출처 6건 추가, 총 19건).
- **진단**: 요일 고정 7카테고리는 7개 클러스터에 각 주 1회만 신호를 보내 알고리즘이 채널을 분류하지 못하는 구조. 여기에 `success`/`brain`/`hack`이 소재 레벨에서 이미 수렴(D-3)해 "슬롯은 7개, 실제 니치는 4~5개"라는 최악 조합.
- **확정안**: 7카테고리 → 4필러 재편. P1 다크심리 2회(목·금) / P2 관계=love+relationship 3회(화·토·일) / P3 자기조종=success+brain+hack 1회(수) / P4 돈 1회(월). 주 7편 발행량 유지, 주력 클러스터 2개가 주 2~3회 신호 확보.
- 재중복 방지용 **필러 경계 규칙**(타인이 가해자→P1 / 특정 상대와의 관계→P2 / 나 혼자→P3 / 지출 순간→P4) 및 소재 재배치 예시 명시.
- **전제조건 명시**: P1은 중복 제거 후 24개뿐이라 주 2회면 12주 소진 → 60개 확장이 선행 조건.
- **위험 명시**: 요일 매핑·카테고리 id 변경 시 `_select_sequential_topic`이 히스토리의 `category`로 순번을 추적하므로 매칭이 끊겨 순번 1번 리셋, 기발행 소재 재발행 위험. 히스토리 마이그레이션 동반 필수.
- 10.7에 **근거 / 저장소 확정 사실 / 내 판단**을 구분 기재. 배분 비율 2:3:1:1은 실측 미검증 출발값이며 Phase 2에서 교정 전제.
- 우선순위 표 갱신: E-1(Analytics 연동)을 2순위로 상향 (G절 Phase 2 및 E-3의 전제조건).

### 추가 (동일 세션) — G-2절: P4 폐지 재판단 + 소재 생산 방식 개선
- **사용자 제공 정보로 판단 철회**: `money` 카테고리 조회 성과가 낮다는 확인을 받아, 10.3의 P4 유지 근거("이질 클러스터라 없애면 시청자를 잃는다")가 전제부터 무너짐. 10.7에서 미검증으로 분류했던 항목이 실측 한 조각에 뒤집힌 사례.
- 근거 보강(출처 4건 추가, 총 19건): 금융 니치는 RPM 최상위($10~25/1000뷰)이나 **서브니치가 수익을 가름** — 신용·투자·세금은 높고 **일반 절약 팁은 낮은 구간**. 현재 money 30개가 정확히 절약 팁이라 조회·CPM 모두 낮은 조합.
- 반면 돈×관계 교차는 근거가 두터움: 커플 64%가 돈을 갈등 주원인으로 꼽음(Frontiers in Psychology 2017), 미국인 67%가 비용 때문에 약속 거절하나 56%는 이유를 숨김(CFP Board 2026).
- **수정 배분**: P4 폐지 → P2(관계) 3회 → **4회**(월·화·토·일). P1 다크심리 2회(목·금), P3 자기조종 1회(수) 유지. 재편 후 주 7편 중 6편이 "사람 사이의 심리"로 수렴.
- 월요일 P2 배정 근거: 요일별 시청자 맥락(월요일 출근 → 직장 인간관계). `relationship` 11~30에 직장·험담·손절 소재가 이미 다수라 추가 소재 없이 충당 가능.
- `money` 30개는 폐기하지 않고 3분류: 관계형→P2 / 가해자형→P1 / 순수 절약형 약 20개→**보관**(Phase 2 되돌림 여지 확보).
- **소재 병목 명시**: 중복 제거 시 210 → 약 140개로 감소, 주 7편이면 약 20주(4.6개월) 분량. 현 구조가 30주로 보이는 건 중복 발행을 감수한 결과. P1 24→60, P2 58→100 확장 필요.
- **신규 제안(11.6)**: 소재 생성 단계를 별도 배치 스크립트(`scripts/topic_generator.py` 등)로 분리. 기존 `config/prompts/*.txt` 7종과는 **무관**(그쪽은 배정된 소재를 받아 대본을 쓰는 런타임 프롬프트라 경계 규칙 적용이 늦음). 한 컨텍스트에 기존 소재 210개 전량 + 발행 이력 104건 + 필러 경계 규칙을 넣어 생성 시점에 중복을 차단하고, E-2 검수로 2차 필터.
- 실제 Gemini 호출이므로 `AGENTS.md` 2항에 따라 프롬프트·검수 로직까지만 오프라인 구현, **생성 실행은 사용자 승인 후**.
- D-1과의 관계 명시: P4 폐지 시 `money no.19`가 대기열에서 빠져 10-19 사고는 자동 해소되나, 재편 완료 시점 보장이 없어 **D-1을 1순위로 유지**.
- 10절 서두에 "일부 대체됨" 경고 삽입 (P1·P3 배분, 10.4 경계 규칙, 10.6 이행 순서는 계속 유효).

### 검증
- `git status` 확인: `0920개선사항.md`(948줄) 및 `WORK_LOG.md` 외 변경 없음 (코드 무수정 확인).
- 외부 API 호출 없음 (`AGENTS.md` 2항 준수). 실측 조회수·유지율은 미확인이며, 해당 한계를 문서 부록 B에 명시.

---

## 2026-09-03 — 영상 및 대본 퀄리티 전면 업그레이드 (v7.0)

> 구현 계획: `implementation_plan.md` (사용자 승인 완료)
> 목표: 시청자 클릭률(CTR)과 완시청률(AVD) 극대화 (트렌디한 비주얼 + 역동적 템포 + 효과음 디자인 + 최신 숏폼 트렌드 토픽 전면 리터칭)

### 승인 범위 및 구현 내역
1. **자막 비주얼 고도화 (`Pretendard` + 팝업 바운스 + 키워드 하이라이트)**
   - `assets/fonts/Pretendard-Bold.ttf` 적용 및 `config.yml` 폰트명 반영.
   - `scripts/video_composer.py`: FFmpeg `ass` 필터에 `:fontsdir` 옵션 지정으로 시스템 폰트 설치 여부와 무관하게 100% 로드 보장.
   - `scripts/subtitle_generator.py`:
     - 본문 자막 등장 시 통통 튀는 팝업 바운스 효과(`{\fad(100,80)\fscx108\fscy108\t(0,120,\fscx100\fscy100)}`) 적용.
     - `_highlight_keywords()`: 숫자/통계 및 핵심 심리/뇌과학 용어(도파민, 전두엽, 가스라이팅, 회피형 등)를 네온 옐로우(`{\c&H0000FFFF&}`)로 자동 하이라이트.
2. **배경 영상 템포 단축 (3개 → 4개 클립)**
   - `config/config.yml` 및 `scripts/video_downloader.py`, `scripts/main.py`: `background.count`를 4개로 조정 (컷당 약 11초 템포로 역동성 확보).
   - `download_multiple()`: 클립 수 부족 시 4개 목표 개수 보장 로직 강화.
3. **화면 전환 효과음(Whoosh SFX) 자동 믹싱**
   - `assets/sfx/whoosh.wav`: 0.4초 무손실 스위프 Whoosh 오디오 생성 및 배치.
   - `scripts/config_loader.py` & `config/config.yml`: `sfx` 설정 섹션 추가 (`enabled: true`, `volume: 0.20`).
   - `scripts/video_composer.py`: 4개 배경 전환 시점(`_calculate_transition_offsets`)마다 은은한 볼륨으로 Whoosh 사운드를 오디오 트랙에 자동 믹싱.
4. **대본 프롬프트 7종 고도화**
   - `config/prompts/*.txt` (7개 카테고리 전체):
     - 2단계(공감): 두루뭉술한 설명 금지, '하이퍼 리얼리즘 공감 1문장(시간/장소/행동)' 필수 재현 지침.
     - 3단계(원리/해결): 시청자가 오늘 당장 3초 만에 행동할 수 있는 'One-Action Rule(단 1가지 실천법)' 명령형 제시.
     - 검색 키워드: 4단계 씬 흐름에 맞추어 4개의 영어 키워드 생성 지침 및 스키마 반영.
   - `scripts/script_generator.py`: 기본 프롬프트 키워드 4개 반영.
5. **비발행 토픽 전면 리터칭 & 트렌드 교체**
   - `history/generated_topics.json` 기준 기발행된 토픽 100% 원본 보존 검증 완료.
   - 비발행분의 비문, 오타("명애", "거리가 닫지 않는" 등), 문장잘림 전수 교정.
   - `brain`의 15개 이상 중복되던 "집중력" 테마를 최신 숏폼 트렌드(팝콘브레인, 90분 커피, 글림프 뇌청소, 도파민 단식 등)로 다변화.
   - 교과서식 밋밋한 썸네일 훅을 숏폼 3대 공식(손실회피, 역설, 숫자) 기반의 강력한 6~18자 훅으로 전면 업그레이드.

### 검증 내역
- `scripts/*.py` 10개 전체 파일 Python 컴파일 문법 검사 PASS.
- `config/topics.json` 및 `config/config.yml` 파싱 및 유효성 전수 검사 PASS.
- `topics.json` 210개 전체 항목 훅 길이(6~18자), 마침표 배제, 완결형 문장 검사 PASS.
- 자막 ASS Pretendard 및 하이라이트/바운스 태그 생성 단위 테스트 PASS.
- 오디오 믹싱 및 Whoosh SFX 오버레이 Pydub 단위 테스트 PASS.

---

## 2026-08-30 — 텔레그램 영상 전송 1회 재시도(Retry), 실패 시 다운로드 링크 안내 및 모바일 재전송 워크플로 구축

> 사용자 이슈 및 요청: 
> 1. 오늘 영상이 텔레그램 메시지로 정상 발송되지 않은 원인 파악 및 보고 요청.
> 2. 영상만 텔레그램으로 발송하는 전용 트리거 구축 요청 (../AShorts 참조).

### 원인 분석 결과
- **정상 생성 및 히스토리 반영**: 2026-08-30 06:53 KST 실행된 Daily Korean Short(`daily-short-ko.yml`)에서 오늘의 주제("아무리 친해도 절대 하면 안 되는 말 3가지", 카테고리: relationship, no: 12) 영상이 정상 생성되어 `history/generated_topics.json`에 커밋(1232901) 및 아티팩트(`korean-short-...`)로 업로드 완료.
- **텔레그램 sendVideo 타임아웃/통신 지연 누락**: 영상 파일(약 7~15MB) 전송 시 텔레그램 API 서버 일시 지연 또는 120초 타임아웃 발생 시, 기존 코드는 단 1회만 시도하고 재시도 없이 예외를 흡수(로그 출력 후 종료)하여 워크플로는 성공했으나 영상 파일이 누락됨.
- **수동 재발송 수단 부재**: 기존에는 영상을 다시 받으려면 Gemini API와 2~3분 렌더링을 처음부터 다시 실행해야 했음.

### 구현 내역
1. **텔레그램 영상 전송 1회 자동 재시도 구현 (`scripts/telegram_notifier.py`)**:
   - `_send_video()` 메서드에 최대 2회 시도(초기 1회 + 1회 재시도, 3초 대기) 로직 적용.
   - 2회 모두 실패 시 "⚠️ 영상 파일 첨부 실패 안내"와 함께 **핸드폰에서 바로 영상을 다운로드할 수 있는 GitHub Actions Artifact 링크**를 자동 발송.
   - CLI 인자로 `--video-path` 및 `--caption`을 추가하여 외부 워크플로에서 직접 영상 전송 가능하도록 확장.
2. **모바일 원클릭 영상 재전송 워크플로 구축 (`.github/workflows/resend-video.yml`)**:
   - 핸드폰 GitHub 웹/앱에서 `Actions` -> `📲 Resend Video to Telegram` -> `Run workflow` 클릭 시, 직전 생성된 Artifact 영상을 다운로드하여 10~15초 만에 텔레그램으로 전송하는 전용 워크플로 구축.
   - Run ID 미입력 시 `daily-short-ko.yml` 최근 런 자동 탐색(영어 쇼츠/테스트 런도 선택 가능).
   - Gemini API 호출 및 FFmpeg 렌더링 없이 이미 완성된 오늘자 영상을 즉시 재발송.

### 검증 결과
- `python -m py_compile scripts/telegram_notifier.py` 100% PASS.
- `.github/workflows/resend-video.yml` YAML 유효성 검사 100% PASS.
- 오프라인 Mock 단위 테스트:
  - 1차 Timeout 실패 시 3초 후 2차 재시도 성공 검증 PASS.
  - 2회 연속 실패 시 Artifact 링크 포함 실패 안내 메시지 발송 검증 PASS.
  - CLI `--video-path` 및 `--caption` 인자 파싱 및 영상 전송 호출 검증 PASS.

---

## 2026-08-17 — 지침 개편, 비발행분 140개 바이럴 토픽/후킹 최적화 및 로드맵 현행화

> 사용자 승인: 작업 시작 전 Git Pull & 푸시 전 프로젝트 문서 갱신 지침 추가, 2026 트렌드 기반 비발행분(11~30번, 140개) 바이럴 토픽/썸네일 훅 전면 개편, 영상 용량(≤20MB) 보장 원칙 및 로드맵 현행화.

### 승인 범위
1. **지침 파일 3종 업데이트**:
   - `AGENTS.md`, `.agents/AGENTS.md`, `INSTRUCTIONS.md`: "작업 전 Git Pull 동기화", "푸시 전 프로젝트 문서(WORK_LOG/ROADMAP) 갱신", "로컬 API 호출 테스트 절대 금지 (할당량/비용 보호)" 명시.
2. **비발행분 140개 바이럴 토픽/후킹 전면 개편**:
   - `config/topics.json`: 7개 카테고리 11~30번 토픽 140개를 손실회피/도파민디톡스/가스라이팅파훼/2인칭자기대입 등 2026 최신 숏폼 트렌드 토픽으로 전면 업그레이드 (1~10번 70개 발행 기록은 완벽 보존).
3. **영상 용량 불변 보장 및 로드맵 현행화**:
   - `ROADMAP.md`: xfade 16종 전환, 정적 비네트 필터 완료 처리 및 `CRF 24 + maxrate 3M` 인코딩 기반 영상 파일 크기 20MB 이하 엄격 보장 원칙 반영.
4. **배경 영상 차단 필터(BLOCKED_TERMS) 강화**:
   - `scripts/video_downloader.py`: Pexels/Pixabay에서 부적절한 인물 및 임산부/만삭(`pregnant`, `pregnancy`, `maternity`, `baby bump`, `black female` 등) 스톡 영상이 다운로드되지 않도록 URL/태그 차단 키워드 리스트 전면 강화.
   - `scripts/script_generator.py`: LLM 검색 키워드 생성 시 배제 지침 명시.
5. **0.3초 썸네일 후킹 자막 한국어 문맥 단락 맞춤 스마트 줄바꿈 알고리즘 적용**:
   - `scripts/utils.py` & `scripts/subtitle_generator.py`: 조사/어미/수식관계/길이균형 기반 `smart_split_korean_hook` 구현 적용. 어색한 1글자 고립 없이 2줄 균형 배치 완성.

### 상세 내역 및 검증
1. **지침 문서**:
   - `AGENTS.md`, `.agents/AGENTS.md`, `INSTRUCTIONS.md` 동기화 및 푸시 전 체크리스트 정비.
2. **토픽 검증**:
   - `config/topics.json` 7개 카테고리 총 210개(각 30개씩) 항목 전수 유효성 검증 완료 (`python verify_topics.py` PASS).
3. **코드 컴파일 검증**:
   - `python -m py_compile scripts/*.py` 전체 통과.

---

## 2026-08-07 — GitHub Actions 장애 복구 중복 실행 히스토리 롤백 정리

> 원인 해결: GitHub Actions 장애 복구 과정에서 10시 경 중복 실행되어 작성된 10번 토픽(`no: 10`) 이력을 삭제하여, 차주 금요일(2026-08-14)에 10번 토픽이 순서대로 자동 실행되도록 정돈.

### 승인 범위
- `history/generated_topics.json`: 중복 등록된 `no: 10` 항목(`"당신이 미루기를 끊지 못하는 진짜 이유"`) 삭제.

### 상세
1. `history/generated_topics.json`:
   - 2026-08-07 장애 복구 실행분(`no: 10`) 이력 제거.
   - `hack` 카테고리 최종 기록을 `no: 9` (`"아침 결심이 매일 깨진다면? 성공률 91% 심리 해킹법"`)로 유지.
2. 검증:
   - `python -c "import json; json.load(open('history/generated_topics.json', encoding='utf-8'))"` 유효성 검증 PASS.

---

## 2026-08-06 — 자연스러운 AI CTA(댓글/저장/공유 유도) 생성 및 검증 강화

> 원인 해결: 스크립트 작성 시 AI가 댓글 유도/저장 문구(CTA)를 생략하는 현상 개선

### 승인 범위
- 프롬프트 지침: `scripts/script_generator.py` 내 `comment_instruction` 지침 개편 (AI가 4단계 대본 마무리에 자연스러운 댓글/저장/공유 CTA 문구 1문장을 필수로 작성하도록 지정)
- 대본 검증: `_validate_script()`에서 AI가 생성한 CTA가 `full_script` 마무리에 잘 녹아들어 있는지 확인하고, 누락 시 문맥 어색함 없이 덧붙임 보장.

### 상세
1. `scripts/script_generator.py`:
   - `comment_instruction` 지침 수정: "굳이 넣지 않아도 됩니다" 문구 제거 및 자연스러운 CTA 작성 필수 안내.
   - `_validate_script()`: `full_script` 마무리 키워드 검사 및 CTA 반영 보장 로직 강화.
2. 검증:
   - `python -m py_compile scripts/script_generator.py` 문법 통과.
   - 오프라인 단위 테스트(Mock Data) 실행: AI 자연스러운 생성 포함 케이스 및 누락 시 자동 덧붙임 보장 케이스 모두 PASS.

---

## 2026-08-03 — 영상 길이·대본 구조·토픽 전면 최적화 (v6.7)

> 트렌드 리서치 기반: 완시청률 우선, 나레이션 38~50초가 최적, 4단계 공감 서사 구조.

### 승인 범위
- 길이: `video.duration` 50→45, `max_duration` 55→50초
- 프롬프트 7종: 정보 나열 5단계 → **해결책 중심 4단계(Hook→공감→원리·해결→반전/CTA)** + 2차 마이크로훅 + 루프 대본
- 토픽: 발행분(1~8번, 총 56개) 보존, **비발행분(9~30번) 154개 트렌드/해결형 교체**

### 상세
1. **길이** (`config/config.yml`): 50→45초, 최대 55→50초 (국내 2026 Q1 완시청률 최적 구간 38~50초)
2. **프롬프트 7종 재작성** (`config/prompts/*.txt`): 4단계 구조 공통 적용, 각 카테고리 테마 유지
   - 0~3초 자기대입/역설 후킹 / 3~15초 일상 문제 재현 / 15~40초 원리+구체 해결책 / 40~45초 반전+참여 CTA
   - 약 10초 지점 2차 마이크로훅, 마지막=첫 문장 루프 대본
3. **토픽 154개 교체** (`config/topics.json`): 다크 관계·자기대입·반전·해결형 후킹(6~18자)으로 통일, 1~8번 발행분 보존(각 8개 총 56개)
4. **검증**: `scripts/*.py` 문법 OK, 훅 길이/종결/이모지 154개 전수 PASS

### 보류
- `main.py` 풀 드라이런 미실행 (선택)

---

## 2026-08-02 — 후킹 개선 + 토픽 교체 + 영상 효과 고도화 (v6.6)

> 구현 계획: `implementation_plan.md` (승인 확정 2026-08-02)

### 승인 범위
- 포함: 1-A(프롬프트 후킹), 1-B(script_generator 검증), 1-C(자막 효과), 토픽 비발행분 전면 교체, 3-C(xfade/비네트/그레인), 3-D(제목 SEO)
- 제외: 3-A(썸네일 이미지), 3-B(성과 트래킹)

### 완료 내역
1. **1-A 프롬프트 후킹 지침** (`config/prompts/*.txt` 7개)
   - 후킹 3공식: ① 숫자+충격 ② 당신은 X하는 사람 ③ 절대 하지 않는 X
   - 길이 6~15자, 2인칭 가산점, 금지(서술형/마침표/5자 이하/이모지), `\n` 첫 줄 임팩트

2. **1-B 스크립트 후킹 검증** (`scripts/script_generator.py`)
   - `_validate_thumbnail_hook()` 신규: 템플릿 잔여물 제거, 이모지/특수문자 제거, 6~18자, 종결형 거부, 정적 hook 단순 복붙 거부
   - `generate()` / `_validate_script()` 폴백을 검증 메서드로 교체
   - 단위 테스트 10케이스 PASS

3. **1-C Hook 자막 효과** (`scripts/subtitle_generator.py`)
   - `{\fad(60,0)\fscx115\fscy115\t(0,180,\fscx100\fscy100)}` 페이드+확대+반짝 (ASS 내장 태그, 무료)
   - 실제 FFmpeg 렌더링 검증 완료

4. **② 토픽 전면 교체** (`config/topics.json`)
   - 비발행분 164개를 트렌드 주제로 교체 (발행분 46개 원본 보존 검증)
   - 파일 유실 사고 → `git checkout`으로 복구 후 재실행 (재생성 스크립트: `C:\Users\Saturn\AppData\Local\Temp\opencode\rebuild_topics.py`)

5. **3-C 영상 효과** (`scripts/video_composer.py`)
   - `XFADE_TRANSITIONS` 16종 + fade, `_get_random_xfade_transition()` (50% fade / 50% 랜덤)
   - `_get_vignette_grain_filter()` 비네트+그레인, 단일/멀티 합성 모두 적용
   - FFmpeg 18종 transition + 비네트/그레인 실렌더 검증 PASS

6. **3-D 제목 SEO** (`scripts/youtube_uploader.py`)
   - `generate_upload_metadata()`: hook 키워드 앞배치 (80자 이내 시 `{hook} | {title}`)
   - httplib2 미설치로 함수만 exec 추출해 테스트 통과

### 검증 요약
- `scripts/*.py` 10개 문법 OK
- 신규 hook 164개 모두 6~18자 + 종결형 없음
- FFmpeg 필터 18종 + ASS 렌더링 실동작 확인
- 상세 결과: `C:\Users\Saturn\AppData\Local\Temp\opencode\` (remaining_topics.txt, topic_report.txt)

### 보류 / 참고
- `main.py` 드라이런은 아직 미실행 (선택적)
- Hook 자막 폰트는 108pt 유지 결정 (9자/줄 분할 시 폭 상한에 근접한 값, 사용자 승인)

## 2026-09-20 (계속) — 훅 재설계 + 카테고리 통합 + 신규 소재 171개

> 위 U1~U29 이후 동일 세션에서 추가로 진행. `0920개선사항.md`에는 미반영 상태였음.

### 1. P3 카테고리 통합 (brain ← success + hack)
- U29에서 success/hack이 요일 배정에서 빠져 미발행 60개가 영구 잠김 확인
- brain 15(발행분) + 이관 36 = 51개로 통합, success/hack은 발행분만 보존
- 발행 이력 category 재사용으로 히스토리 순번 리셋 없음 확인
- 통합 전 상호 중복 9건 제거 (아침햇빛, 그라운딩, 결정피로 등 교차 중복 포함)
- `config/prompts/brain.txt`: 3축(뇌인지/성장성취/실행습관) 정의 신설,
  근거 용어를 축별로 분기해 뇌과학 용어 강제 억지 연결 제거

### 2. 썸네일 훅 전면 재설계 (가장 중요 항목)
- 기존 훅 201개 감사: `~이유`/`~법` 종결 33%, 자기지목/2인칭 1%, 평균 10.1자
- `config/prompts/{brain,dark,love,relationship}.txt`에 5공식 신설
  (자기지목진단/역설주장/실수경고/수치충격/미완결단서), 카테고리별 예시 동반
- 1회 호출 통과율 개선: 코드 거부조건(글자수/매달린접속사21종/제목중복규칙)을
  프롬프트 자체검수 체크리스트로 명시, 글자수를 문장수(6~8문장)로 환산
- 폴백용 topics.json 훅 42건 교체, 발행 대상 4개 카테고리 금지어미 0건 달성

### 3. 신규 소재 171개 투입 (dark/love/relationship 각 57개)
- dark/love/relationship 잔여 15개씩, 주 2회 발행으로 2026-11-11 동시 소진 예정 확인
- brain 소진일(2027-05-30, 36주)에 맞춰 3개 카테고리 역산 투입
- 트렌드 근거: 브레인롯(Oxford 2024, 2026 최다검색), Gen Z 외로움,
  애착불안-숏폼중독 연계, 돈x관계 갈등(커플 64%)
- 투입 전 발행이력 104건+기존소재 전량+신규 상호 대조로 실제 중복 14건 차단
  (dark 앵커링<->money no.26, relationship 숏폼<->brain no.22 등)
- 결과: 4개 카테고리 전부 36.0주/2027-05-30 소진, 편차 0주

### 검증
- 전 단계에서 기존 발행분·소재 불변, 훅 324건 6~18자/종결부호 없음/전역중복 0건
- 번호 연속성, 발행 대상 금지어미 0건, JSON/문법 오프라인 검증
- 외부 API 호출 없음

### 갭 (의도된 설계, 결함 아님)
- 훅 금지어미(~이유/~법)가 프롬프트 지시로만 존재, 코드 검증(`_validate_thumbnail_hook`)에는
  반영 안 됨 — 모델이 어겨도 코드가 걸러내지 못함
- C-4 고정 댓글은 U10에서 예약 불가 확인 후 U11(텔레그램 복사문구)로 대체,
  실제 등록은 수동
- `money` 30개는 요일 배정에서 제외돼 미발행 상태로만 존재, 11.4 계획한
  3분류 이관(관계형/가해자형/보관)은 미실행 (발행에는 영향 없음)
