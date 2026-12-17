import test from "node:test";
import assert from "node:assert/strict";
import { handleTelegramWebhook, replyWithStatus, runCheck } from "./monitor.mjs";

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
