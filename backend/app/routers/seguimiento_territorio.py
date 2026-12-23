"""Articulaciones con establecimientos y talleres, que se mantienen a lo largo del tiempo."""
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.establecimiento import EstablecimientoArticulado, EstablecimientoEstado
from app.models.relevamiento import Relevamiento
from app.models.relevamiento_taller import RelevamientoTaller
from app.models.seguimiento import SegArticulacion, SegTaller
from app.models.taller import Taller
from app.models.usuario import Usuario
from app.routers.seguimiento import emaus_propio, hoy, texto, usuario_panel

router = APIRouter(prefix="/seguimiento", tags=["seguimiento"])

ACCIONES = ["institucion", "alfa", "seguimiento", "intercambio", "otros"]
COLUMNAS = {"institucion": "accion_institucion", "alfa": "accion_articulacion_alfa",
            "seguimiento": "accion_seguimiento", "intercambio": "accion_intercambio", "otros": "accion_otros"}


def periodo(r: Relevamiento) -> str:
    s = r.semestre.value if hasattr(r.semestre, "value") else r.semestre
    return f"{s}º semestre {r.anio}"


def relevamientos_de(db: Session, emaus_id: int) -> list[Relevamiento]:
    """Del más nuevo al más viejo."""
    filas = db.query(Relevamiento).filter_by(emaus_id=emaus_id).all()
    return sorted(filas, key=lambda r: (r.anio, str(getattr(r.semestre, "value", r.semestre))), reverse=True)


def articulaciones(db: Session, emaus_id: int) -> list[dict]:
    # de los relevamientos, lo último informado de cada establecimiento
    filas = {}
    for r in relevamientos_de(db, emaus_id):
        pares = (db.query(EstablecimientoArticulado, EstablecimientoEstado)
                 .join(EstablecimientoEstado, EstablecimientoEstado.id == EstablecimientoArticulado.establecimiento_id)
                 .filter(EstablecimientoArticulado.relevamiento_id == r.id))
        for a, e in pares:
            filas.setdefault(f"e{e.id}", {
                "clave": f"e{e.id}", "establecimiento_id": e.id, "nombre": e.nombre or "Sin nombre",
                "localidad": e.localidad, "activa": True, "detalle": a.detalle_otros, "hasta": None,
                "acciones": [c for c, col in COLUMNAS.items() if getattr(a, col)],
                "origen": f"Relevamiento del {periodo(r)}",
            })
    # lo que se cambió en la plataforma manda
    for s in db.query(SegArticulacion).filter_by(emaus_id=emaus_id):
        clave = f"e{s.establecimiento_id}" if s.establecimiento_id else f"m{s.id}"
        filas[clave] = {
            "clave": clave, "establecimiento_id": s.establecimiento_id, "nombre": s.nombre,
            "localidad": s.localidad, "activa": bool(s.activa), "detalle": s.detalle,
            "hasta": s.hasta.isoformat() if s.hasta else None,
            "acciones": [c for c in (s.acciones or "").split(",") if c],
            "origen": f"Desde {s.desde:%d/%m/%Y}" if s.desde else filas.get(clave, {}).get("origen"),
        }
    return sorted(filas.values(), key=lambda f: f["nombre"].lower())


def talleres(db: Session, emaus_id: int) -> list[dict]:
    salida = [{"id": t.id, "fecha": t.fecha.isoformat(), "periodo": None, "eje": t.eje, "tematica": t.tematica,
               "participantes": t.participantes, "espacio": t.espacio, "capacitadores": t.capacitadores,
               "notas": t.notas}
              for t in db.query(SegTaller).filter_by(emaus_id=emaus_id)
              .order_by(SegTaller.fecha.desc(), SegTaller.id.desc())]
    for r in relevamientos_de(db, emaus_id):
        # la planilla se sincroniza en relevamiento_taller; la carga web, en taller
        filas = db.query(RelevamientoTaller).filter_by(relevamiento_id=r.id).all() \
            or db.query(Taller).filter_by(relevamiento_id=r.id).all()
        salida += [{"id": None, "fecha": None, "periodo": periodo(r), "eje": t.eje, "tematica": t.tematica,
                    "participantes": t.cantidad_participantes, "espacio": None,
                    "capacitadores": getattr(t, "perfil_capacitadores_texto", None)
                    or getattr(t, "perfil_capacitadores", None), "notas": None}
                   for t in filas]
    return salida


