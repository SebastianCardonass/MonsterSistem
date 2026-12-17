const STATE_KEY = "uptime";
const STATUS_UPDATES_KEY = "recent-status-updates";
const REQUEST_TIMEOUT_MS = 8000;
const dateFormat = new Intl.DateTimeFormat("es-CO", {
  timeZone: "America/Bogota",
  dateStyle: "medium",
  timeStyle: "short",
});

async function checkHealth(url, request) {
  try {
    const response = await request(url, {
      headers: { Accept: "application/json", "Cache-Control": "no-cache" },
      redirect: "manual",
      signal: AbortSignal.timeout(REQUEST_TIMEOUT_MS),
    });
    if (!response.ok) return `El servidor devolvió HTTP ${response.status}.`;
    const body = await response.json();
    if (body?.ok === true && body.data?.status === "ok" && body.data?.database === "connected") {
      return null;
    }
    return "El endpoint no confirmó que MONSTER y PostgreSQL estén disponibles.";
  } catch {
    return "El endpoint no respondió con un estado válido.";
  }
}

function messageFor(event) {
  const time = dateFormat.format(event.at);
  if (event.type === "down") {
    return `🚨 MONSTER no responde\nPrimer fallo detectado el ${time} (Colombia).\n${event.reason}`;
  }
  return `✅ MONSTER volvió a funcionar\nLa aplicación y PostgreSQL respondieron el ${time} (Colombia).`;
}

async function sendMessage(env, text, request) {
  try {
    const response = await request(`https://api.telegram.org/bot${env.TELEGRAM_BOT_TOKEN}/sendMessage`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ chat_id: env.TELEGRAM_CHAT_ID, text }),
      redirect: "manual",
      signal: AbortSignal.timeout(REQUEST_TIMEOUT_MS),
    });
    const body = await response.json();
    if (response.ok && body?.ok === true) return null;
    const retryAfter = Number(body?.parameters?.retry_after);
    return {
      error: `Telegram no confirmó el envío (HTTP ${response.status})`,
      retryMs: retryAfter > 0 && Number.isFinite(retryAfter) ? retryAfter * 1000 : 0,
    };
  } catch {
    return { error: "No se pudo confirmar el envío a Telegram", retryMs: 0 };
  }
}

export async function runCheck(storage, env, scheduledTime, request = (url, options) => fetch(url, options)) {
  if (!/^\d+:[A-Za-z0-9_-]+$/.test(env.TELEGRAM_BOT_TOKEN ?? "") || !/^-?\d+$/.test(env.TELEGRAM_CHAT_ID ?? "")) {
    return "Falta configurar el bot o el chat de Telegram";
  }

  const state = (await storage.get(STATE_KEY)) ?? {
    lastCheck: -1,
    firstFailure: null,
    down: false,
    pending: [],
    retryAt: 0,
  };
  if (scheduledTime <= state.lastCheck) return null;

  const failure = await checkHealth(env.MONSTER_HEALTH_URL, request);
  state.lastCheck = scheduledTime;

  if (failure === null) {
    if (state.down) state.pending.push({ type: "up", at: scheduledTime });
    state.firstFailure = null;
    state.down = false;
  } else if (state.firstFailure === null) {
    state.firstFailure = scheduledTime;
  } else if (!state.down) {
    state.down = true;
    state.pending.push({ type: "down", at: state.firstFailure, reason: failure });
  }

  // Una interrupción de Telegram no borra avisos pendientes ni su orden.
  await storage.put(STATE_KEY, state);
  if (!state.pending.length || scheduledTime < state.retryAt) return null;

  const result = await sendMessage(env, messageFor(state.pending[0]), request);
  if (result) {
    if (result.retryMs) {
      state.retryAt = scheduledTime + result.retryMs;
      await storage.put(STATE_KEY, state);
    }
    return result.error;
  }

  state.pending.shift();
  state.retryAt = 0;
  await storage.put(STATE_KEY, state);
  return null;
}

export async function replyWithStatus(storage, env, updateId, request = (url, options) => fetch(url, options)) {
  const recent = (await storage.get(STATUS_UPDATES_KEY)) ?? [];
  if (recent.includes(updateId)) return null;

  const failure = await checkHealth(env.MONSTER_HEALTH_URL, request);
  const checkedAt = dateFormat.format(Date.now());
  const summary = failure === null
    ? "🟢 MONSTER está operativo\nLa aplicación y PostgreSQL responden."
    : `🔴 MONSTER no confirmó su disponibilidad\n${failure}`;
  const result = await sendMessage(env, `${summary}\nComprobación del ${checkedAt} (Colombia).`, request);
  if (result) return result.error;

  await storage.put(STATUS_UPDATES_KEY, [...recent.slice(-31), updateId]);
  return null;
}

function hasWebhookSecret(request, expected) {
  const provided = request.headers.get("X-Telegram-Bot-Api-Secret-Token");
  if (!expected || provided?.length !== expected.length) return false;
  let difference = 0;
  for (let index = 0; index < expected.length; index += 1) {
    difference |= expected.charCodeAt(index) ^ provided.charCodeAt(index);
  }
  return difference === 0;
}

export async function handleTelegramWebhook(request, env, reply) {
  if (request.method !== "POST" || new URL(request.url).pathname !== "/telegram/webhook") {
    return new Response(null, { status: 404 });
  }
  if (!hasWebhookSecret(request, env.TELEGRAM_WEBHOOK_SECRET)) {
    return new Response(null, { status: 403 });
  }

  let update;
  try {
    update = await request.json();
  } catch {
    return new Response(null, { status: 400 });
  }
  const message = update?.message;
  if (!Number.isSafeInteger(update?.update_id) || message?.chat?.type !== "private" ||
      String(message.chat.id) !== env.TELEGRAM_CHAT_ID ||
      typeof message.text !== "string" || message.text.trim().toLowerCase() !== "/status") {
    return new Response(null, { status: 204 });
  }

  try {
    const error = await reply(update.update_id);
    if (!error) return new Response(null, { status: 204 });
    console.warn(error);
  } catch {
    console.warn("No se pudo procesar el comando /status");
  }
  return new Response(null, { status: 503 });
}
