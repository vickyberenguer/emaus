"""Respuestas a las invitaciones: por el link del mail o leyendo la casilla de la plataforma."""
import base64
import email
import hashlib
import hmac
import imaplib
import logging
import re
import time
from datetime import datetime, timedelta, timezone
from email import policy
from email.utils import parseaddr

from sqlalchemy.orm import Session

from app.config import get_settings
from app.models.seguimiento import SegAgenda, SegAsistencia, SegCorreoEstado

log = logging.getLogger(__name__)

PARTSTAT = {"ACCEPTED": "si", "DECLINED": "no", "TENTATIVE": "quizas"}


def sello() -> str:
    return f"{datetime.now(timezone.utc):%Y%m%dT%H%M%SZ}"


def _firma(cuerpo: str) -> str:
    clave = get_settings().jwt_secret_key.encode()
    return hmac.new(clave, f"asistencia:{cuerpo}".encode(), hashlib.sha256).hexdigest()[:32]


def codigo(agenda_id: int, mail: str) -> str:
    """Identifica la invitación de una persona; no se puede armar sin la clave del servidor."""
    cuerpo = base64.urlsafe_b64encode(f"{agenda_id}:{mail}".encode()).decode().rstrip("=")
    return f"{cuerpo}.{_firma(cuerpo)}"


def leer_codigo(valor: str) -> tuple[int, str] | None:
    cuerpo, _, firma = (valor or "").partition(".")
    if not firma or not hmac.compare_digest(firma.encode(), _firma(cuerpo).encode()):  # en bytes: admite cualquier texto
        return None
    agenda_id, _, mail = base64.urlsafe_b64decode(cuerpo + "=" * (-len(cuerpo) % 4)).decode().partition(":")
    return int(agenda_id), mail


def anotar(db: Session, ev: SegAgenda, mail: str, respuesta: str, cuando: str) -> bool:
    """Guarda la respuesta de alguien invitado, si es más nueva que la que había."""
    mail = mail.lower()
    if ev.estado == "cancelada" or mail not in (ev.invitados_avisados or "").split(","):
        return False
    fila = db.query(SegAsistencia).filter_by(agenda_id=ev.id, mail=mail).first()
    if not fila:
        fila = SegAsistencia(agenda_id=ev.id, mail=mail)
        db.add(fila)
    elif cuando < fila.respondido_en or (cuando == fila.respondido_en and respuesta == fila.respuesta):
        return False
    fila.respuesta, fila.respondido_en = respuesta, cuando
    db.commit()
    return True


def procesar_mail(db: Session, crudo: bytes) -> bool:
    """Si el mail es la respuesta a una invitación de la agenda, la anota."""
    msg = email.message_from_bytes(crudo, policy=policy.default)
    remitente = parseaddr(str(msg.get("From", "")))[1].lower()
    for parte in msg.walk():
        if parte.get_content_type() not in ("text/calendar", "application/ics"):
            continue
        datos = parte.get_payload(decode=True) or b""
        texto = re.sub(r"\r?\n[ \t]", "", datos.decode("utf-8", "replace")).replace("\r", "")
        uid = re.search(r"^UID:agenda-(\d+)@relevamientoemaus", texto, re.M)
        asistente = re.search(r"^ATTENDEE[;:].*$", texto, re.M)
        if "METHOD:REPLY" not in texto or not uid or not asistente:
            continue
        estado = re.search(r"PARTSTAT=([A-Z-]+)", asistente.group(0))
        quien = re.search(r"mailto:([^\s;]+)", asistente.group(0), re.I)
        if not estado or not quien or estado.group(1) not in PARTSTAT:
            continue
        # quien contesta tiene que ser la persona invitada
        if quien.group(1).lower() != remitente:
            continue
        ev = db.get(SegAgenda, int(uid.group(1)))
        secuencia = re.search(r"^SEQUENCE:(\d+)", texto, re.M)
        if not ev or int(secuencia.group(1) if secuencia else 0) < (ev.secuencia_horario or 0):
            continue  # contestó sobre un día u horario que ya cambió
        cuando = re.search(r"^DTSTAMP:(\d{8}T\d{6}Z)", texto, re.M)
        return anotar(db, ev, remitente, PARTSTAT[estado.group(1)], cuando.group(1) if cuando else sello())
    return False


def leer_casilla(db: Session, espera: int = 60) -> int:
    """Lee los mails nuevos de la casilla (sin marcarlos como leídos). Devuelve cuántas respuestas sumó."""
    s = get_settings()
    if not (s.smtp_user and s.smtp_password):
        return 0
    estado = db.get(SegCorreoEstado, 1)
    if not estado:
        estado = SegCorreoEstado(id=1, ultimo_uid=0)
        db.add(estado)
    ahora = datetime.utcnow()
    if estado.revisado_en and ahora - estado.revisado_en < timedelta(seconds=espera):
        return 0
    estado.revisado_en = ahora
    db.commit()
    nuevas, fin = 0, time.monotonic() + 8
    try:
        with imaplib.IMAP4_SSL("imap.gmail.com", 993, timeout=8) as imap:
            imap.login(s.smtp_user, s.smtp_password.replace(" ", ""))
            imap.select("INBOX", readonly=True)
            validez = (imap.response("UIDVALIDITY")[1] or [b""])[0]
            validez = (validez or b"").decode()
            if validez != estado.validez:
                estado.validez, estado.ultimo_uid = validez, 0
            desde = f"{ahora - timedelta(days=90):%d-%b-%Y}"
            _, datos = imap.uid("search", None, f"UID {estado.ultimo_uid + 1}:* SINCE {desde} SMALLER 200000")
            for uid in sorted(int(x) for x in (datos[0] or b"").split()):
                if uid <= estado.ultimo_uid:
                    continue
                if time.monotonic() > fin:
                    break  # sigue la próxima vez
                _, partes = imap.uid("fetch", str(uid), "(BODY.PEEK[])")
                crudo = next((p[1] for p in partes if isinstance(p, tuple)), None)
                try:
                    nuevas += bool(crudo) and procesar_mail(db, crudo)
                except Exception:  # un mail mal armado no frena a los demás
                    log.exception("No se pudo leer una respuesta")
                    db.rollback()
                estado.ultimo_uid = uid
                db.commit()
    except (OSError, imaplib.IMAP4.error):
        log.exception("No se pudo leer la casilla")
    return nuevas
