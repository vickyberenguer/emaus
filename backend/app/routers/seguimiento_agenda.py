"""Agenda: reuniones y visitas programadas, y todo lo que tiene fecha (tareas, etapas, acciones)."""
import re
from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app import asistencia, atl, correo
from app.config import get_settings
from app.database import get_db
from app.invitaciones import ics
from app.models.seguimiento import SegActividad, SegAgenda, SegAsistencia, SegContacto, SegHito
from app.models.usuario import Usuario
from app.routers.seguimiento import (
    TIPOS_ACTIVIDAD, Contexto, cargar_acciones, espacio_propio, evento, hoy, ids_de, mails_de, mis_emaus_ids,
    mis_proyectos_ids, nombre, rol_de, texto, usuario_seg,
)

router = APIRouter(prefix="/seguimiento", tags=["seguimiento"])

ROLES = ("admin", "responsable", "btu")
MAIL = re.compile(r"^[^@\s<>\"',;:]+@[^@\s<>\"',;:]+\.[a-zA-Z]{2,}$")


def mis_espacios(db: Session, u: Usuario) -> tuple[set[int], set[int]]:
    """Emaúses y proyectos cuya agenda ve un usuario (BTU no entra a las fichas)."""
    if rol_de(u) == "btu":
        return set(), set()
    return mis_emaus_ids(db, u), mis_proyectos_ids(db, u)


def puede_ver(u: Usuario, ev: SegAgenda, emaus: set[int], proyectos: set[int]) -> bool:
    return (rol_de(u) == "admin" or ev.creado_por == u.id or u.id in ids_de(ev.participantes)
            or ev.emaus_id in emaus or ev.proyecto_id in proyectos)


