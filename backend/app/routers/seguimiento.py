"""Módulo Seguimiento: el día a día de cada Emaús (actividades, tareas, alertas, novedades)."""
import re
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app import correo, push
from app.asignaciones import reconciliar
from app.config import get_settings
from app.database import get_db
from app.models.btu import BtuBeca, BtuPersona
from app.models.control import ControlRelevamiento
from app.models.emaus import Diocesis, Emaus, ResponsableEmaus
from app.models.espacio_educativo import EspacioEducativo, RelevamientoEE
from app.models.establecimiento import EstablecimientoArticulado, EstablecimientoEstado
from app.models.pastoral_pi import PastoralPI
from app.models.relevamiento import Relevamiento
from app.models.seguimiento import (
    SegAccion, SegAccionEstado, SegActividad, SegAdjunto, SegAsignacion, SegContacto, SegDestino,
    SegMensaje, SegMeta, SegPriorizacion, SegProyecto, SegRespuesta, SegVisto,
)
from app.models.taller import Taller
from app.models.usuario import Usuario
from app.routers.auth import get_current_user

router = APIRouter(prefix="/seguimiento", tags=["seguimiento"])

TIPOS_ACTIVIDAD = ["Reunión presencial", "Reunión virtual", "Llamada", "WhatsApp",
                   "Viaje / visita", "Capacitación o encuentro"]
ROLES_CONTACTO = ["Coordinación", "ATL", "Grupo motor", "Educador/a", "Líder de PI", "Capacitadora"]
TEMAS = ["Equipo", "Espacios Educativos", "Infraestructura", "Becas", "Rendiciones",
         "Institucional", "Otro"]


# ============================================================
# Acceso y utilidades
# ============================================================

def rol_de(u: Usuario) -> str:
    return getattr(u.rol, "value", u.rol)


def puede_entrar(u: Usuario) -> bool:
    if rol_de(u) == "admin":
        return True
    return get_settings().seguimiento_abierto and rol_de(u) in ("responsable", "btu")


def usuario_seg(u: Usuario = Depends(get_current_user)) -> Usuario:
    """Puede usar la bandeja (admin siempre; referentes y BTU cuando se abra)."""
    if not puede_entrar(u):
        raise HTTPException(403, "Todavía no tenés acceso a Seguimiento")
    return u


def usuario_panel(u: Usuario = Depends(usuario_seg)) -> Usuario:
    if rol_de(u) == "btu":
        raise HTTPException(403, "Este rol usa solo la bandeja")
    return u


def solo_admin(u: Usuario = Depends(usuario_seg)) -> Usuario:
    if rol_de(u) != "admin":
        raise HTTPException(403, "Solo coordinación puede hacer esto")
    return u


def hoy() -> date:
    return datetime.now(timezone(timedelta(hours=-3))).date()


def ahora() -> datetime:
    """Hora argentina, para mostrar la fecha correcta."""
    return datetime.now(timezone(timedelta(hours=-3))).replace(tzinfo=None)


def semestre_de(d: date) -> str:
    return "1" if d.month <= 6 else "2"


def nombre(u: Usuario | None) -> str:
    return f"{u.nombre} {u.apellido}".strip() if u else "—"


def texto(valor: str | None, largo: int, obligatorio: str | None = None) -> str | None:
    valor = (valor or "").strip()[:largo]
    if not valor and obligatorio:
        raise HTTPException(400, f"Falta {obligatorio}")
    return valor or None


def mis_emaus_ids(db: Session, u: Usuario) -> set[int]:
    if rol_de(u) == "responsable":
        return {r.emaus_id for r in db.query(ResponsableEmaus).filter_by(responsable_id=u.id)}
    return {e.id for e in db.query(Emaus.id).filter(Emaus.activo == True)}  # noqa: E712


def emaus_propio(db: Session, u: Usuario, emaus_id: int) -> Emaus:
    emaus = db.get(Emaus, emaus_id)
    if not emaus or emaus_id not in mis_emaus_ids(db, u):
        raise HTTPException(404, "Emaús no encontrado")
    return emaus


def mis_proyectos_ids(db: Session, u: Usuario) -> set[int]:
    q = db.query(SegProyecto.id).filter(SegProyecto.activo == True)  # noqa: E712
    if rol_de(u) == "responsable":
        q = q.filter(SegProyecto.referente_id == u.id)
    return {x.id for x in q}


def espacio_propio(db: Session, u: Usuario, emaus_id: int | None, proyecto_id: int | None) -> dict:
    """De qué es un registro: de un Emaús o de un proyecto, y que sea del usuario."""
    if bool(emaus_id) == bool(proyecto_id):
        raise HTTPException(400, "Falta indicar el Emaús o el proyecto")
    if emaus_id:
        emaus_propio(db, u, emaus_id)
        return {"emaus_id": emaus_id}
    if proyecto_id not in mis_proyectos_ids(db, u):
        raise HTTPException(404, "Proyecto no encontrado")
    return {"proyecto_id": proyecto_id}


def referentes_por_emaus(db: Session) -> dict[int, list[Usuario]]:
    out = defaultdict(list)
    q = (db.query(ResponsableEmaus.emaus_id, Usuario)
         .join(Usuario, Usuario.id == ResponsableEmaus.responsable_id)
         .filter(Usuario.activo == True))  # noqa: E712
    for emaus_id, u in q:
        out[emaus_id].append(u)
    return out


# ============================================================
# Mensajes: quién ve, quién marca, a quién se avisa
# ============================================================

