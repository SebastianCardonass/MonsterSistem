import test from "node:test";
import assert from "node:assert/strict";
import { createHmac } from "node:crypto";
import { ensureBotSetup, forwardToMonster, handleTelegramWebhook, replyWithStatus, runCheck } from "./monitor.mjs";

const env = {
  MONSTER_HEALTH_URL: "https://monster.example/api/health",
  TELEGRAM_BOT_TOKEN: "123:example_token",
  TELEGRAM_CHAT_ID: "456",
  TELEGRAM_WEBHOOK_SECRET: "example_webhook_secret",
};
const minute = 60_000;

function monitorFixture(healthResponses, telegramResponses = []) {
  const savedState = new Map();
  const health = [];
  const messages = [];
  const storage = {
    async get(key) { return structuredClone(savedState.get(key)); },
    async put(key, state) { savedState.set(key, structuredClone(state)); },
  };
  const request = async (url, options) => {
    if (url === env.MONSTER_HEALTH_URL) {
      const response = healthResponses.shift();
      health.push(url);
      if (response instanceof Error) throw response;
      return response;
    }
    assert.equal(url, "https://api.telegram.org/bot123:example_token/sendMessage");
    const message = JSON.parse(options.body);
    assert.equal(message.chat_id, env.TELEGRAM_CHAT_ID);
    messages.push(message.text);
    return telegramResponses.shift() ?? Response.json({ ok: true });
  };
  return {
    at: (tick) => runCheck(storage, env, tick * minute, request),
    status: (updateId) => replyWithStatus(storage, env, updateId, request),
    health,
    messages,
  };
}

function healthy() {
  return Response.json({ ok: true, data: { status: "ok", database: "connected" } });
}

function failed() {
  return new Response("Gateway timeout", { status: 504 });
}

test("confirma dos fallos y envía una sola caída y recuperación", async () => {
  const monitor = monitorFixture([healthy(), failed(), failed(), failed(), healthy(), healthy()]);
  for (const tick of [1, 2]) await monitor.at(tick);
  assert.equal(monitor.messages.length, 0);
  for (const tick of [3, 4, 5, 6]) await monitor.at(tick);
  assert.equal(monitor.messages.length, 2);
  assert.match(monitor.messages[0], /MONSTER no responde/);
  assert.match(monitor.messages[1], /MONSTER volvió a funcionar/);
});

test("un fallo aislado se descarta y un tick repetido no cuenta dos veces", async () => {
  const monitor = monitorFixture([failed(), healthy(), failed(), healthy()]);
  for (const tick of [1, 1, 2, 1, 3, 4]) await monitor.at(tick);
  assert.equal(monitor.health.length, 4);
  assert.equal(monitor.messages.length, 0);
});

test("HTTP 200 sin confirmación de PostgreSQL cuenta como fallo", async () => {
  const dbDown = Response.json({ ok: true, data: { status: "ok", database: "unavailable" } });
  const monitor = monitorFixture([new Error("Connection lost"), dbDown]);
  await monitor.at(1);
  await monitor.at(2);
  assert.equal(monitor.messages.length, 1);
  assert.match(monitor.messages[0], /PostgreSQL/);
});

test("conserva los avisos en orden cuando Telegram vuelve a responder", async () => {
  const rateLimited = Response.json({ ok: false, parameters: { retry_after: 90 } }, { status: 429 });
  const monitor = monitorFixture([failed(), failed(), healthy(), healthy(), healthy()], [rateLimited]);
  await monitor.at(1);
  assert.match(await monitor.at(2), /HTTP 429/);
  await monitor.at(3);
  assert.equal(monitor.messages.length, 1);
  await monitor.at(4);
  await monitor.at(5);
  assert.equal(monitor.messages.length, 3);
  assert.match(monitor.messages[1], /MONSTER no responde/);
  assert.match(monitor.messages[2], /MONSTER volvió a funcionar/);
});

test("/status informa el estado en vivo sin alterar el contador del Cron", async () => {
  const monitor = monitorFixture([failed(), healthy(), failed()]);
  await monitor.at(1);
  assert.equal(await monitor.status(42), null);
  assert.match(monitor.messages[0], /MONSTER está operativo/);
  assert.match(monitor.messages[0], /PostgreSQL/);
  await monitor.at(2);
  assert.match(monitor.messages[1], /MONSTER no responde/);
});

test("/status informa una caída y evita responder de nuevo al mismo update", async () => {
  const monitor = monitorFixture([failed()]);
  await monitor.status(42);
  await monitor.status(42);
  assert.equal(monitor.health.length, 1);
  assert.equal(monitor.messages.length, 1);
  assert.match(monitor.messages[0], /HTTP 504/);
});

