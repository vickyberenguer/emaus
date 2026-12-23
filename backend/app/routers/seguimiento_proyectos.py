"""Seguimiento · Proyectos (con o sin Emaús en la diócesis), sus etapas y rendiciones."""
from collections import defaultdict
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.emaus import Diocesis
from app.models.seguimiento import (
    SegActividad, SegAdjunto, SegHito, SegMeta, SegPriorizacion, SegProyecto,
)
from app.models.usuario import Usuario
from app.routers.seguimiento import (
    Contexto, espacio_propio, hoy, mis_proyectos_ids, nombre, pendientes, rol_de, semaforo,
    semestre_de, seguimiento_de, solo_admin, texto, usuario_panel,
)

router = APIRouter(prefix="/seguimiento", tags=["seguimiento"])

ESTADOS = ["por empezar", "en curso", "en pausa", "finalizado"]


def resumen_proyectos(db: Session, ctx: Contexto, ids: set[int]) -> list[dict]:
    ref = hoy()
    if not ids:
        return []
    diocesis = {d.id: d.nombre for d in db.query(Diocesis)}
    priorizaciones = {x.id: x.nombre for x in db.query(SegPriorizacion)}
    actividades, hitos, metas = defaultdict(list), defaultdict(list), defaultdict(list)
    for a in db.query(SegActividad).filter(SegActividad.proyecto_id.in_(ids)):
        actividades[a.proyecto_id].append(a.fecha)
    for h in db.query(SegHito).filter(SegHito.proyecto_id.in_(ids)).order_by(SegHito.fecha, SegHito.id):
        hitos[h.proyecto_id].append(h)
    for m in db.query(SegMeta).filter(SegMeta.proyecto_id.in_(ids), SegMeta.anio == ref.year,
                                      SegMeta.semestre == semestre_de(ref)):
        metas[m.proyecto_id].append(m.cumplida)
    filas = []
    for pid in ids:
        p = ctx.proyectos[pid]
        referente = ctx.usuarios.get(p.referente_id)
        tareas, alertas, ult_nov = pendientes(ctx, "proyecto_id", pid, {p.referente_id})
        abiertos = [h for h in hitos[pid] if not h.hecho]
        vencidas = (sum(1 for m in tareas if m.vence and m.vence < ref)
                    + sum(1 for h in abiertos if h.fecha and h.fecha < ref))
        ult_act = max(actividades[pid], default=None)
        marcadas = [m for m in metas[pid] if m is not None]
        alcance = round(100 * sum(marcadas) / len(marcadas)) if marcadas else None
        if p.estado in ("finalizado", "en pausa"):
            color, motivos = "gris", [f"Proyecto {p.estado}"]
        else:
            color, motivos = semaforo((ref - ult_act).days if ult_act else None,
                                      (ref - ult_nov).days if ult_nov else None, vencidas, alcance,
                                      espera_novedades=bool(p.referente_id))  # sin referente, nadie las manda
        proximo = next((h for h in abiertos if h.fecha), abiertos[0] if abiertos else None)
        filas.append({
            "id": pid, "nombre": p.nombre, "diocesis": diocesis.get(p.diocesis_id, "—"),
            "referente": nombre(referente) if referente else "Sin referente",
            "sigue": nombre(ctx.usuarios[p.admin_id]) if p.admin_id in ctx.usuarios else None,
            "priorizaciones": [priorizaciones[int(i)] for i in (p.priorizaciones or "").split(",")
                               if i and int(i) in priorizaciones],
            "estado": p.estado, "semaforo": color, "motivos": motivos,
            "ultima_actividad": ult_act, "ultima_novedad": ult_nov,
            "tareas_abiertas": len(tareas), "tareas_vencidas": vencidas, "alertas": alertas,
            "alcance": alcance, "metas_total": len(metas[pid]),
            "metas_cumplidas": sum(bool(m) for m in metas[pid]),
            "proximo": {"texto": proximo.texto, "fecha": proximo.fecha} if proximo else None,
        })
    return sorted(filas, key=lambda f: (f["diocesis"], f["nombre"]))