class Contexto:
    """Mensajes con sus destinos, cargados de una vez."""

    def __init__(self, db: Session, user: Usuario):
        self.db = db
        self.user = user
        self.admin = rol_de(user) == "admin"
        self.usuarios = {u.id: u for u in db.query(Usuario)}
        self.emaus = {e.id: e for e in db.query(Emaus)}
        self.referentes = referentes_por_emaus(db)
        self.proyectos = {p.id: p for p in db.query(SegProyecto)}
        es_referente = rol_de(user) == "responsable"
        self.mios = mis_emaus_ids(db, user) if es_referente else set()
        # un referente: sus proyectos; un admin: los que eligió seguir
        self.mis_proyectos = (mis_proyectos_ids(db, user) if es_referente else
                              {p.id for p in self.proyectos.values() if p.activo and p.admin_id == user.id})
        self.destinos = defaultdict(list)
        for d in db.query(SegDestino).order_by(SegDestino.id):
            self.destinos[d.mensaje_id].append(d)
        self.mensajes = db.query(SegMensaje).order_by(SegMensaje.id.desc()).all()

    def autor(self, m: SegMensaje) -> str:
        return nombre(self.usuarios.get(m.creado_por)) if m.creado_por else "CORApp (automático)"

    def es_mio_el_destino(self, d: SegDestino) -> bool:
        return (d.usuario_id == self.user.id or d.emaus_id in self.mios
                or d.proyecto_id in self.mis_proyectos)

    def para_mi(self, m: SegMensaje) -> bool:
        if m.solo_nacional and rol_de(self.user) == "responsable":
            return False
        if m.creado_por == self.user.id:  # lo propio es "para mí" solo si me lo asigné
            return any(d.usuario_id == self.user.id for d in self.destinos[m.id])
        return any(self.es_mio_el_destino(d) for d in self.destinos[m.id])

    def visible(self, m: SegMensaje) -> bool:
        return self.admin or m.creado_por == self.user.id or self.para_mi(m)

    def puede_marcar(self, m: SegMensaje, d: SegDestino) -> bool:
        if m.tipo == "novedad":
            return False
        if self.admin or self.es_mio_el_destino(d):
            return True
        return m.tipo == "alerta" and m.creado_por == self.user.id

    def personas(self, m: SegMensaje) -> list[Usuario]:
        """A quiénes les llega (sin quien lo escribió)."""
        out = {}
        for d in self.destinos[m.id]:
            if d.usuario_id:
                candidatos = [self.usuarios.get(d.usuario_id)]
            elif d.proyecto_id:
                proyecto = self.proyectos.get(d.proyecto_id)
                candidatos = ([self.usuarios.get(i) for i in (proyecto.referente_id, proyecto.admin_id)]
                              if proyecto else [])
            else:
                candidatos = self.referentes.get(d.emaus_id, [])
            for u in candidatos:
                if not u or not u.activo or u.id == m.creado_por:
                    continue
                if m.solo_nacional and rol_de(u) == "responsable":
                    continue
                out[u.id] = u
        return list(out.values())

    def nombre_destino(self, d: SegDestino) -> str:
        if d.emaus_id:
            e = self.emaus.get(d.emaus_id)
            return e.nombre if e else "Emaús"
        if d.proyecto_id:
            proyecto = self.proyectos.get(d.proyecto_id)
            return proyecto.nombre if proyecto else "Proyecto"
        return nombre(self.usuarios.get(d.usuario_id))


def serializar(ctx: Contexto, m: SegMensaje, respuestas, vistos) -> dict:
    destinos = ctx.destinos[m.id]
    visto = vistos.get(m.id, set())
    para_mi = ctx.para_mi(m)
    es_mio = m.creado_por == ctx.user.id
    personas = ctx.personas(m)
    return {
        "id": m.id, "tipo": m.tipo, "titulo": m.titulo, "detalle": m.detalle, "tema": m.tema,
        "vence": m.vence, "urgente": m.urgente, "solo_nacional": m.solo_nacional, "para": m.para,
        "de": ctx.autor(m), "es_mio": es_mio, "para_mi": para_mi,
        "puede_borrar": es_mio or ctx.admin, "fecha": m.creado_en,
        "sin_leer": (para_mi or es_mio) and ctx.user.id not in visto,
        "cerrada": m.tipo != "novedad" and all(d.cumplido for d in destinos),
        "cumplidos": sum(d.cumplido for d in destinos),
        "destinos": [{
            "id": d.id, "emaus_id": d.emaus_id, "proyecto_id": d.proyecto_id, "usuario_id": d.usuario_id,
            "nombre": ctx.nombre_destino(d), "asignado": d.asignado, "cumplido": d.cumplido,
            "puede_marcar": ctx.puede_marcar(m, d),
        } for d in destinos],
        "enterados": sum(u.id in visto for u in personas),
        "faltan": [nombre(u) for u in personas if u.id not in visto] if (es_mio or ctx.admin) else [],
        "personas": len(personas),
        "respuestas": [{"de": nombre(ctx.usuarios.get(r.usuario_id)), "texto": r.texto,
                        "fecha": r.creado_en} for r in respuestas.get(m.id, [])],
    }


def mensajes_de(db: Session, ctx: Contexto, filtro=None) -> list[dict]:
    lista = [m for m in ctx.mensajes if ctx.visible(m) and (filtro is None or filtro(m))]
    ids = [m.id for m in lista]
    respuestas, vistos = defaultdict(list), defaultdict(set)
    if ids:
        for r in db.query(SegRespuesta).filter(SegRespuesta.mensaje_id.in_(ids)).order_by(SegRespuesta.id):
            respuestas[r.mensaje_id].append(r)
        for v in db.query(SegVisto).filter(SegVisto.mensaje_id.in_(ids)):
            vistos[v.mensaje_id].add(v.usuario_id)
    return [serializar(ctx, m, respuestas, vistos) for m in lista]


