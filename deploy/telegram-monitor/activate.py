"""Vincula un chat de Telegram y despliega el monitor con sus secretos."""

import argparse
from getpass import getpass
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener


WRANGLER_VERSION = "4.172.1"
MONITOR_DIR = Path(__file__).resolve().parent


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


HTTPS = build_opener(NoRedirect())


def telegram(token, method, data):
    request = Request(
        f"https://api.telegram.org/bot{token}/{method}",
        data=json.dumps(data).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with HTTPS.open(request, timeout=15) as response:
            payload = json.load(response)
    except HTTPError as error:
        raise SystemExit(f"Telegram rechazó {method} (HTTP {error.code}).") from None
    except (OSError, URLError, ValueError):
        raise SystemExit(f"No se pudo comprobar {method} en Telegram.") from None
    if payload.get("ok") is not True:
        raise SystemExit(f"Telegram no confirmó {method}.")
    return payload["result"]


def pair_chat(token):
    bot = telegram(token, "getMe", {})
    username = bot["username"]
    code = "MONSTER-" + secrets.token_hex(4)
    print(f"Abre https://t.me/{username}?start={code} y pulsa Iniciar.", flush=True)
    print(f"Si el chat ya está abierto, envía /start {code}.", flush=True)
    deadline = time.monotonic() + 300
    while time.monotonic() < deadline:
        updates = telegram(token, "getUpdates", {"timeout": 8})
        for update in updates:
            message = update.get("message", {})
            chat = message.get("chat", {})
            if chat.get("type") == "private" and message.get("text") == f"/start {code}":
                return str(chat["id"])
        time.sleep(2)
    raise SystemExit("El código de vinculación venció. Ejecuta la activación de nuevo.")


def deploy(npm, bindings):
    # Wrangler recibe el secreto por un archivo privado temporal, fuera del repo.
    with tempfile.TemporaryDirectory(prefix="monster-telegram-") as directory:
        credentials = Path(directory) / "secrets.json"
        descriptor = os.open(credentials, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(descriptor, "w", encoding="utf-8") as file:
            json.dump(bindings, file)
        args = [
            npm, "exec", "--yes", f"--package=wrangler@{WRANGLER_VERSION}", "--",
            "wrangler", "deploy", "--secrets-file", str(credentials),
        ]
        return subprocess.run(args, cwd=MONITOR_DIR, check=False).returncode


def register_webhook(token, webhook_url, secret):
    probe = Request(webhook_url, data=b'{"update_id":0}', method="POST", headers={
        "Content-Type": "application/json",
        "User-Agent": "MONSTER-Status/1.0 (+https://monsterpos.xyz)",
        "X-Telegram-Bot-Api-Secret-Token": secret,
    })
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        try:
            with HTTPS.open(probe, timeout=8) as response:
                if response.status == 204:
                    break
        except (OSError, URLError):
            pass
        time.sleep(3)
    else:
        raise SystemExit("El Worker está publicado, pero su webhook todavía no acepta solicitudes.")

    result = telegram(token, "setWebhook", {
        "url": webhook_url,
        "secret_token": secret,
        "allowed_updates": ["message", "callback_query"],
        "max_connections": 1,
    })
    if result is not True or telegram(token, "getWebhookInfo", {}).get("url") != webhook_url:
        raise SystemExit("Telegram no confirmó el webhook del comando /status.")
    print("Telegram confirmó el webhook del comando /status.", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--worker-url", required=True, help="URL HTTPS del monitor en workers.dev")
    parser.add_argument("--keep-chat", action="store_true", help="Conserva el chat y el token guardados en Cloudflare")
    args = parser.parse_args()
    worker_url = args.worker_url.rstrip("/")
    if not re.fullmatch(r"https://monsterpos-telegram-monitor\.[a-z0-9][a-z0-9-]*\.workers\.dev", worker_url):
        parser.error("Usa la URL de monsterpos-telegram-monitor en workers.dev.")
    webhook_url = worker_url + "/telegram/webhook"

    if not sys.stdin.isatty():
        raise SystemExit("Abre la activación en una terminal interactiva para ingresar el secreto.")
    npm = shutil.which("npm.cmd" if os.name == "nt" else "npm")
    if npm is None:
        raise SystemExit("La activación requiere Node.js con npm.")
    token = getpass("Token del bot de Telegram (oculto): ").strip()
    if not re.fullmatch(r"\d+:[A-Za-z0-9_-]+", token):
        raise SystemExit("El token no tiene el formato de BotFather.")

    active_webhook = telegram(token, "getWebhookInfo", {}).get("url")
    if active_webhook and (not args.keep_chat or active_webhook != webhook_url):
        raise SystemExit("El bot ya tiene un webhook. Conserva el chat existente y verifica el destino antes de cambiarlo.")

    secret = secrets.token_urlsafe(32)
    bindings = {"TELEGRAM_WEBHOOK_SECRET": secret}
    if not args.keep_chat:
        bindings.update(TELEGRAM_BOT_TOKEN=token, TELEGRAM_CHAT_ID=pair_chat(token))
        input("Chat privado vinculado. Pulsa Intro cuando hayas autorizado Cloudflare para desplegar: ")
    while (status := deploy(npm, bindings)) != 0:
        answer = input("Cloudflare no completó el despliegue. Pulsa Intro para reintentar o escribe salir: ")
        if answer.strip().lower() == "salir":
            raise SystemExit(status)
    register_webhook(token, webhook_url, secret)


if __name__ == "__main__":
    main()