test("el webhook solo procesa /status desde el chat privado vinculado", async () => {
  const received = [];
  const reply = async (updateId) => { received.push(updateId); };
  const post = (secret, chat, text, path = "/telegram/webhook") => handleTelegramWebhook(
    new Request("https://monitor.example" + path, {
      method: "POST",
      headers: { "X-Telegram-Bot-Api-Secret-Token": secret },
      body: JSON.stringify({ update_id: 42, message: { chat, text } }),
    }), env, reply,
  );
  const owner = { id: 456, type: "private" };
  const secret = env.TELEGRAM_WEBHOOK_SECRET;
  assert.equal((await post("wrong-secret", owner, "/status")).status, 403);
  assert.equal((await post(secret, owner, "/status", "/")).status, 404);
  assert.equal((await post(secret, owner, "/start")).status, 204);
  assert.equal((await post(secret, { id: 789, type: "private" }, "/status")).status, 204);
  assert.equal((await post(secret, { id: 456, type: "group" }, "/status")).status, 204);
  assert.deepEqual(received, []);
  assert.equal((await post(secret, owner, "/status")).status, 204);
  assert.deepEqual(received, [42]);
});

test("reenvía comandos y botones de cualquier chat privado, no grupos ni texto suelto", async () => {
  const forwarded = [];
  const forward = async (_env, body, chatId) => { forwarded.push([JSON.parse(body).update_id, chatId]); return true; };
  const withUrl = { ...env, MONSTER_TELEGRAM_URL: "https://monster.example/api/telegram/update" };
  const post = (update) => handleTelegramWebhook(
    new Request("https://monitor.example/telegram/webhook", {
      method: "POST",
      headers: { "X-Telegram-Bot-Api-Secret-Token": env.TELEGRAM_WEBHOOK_SECRET },
      body: JSON.stringify(update),
    }), withUrl, async () => null, forward,
  );
  const admin = { id: 789, type: "private" };
  assert.equal((await post({ update_id: 1, message: { chat: admin, text: "/cuadre" } })).status, 204);
  assert.equal((await post({ update_id: 2, message: { chat: admin, text: "/reporte@MonsterBot 7d" } })).status, 204);
  await post({ update_id: 3, callback_query: { id: "x", data: "rep:hoy", message: { chat: admin } } });
  await post({ update_id: 4, message: { chat: admin, text: "hola" } });
  await post({ update_id: 5, message: { chat: { id: -1, type: "group" }, text: "/cuadre" } });
  await post({ update_id: 6, message: { chat: { id: 456, type: "private" }, text: "/status" } });
  assert.deepEqual(forwarded, [[1, 789], [2, 789], [3, 789]]);
});

test("firma el reenvío con el token y avisa al chat si MONSTER no responde", async () => {
  const withUrl = { ...env, MONSTER_TELEGRAM_URL: "https://monster.example/api/telegram/update" };
  const body = JSON.stringify({ update_id: 9 });
  const calls = [];
  const ok = await forwardToMonster(withUrl, body, 789, async (url, options) => {
    calls.push([url, options]);
    return new Response(null, { status: 200 });
  });
  assert.equal(ok, true);
  const expected = createHmac("sha256", env.TELEGRAM_BOT_TOKEN).update(body).digest("hex");
  assert.equal(calls[0][1].headers["X-Monster-Signature"], expected);

  const sent = [];
  const down = await forwardToMonster(withUrl, body, 789, async (url, options) => {
    if (url === withUrl.MONSTER_TELEGRAM_URL) throw new Error("down");
    sent.push(JSON.parse(options.body));
    return Response.json({ ok: true });
  });
  assert.equal(down, false);
  assert.equal(sent[0].chat_id, 789);
  assert.match(sent[0].text, /no respondió/);
});

test("amplía el webhook a callback_query y publica comandos una sola vez", async () => {
  const saved = new Map();
  const storage = { async get(key) { return saved.get(key); }, async put(key, value) { saved.set(key, value); } };
  const calls = [];
  const request = async (url, options) => {
    const method = url.split("/").pop();
    calls.push([method, JSON.parse(options.body)]);
    if (method === "getWebhookInfo") {
      return Response.json({ ok: true, result: { url: "https://w.example/telegram/webhook", allowed_updates: ["message"] } });
    }
    return Response.json({ ok: true, result: true });
  };
  assert.equal(await ensureBotSetup(storage, env, request), null);
  assert.deepEqual(calls.map(([method]) => method), ["getWebhookInfo", "setWebhook", "setMyCommands"]);
  assert.deepEqual(calls[1][1].allowed_updates, ["message", "callback_query"]);
  assert.equal(calls[1][1].secret_token, env.TELEGRAM_WEBHOOK_SECRET);
  await ensureBotSetup(storage, env, request);
  assert.equal(calls.length, 3);
});
