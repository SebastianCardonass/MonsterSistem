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

const BOT_SETUP_KEY = "bot-setup-v3";
const BOT_COMMANDS = [
  { command: "cuadre", description: "Cuadre de hoy: ventas, pagos y caja" },
  { command: "reporte", description: "Reporte de ventas por días" },
  { command: "buscar", description: "Buscar equipos y productos, ej: /buscar iphone 14" },
  { command: "status", description: "Estado del servidor" },
  { command: "ayuda", description: "Ver los comandos" },
];

async function telegramCall(env, method, payload, request) {
  try {
    const response = await request(`https://api.telegram.org/bot${env.TELEGRAM_BOT_TOKEN}/${method}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
      redirect: "manual",
      signal: AbortSignal.timeout(REQUEST_TIMEOUT_MS),
    });
    const body = await response.json();
    return response.ok && body?.ok === true ? body : null;
  } catch {
    return null;
  }
}

// Amplía el webhook para recibir los botones de /reporte y publica el menú de
// comandos. Se hace una sola vez desde el Cron, con el mismo secreto del webhook.
export async function ensureBotSetup(storage, env, request = (url, options) => fetch(url, options)) {
  if (!env.TELEGRAM_WEBHOOK_SECRET || (await storage.get(BOT_SETUP_KEY))) return null;
  const info = await telegramCall(env, "getWebhookInfo", {}, request);
  const url = info?.result?.url;
  if (!url || !url.endsWith("/telegram/webhook")) return "El webhook del bot no está registrado";
  const allowed = info.result.allowed_updates ?? [];
  if (!allowed.includes("callback_query")) {
    const set = await telegramCall(env, "setWebhook", {
      url,
      secret_token: env.TELEGRAM_WEBHOOK_SECRET,
      allowed_updates: ["message", "callback_query"],
      max_connections: 1,
    }, request);
    if (!set) return "Telegram no confirmó la actualización del webhook";
  }
  if (!(await telegramCall(env, "setMyCommands", { commands: BOT_COMMANDS }, request))) {
    return "Telegram no confirmó el menú de comandos";
  }
  await storage.put(BOT_SETUP_KEY, true);
  return null;
}

async function signBody(token, body) {
  const key = await crypto.subtle.importKey(
    "raw",
    new TextEncoder().encode(token),
    { name: "HMAC", hash: "SHA-256" },
    false,
    ["sign"],
  );
  const signature = await crypto.subtle.sign("HMAC", key, new TextEncoder().encode(body));
  return [...new Uint8Array(signature)].map((byte) => byte.toString(16).padStart(2, "0")).join("");
}

// Reenvía a MONSTER los comandos de los administradores (/cuadre, /reporte,
// vinculación y botones). La firma usa el token del bot, que ambos conocen.
export async function forwardToMonster(env, body, chatId, request = (url, options) => fetch(url, options)) {
  let delivered = false;
  try {
    const response = await request(env.MONSTER_TELEGRAM_URL, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-Monster-Signature": await signBody(env.TELEGRAM_BOT_TOKEN, body),
      },
      body,
      redirect: "manual",
      signal: AbortSignal.timeout(25000),
    });
    delivered = response.ok;
  } catch {
    delivered = false;
  }
  if (!delivered && chatId) {
    await telegramCall(env, "sendMessage", {
      chat_id: chatId,
      text: "⚠️ MONSTER no respondió en este momento. Intenta de nuevo en un minuto o usa /status.",
    }, request);
  }
  return delivered;
}

export async function handleTelegramWebhook(request, env, reply, forward = forwardToMonster) {
  if (request.method !== "POST" || new URL(request.url).pathname !== "/telegram/webhook") {
    return new Response(null, { status: 404 });
  }
  if (!hasWebhookSecret(request, env.TELEGRAM_WEBHOOK_SECRET)) {
    return new Response(null, { status: 403 });
  }

  let body;
  let update;
  try {
    body = await request.text();
    update = JSON.parse(body);
  } catch {
    return new Response(null, { status: 400 });
  }
  if (!Number.isSafeInteger(update?.update_id)) return new Response(null, { status: 204 });

  const message = update.message;
  const callback = update.callback_query;
  const chat = message?.chat ?? callback?.message?.chat;
  if (chat?.type !== "private") return new Response(null, { status: 204 });

  const command = typeof message?.text === "string"
    ? message.text.trim().split(/\s+/)[0].split("@")[0].toLowerCase()
    : "";
  if (command === "/status" && String(chat.id) === env.TELEGRAM_CHAT_ID) {
    try {
      const error = await reply(update.update_id);
      if (!error) return new Response(null, { status: 204 });
      console.warn(error);
    } catch {
      console.warn("No se pudo procesar el comando /status");
    }
    return new Response(null, { status: 503 });
  }

  if ((command.startsWith("/") || callback) && env.MONSTER_TELEGRAM_URL) {
    await forward(env, body, chat.id);
  }
  // Si MONSTER no responde, el usuario ya recibió el aviso: no se reintenta.
  return new Response(null, { status: 204 });
}
