"""Almacenamiento de fotos de equipos.

En producción las fotos van a Cloudflare R2 (API compatible con S3) y en la
base solo se guarda la llave del objeto y su URL pública. Las peticiones se
firman con AWS Signature V4 usando solo la librería estándar, sin boto3.

Sin R2 configurado se guardan en Config.UPLOADS_DIR y se sirven desde
/media/<llave> solo con sesión iniciada; siguen visibles después de activar R2.
"""

from __future__ import annotations

import hashlib
import hmac
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

from config import Config
from utils.errors import ApiError

LOCAL_MEDIA_PREFIX = "/media/"
_REGION = "auto"
_SERVICE = "s3"


def r2_enabled() -> bool:
    return all(
        (
            Config.R2_ACCOUNT_ID,
            Config.R2_ACCESS_KEY_ID,
            Config.R2_SECRET_ACCESS_KEY,
            Config.R2_BUCKET,
            Config.R2_PUBLIC_URL,
        )
    )


def public_origin() -> str:
    """Origen de las imágenes para la Content-Security-Policy ("" si son locales)."""
    if not r2_enabled():
        return ""
    url = Config.R2_PUBLIC_URL
    scheme, _, rest = url.partition("://")
    host = rest.split("/", 1)[0]
    return f"{scheme}://{host}" if host else ""


def _sign(key: bytes, message: str) -> bytes:
    return hmac.new(key, message.encode("utf-8"), hashlib.sha256).digest()


def _r2_request(method: str, key: str, body: bytes = b"", content_type: str = "") -> None:
    host = f"{Config.R2_ACCOUNT_ID}.r2.cloudflarestorage.com"
    canonical_uri = "/" + quote(Config.R2_BUCKET, safe="") + "/" + quote(key, safe="/")
    now = datetime.now(timezone.utc)
    amz_date = now.strftime("%Y%m%dT%H%M%SZ")
    date_stamp = now.strftime("%Y%m%d")
    payload_hash = hashlib.sha256(body).hexdigest()

    headers = {
        "host": host,
        "x-amz-content-sha256": payload_hash,
        "x-amz-date": amz_date,
    }
    if content_type:
        headers["content-type"] = content_type
        headers["cache-control"] = "public, max-age=31536000, immutable"
    signed_names = sorted(headers)
    canonical_headers = "".join(f"{name}:{headers[name]}\n" for name in signed_names)
    signed_headers = ";".join(signed_names)
    canonical_request = "\n".join(
        (method, canonical_uri, "", canonical_headers, signed_headers, payload_hash)
    )
    scope = f"{date_stamp}/{_REGION}/{_SERVICE}/aws4_request"
    string_to_sign = "\n".join(
        (
            "AWS4-HMAC-SHA256",
            amz_date,
            scope,
            hashlib.sha256(canonical_request.encode("utf-8")).hexdigest(),
        )
    )
    signing_key = _sign(
        _sign(
            _sign(
                _sign(("AWS4" + Config.R2_SECRET_ACCESS_KEY).encode("utf-8"), date_stamp),
                _REGION,
            ),
            _SERVICE,
        ),
        "aws4_request",
    )
    signature = hmac.new(signing_key, string_to_sign.encode("utf-8"), hashlib.sha256).hexdigest()
    headers["authorization"] = (
        f"AWS4-HMAC-SHA256 Credential={Config.R2_ACCESS_KEY_ID}/{scope}, "
        f"SignedHeaders={signed_headers}, Signature={signature}"
    )

    request = Request(
        f"https://{host}{canonical_uri}",
        data=body if method == "PUT" else None,
        method=method,
        headers={name: value for name, value in headers.items() if name != "host"},
    )
    try:
        with urlopen(request, timeout=30) as response:
            response.read()
    except HTTPError as error:
        if method == "DELETE" and error.code == 404:
            return
        detail = error.read()[:300].decode("utf-8", "replace")
        raise ApiError(
            f"Cloudflare R2 rechazó la foto ({error.code}). Revisa la configuración del bucket. {detail}",
            502,
        ) from error
    except URLError as error:
        raise ApiError("No se pudo conectar con Cloudflare R2. Intenta de nuevo.", 502) from error


def _local_path(key: str) -> Path:
    base = Config.UPLOADS_DIR.resolve()
    path = (base / key).resolve()
    if base not in path.parents:
        raise ApiError("Ruta de archivo inválida.", 400)
    return path


def save(key: str, data: bytes, content_type: str) -> str:
    """Guarda el archivo y devuelve su URL."""
    if r2_enabled():
        _r2_request("PUT", key, data, content_type)
        return f"{Config.R2_PUBLIC_URL}/{quote(key, safe='/')}"
    path = _local_path(key)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return LOCAL_MEDIA_PREFIX + quote(key, safe="/")


def delete(key: str) -> None:
    path = _local_path(key)
    if path.exists():
        path.unlink()
        return
    if r2_enabled():
        _r2_request("DELETE", key)


def read(key: str, url: str) -> bytes:
    """Bytes de una foto, esté en disco (subida antes de R2) o en R2."""
    path = _local_path(key)
    if path.is_file():
        return path.read_bytes()
    if not url.startswith(("https://", "http://")):
        raise ApiError("La foto no está disponible.", 404)
    request = Request(url, headers={"User-Agent": "monster-pos"})
    try:
        with urlopen(request, timeout=30) as response:
            return response.read()
    except (HTTPError, URLError) as error:
        raise ApiError("No se pudo descargar la foto. Intenta de nuevo.", 502) from error


def local_file(key: str) -> Path:
    return _local_path(key)