def aviso_externo(ctx: Contexto, m: SegMensaje, por_mail: bool) -> dict:
    """Mail y links de WhatsApp. Afuera va solo el título y el link, nunca el detalle."""
    s = get_settings()
    personas = ctx.personas(m)
    if not s.seguimiento_abierto:
        personas = [u for u in personas if rol_de(u) == "admin"]
    etiqueta = {"tarea": "Tarea", "alerta": "Alerta", "novedad": "Novedad"}[m.tipo]
    link = f"{s.app_url.rstrip('/')}/pages/seguimiento.html#mensaje-{m.id}"
    cuerpo = f"{etiqueta}{' urgente' if m.urgente else ''}: {m.titulo}\n{link}"
    enviados = []
    if por_mail:
        enviados = correo.enviar([u.email for u in personas], f"[CORApp] {etiqueta}: {m.titulo}",
                                 f"{cuerpo}\n\nDe: {ctx.autor(m)}")
    avisados = push.avisar(ctx.db, [u.id for u in personas], f"CORApp · {etiqueta}", m.titulo, link, m.urgente)
    return {
        "push_enviados": avisados, "mail_configurado": correo.configurado(), "mail_pedido": por_mail,
        "mails_enviados": len(enviados), "abierto": s.seguimiento_abierto, "texto": cuerpo,
        "personas": [{"nombre": nombre(u),
                      "telefono": re.sub(r"\D", "", u.telefono or "") or None} for u in personas],
    }


# ============================================================
# Acciones mensuales
# ============================================================

def acciones_del_semestre(acciones, estados, emaus_id: int, ref: date) -> list[dict]:
    """Acciones que le tocaron a un Emaús desde el inicio del semestre hasta el mes actual."""
    out = []
    primero = 1 if ref.month <= 6 else 7
    for mes in range(primero, ref.month + 1):
        for a in acciones:
            if not a.activa or str(mes) not in a.meses.split(","):
                continue
            if (a.desde_anio, a.desde_mes) > (ref.year, mes):
                continue
            estado = estados.get((a.id, emaus_id, mes))
            out.append({"accion_id": a.id, "texto": a.texto, "anio": ref.year, "mes": mes,
                        "estado": estado, "vencida": estado is None and mes < ref.month})
    return out


def cargar_acciones(db: Session, ref: date):
    acciones = db.query(SegAccion).order_by(SegAccion.id).all()
    estados = {(e.accion_id, e.emaus_id, e.mes): e.estado
               for e in db.query(SegAccionEstado).filter(SegAccionEstado.anio == ref.year)}
    return acciones, estados


def semaforo(dias_act, dias_nov, vencidas: int, alcance, espera_novedades: bool = True) -> tuple[str, list[str]]:
    rojo, amarillo = [], []
    if dias_act is None and not vencidas and alcance is None:
        return "gris", ["Sin registros todavía"]
    if dias_act is not None and dias_act > 45:
        rojo.append(f"{dias_act} días sin actividad")
    elif dias_act is not None and dias_act > 30:
        amarillo.append(f"{dias_act} días sin actividad")
    if espera_novedades and dias_act is not None and (dias_nov is None or dias_nov > 30):
        amarillo.append("Sin novedades hace más de 30 días")
    if vencidas >= 2:
        rojo.append(f"{vencidas} tareas o acciones vencidas")
    elif vencidas == 1:
        amarillo.append("1 tarea o acción vencida")
    if alcance is not None and alcance < 60:
        rojo.append(f"Alcance {alcance}%")
    elif alcance is not None and alcance < 80:
        amarillo.append(f"Alcance {alcance}%")
    if rojo:
        return "rojo", rojo + amarillo
    return ("amarillo", amarillo) if amarillo else ("verde", [])


def pendientes(ctx: Contexto, campo: str, valor: int, ids_ref: set[int]):
    """Tareas sin cumplir, alertas abiertas y última novedad del referente de un Emaús o proyecto."""
    tareas, alertas, novedades = [], 0, []
    for m in ctx.mensajes:
        if not ctx.visible(m):
            continue
        for d in ctx.destinos[m.id]:
            if getattr(d, campo) != valor:
                continue
            if m.tipo == "tarea" and not d.cumplido:
                tareas.append(m)
            elif m.tipo == "alerta" and not d.cumplido:
                alertas += 1
            elif m.tipo == "novedad" and m.creado_por in ids_ref:
                # solo lo que informa el referente cuenta como novedad
                novedades.append(m.creado_en.date())
    return tareas, alertas, max(novedades, default=None)