@router.get("/emaus/{emaus_id}/territorio")
def territorio(emaus_id: int, db: Session = Depends(get_db), u: Usuario = Depends(usuario_panel)):
    emaus_propio(db, u, emaus_id)
    return {"articulaciones": articulaciones(db, emaus_id), "talleres": talleres(db, emaus_id)}


class ArticulacionIn(BaseModel):
    clave: str | None = None
    establecimiento_id: int | None = None
    nombre: str | None = None
    localidad: str | None = None
    acciones: list[str] = []
    detalle: str | None = None


def _fila_articulacion(db: Session, emaus_id: int, body: ArticulacionIn, u: Usuario) -> SegArticulacion:
    """La fila propia de esa articulación; si venía solo del relevamiento (o es nueva), la crea."""
    fila = None
    estab = None
    if body.establecimiento_id:
        estab = db.get(EstablecimientoEstado, body.establecimiento_id)
        if not estab:
            raise HTTPException(404, "Establecimiento no encontrado")
        fila = db.query(SegArticulacion).filter_by(emaus_id=emaus_id, establecimiento_id=estab.id).first()
    elif body.clave and body.clave.startswith("m") and body.clave[1:].isdigit():
        fila = db.get(SegArticulacion, int(body.clave[1:]))
        if not fila or fila.emaus_id != emaus_id:
            raise HTTPException(404, "Articulación no encontrada")
    if not fila:
        nueva = not body.clave
        fila = SegArticulacion(
            emaus_id=emaus_id, establecimiento_id=estab.id if estab else None,
            nombre=(estab.nombre if estab and estab.nombre else texto(body.nombre, 500, "el establecimiento")),
            localidad=estab.localidad if estab else texto(body.localidad, 200),
            desde=hoy() if nueva else None, actualizado_por=u.id)
        db.add(fila)
    fila.actualizado_por = u.id
    return fila


@router.put("/emaus/{emaus_id}/articulaciones", status_code=204)
def guardar_articulacion(emaus_id: int, body: ArticulacionIn, db: Session = Depends(get_db),
                         u: Usuario = Depends(usuario_panel)):
    emaus_propio(db, u, emaus_id)
    fila = _fila_articulacion(db, emaus_id, body, u)
    if fila.activa is False:  # vuelve a articular
        fila.desde = hoy()
    fila.activa, fila.hasta = True, None
    fila.acciones = ",".join(a for a in ACCIONES if a in body.acciones)
    fila.detalle = texto(body.detalle, 4000)
    db.commit()
    return Response(status_code=204)


@router.post("/emaus/{emaus_id}/articulaciones/baja", status_code=204)
def quitar_articulacion(emaus_id: int, body: ArticulacionIn, db: Session = Depends(get_db),
                        u: Usuario = Depends(usuario_panel)):
    emaus_propio(db, u, emaus_id)
    fila = _fila_articulacion(db, emaus_id, body, u)
    if fila.id is None:
        fila.acciones = ",".join(a for a in ACCIONES if a in body.acciones)
        fila.detalle = texto(body.detalle, 4000)
    fila.activa, fila.hasta = False, hoy()
    db.commit()
    return Response(status_code=204)


class TallerIn(BaseModel):
    fecha: date
    eje: str
    tematica: str
    participantes: int | None = None
    espacio: str | None = None
    capacitadores: str | None = None
    notas: str | None = None


@router.post("/emaus/{emaus_id}/talleres", status_code=201)
def sumar_taller(emaus_id: int, body: TallerIn, db: Session = Depends(get_db),
                 u: Usuario = Depends(usuario_panel)):
    emaus_propio(db, u, emaus_id)
    if body.participantes is not None and not 0 <= body.participantes <= 100000:
        raise HTTPException(400, "La cantidad de participantes no es válida")
    t = SegTaller(emaus_id=emaus_id, fecha=body.fecha, eje=texto(body.eje, 100, "el eje"),
                  tematica=texto(body.tematica, 300, "la temática"), participantes=body.participantes,
                  espacio=texto(body.espacio, 300), capacitadores=texto(body.capacitadores, 500),
                  notas=texto(body.notas, 4000), creado_por=u.id)
    db.add(t)
    db.commit()
    return {"id": t.id}


@router.delete("/talleres/{taller_id}", status_code=204)
def borrar_taller(taller_id: int, db: Session = Depends(get_db), u: Usuario = Depends(usuario_panel)):
    t = db.get(SegTaller, taller_id)
    if not t:
        raise HTTPException(404, "Taller no encontrado")
    emaus_propio(db, u, t.emaus_id)
    db.delete(t)
    db.commit()
    return Response(status_code=204)
