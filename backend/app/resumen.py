"""Resumen semanal (los lunes): lo que cada persona tiene sin leer, vencido o por vencer en la semana."""
import logging
from datetime import date, timedelta
from pathlib import Path

from sqlalchemy.orm import Session

from app import asistencia, correo, push
from app.config import get_settings
from app.models.seguimiento import SegAgenda, SegAsistencia, SegVisto
from app.models.usuario import Usuario
from app.routers.seguimiento import Contexto, hoy, puede_entrar, rol_de

log = logging.getLogger(__name__)


DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]

# Presentación de la plataforma: sale una sola vez, en el resumen de esa fecha, a referentes y admin.
# El texto (la primera línea es el asunto) y los PDF van en app/anuncio/, fuera de GitHub.
ANUNCIO_FECHA = date(2027, 1, 4)
ANUNCIO_ROLES = ("responsable", "admin")
ANUNCIO_DIR = Path(__file__).parent / "anuncio"
ANUNCIO_PDF = {"guia_de_arranque_referentes.pdf": "Guía de arranque - Referentes.pdf",
               "manual_de_uso.pdf": "CORApp - Manual de uso.pdf"}


def pendientes_de(db: Session, u: Usuario) -> dict[str, list[str]]:
    ctx, ref = Contexto(db, u), hoy()
    vistos = {v.mensaje_id for v in db.query(SegVisto).filter_by(usuario_id=u.id)}
    sin_leer, vencidas, proximas = [], [], []
    for m in reversed(ctx.mensajes):
        if not ctx.visible(m):
            continue
        para_mi = ctx.para_mi(m)
        if para_mi and m.id not in vistos:
            sin_leer.append(m.titulo)
        propias = [d for d in ctx.destinos[m.id] if para_mi and ctx.es_mio_el_destino(d) and not d.cumplido]
        if m.tipo == "tarea" and propias and m.vence:
            if m.vence < ref:
                vencidas.append(f"{m.titulo} (venció el {m.vence:%d/%m})")
            elif m.vence <= ref + timedelta(days=6):  # de lunes a domingo
                proximas.append(f"{m.titulo} (vence el {m.vence:%d/%m})")
    return {"Reuniones y visitas de esta semana": reuniones_de(db, ctx, u),
            "Sin leer": sin_leer, "Vencidas": vencidas, "Vencen esta semana": proximas}


def reuniones_de(db: Session, ctx: Contexto, u: Usuario) -> list[str]:
    """Las programadas en las que participa, o de sus Emaúses y proyectos, salvo las que dijo que no."""
    ref = hoy()
    no_va = {a.agenda_id for a in db.query(SegAsistencia).filter_by(mail=u.email.lower(), respuesta="no")}
    filas = db.query(SegAgenda).filter(SegAgenda.estado == "programada",
                                       SegAgenda.fecha.between(ref, ref + timedelta(days=6)))
    salida = []
    for ev in sorted(filas, key=lambda e: (e.fecha, e.hora or "")):
        mia = (ev.creado_por == u.id or str(u.id) in (ev.participantes or "").split(",")
               or ev.emaus_id in ctx.mios or ev.proyecto_id in ctx.mis_proyectos)
        if not mia or ev.id in no_va:
            continue
        de = ctx.emaus.get(ev.emaus_id) or ctx.proyectos.get(ev.proyecto_id)
        cuando = f"{DIAS[ev.fecha.weekday()]} {ev.fecha:%d/%m}" + (f" {ev.hora}" if ev.hora else "")
        salida.append(f"{cuando} · {ev.titulo}" + (f" ({de.nombre})" if de else ""))
    return salida


def anuncio() -> tuple[str, str, list[tuple[str, bytes]]] | None:
    """(asunto, texto, adjuntos), o None si falta algún archivo."""
    try:
        asunto, _, texto = (ANUNCIO_DIR / "texto.txt").read_text(encoding="utf-8").partition("\n")
        adjuntos = [(nombre, (ANUNCIO_DIR / archivo).read_bytes()) for archivo, nombre in ANUNCIO_PDF.items()]
    except OSError:
        log.exception("Falta un archivo del anuncio: sale solo el resumen común")
        return None
    return asunto.strip(), texto.strip(), adjuntos


def probar_anuncio(db: Session, para: str) -> dict:
    """Manda el anuncio a una sola casilla de un admin, para revisarlo antes de la fecha."""
    para = para.strip().lower()
    admins = {u.email.lower() for u in db.query(Usuario).filter(Usuario.activo == True)  # noqa: E712
              if rol_de(u) == "admin"}
    if para not in admins:
        return {"ok": False, "error": "La prueba solo sale al mail de ingreso de un administrador"}
    presentacion = anuncio()
    if not presentacion:
        return {"ok": False, "error": "Faltan archivos del anuncio"}
    asunto, texto, adjuntos = presentacion
    enviados = correo.enviar([para], asunto, texto, adjuntos=adjuntos)
    return {"ok": bool(enviados), "mails": len(enviados)}


def enviar_resumen(db: Session) -> dict:
    """Lo dispara una regla semanal de EventBridge. Salvo el anuncio, no manda nada a quien no tiene pendientes."""
    asistencia.leer_casilla(db, espera=0)
    enviados, avisados = 0, 0
    link = f"{get_settings().app_url.rstrip('/')}/pages/seguimiento.html"
    presentacion = anuncio() if hoy() == ANUNCIO_FECHA else None
    for u in db.query(Usuario).filter(Usuario.activo == True).all():  # noqa: E712
        if not puede_entrar(u):  # mientras esté cerrado, solo administradores
            continue
        grupos = {k: v for k, v in pendientes_de(db, u).items() if v}
        nuevo = presentacion if rol_de(u) in ANUNCIO_ROLES else None
        if not grupos and not nuevo:
            continue
        total = sum(len(v) for v in grupos.values())
        lista = "\n\n".join(f"{k}:\n" + "\n".join(f"- {t}" for t in v[:15]) for k, v in grupos.items())
        if nuevo:
            asunto, texto, adjuntos = nuevo
            cuerpo = texto + (f"\n\nEstos son tus pendientes:\n\n{lista}" if grupos else "")
            enviados += len(correo.enviar([u.email], asunto, cuerpo, adjuntos=adjuntos))
        else:
            enviados += len(correo.enviar([u.email], f"[CORApp] Tus pendientes de la semana ({total})",
                                          f"{lista}\n\n{link}"))
        if total:
            avisados += push.avisar(db, [u.id], "CORApp", f"Tenés {total} pendientes", link)
    return {"ok": True, "mails": enviados, "celulares": avisados, "anuncio": bool(presentacion)}