@router.get("/agenda")
def agenda(desde: date, hasta: date, db: Session = Depends(get_db), u: Usuario = Depends(usuario_seg)):
    if not timedelta(0) <= hasta - desde <= timedelta(days=100):
        raise HTTPException(400, "El período no es válido")
    ctx = Contexto(db, u)
    emaus, proyectos = mis_espacios(db, u)
    ref = hoy()
    eventos = []

    programadas = db.query(SegAgenda).filter(SegAgenda.fecha.between(desde, hasta), SegAgenda.estado != "cancelada")
    registradas = set()
    for ev in programadas:
        if puede_ver(u, ev, emaus, proyectos):
            eventos.append(evento(ctx, ev))
            if ev.actividad_id:
                registradas.add(ev.actividad_id)

    for a in db.query(SegActividad).filter(SegActividad.fecha.between(desde, hasta)):
        if a.id in registradas or not (a.emaus_id in emaus or a.proyecto_id in proyectos):
            continue
        de = ctx.emaus.get(a.emaus_id) if a.emaus_id else ctx.proyectos.get(a.proyecto_id)
        eventos.append({
            "id": a.id, "clase": "actividad", "tipo": a.tipo, "titulo": a.temas.split("\n")[0][:120],
            "fecha": a.fecha.isoformat(), "espacio": de.nombre if de else None, "detalle": a.temas,
            "emaus_id": a.emaus_id, "proyecto_id": a.proyecto_id, "estado": "hecha",
            "destinos": [{"espacio": f"e:{a.emaus_id}" if a.emaus_id else f"p:{a.proyecto_id}",
                          "personas": [a.creado_por], "cumplido": True}],
        })

    for m in ctx.mensajes:
        if m.tipo != "tarea" or not m.vence or not desde <= m.vence <= hasta or not ctx.visible(m):
            continue
        destinos = []
        for d in ctx.destinos[m.id]:
            if d.usuario_id:
                personas = [d.usuario_id]
            elif d.proyecto_id:
                p = ctx.proyectos.get(d.proyecto_id)
                personas = [i for i in (p.referente_id, p.admin_id) if i] if p else []
            else:
                personas = [x.id for x in ctx.referentes.get(d.emaus_id, [])]
            destinos.append({"espacio": f"e:{d.emaus_id}" if d.emaus_id else f"p:{d.proyecto_id}" if d.proyecto_id else None,
                             "nombre": ctx.nombre_destino(d), "personas": personas, "cumplido": d.cumplido})
        eventos.append({
            "id": m.id, "clase": "tarea", "tipo": "Tarea", "titulo": m.titulo, "fecha": m.vence.isoformat(),
            "espacio": destinos[0]["nombre"] if len(destinos) == 1 else f"{len(destinos)} destinatarios",
            "estado": "vencida" if m.vence < ref else "pendiente", "destinos": destinos,
        })

    for h in db.query(SegHito).filter(SegHito.fecha.between(desde, hasta)):
        p = ctx.proyectos.get(h.proyecto_id)
        if not p or h.proyecto_id not in proyectos:
            continue
        eventos.append({
            "id": h.id, "clase": "proyecto", "tipo": "Rendición" if h.tipo == "rendicion" else "Etapa",
            "titulo": h.texto, "fecha": h.fecha.isoformat(), "espacio": p.nombre, "proyecto_id": p.id,
            "estado": "hecha" if h.hecho else "vencida" if h.fecha < ref else "pendiente",
            "destinos": [{"espacio": f"p:{p.id}", "personas": [i for i in (p.referente_id, p.admin_id) if i],
                          "cumplido": bool(h.hecho)}],
        })
    eventos.sort(key=lambda e: (e["fecha"], e.get("hora") or "", e["titulo"].lower()))

    # las acciones del mes no tienen día: van aparte
    acciones, meses = [], []
    d = desde.replace(day=1)
    while d <= hasta:
        meses.append((d.year, d.month))
        d = (d + timedelta(days=32)).replace(day=1)
    activos = [e for e in ctx.emaus.values() if e.id in emaus and e.activo]
    for anio, mes in meses:
        todas, estados = cargar_acciones(db, date(anio, mes, 1))
        for a in todas:
            if not a.activa or str(mes) not in a.meses.split(",") or (a.desde_anio, a.desde_mes) > (anio, mes):
                continue
            acciones.append({"texto": a.texto, "anio": anio, "mes": mes, "emaus": [
                {"espacio": f"e:{e.id}", "personas": [x.id for x in ctx.referentes.get(e.id, [])],
                 "estado": estados.get((a.id, e.id, mes))} for e in activos]})

    personas = sorted((x for x in ctx.usuarios.values() if x.activo and rol_de(x) in ROLES),
                      key=lambda x: nombre(x).lower())
    return {"eventos": eventos, "acciones": acciones,
            "personas": [{"id": x.id, "nombre": nombre(x), "rol": rol_de(x)} for x in personas],
            "tipos": TIPOS_ACTIVIDAD}


@router.get("/agenda/contactos")
def contactos_para_invitar(emaus_id: int | None = None, proyecto_id: int | None = None,
                           db: Session = Depends(get_db), u: Usuario = Depends(usuario_seg)):
    if rol_de(u) == "btu":
        return []
    de = espacio_propio(db, u, emaus_id, proyecto_id)
    filas = db.query(SegContacto).filter_by(**de).order_by(SegContacto.nombre)
    sugeridos = [{"nombre": c.nombre, "rol": c.rol, "mail": c.mail} for c in filas if c.mail]
    if emaus_id:
        propios = atl.mails(db)
        sugeridos = [{"nombre": f"{nombre(x)} (ATL)", "rol": "ATL", "mail": propios.get(x.id) or x.email}
                     for x in atl.atls_de(db, {emaus_id})] + sugeridos
    return sugeridos


class AgendaIn(BaseModel):
    tipo: str
    titulo: str
    fecha: date
    hora: str | None = None
    duracion_min: int | None = None
    lugar: str | None = None
    detalle: str | None = None
    emaus_id: int | None = None
    proyecto_id: int | None = None
    participantes: list[int] = []
    invitados: str | None = None
    invitar: bool = True