def resumen_emaus(db: Session, ctx: Contexto, ids: set[int]) -> list[dict]:
    """Una fila del panel por Emaús, con los datos reales de la plataforma."""
    ref = hoy()
    if not ids:
        return []
    diocesis = {d.id: d.nombre for d in db.query(Diocesis)}
    actividades = defaultdict(list)
    for a in db.query(SegActividad.emaus_id, SegActividad.fecha).filter(SegActividad.emaus_id.in_(ids)):
        actividades[a.emaus_id].append(a.fecha)

    control = {}
    for c in db.query(ControlRelevamiento).filter(ControlRelevamiento.emaus_id.in_(ids)).order_by(
            ControlRelevamiento.anio, ControlRelevamiento.semestre):
        control[c.emaus_id] = c  # queda el último período

    ee_activos = defaultdict(int)
    for e in db.query(EspacioEducativo.emaus_id).filter(
            EspacioEducativo.emaus_id.in_(ids), EspacioEducativo.activo == True):  # noqa: E712
        ee_activos[e.emaus_id] += 1

    becas = defaultdict(lambda: {"activas": 0, "certificados_pendientes": 0})
    for b in db.query(BtuBeca.emaus_id, BtuBeca.estado, BtuBeca.certificado_estado).filter(
            BtuBeca.emaus_id.in_(ids), BtuBeca.anio == ref.year):
        if b.estado == "activa":
            becas[b.emaus_id]["activas"] += 1
            if b.certificado_estado == "pendiente":
                becas[b.emaus_id]["certificados_pendientes"] += 1

    metas = defaultdict(list)
    for m in db.query(SegMeta).filter(SegMeta.emaus_id.in_(ids), SegMeta.anio == ref.year,
                                      SegMeta.semestre == semestre_de(ref)):
        metas[m.emaus_id].append(m.cumplida)

    acciones, estados = cargar_acciones(db, ref)
    filas = []
    for eid in ids:
        e = ctx.emaus[eid]
        referentes = ctx.referentes.get(eid, [])
        ids_ref = {u.id for u in referentes}
        tareas, alertas, ult_nov = pendientes(ctx, "emaus_id", eid, ids_ref)
        tareas_vencidas = sum(1 for m in tareas if m.vence and m.vence < ref)
        del_semestre = acciones_del_semestre(acciones, estados, eid, ref)
        del_mes = [a for a in del_semestre if a["mes"] == ref.month and a["estado"] != "no_aplica"]
        acc_vencidas = sum(a["vencida"] for a in del_semestre)
        ult_act = max(actividades[eid], default=None)
        lista_metas = metas[eid]
        marcadas = [m for m in lista_metas if m is not None]
        alcance = round(100 * sum(marcadas) / len(marcadas)) if marcadas else None
        color, motivos = semaforo(
            (ref - ult_act).days if ult_act else None,
            (ref - ult_nov).days if ult_nov else None,
            tareas_vencidas + acc_vencidas, alcance)
        proximas = sorted(tareas, key=lambda m: (m.vence is None, m.vence or ref, m.id))
        c = control.get(eid)
        filas.append({
            "id": eid, "nombre": e.nombre, "diocesis": diocesis.get(e.diocesis_id, "—"),
            "referente": ", ".join(nombre(u) for u in referentes) or "Sin referente",
            "semaforo": color, "motivos": motivos,
            "ultima_actividad": ult_act, "ultima_novedad": ult_nov,
            "tareas_abiertas": len(tareas), "tareas_vencidas": tareas_vencidas,
            "alertas": alertas,
            "acciones_hechas": sum(a["estado"] == "hecha" for a in del_mes),
            "acciones_total": len(del_mes), "acciones_vencidas": acc_vencidas,
            "ee_activos": ee_activos[eid],
            "ee_completos": c.ee_declarados_completos if c else None,
            "ee_total": c.ee_count if c else None,
            "periodo": f"{c.semestre}º semestre {c.anio}" if c else None,
            "becas": becas[eid]["activas"],
            "certificados_pendientes": becas[eid]["certificados_pendientes"],
            "metas_cumplidas": sum(bool(m) for m in lista_metas), "metas_total": len(lista_metas),
            "alcance": alcance,
            "proximo_paso": proximas[0].titulo if proximas else None,
        })
    orden = {"rojo": 0, "amarillo": 1, "gris": 2, "verde": 3}
    return sorted(filas, key=lambda f: (orden[f["semaforo"]], f["nombre"]))


# ============================================================
# Consulta
# ============================================================

@router.get("/acceso")
def acceso(u: Usuario = Depends(get_current_user)):
    return {"habilitado": puede_entrar(u), "abierto": get_settings().seguimiento_abierto}


@router.get("/opciones")
def opciones(db: Session = Depends(get_db), u: Usuario = Depends(usuario_seg)):
    """Todo lo que hace falta para armar los formularios."""
    refs = referentes_por_emaus(db)
    ids = mis_emaus_ids(db, u)
    diocesis = {d.id: d.nombre for d in db.query(Diocesis)}
    emaus = [{"id": e.id, "nombre": e.nombre, "diocesis": diocesis.get(e.diocesis_id, "—")}
             for e in db.query(Emaus).order_by(Emaus.nombre) if e.id in ids and e.activo]
    activos = db.query(Usuario).filter(Usuario.activo == True).order_by(Usuario.nombre).all()  # noqa: E712
    con_emaus = {x.id for lista in refs.values() for x in lista}
    con_emaus |= {p.referente_id for p in db.query(SegProyecto).filter(SegProyecto.activo == True)}  # noqa: E712
    mis_p = mis_proyectos_ids(db, u)
    proyectos = [{"id": p.id, "nombre": p.nombre, "diocesis": diocesis.get(p.diocesis_id, "—")}
                 for p in db.query(SegProyecto).order_by(SegProyecto.nombre) if p.id in mis_p]
    return {
        "yo": {"id": u.id, "nombre": nombre(u), "rol": rol_de(u)},
        "abierto": get_settings().seguimiento_abierto,
        "emaus": emaus, "proyectos": proyectos,
        "diocesis": [{"id": i, "nombre": n} for i, n in sorted(diocesis.items(), key=lambda x: x[1])],
        "priorizaciones": [{"id": x.id, "nombre": x.nombre} for x in
                           db.query(SegPriorizacion).filter(SegPriorizacion.activa == True)],  # noqa: E712
        "adjuntos": bool(get_settings().s3_bucket_adjuntos), "clave_push": push.clave_publica(),
        "equipo": [{"id": x.id, "nombre": nombre(x)} for x in activos
                   if rol_de(x) in ("admin", "btu") and x.id != u.id],
        "referentes": [{"id": x.id, "nombre": nombre(x)} for x in activos
                       if rol_de(x) == "responsable" and x.id in con_emaus],
        "admins": [{"id": x.id, "nombre": nombre(x)} for x in activos if rol_de(x) == "admin"],
        "referentes_todos": [{"id": x.id, "nombre": nombre(x)} for x in activos if rol_de(x) == "responsable"],
        "tipos_actividad": TIPOS_ACTIVIDAD, "roles_contacto": ROLES_CONTACTO, "temas": TEMAS,
    }


