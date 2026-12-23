/**
 * AutoShorts Scheduler Worker
 *
 * 역할
 *  - Cloudflare Cron이 정해진 시각에 깨어나 GitHub Actions `workflow_dispatch`를 호출한다.
 *  - GitHub `schedule`은 6~15시간 지연되므로 4개 저장소에서 모두 제거했다.
 *  - 발행(예약 게시) 로직은 기존 워크플로가 그대로 담당한다. 이 Worker는 "언제 시작할지"만 정한다.
 *
 * 엔드포인트 (TEST_TOKEN 필요)
 *  - GET /health               : 설정 상태 확인 (시크릿 값은 절대 노출하지 않음)
 *  - GET /test?target=<key>    : `ping=true`로 dispatch → 본 작업 skip, 외부 API 호출 0회
 *  - GET /run?target=<key>     : 실제 실행 dispatch (본 작업 수행)
 *
 * target key: autoshorts | ir-auto | performance | autoblog | ashorts
 *
 * 주의
 *  - `/test`는 각 워크플로에 `ping` 입력과 `ping` 잡이 추가된 뒤에만 안전하다.
 *    (ping 입력이 없으면 GitHub이 422를 반환하거나, 실제 작업이 실행될 수 있다.)
 *  - Cloudflare 크론은 요일이 1=일요일 … 7=토요일이다. (일반 크론의 6=토요일과 다름)
 *    혼동 방지를 위해 요일은 SAT/MON 같은 3글자 표기를 쓴다.
 */

const GITHUB_API = "https://api.github.com";
const MAX_ATTEMPTS = 3;
const RETRY_BASE_MS = 1500;

/** UTC cron → 대상 워크플로 (Cloudflare 크론은 UTC 기준) */
const TARGETS = {
  // 09:00 KST — AutoShorts 일일 (한국어)
  "0 0 * * *": {
    key: "autoshorts",
    label: "AutoShorts 일일 (한국어)",
    kst: "매일 09:00",
    repo: "GoldSH69/AutoShorts",
    workflow: "daily-short-ko.yml",
    scheduled: true,
  },
  // 09:30 KST — IR-Auto 일일 (한국어)
  "30 0 * * *": {
    key: "ir-auto",
    label: "IR-Auto 일일 (한국어)",
    kst: "매일 09:30",
    repo: "GoldSH69/IR-Auto",
    workflow: "daily-short-ko.yml",
    scheduled: true,
  },
  // 토 11:00 KST — AutoShorts 월간 성과(통계)
  "0 2 * * SAT": {
    key: "performance",
    label: "AutoShorts 월간 성과(통계)",
    kst: "토요일 11:00",
    repo: "GoldSH69/AutoShorts",
    workflow: "performance-monthly.yml",
    scheduled: true,
  },
  // 08:30 KST — AutoBlog 일일 (UTC 23:30 = KST 익일 08:30). 외부 호출은 수동 실행과 구분한다.
  "30 23 * * *": {
    key: "autoblog",
    label: "AutoBlog 일일",
    kst: "매일 08:30",
    repo: "GoldSH69/autoblog",
    workflow: "daily-publish.yml",
    scheduled: true,
    cronInputs: { scheduled: "true" },
  },
};

/** 자동 크론이 없고 수동(/run, /test)으로만 실행하는 대상 */
const MANUAL_TARGETS = {
  ashorts: {
    key: "ashorts",
    label: "AShorts 일일 (영어) — 자동 중지, 수동 전용",
    kst: "매일 10:00 (중지됨)",
    repo: "GoldSH69/AShorts",
    workflow: "daily-short-en.yml",
    scheduled: false,
  },
};

/** 표준 크론 표기(6=토)를 쓰던 구버전 표기 호환용 */
const CRON_ALIASES = {
  "0 2 * * 6": "0 2 * * SAT",
  "0 2 * * 7": "0 2 * * SAT",
};

function resolveCron(cron) {
  return CRON_ALIASES[cron] ?? cron;
}

const TARGETS_BY_KEY = Object.fromEntries(
  [
    ...Object.entries(TARGETS).map(([cron, target]) => [target.key, { cron, ...target }]),
    ...Object.entries(MANUAL_TARGETS).map(([key, target]) => [key, { cron: null, ...target }]),
  ]
);

function log(level, message, extra = {}) {
  const line = JSON.stringify({ level, message, at: new Date().toISOString(), ...extra });
  if (level === "error") console.error(line);
  else console.log(line);
}