def validar(db: Session, u: Usuario, body: AgendaIn) -> dict:
    if body.tipo not in TIPOS_ACTIVIDAD:
        raise HTTPException(400, "Tipo no válido")
    if body.hora and not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", body.hora):
        raise HTTPException(400, "La hora no es válida")
    if body.duracion_min is not None and not 15 <= body.duracion_min <= 720:
        raise HTTPException(400, "La duración no es válida")
    if body.emaus_id or body.proyecto_id:
        if rol_de(u) == "btu":
            raise HTTPException(403, "Sin acceso a ese Emaús o proyecto")
        espacio_propio(db, u, body.emaus_id, body.proyecto_id)
    participantes = []
    if body.participantes:
        for x in db.query(Usuario).filter(Usuario.id.in_(body.participantes), Usuario.activo == True):  # noqa: E712
            # un referente invita al equipo nacional y a sí mismo
            if rol_de(x) in ROLES and (rol_de(u) != "responsable" or x.id == u.id or rol_de(x) != "responsable"):
                participantes.append(x.id)
    invitados = list(dict.fromkeys(x.lower() for x in re.split(r"[,;\s]+", body.invitados or "") if x))
    if len(invitados) > 10:
        raise HTTPException(400, "Se pueden invitar hasta 10 mails de afuera")
    malos = [x for x in invitados if not MAIL.match(x)]
    if malos:
        raise HTTPException(400, f"Este mail no parece válido: {malos[0]}")
    return {
        "tipo": body.tipo, "titulo": texto(body.titulo, 200, "el título"), "fecha": body.fecha,
        "hora": body.hora or None, "duracion_min": body.duracion_min if body.hora else None,
        "lugar": texto(body.lugar, 300), "detalle": texto(body.detalle, 4000),
        "emaus_id": body.emaus_id, "proyecto_id": body.proyecto_id,
        "participantes": ",".join(map(str, sorted(participantes)))[:500],
        "invitados": ",".join(invitados)[:1000],
    }


def enviar_invitaciones(db: Session, ev: SegAgenda, cambio: bool = False, cancelada: bool = False) -> dict:
    """Manda la invitación (o la anulación) y recuerda a quiénes. Al detalle no sale de la plataforma."""
    s = get_settings()
    usuarios = [x for x in db.query(Usuario).filter(Usuario.id.in_(ids_de(ev.participantes)),
                                                     Usuario.activo == True)]  # noqa: E712
    propios = [x.email.lower() for x in usuarios if s.seguimiento_abierto or rol_de(x) == "admin"]
    externos = [x for x in mails_de(ev.invitados) if s.seguimiento_abierto and x not in propios]
    actuales = [] if cancelada else list(dict.fromkeys(propios + externos))
    antes = mails_de(ev.invitados_avisados)
    anular = [x for x in antes if x not in actuales]

    cuando = f"{ev.fecha:%d/%m/%Y}" + (f" a las {ev.hora} (hora de Argentina)" if ev.hora else "")
    link = f"{s.app_url.rstrip('/')}/pages/seguimiento.html#agenda-{ev.fecha.isoformat()}"

    def mandar(para: list[str], metodo: str, encabezado: str, con_link: bool) -> list[str]:
        def cuerpo(x: str) -> str:
            texto_ = f"{encabezado}: {ev.titulo}\n{ev.tipo} · {cuando}"
            texto_ += f"\nLugar: {ev.lugar}" if ev.lugar else ""
            if metodo == "REQUEST":
                texto_ += f"\n\nConfirmá si vas: {s.app_url.rstrip('/')}/pages/asistencia.html#{asistencia.codigo(ev.id, x)}"
            return texto_ + (f"\n\nVer en CORApp: {link}" if con_link else "")

        def calendario(x: str) -> tuple[str, str]:
            return metodo, ics(
                uid=f"agenda-{ev.id}@relevamientoemaus", secuencia=ev.secuencia, metodo=metodo, titulo=ev.titulo,
                fecha=ev.fecha, hora=ev.hora, duracion_min=ev.duracion_min, lugar=ev.lugar,
                descripcion=f"{ev.tipo}. Agendado en CORApp.",
                organizador=s.smtp_user or "no-responder@relevamientoemaus.netlify.app", para=x)

        return correo.enviar(para, f"[CORApp] {encabezado}: {ev.titulo} — {ev.fecha:%d/%m}", cuerpo, calendario) if para else []

    encabezado = "Cambio" if cambio else "Invitación"
    enviados = (mandar([x for x in actuales if x in propios], "REQUEST", encabezado, True)
                + mandar([x for x in actuales if x not in propios], "REQUEST", encabezado, False))
    mandar(anular, "CANCEL", "Cancelada", False)
    ev.invitados_avisados = ",".join(dict.fromkeys(
        enviados + [x for x in antes if x in actuales]))[:2000]
    db.commit()
    return {"pedidos": len(actuales), "enviados": len(enviados), "anulados": len(anular),
            "configurado": correo.configurado(), "abierto": s.seguimiento_abierto}