@router.get("/panel")
def panel(db: Session = Depends(get_db), u: Usuario = Depends(usuario_panel)):
    ctx = Contexto(db, u)
    activos = {i for i, e in ctx.emaus.items() if e.activo}
    return resumen_emaus(db, ctx, mis_emaus_ids(db, u) & activos)


def seguimiento_de(db: Session, ctx: Contexto, campo: str, valor: int) -> dict:
    """Actividades, mensajes, contactos y metas de un Emaús o un proyecto."""
    actividades = (db.query(SegActividad).filter(getattr(SegActividad, campo) == valor)
                   .order_by(SegActividad.fecha.desc(), SegActividad.id.desc()).all())
    adjuntos = defaultdict(list)
    for a in db.query(SegAdjunto).filter(SegAdjunto.subido == True,  # noqa: E712
                                         SegAdjunto.actividad_id.in_([x.id for x in actividades])):
        adjuntos[a.actividad_id].append({"id": a.id, "nombre": a.nombre, "tipo": a.tipo})
    return {
        "actividades": [{
            "id": a.id, "tipo": a.tipo, "fecha": a.fecha, "con_quien": a.con_quien, "temas": a.temas,
            "de": nombre(ctx.usuarios.get(a.creado_por)), "adjuntos": adjuntos[a.id],
            "puede_borrar": ctx.admin or a.creado_por == ctx.user.id,
        } for a in actividades],
        "mensajes": mensajes_de(db, ctx, lambda m: any(getattr(d, campo) == valor for d in ctx.destinos[m.id])),
        "contactos": [{"id": c.id, "nombre": c.nombre, "rol": c.rol, "telefono": c.telefono, "mail": c.mail}
                      for c in db.query(SegContacto)
                      .filter(getattr(SegContacto, campo) == valor, SegContacto.activo == True)  # noqa: E712
                      .order_by(SegContacto.nombre)],
        "metas": [{"id": m.id, "anio": m.anio, "semestre": m.semestre, "texto": m.texto, "cumplida": m.cumplida}
                  for m in db.query(SegMeta).filter(getattr(SegMeta, campo) == valor)
                  .order_by(SegMeta.anio.desc(), SegMeta.semestre.desc(), SegMeta.id)],
    }


def historial(db: Session, ctx: Contexto, emaus_id: int) -> list[dict]:
    reconciliar(db, [emaus_id])
    filas = db.query(SegAsignacion).filter_by(emaus_id=emaus_id).all()
    filas.sort(key=lambda f: (f.hasta is not None, -f.id))
    return [{"nombre": nombre(ctx.usuarios.get(f.usuario_id)), "desde": f.desde, "hasta": f.hasta}
            for f in filas]


@router.get("/emaus/{emaus_id}")
def ficha(emaus_id: int, db: Session = Depends(get_db), u: Usuario = Depends(usuario_panel)):
    emaus_propio(db, u, emaus_id)
    ctx = Contexto(db, u)
    ref = hoy()
    acciones, estados = cargar_acciones(db, ref)

    ultimo = (db.query(Relevamiento).filter_by(emaus_id=emaus_id)
              .order_by(Relevamiento.anio.desc(), Relevamiento.semestre.desc()).first())
    asistentes = {}
    talleres, establecimientos, pi = [], [], None
    if ultimo:
        campos = ["0_6", "7_14", "15_24", "25_35", "35_50", "mas_50"]
        for r in db.query(RelevamientoEE).filter_by(relevamiento_id=ultimo.id):
            valores = [getattr(r, f"asistentes_{c}") for c in campos]
            if any(v is not None for v in valores):
                asistentes[r.espacio_educativo_id] = sum(v or 0 for v in valores)
        talleres = [{"eje": t.eje, "tematica": t.tematica, "participantes": t.cantidad_participantes}
                    for t in db.query(Taller).filter_by(relevamiento_id=ultimo.id)]
        establecimientos = [
            {"nombre": est.nombre, "localidad": est.localidad}
            for _, est in db.query(EstablecimientoArticulado, EstablecimientoEstado)
            .join(EstablecimientoEstado,
                  EstablecimientoEstado.id == EstablecimientoArticulado.establecimiento_id)
            .filter(EstablecimientoArticulado.relevamiento_id == ultimo.id)]
        p = db.query(PastoralPI).filter_by(relevamiento_id=ultimo.id).first()
        if p:
            pi = {"Comunidades": p.comunidades_total, "Capacitadoras": p.capacitadoras,
                  "Líderes": p.lideres, "Familias": p.familias,
                  "Niños de 0 a 3": p.ninos_0_3, "Niños de 4 a 6": p.ninos_4_6}

    ees = [{"id": e.id, "nombre": e.nombre, "direccion": e.direccion,
            "ubicacion": e.geolocalizacion, "asistentes": asistentes.get(e.id)}
           for e in db.query(EspacioEducativo).filter_by(emaus_id=emaus_id, activo=True)
           .order_by(EspacioEducativo.nombre)]

    becas = [{"nombre": p.apellido_nombres, "carrera": b.carrera, "estado": b.estado,
              "certificado": b.certificado_estado, "espacio": b.espacio_educativo}
             for b, p in db.query(BtuBeca, BtuPersona)
             .join(BtuPersona, BtuPersona.id == BtuBeca.persona_id)
             .filter(BtuBeca.emaus_id == emaus_id, BtuBeca.anio == ref.year)
             .order_by(BtuPersona.apellido_nombres)]

    return {
        "resumen": resumen_emaus(db, ctx, {emaus_id})[0],
        **seguimiento_de(db, ctx, "emaus_id", emaus_id),
        "historial": historial(db, ctx, emaus_id),
        "acciones": acciones_del_semestre(acciones, estados, emaus_id, ref),
        "relevamiento": {"periodo": f"{ultimo.semestre.value if hasattr(ultimo.semestre, 'value') else ultimo.semestre}º semestre {ultimo.anio}"} if ultimo else None,
        "espacios": ees, "talleres": talleres, "establecimientos": establecimientos,
        "pastoral": pi, "becas": becas,
    }