@router.get("/proyectos")
def listar(db: Session = Depends(get_db), u: Usuario = Depends(usuario_panel)):
    return resumen_proyectos(db, Contexto(db, u), mis_proyectos_ids(db, u))


@router.get("/proyectos/{proyecto_id}")
def ficha(proyecto_id: int, db: Session = Depends(get_db), u: Usuario = Depends(usuario_panel)):
    espacio_propio(db, u, None, proyecto_id)
    ctx = Contexto(db, u)
    p = ctx.proyectos[proyecto_id]
    return {
        "resumen": resumen_proyectos(db, ctx, {proyecto_id})[0],
        "datos": {
            "diocesis_id": p.diocesis_id, "nombre": p.nombre, "referente_id": p.referente_id,
            "admin_id": p.admin_id,
            "priorizaciones": [int(i) for i in (p.priorizaciones or "").split(",") if i],
            "responsable_local": p.responsable_local, "inicio": p.inicio, "fin": p.fin,
            "estado": p.estado, "presupuesto": p.presupuesto, "participantes": p.participantes,
            "descripcion": p.descripcion,
        },
        **seguimiento_de(db, ctx, "proyecto_id", proyecto_id),
        "hitos": [{"id": h.id, "tipo": h.tipo, "texto": h.texto, "fecha": h.fecha, "hecho": h.hecho,
                   "vencido": bool(not h.hecho and h.fecha and h.fecha < hoy())}
                  for h in db.query(SegHito).filter_by(proyecto_id=proyecto_id)
                  .order_by(SegHito.fecha, SegHito.id)],
        "adjuntos": [{"id": a.id, "nombre": a.nombre, "tipo": a.tipo}
                     for a in db.query(SegAdjunto).filter_by(proyecto_id=proyecto_id, subido=True)],
    }


class ProyectoIn(BaseModel):
    nombre: str
    diocesis_id: int
    referente_id: int | None = None
    admin_id: int | None = None
    priorizaciones: list[int] = []
    responsable_local: str | None = None
    inicio: date | None = None
    fin: date | None = None
    estado: str = "en curso"
    presupuesto: str | None = None
    participantes: int | None = None
    descripcion: str | None = None


def datos_proyecto(db: Session, body: ProyectoIn) -> dict:
    if not db.get(Diocesis, body.diocesis_id):
        raise HTTPException(400, "Elegí la diócesis")
    if body.estado not in ESTADOS:
        raise HTTPException(400, "Estado no válido")
    if body.referente_id:
        r = db.get(Usuario, body.referente_id)
        if not r or rol_de(r) != "responsable":
            raise HTTPException(400, "El referente no es válido")
    if body.admin_id:
        a = db.get(Usuario, body.admin_id)
        if not a or not a.activo or rol_de(a) != "admin":
            raise HTTPException(400, "Quien lo sigue desde coordinación tiene que ser admin")
    validas = {x.id for x in db.query(SegPriorizacion)}
    return {
        "nombre": texto(body.nombre, 200, "el nombre"), "diocesis_id": body.diocesis_id,
        "referente_id": body.referente_id, "admin_id": body.admin_id,
        "priorizaciones": ",".join(str(i) for i in body.priorizaciones if i in validas),
        "responsable_local": texto(body.responsable_local, 200), "inicio": body.inicio, "fin": body.fin,
        "estado": body.estado, "presupuesto": texto(body.presupuesto, 100),
        "participantes": body.participantes, "descripcion": texto(body.descripcion, 8000),
    }


@router.post("/proyectos", status_code=201)
def crear(body: ProyectoIn, db: Session = Depends(get_db), u: Usuario = Depends(solo_admin)):
    p = SegProyecto(**datos_proyecto(db, body))
    db.add(p)
    db.commit()
    return {"id": p.id}