def propio(db: Session, u: Usuario, agenda_id: int) -> SegAgenda:
    ev = db.get(SegAgenda, agenda_id)
    if not ev or ev.estado == "cancelada" or not puede_ver(u, ev, *mis_espacios(db, u)):
        raise HTTPException(404, "No se encontró en la agenda")
    if not (rol_de(u) == "admin" or ev.creado_por == u.id):
        raise HTTPException(403, "Solo quien lo programó o coordinación puede cambiarlo")
    if ev.estado == "hecha":
        raise HTTPException(400, "Ya está registrada como actividad")
    return ev


@router.post("/agenda", status_code=201)
def programar(body: AgendaIn, db: Session = Depends(get_db), u: Usuario = Depends(usuario_seg)):
    datos = validar(db, u, body)
    if body.fecha < hoy():
        raise HTTPException(400, "Para algo que ya pasó, usá \"Registrar actividad\"")
    ev = SegAgenda(**datos, creado_por=u.id)
    db.add(ev)
    db.commit()
    return {"id": ev.id, "invitacion": enviar_invitaciones(db, ev) if body.invitar else None}


@router.put("/agenda/{agenda_id}")
def cambiar(agenda_id: int, body: AgendaIn, db: Session = Depends(get_db), u: Usuario = Depends(usuario_seg)):
    ev = propio(db, u, agenda_id)
    datos = validar(db, u, body)
    if body.fecha != ev.fecha and body.fecha < hoy():
        raise HTTPException(400, "La fecha nueva no puede ser anterior a hoy")
    otro_horario = (datos["fecha"], datos["hora"]) != (ev.fecha, ev.hora)
    for campo, valor in datos.items():
        setattr(ev, campo, valor)
    ev.secuencia += 1
    if otro_horario:  # hay que volver a confirmar
        ev.secuencia_horario = ev.secuencia
        db.query(SegAsistencia).filter_by(agenda_id=ev.id).delete()
    ya_invitados = bool(ev.invitados_avisados)
    db.commit()
    return {"id": ev.id, "invitacion": enviar_invitaciones(db, ev, cambio=ya_invitados) if body.invitar else None}


@router.delete("/agenda/{agenda_id}")
def cancelar(agenda_id: int, db: Session = Depends(get_db), u: Usuario = Depends(usuario_seg)):
    ev = propio(db, u, agenda_id)
    ev.estado = "cancelada"
    ev.secuencia += 1
    db.commit()
    return {"invitacion": enviar_invitaciones(db, ev, cancelada=True)}


@router.post("/agenda/respuestas")
def revisar_respuestas(db: Session = Depends(get_db), u: Usuario = Depends(usuario_seg)):
    """Lo pide la pantalla al abrir la agenda: lee la casilla por si alguien contestó."""
    return {"nuevas": asistencia.leer_casilla(db)}