@router.get("/mensajes")
def bandeja(db: Session = Depends(get_db), u: Usuario = Depends(usuario_seg)):
    return mensajes_de(db, Contexto(db, u))


# ============================================================
# Mensajes: alta y cambios
# ============================================================

class MensajeIn(BaseModel):
    tipo: str
    titulo: str
    detalle: str | None = None
    tema: str | None = None
    vence: date | None = None
    urgente: bool = False
    solo_nacional: bool = False
    para: str
    emaus_ids: list[int] = []
    proyecto_ids: list[int] = []
    usuario_ids: list[int] = []
    asignado: str | None = None
    por_mail: bool = True


def crear_mensaje(db: Session, u: Usuario, body: MensajeIn) -> SegMensaje:
    rol = rol_de(u)
    if body.tipo not in ("tarea", "alerta", "novedad"):
        raise HTTPException(400, "Tipo no válido")
    titulo = texto(body.titulo, 200, "el título")
    activos = {e.id for e in db.query(Emaus).filter(Emaus.activo == True)}  # noqa: E712
    referentes = referentes_por_emaus(db)
    ids_ref = {x.id for lista in referentes.values() for x in lista}
    ids_ref |= {p.referente_id for p in db.query(SegProyecto).filter(SegProyecto.activo == True)  # noqa: E712
                if p.referente_id}
    equipo = {x.id for x in db.query(Usuario).filter(Usuario.activo == True)  # noqa: E712
              if rol_de(x) in ("admin", "btu")}

    emaus_ids, usuario_ids, proyecto_ids = [], [], []
    if body.para == "todos" and rol == "admin":
        emaus_ids = sorted(activos)
    elif body.para == "referentes" and rol == "admin":
        usuario_ids = sorted(ids_ref - {u.id})
    elif body.para == "algunos":
        permitidos = activos & mis_emaus_ids(db, u)
        emaus_ids = [i for i in dict.fromkeys(body.emaus_ids) if i in permitidos]
        mios = mis_proyectos_ids(db, u)
        proyecto_ids = [i for i in dict.fromkeys(body.proyecto_ids) if i in mios]
    elif body.para == "personas":
        permitidos = equipo if rol == "responsable" else equipo | ids_ref
        # uno puede asignarse tareas y alertas; una novedad propia no informa a nadie
        permitidos = permitidos - {u.id} if body.tipo == "novedad" else permitidos | {u.id}
        usuario_ids = [i for i in dict.fromkeys(body.usuario_ids) if i in permitidos]
    else:
        raise HTTPException(403, "No podés mandar a ese grupo")
    if not emaus_ids and not usuario_ids and not proyecto_ids:
        raise HTTPException(400, "Elegí para quién es")

    m = SegMensaje(
        tipo=body.tipo, titulo=titulo, detalle=texto(body.detalle, 4000),
        tema=body.tema if body.tema in TEMAS else "Otro",
        vence=body.vence if body.tipo == "tarea" else None, urgente=body.urgente,
        solo_nacional=body.solo_nacional and rol != "responsable", para=body.para,
        creado_por=u.id, creado_en=ahora(),
    )
    db.add(m)
    db.flush()
    asignado = texto(body.asignado, 200) if body.tipo == "tarea" and len(emaus_ids) + len(proyecto_ids) == 1 else None
    db.add_all([SegDestino(mensaje_id=m.id, emaus_id=i, asignado=asignado) for i in emaus_ids])
    db.add_all([SegDestino(mensaje_id=m.id, proyecto_id=i, asignado=asignado) for i in proyecto_ids])
    db.add_all([SegDestino(mensaje_id=m.id, usuario_id=i) for i in usuario_ids])
    db.add(SegVisto(mensaje_id=m.id, usuario_id=u.id))
    db.commit()
    return m


@router.post("/mensajes", status_code=201)
def nuevo_mensaje(body: MensajeIn, db: Session = Depends(get_db), u: Usuario = Depends(usuario_seg)):
    m = crear_mensaje(db, u, body)
    ctx = Contexto(db, u)
    return {"id": m.id, "aviso": aviso_externo(ctx, m, body.por_mail)}