@router.put("/proyectos/{proyecto_id}", status_code=204)
def editar(proyecto_id: int, body: ProyectoIn, db: Session = Depends(get_db),
           u: Usuario = Depends(solo_admin)):
    p = db.get(SegProyecto, proyecto_id)
    if not p or not p.activo:
        raise HTTPException(404, "Proyecto no encontrado")
    for campo, valor in datos_proyecto(db, body).items():
        setattr(p, campo, valor)
    db.commit()
    return Response(status_code=204)


@router.delete("/proyectos/{proyecto_id}", status_code=204)
def baja(proyecto_id: int, db: Session = Depends(get_db), u: Usuario = Depends(solo_admin)):
    p = db.get(SegProyecto, proyecto_id)
    if p:
        p.activo = False  # conserva sus registros
        db.commit()
    return Response(status_code=204)


class HitoIn(BaseModel):
    tipo: str
    texto: str
    fecha: date | None = None


class HitoEstadoIn(BaseModel):
    hecho: bool


@router.post("/proyectos/{proyecto_id}/hitos", status_code=201)
def nuevo_hito(proyecto_id: int, body: HitoIn, db: Session = Depends(get_db),
               u: Usuario = Depends(usuario_panel)):
    espacio_propio(db, u, None, proyecto_id)
    if body.tipo not in ("etapa", "rendicion"):
        raise HTTPException(400, "Tipo no válido")
    h = SegHito(proyecto_id=proyecto_id, tipo=body.tipo, fecha=body.fecha,
                texto=texto(body.texto, 200, "la descripción"))
    db.add(h)
    db.commit()
    return {"id": h.id}


def hito_propio(db: Session, u: Usuario, hito_id: int) -> SegHito:
    h = db.get(SegHito, hito_id)
    if not h:
        raise HTTPException(404, "No encontrado")
    espacio_propio(db, u, None, h.proyecto_id)
    return h


@router.patch("/hitos/{hito_id}", status_code=204)
def marcar_hito(hito_id: int, body: HitoEstadoIn, db: Session = Depends(get_db),
                u: Usuario = Depends(usuario_panel)):
    hito_propio(db, u, hito_id).hecho = body.hecho
    db.commit()
    return Response(status_code=204)


@router.delete("/hitos/{hito_id}", status_code=204)
def borrar_hito(hito_id: int, db: Session = Depends(get_db), u: Usuario = Depends(solo_admin)):
    h = db.get(SegHito, hito_id)
    if h:
        db.delete(h)
        db.commit()
    return Response(status_code=204)


class NombreIn(BaseModel):
    nombre: str
    provincia: str | None = None


@router.post("/priorizaciones", status_code=201)
def nueva_priorizacion(body: NombreIn, db: Session = Depends(get_db), u: Usuario = Depends(solo_admin)):
    x = SegPriorizacion(nombre=texto(body.nombre, 80, "el nombre"), activa=True)
    db.add(x)
    db.commit()
    return {"id": x.id}


@router.delete("/priorizaciones/{priorizacion_id}", status_code=204)
def quitar_priorizacion(priorizacion_id: int, db: Session = Depends(get_db), u: Usuario = Depends(solo_admin)):
    x = db.get(SegPriorizacion, priorizacion_id)
    if x:
        x.activa = False
        db.commit()
    return Response(status_code=204)


@router.post("/diocesis", status_code=201)
def nueva_diocesis(body: NombreIn, db: Session = Depends(get_db), u: Usuario = Depends(solo_admin)):
    """Para las diócesis que tienen proyectos pero no Emaús."""
    nombre_d = texto(body.nombre, 200, "el nombre de la diócesis")
    if any(d.nombre.strip().lower() == nombre_d.lower() for d in db.query(Diocesis)):
        raise HTTPException(400, "Esa diócesis ya existe")
    d = Diocesis(nombre=nombre_d, provincia=texto(body.provincia, 100, "la provincia"))
    db.add(d)
    db.commit()
    return {"id": d.id}
