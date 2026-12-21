# Monitor de MONSTER por Telegram

El Worker consulta `https://monsterpos.xyz/api/health` cada minuto desde Cloudflare. Cuenta como fallo que la respuesta HTTP indique un error, que la petición no responda en ocho segundos o que el JSON no confirme la conexión a PostgreSQL. Tras dos fallos consecutivos envía un aviso. La primera comprobación satisfactoria después de una caída genera el aviso de recuperación.

El estado y los avisos pendientes se conservan entre ejecuciones. Si Telegram rechaza un envío, el monitor vuelve a intentarlo en un ciclo posterior. El Worker se ejecuta por Cron y guarda sus credenciales como secretos de Cloudflare.

El comando `/status` responde en el chat privado vinculado después de una comprobación nueva del mismo endpoint. La solicitud manual funciona por separado del contador de fallos del Cron. El webhook exige el encabezado secreto de Telegram y verifica el chat antes de responder.

## Avisos y comandos de administradores

Además de `/status`, el Worker reenvía a MONSTER (`MONSTER_TELEGRAM_URL`, `/api/telegram/update`) los comandos de cualquier chat privado y los botones de `/reporte`. El reenvío va firmado con HMAC-SHA256 usando el token del bot como clave, así que el servidor necesita el mismo token en `/srv/monster/.env` como `TELEGRAM_BOT_TOKEN`. MONSTER responde solo a chats vinculados por un administrador desde **Configuración → Telegram**.

- Avisos automáticos: venta (con productos, cliente, pago, retoma y utilidad), venta anulada, garantía nueva, cambio de equipo por garantía y compra de usados. El superadministrador los recibe de todas las tiendas; el administrador, de la suya.
- `/cuadre`: ventas del día, medios de pago, caja (base, entradas, salidas, efectivo esperado y diferencia al cierre) y la lista de ventas del día.
- `/buscar iphone 14`: equipos disponibles (en stock, en servicio o prestados) y productos con existencias que coincidan con marca, modelo, color, memoria, IMEI o SKU. Cada resultado sale numerado y en su propio bloque, con estado, condición, batería, IMEI (se copia con un toque), precio, costo, tienda y, si el teléfono los tiene, sus avisos (cámara, pantalla, batería o Face ID). También sirve `/buscar pantalla` o `/buscar face` para ver los equipos con ese aviso.
- `/reporte`: botones Hoy, Ayer, Últimos 7 días, Esta semana, Este mes, Mes anterior y Últimos 30 días; también `/reporte 2026-12-01 2026-12-15` o `/reporte 01/12 15/12`.

Al desplegar esta versión del Worker, el primer Cron amplía el webhook para recibir botones (`callback_query`) y publica el menú de comandos. Si MONSTER no responde, el Worker avisa en el chat en vez de reintentar.

## Activación

1. Crea un bot para MONSTER con `@BotFather` en Telegram.
2. Abre [Workers & Pages](https://dash.cloudflare.com/?to=/:account/workers-and-pages) en tu cuenta de Cloudflare. En una cuenta nueva, esto inicializa su subdominio `workers.dev`.
3. Autoriza tu cuenta de Cloudflare con `npm exec --yes --package=wrangler@4.172.1 -- wrangler login --use-keyring --scopes account:read user:read workers:write workers_scripts:write`.
4. Desde la raíz del proyecto en Windows, ejecuta `.\.venv\Scripts\python.exe deploy\telegram-monitor\activate.py --worker-url https://monsterpos-telegram-monitor.TU-SUBDOMINIO.workers.dev` con el subdominio de tu cuenta. La activación pide el token sin mostrarlo, vincula tu chat privado y registra el webhook después de desplegar el Worker.

Para agregar `/status` a un monitor activo, usa la misma orden con `--keep-chat`. Se conservan el token y el chat que ya están guardados en Cloudflare.

En el panel de Cloudflare, el historial de **Workers & Pages → monsterpos-telegram-monitor → Observability** permite revisar las ejecuciones programadas. Cloudflare puede tardar hasta 15 minutos en propagar un Cron nuevo.

## Pruebas locales

Ejecuta `node --test deploy/telegram-monitor/monitor.test.mjs` desde la raíz del proyecto. Las pruebas simulan los fallos del sitio y de Telegram.