def mensaje_visible(db: Session, u: Usuario, mensaje_id: int) -> tuple[Contexto, SegMensaje]:
    ctx = Contexto(db, u)
    m = next((x for x in ctx.mensajes if x.id == mensaje_id), None)
    if not m or not ctx.visible(m):
        raise HTTPException(404, "Mensaje no encontrado")
    return ctx, m


class CumplidoIn(BaseModel):
    valor: bool
    destino_id: int | None = None  # sin destino: todos los que se puedan marcar


@router.post("/mensajes/{mensaje_id}/cumplido", status_code=204)
def marcar_cumplido(mensaje_id: int, body: CumplidoIn, db: Session = Depends(get_db),
                    u: Usuario = Depends(usuario_seg)):
    ctx, m = mensaje_visible(db, u, mensaje_id)
    elegidos = [d for d in ctx.destinos[m.id]
                if (body.destino_id is None or d.id == body.destino_id) and ctx.puede_marcar(m, d)]
    if not elegidos:
        raise HTTPException(403, "No podés marcar esto")
    for d in elegidos:
        d.cumplido = body.valor
        d.cumplido_por = u.id if body.valor else None
        d.cumplido_en = datetime.utcnow() if body.valor else None
    db.commit()
    return Response(status_code=204)


@router.post("/mensajes/{mensaje_id}/visto", status_code=204)
def marcar_visto(mensaje_id: int, db: Session = Depends(get_db), u: Usuario = Depends(usuario_seg)):
    mensaje_visible(db, u, mensaje_id)
    if not db.get(SegVisto, (mensaje_id, u.id)):
        db.add(SegVisto(mensaje_id=mensaje_id, usuario_id=u.id))
        db.commit()
    return Response(status_code=204)


class RespuestaIn(BaseModel):
    texto: str


@router.post("/mensajes/{mensaje_id}/respuestas", status_code=204)
def responder(mensaje_id: int, body: RespuestaIn, db: Session = Depends(get_db),
              u: Usuario = Depends(usuario_seg)):
    mensaje_visible(db, u, mensaje_id)
    db.add(SegRespuesta(mensaje_id=mensaje_id, usuario_id=u.id,
                        texto=texto(body.texto, 4000, "el texto"), creado_en=ahora()))
    # con una respuesta nueva vuelve a figurar sin leer para el resto
    db.query(SegVisto).filter(SegVisto.mensaje_id == mensaje_id, SegVisto.usuario_id != u.id).delete()
    if not db.get(SegVisto, (mensaje_id, u.id)):
        db.add(SegVisto(mensaje_id=mensaje_id, usuario_id=u.id))
    db.commit()
    return Response(status_code=204)


@router.delete("/mensajes/{mensaje_id}", status_code=204)
def borrar_mensaje(mensaje_id: int, db: Session = Depends(get_db), u: Usuario = Depends(usuario_seg)):
    ctx, m = mensaje_visible(db, u, mensaje_id)
    if not (ctx.admin or m.creado_por == u.id):
        raise HTTPException(403, "Solo quien lo creó o coordinación puede borrarlo")
    for modelo in (SegDestino, SegRespuesta, SegVisto):
        db.query(modelo).filter(modelo.mensaje_id == m.id).delete()
    db.delete(m)
    db.commit()
    return Response(status_code=204)


# ============================================================
# Actividades, contactos, metas
# ============================================================

class ActividadIn(BaseModel):
    emaus_id: int | None = None
    proyecto_id: int | None = None
    tipo: str
    fecha: date
    temas: str
    con_quien: str | None = None
    proximo_paso: str | None = None
    vence: date | None = None


@router.post("/actividades", status_code=201)
def nueva_actividad(body: ActividadIn, db: Session = Depends(get_db), u: Usuario = Depends(usuario_panel)):
    de = espacio_propio(db, u, body.emaus_id, body.proyecto_id)
    if body.tipo not in TIPOS_ACTIVIDAD:
        raise HTTPException(400, "Tipo de actividad no válido")
    if body.fecha > hoy():
        raise HTTPException(400, "La actividad no puede tener fecha futura")
    a = SegActividad(**de, tipo=body.tipo, fecha=body.fecha,
                     temas=texto(body.temas, 8000, "los temas y acuerdos"),
                     con_quien=texto(body.con_quien, 300), creado_por=u.id)
    db.add(a)
    db.commit()
    if texto(body.proximo_paso, 200):
        crear_mensaje(db, u, MensajeIn(tipo="tarea", titulo=body.proximo_paso, para="algunos",
                                       emaus_ids=[body.emaus_id] if body.emaus_id else [],
                                       proyecto_ids=[body.proyecto_id] if body.proyecto_id else [],
                                       vence=body.vence, por_mail=False))
    return {"id": a.id}


@router.delete("/actividades/{actividad_id}", status_code=204)
def borrar_actividad(actividad_id: int, db: Session = Depends(get_db), u: Usuario = Depends(usuario_panel)):
    a = db.get(SegActividad, actividad_id)
    if not a:
        raise HTTPException(404, "Actividad no encontrada")
    espacio_propio(db, u, a.emaus_id, a.proyecto_id)
    if not (rol_de(u) == "admin" or a.creado_por == u.id):
        raise HTTPException(403, "Solo quien la cargó o coordinación puede borrarla")
    for adjunto in db.query(SegAdjunto).filter_by(actividad_id=a.id):
        adjunto.actividad_id = None  # el archivo queda sin referencia
    db.delete(a)
    db.commit()
    return Response(status_code=204)


class ContactoIn(BaseModel):
    emaus_id: int | None = None
    proyecto_id: int | None = None
    nombre: str
    rol: str
    telefono: str | None = None
    mail: str | None = None


