import { DurableObject } from "cloudflare:workers";
import { ensureBotSetup, handleTelegramWebhook, replyWithStatus, runCheck } from "./monitor.mjs";

export class Monitor extends DurableObject {
  async check(scheduledTime) {
    // Serializa las comprobaciones, incluido el envío y su confirmación.
    const error = await this.ctx.blockConcurrencyWhile(async () => {
      try {
        return await runCheck(this.ctx.storage, this.env, scheduledTime);
      } catch {
        return "No se pudo guardar o leer el estado del monitor";
      }
    });
    if (error) throw new Error(error);
    const setupError = await ensureBotSetup(this.ctx.storage, this.env).catch(() => "No se pudo preparar el bot");
    if (setupError) console.warn(setupError);
  }

  async status(updateId) {
    return this.ctx.blockConcurrencyWhile(() => replyWithStatus(this.ctx.storage, this.env, updateId));
  }
}

export default {
  async scheduled(event, env) {
    const monitor = env.MONITOR.getByName("monsterpos");
    await monitor.check(event.scheduledTime);
  },
  async fetch(request, env) {
    return handleTelegramWebhook(request, env, (updateId) => {
      const status = env.MONITOR.getByName("monsterpos-status");
      return status.status(updateId);
    });
  },
};