function sleep(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

function json(data, status = 200) {
  return new Response(JSON.stringify(data, null, 2), {
    status,
    headers: { "content-type": "application/json; charset=utf-8" },
  });
}

/** 타이밍 공격을 줄이기 위한 단순 상수 시간 비교 */
function safeEqual(a, b) {
  if (typeof a !== "string" || typeof b !== "string" || a.length !== b.length) return false;
  let diff = 0;
  for (let i = 0; i < a.length; i += 1) diff |= a.charCodeAt(i) ^ b.charCodeAt(i);
  return diff === 0;
}

async function dispatchOnce(env, target, inputs) {
  const body = { ref: env.WORKFLOW_REF || "main" };
  if (inputs && Object.keys(inputs).length > 0) body.inputs = inputs;

  const response = await fetch(
    `${GITHUB_API}/repos/${target.repo}/actions/workflows/${target.workflow}/dispatches`,
    {
      method: "POST",
      headers: {
        Authorization: `Bearer ${env.GITHUB_PAT}`,
        Accept: "application/vnd.github+json",
        "Content-Type": "application/json",
        "User-Agent": "autoshorts-scheduler-worker",
        "X-GitHub-Api-Version": "2022-11-28",
      },
      body: JSON.stringify(body),
    }
  );

  const text = await response.text();
  return { status: response.status, ok: response.ok, body: text.slice(0, 500) };
}

/** 재시도 포함 dispatch. GitHub dispatch 성공 응답은 204 No Content. */
async function runDispatch(env, target, inputs) {
  if (!env.GITHUB_PAT) {
    return { ok: false, status: 0, attempts: 0, error: "GITHUB_PAT secret이 설정되지 않았습니다." };
  }

  let last = { status: 0, body: "" };

  for (let attempt = 1; attempt <= MAX_ATTEMPTS; attempt += 1) {
    try {
      const result = await dispatchOnce(env, target, inputs);
      last = result;

      if (result.ok) {
        return { ok: true, status: result.status, attempts: attempt };
      }

      // 네트워크/서버 오류와 rate limit만 재시도. 4xx(권한/입력 오류)는 즉시 중단.
      const retryable = result.status >= 500 || result.status === 429;
      log("error", "dispatch 실패", {
        target: target.key,
        attempt,
        status: result.status,
        body: result.body,
        retryable,
      });
      if (!retryable) {
        return { ok: false, status: result.status, attempts: attempt, error: result.body };
      }
    } catch (error) {
      last = { status: 0, body: String(error) };
      log("error", "dispatch 예외", { target: target.key, attempt, error: String(error) });
    }

    if (attempt < MAX_ATTEMPTS) await sleep(RETRY_BASE_MS * attempt);
  }

  return { ok: false, status: last.status, attempts: MAX_ATTEMPTS, error: last.body };
}

async function handleFetch(request, env) {
  const url = new URL(request.url);
  const path = url.pathname.replace(/\/+$/, "") || "/";

  if (path === "/health") {
    return json({
      ok: true,
      workflowRef: env.WORKFLOW_REF || "main",
      configured: {
        GITHUB_PAT: Boolean(env.GITHUB_PAT),
        TEST_TOKEN: Boolean(env.TEST_TOKEN),
      },
      targets: [
        ...Object.entries(TARGETS).map(([cron, target]) => ({
          key: target.key,
          label: target.label,
          kst: target.kst,
          scheduled: true,
          cron,
          repo: target.repo,
          workflow: target.workflow,
        })),
        ...Object.values(MANUAL_TARGETS).map((target) => ({
          key: target.key,
          label: target.label,
          kst: target.kst,
          scheduled: false,
          cron: null,
          repo: target.repo,
          workflow: target.workflow,
        })),
      ],
    });
  }

  if (path !== "/test" && path !== "/run") {
    return json({ error: "not found", endpoints: ["/health", "/test?target=<key>", "/run?target=<key>"] }, 404);
  }

  if (request.method !== "GET") {
    return json({ error: "method not allowed", allow: "GET" }, 405);
  }

  if (!env.TEST_TOKEN) {
    return json(
      { error: "TEST_TOKEN secret이 설정되지 않아 수동 엔드포인트를 사용할 수 없습니다." },
      403
    );
  }

  const token = request.headers.get("x-test-token") || url.searchParams.get("token") || "";
  if (!safeEqual(token, env.TEST_TOKEN)) {
    return json({ error: "unauthorized" }, 401);
  }

  const key = (url.searchParams.get("target") || "").trim();
  const target = TARGETS_BY_KEY[key];
  if (!target) {
    return json({ error: "unknown target", targets: Object.keys(TARGETS_BY_KEY) }, 400);
  }

  const isTest = path === "/test";
  const inputs = isTest ? { ping: "true" } : {};

  log("info", isTest ? "수동 테스트 dispatch" : "수동 실행 dispatch", { target: key });
  const result = await runDispatch(env, target, inputs);
  log(result.ok ? "info" : "error", "수동 dispatch 결과", {
    target: key,
    ok: result.ok,
    status: result.status,
    attempts: result.attempts,
  });

  return json(
    {
      ok: result.ok,
      mode: isTest ? "test(ping=true)" : "run",
      target: key,
      repo: target.repo,
      workflow: target.workflow,
      status: result.status,
      attempts: result.attempts,
      detail: result.error ?? null,
    },
    result.ok ? 200 : 502
  );
}

export default {
  async scheduled(event, env) {
    const cron = resolveCron(event.cron);
    const target = TARGETS[cron];
    if (!target) {
      log("error", "알 수 없는 cron 트리거", { cron: event.cron });
      return;
    }

    log("info", "cron 시작", {
      cron: event.cron,
      target: target.key,
      label: target.label,
      kst: target.kst,
    });
    const result = await runDispatch(env, target, target.cronInputs || {});
    log(result.ok ? "info" : "error", "cron dispatch 결과", {
      target: target.key,
      ok: result.ok,
      status: result.status,
      attempts: result.attempts,
      cron: event.cron,
    });
  },

  async fetch(request, env) {
    return handleFetch(request, env);
  },
};