def datos_contacto(body: ContactoIn) -> dict:
    return {"nombre": texto(body.nombre, 200, "el nombre"), "rol": texto(body.rol, 60, "el rol"),
            "telefono": texto(body.telefono, 30), "mail": texto(body.mail, 200)}


@router.post("/contactos", status_code=201)
def nuevo_contacto(body: ContactoIn, db: Session = Depends(get_db), u: Usuario = Depends(usuario_panel)):
    de = espacio_propio(db, u, body.emaus_id, body.proyecto_id)
    c = SegContacto(**de, **datos_contacto(body))
    db.add(c)
    db.commit()
    return {"id": c.id}


def contacto_propio(db: Session, u: Usuario, contacto_id: int) -> SegContacto:
    c = db.get(SegContacto, contacto_id)
    if not c:
        raise HTTPException(404, "Contacto no encontrado")
    espacio_propio(db, u, c.emaus_id, c.proyecto_id)
    return c


@router.put("/contactos/{contacto_id}", status_code=204)
def editar_contacto(contacto_id: int, body: ContactoIn, db: Session = Depends(get_db),
                    u: Usuario = Depends(usuario_panel)):
    c = contacto_propio(db, u, contacto_id)
    for campo, valor in datos_contacto(body).items():
        setattr(c, campo, valor)
    db.commit()
    return Response(status_code=204)


@router.delete("/contactos/{contacto_id}", status_code=204)
def baja_contacto(contacto_id: int, db: Session = Depends(get_db), u: Usuario = Depends(usuario_panel)):
    contacto_propio(db, u, contacto_id).activo = False
    db.commit()
    return Response(status_code=204)


class MetaIn(BaseModel):
    emaus_id: int | None = None
    proyecto_id: int | None = None
    texto: str


class MetaEstadoIn(BaseModel):
    cumplida: bool | None = None


@router.post("/metas", status_code=201)
def nueva_meta(body: MetaIn, db: Session = Depends(get_db), u: Usuario = Depends(usuario_panel)):
    de = espacio_propio(db, u, body.emaus_id, body.proyecto_id)
    ref = hoy()
    m = SegMeta(**de, anio=ref.year, semestre=semestre_de(ref),
                texto=texto(body.texto, 2000, "la meta"), creado_por=u.id)
    db.add(m)
    db.commit()
    return {"id": m.id}


@router.patch("/metas/{meta_id}", status_code=204)
def evaluar_meta(meta_id: int, body: MetaEstadoIn, db: Session = Depends(get_db),
                 u: Usuario = Depends(usuario_panel)):
    m = db.get(SegMeta, meta_id)
    if not m:
        raise HTTPException(404, "Meta no encontrada")
    espacio_propio(db, u, m.emaus_id, m.proyecto_id)
    m.cumplida = body.cumplida
    db.commit()
    return Response(status_code=204)


@router.delete("/metas/{meta_id}", status_code=204)
def borrar_meta(meta_id: int, db: Session = Depends(get_db), u: Usuario = Depends(solo_admin)):
    m = db.get(SegMeta, meta_id)
    if m:
        db.delete(m)
        db.commit()
    return Response(status_code=204)


# ============================================================
# Acciones mensuales
# ============================================================

class AccionIn(BaseModel):
    texto: str
    meses: list[int]


class AccionEstadoIn(BaseModel):
    emaus_id: int
    anio: int
    mes: int
    estado: str | None = None  # hecha | no_aplica | null


@router.get("/acciones")
def listar_acciones(db: Session = Depends(get_db), u: Usuario = Depends(solo_admin)):
    return [{"id": a.id, "texto": a.texto, "meses": [int(x) for x in a.meses.split(",")]}
            for a in db.query(SegAccion).filter(SegAccion.activa == True).order_by(SegAccion.id)]  # noqa: E712


@router.post("/acciones", status_code=201)
def nueva_accion(body: AccionIn, db: Session = Depends(get_db), u: Usuario = Depends(solo_admin)):
    meses = sorted({m for m in body.meses if 1 <= m <= 12})
    if not meses:
        raise HTTPException(400, "Elegí al menos un mes")
    ref = hoy()
    a = SegAccion(texto=texto(body.texto, 200, "la acción"), meses=",".join(map(str, meses)),
                  desde_anio=ref.year, desde_mes=ref.month, activa=True)
    db.add(a)
    db.commit()
    return {"id": a.id}


@router.delete("/acciones/{accion_id}", status_code=204)
def desactivar_accion(accion_id: int, db: Session = Depends(get_db), u: Usuario = Depends(solo_admin)):
    a = db.get(SegAccion, accion_id)
    if a:
        a.activa = False
        db.commit()
    return Response(status_code=204)


@router.put("/acciones/{accion_id}/estado", status_code=204)
def marcar_accion(accion_id: int, body: AccionEstadoIn, db: Session = Depends(get_db),
                  u: Usuario = Depends(usuario_panel)):
    emaus_propio(db, u, body.emaus_id)
    if not db.get(SegAccion, accion_id) or body.estado not in (None, "hecha", "no_aplica"):
        raise HTTPException(400, "Datos no válidos")
    clave = (accion_id, body.emaus_id, body.anio, body.mes)
    actual = db.get(SegAccionEstado, clave)
    if body.estado is None:
        if actual:
            db.delete(actual)
    elif actual:
        actual.estado, actual.usuario_id = body.estado, u.id
    else:
        db.add(SegAccionEstado(accion_id=accion_id, emaus_id=body.emaus_id, anio=body.anio,
                               mes=body.mes, estado=body.estado, usuario_id=u.id))
    db.commit()
    return Response(status_code=204)
