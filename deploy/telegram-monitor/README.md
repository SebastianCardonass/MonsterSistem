# Monitor de MONSTER por Telegram

El Worker consulta `https://monsterpos.xyz/api/health` cada minuto desde Cloudflare. Cuenta como fallo que la respuesta HTTP indique un error, que la petición no responda en ocho segundos o que el JSON no confirme la conexión a PostgreSQL. Tras dos fallos consecutivos envía un aviso. La primera comprobación satisfactoria después de una caída genera el aviso de recuperación.

El estado y los avisos pendientes se conservan entre ejecuciones. Si Telegram rechaza un envío, el monitor vuelve a intentarlo en un ciclo posterior. El Worker se ejecuta por Cron y guarda sus credenciales como secretos de Cloudflare.

El comando `/status` responde en el chat privado vinculado después de una comprobación nueva del mismo endpoint. La solicitud manual funciona por separado del contador de fallos del Cron. El webhook exige el encabezado secreto de Telegram y verifica el chat antes de responder.

## Activación

1. Crea un bot para MONSTER con `@BotFather` en Telegram.
2. Abre [Workers & Pages](https://dash.cloudflare.com/?to=/:account/workers-and-pages) en tu cuenta de Cloudflare. En una cuenta nueva, esto inicializa su subdominio `workers.dev`.
3. Autoriza tu cuenta de Cloudflare con `npm exec --yes --package=wrangler@4.172.1 -- wrangler login --use-keyring --scopes account:read user:read workers:write workers_scripts:write`.
4. Desde la raíz del proyecto en Windows, ejecuta `.\.venv\Scripts\python.exe deploy\telegram-monitor\activate.py --worker-url https://monsterpos-telegram-monitor.TU-SUBDOMINIO.workers.dev` con el subdominio de tu cuenta. La activación pide el token sin mostrarlo, vincula tu chat privado y registra el webhook después de desplegar el Worker.

Para agregar `/status` a un monitor activo, usa la misma orden con `--keep-chat`. Se conservan el token y el chat que ya están guardados en Cloudflare.

En el panel de Cloudflare, el historial de **Workers & Pages → monsterpos-telegram-monitor → Observability** permite revisar las ejecuciones programadas. Cloudflare puede tardar hasta 15 minutos en propagar un Cron nuevo.

## Pruebas locales

Ejecuta `node --test deploy/telegram-monitor/monitor.test.mjs` desde la raíz del proyecto. Las pruebas simulan los fallos del sitio y de Telegram.
