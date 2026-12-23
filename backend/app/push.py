"""Avisos en el celular (Web Push): cifrado RFC 8291 y firma VAPID, con la librería que ya está en el Layer.

La clave privada se deriva de JWT_SECRET_KEY: no hay nada nuevo que configurar ni guardar.
"""
import base64
import hashlib
import hmac
import json
import logging
import os
import time
import urllib.error
import urllib.parse
import urllib.request

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from jose import jwt
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models.seguimiento import SegPush

log = logging.getLogger(__name__)

SERVICIOS = ("fcm.googleapis.com", "push.apple.com", "push.services.mozilla.com", "notify.windows.com")
_ORDEN_P256 = 0xFFFFFFFF00000000FFFFFFFFFFFFFFFFBCE6FAADA7179E84F3B9CAC2FC632551


def b64(datos: bytes) -> str:
    return base64.urlsafe_b64encode(datos).rstrip(b"=").decode()


def de_b64(valor: str) -> bytes:
    return base64.urlsafe_b64decode(valor + "=" * (-len(valor) % 4))


def servicio_valido(endpoint: str) -> bool:
    """Solo se envía a los servicios de avisos de los navegadores."""
    partes = urllib.parse.urlsplit(endpoint)
    host = partes.hostname or ""
    return partes.scheme == "https" and any(host == s or host.endswith("." + s) for s in SERVICIOS)


def _clave_privada():
    semilla = HKDF(algorithm=hashes.SHA256(), length=40, salt=None, info=b"corapp-vapid").derive(
        get_settings().jwt_secret_key.encode())
    return ec.derive_private_key(int.from_bytes(semilla, "big") % (_ORDEN_P256 - 1) + 1, ec.SECP256R1())


def _punto(clave_publica) -> bytes:
    return clave_publica.public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)


def clave_publica() -> str:
    return b64(_punto(_clave_privada().public_key()))


def cifrar(contenido: bytes, p256dh: str, auth: str) -> bytes:
    def h(clave, dato):
        return hmac.new(clave, dato, hashlib.sha256).digest()

    del_telefono = de_b64(p256dh)
    efimera = ec.generate_private_key(ec.SECP256R1())
    propia = _punto(efimera.public_key())
    compartido = efimera.exchange(ec.ECDH(), ec.EllipticCurvePublicKey.from_encoded_point(
        ec.SECP256R1(), del_telefono))
    ikm = h(h(de_b64(auth), compartido), b"WebPush: info\x00" + del_telefono + propia + b"\x01")
    sal = os.urandom(16)
    prk = h(sal, ikm)
    cek = h(prk, b"Content-Encoding: aes128gcm\x00\x01")[:16]
    nonce = h(prk, b"Content-Encoding: nonce\x00\x01")[:12]
    cifrado = AESGCM(cek).encrypt(nonce, contenido + b"\x02", None)
    return sal + (4096).to_bytes(4, "big") + bytes([len(propia)]) + propia + cifrado


def cabecera_vapid(endpoint: str) -> str:
    partes = urllib.parse.urlsplit(endpoint)
    pem = _clave_privada().private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                         serialization.NoEncryption()).decode()
    token = jwt.encode({"aud": f"{partes.scheme}://{partes.netloc}", "exp": int(time.time()) + 12 * 3600,
                        "sub": get_settings().app_url}, pem, algorithm="ES256")
    return f"vapid t={token}, k={clave_publica()}"


def _enviar(sub: SegPush, contenido: bytes, urgente: bool) -> int:
    """Código de respuesta del servicio de avisos (0 = no se pudo conectar)."""
    pedido = urllib.request.Request(sub.endpoint, data=cifrar(contenido, sub.p256dh, sub.auth), headers={
        "Authorization": cabecera_vapid(sub.endpoint), "Content-Encoding": "aes128gcm",
        "Content-Type": "application/octet-stream", "TTL": "86400",
        "Urgency": "high" if urgente else "normal",
    })
    try:
        with urllib.request.urlopen(pedido, timeout=4) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code
    except OSError:
        return 0


def avisar(db: Session, usuario_ids: list[int], titulo: str, texto: str, url: str, urgente: bool = False) -> int:
    """Manda el aviso a los teléfonos de esas personas. Nunca interrumpe la operación."""
    if not usuario_ids:
        return 0
    contenido = json.dumps({"titulo": titulo, "texto": texto[:200], "url": url}).encode()
    enviados = 0
    try:
        for sub in db.query(SegPush).filter(SegPush.usuario_id.in_(usuario_ids)).all():
            if not servicio_valido(sub.endpoint):
                continue
            codigo = _enviar(sub, contenido, urgente)
            if codigo in (404, 410):  # el teléfono dio de baja los avisos
                db.delete(sub)
            elif 200 <= codigo < 300:
                enviados += 1
            else:
                log.warning("Aviso al celular rechazado: %s", codigo)
        db.commit()
    except Exception:
        db.rollback()
        log.exception("No se pudieron enviar avisos al celular")
    return enviados
