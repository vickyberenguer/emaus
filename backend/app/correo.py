"""Avisos por mail desde la cuenta propia de la plataforma.

Dos formas: el script publicado en esa cuenta de Google, o SMTP con contraseña de aplicación.
"""
import json
import logging
import smtplib
import urllib.request
from email.message import EmailMessage

from app.config import get_settings

log = logging.getLogger(__name__)


def configurado() -> bool:
    s = get_settings()
    return bool((s.mail_script_url and s.mail_script_token) or (s.smtp_user and s.smtp_password))


def _enviar_por_script(destinatarios: list[str], asunto: str, texto: str) -> list[str]:
    s = get_settings()
    pedido = urllib.request.Request(
        s.mail_script_url,
        data=json.dumps({"token": s.mail_script_token, "para": destinatarios,
                         "asunto": asunto, "texto": texto}).encode(),
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(pedido, timeout=20) as r:
            respuesta = json.load(r)
    except (OSError, ValueError):
        log.exception("No se pudo enviar avisos por el script")
        return []
    if not respuesta.get("ok"):
        log.error("El script de correo rechazó el pedido: revisar el TOKEN")
        return []
    return respuesta.get("enviados", [])


def enviar(destinatarios: list[str], asunto: str, texto, invitacion=None, adjuntos=()) -> list[str]:
    """Un mail por persona. Devuelve a quiénes se pudo enviar; nunca interrumpe la operación.

    `texto` puede ser una función (para) -> texto, cuando cada persona recibe el suyo.
    `invitacion(para)` -> (método, ics) agrega la invitación de calendario (solo por SMTP).
    `adjuntos` = [(nombre, contenido)] de PDF; con adjuntos se manda siempre por SMTP.
    """
    s = get_settings()
    if not configurado() or not destinatarios:
        return []
    asunto = " ".join(asunto.split())
    cuerpo = texto if callable(texto) else (lambda _: texto)
    if s.mail_script_url and s.mail_script_token and not adjuntos:
        if callable(texto):
            return [x for para in destinatarios for x in _enviar_por_script([para], asunto, cuerpo(para))]
        return _enviar_por_script(destinatarios, asunto, texto)
    enviados = []
    try:
        with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=60 if adjuntos else 10) as smtp:
            smtp.login(s.smtp_user, s.smtp_password.replace(" ", ""))
            for para in destinatarios:
                msg = EmailMessage()
                msg["From"] = f"CORApp <{s.smtp_user}>"
                msg["To"] = para
                msg["Subject"] = asunto
                msg.set_content(cuerpo(para))
                if invitacion:
                    metodo, calendario = invitacion(para)
                    msg.add_alternative(calendario, subtype="calendar", params={"method": metodo})
                for nombre, contenido in adjuntos:
                    msg.add_attachment(contenido, maintype="application", subtype="pdf", filename=nombre)
                try:
                    smtp.send_message(msg)
                    enviados.append(para)
                except smtplib.SMTPException:
                    log.exception("No se pudo enviar un aviso")
    except (OSError, smtplib.SMTPException):
        log.exception("No se pudo conectar para enviar avisos")
    return enviados


def enviar_en_copia_oculta(destinatarios: list[str], asunto: str, texto: str, responder_a: str | None = None) -> list[str]:
    """Un solo mail para varias personas, sin que se vean entre sí."""
    s = get_settings()
    if not configurado() or not destinatarios:
        return []
    asunto = " ".join(asunto.split())
    if s.mail_script_url and s.mail_script_token:
        return [x for para in destinatarios for x in _enviar_por_script([para], asunto, texto)]
    msg = EmailMessage()
    msg["From"] = f"CORApp <{s.smtp_user}>"
    msg["To"] = s.smtp_user
    msg["Bcc"] = ", ".join(destinatarios)
    msg["Subject"] = asunto
    if responder_a:
        msg["Reply-To"] = responder_a
    msg.set_content(texto)
    try:
        with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=10) as smtp:
            smtp.login(s.smtp_user, s.smtp_password.replace(" ", ""))
            rechazados = smtp.send_message(msg) or {}
    except (OSError, ValueError, smtplib.SMTPException):
        log.exception("No se pudo enviar el aviso en copia oculta")
        return []
    return [x for x in destinatarios if x not in rechazados]
