"""Módulo BTU — gestión de Becas Terciario Universitarias.

Acceso: rol admin y rol btu (administrativo). Reemplaza las planillas
"0 - <EMAÚS> BTU ..." de Drive y la planilla CONTROL INFO BTU.
"""
import json
from collections import Counter
from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload

from app.database import get_db
from app.models.btu import BtuPersona, BtuBeca, BtuPago, BtuCupo, BtuHistorial
from app.models.emaus import Emaus, Diocesis
from app.models.espacio_educativo import EspacioEducativo
from app.models.usuario import Usuario
from app.routers.auth import require_rol

router = APIRouter(prefix="/btu", tags=["btu"])
acceso = require_rol("admin", "btu")

MESES = {2: "Febrero", 3: "Marzo", 4: "Abril", 5: "Mayo", 6: "Junio", 7: "Julio",
         8: "Agosto", 9: "Septiembre", 10: "Octubre", 11: "Noviembre", 12: "Diciembre"}

MOTIVOS_BAJA = [
    "Abandono",
    "Abandono por dificultades para cursar",
    "Abandono por dificultades económicas",
    "Abandono por dificultades familiares",
    "Abandono por dificultades de salud",
    "Abandono por acceso a beneficios del Estado",
    "Cambio de domicilio / Mudanza",
    "Cesión de becas por mejora de condiciones",
    "Cesión de becas por pase a promotor o ATL",
    "Cierre del Emaús",
    "Egreso / Finalización de cursada",
    "Embarazo / Maternidad",
    "Fallecimiento",
    "Inserción laboral",
    "Quita de beca",
    "Quita de beca por falta de documentación",
    "Renuncia voluntaria de la beca",
    "Renuncia voluntaria de la beca por motivos personales",
]
MOTIVO_EGRESO = "Egreso / Finalización de cursada"

COMPONENTES_PLAN = [
    "ROL", "Mochilero", "Proyecto de Vida", "Itinerancia", "Promotor",
    "Capacitador", "Apoyo Escolar", "No está vinculado con ningún componente del Plan",
]

# Vínculo con el EE: None = sin completar; SIN_EE = se informó que no pertenece a ninguno.
SIN_EE = "No pertenece a ningún EE"

CAMPOS_OBLIGATORIOS = ["dni", "sexo", "fecha_nacimiento", "institucion", "nivel",
                       "ambito", "carrera", "anio_cursada"]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _rama(carrera: Optional[str]) -> Optional[str]:
    if not carrera:
        return None
    try:
        from scripts.scraper_btu_becarios import clasificar_rama
        return clasificar_rama(carrera)
    except Exception:
        return None


def _log(db: Session, user: Usuario, accion: str, beca: Optional[BtuBeca] = None,
         persona_id: Optional[int] = None, detalle: Optional[dict] = None):
    db.add(BtuHistorial(
        beca_id=beca.id if beca else None,
        persona_id=persona_id or (beca.persona_id if beca else None),
        usuario_id=user.id, accion=accion,
        detalle=json.dumps(detalle, ensure_ascii=False, default=str) if detalle else None,
    ))


def _faltantes(beca: BtuBeca) -> list[str]:
    p = beca.persona
    datos = {
        "dni": p.dni, "sexo": p.sexo, "fecha_nacimiento": p.fecha_nacimiento,
        "institucion": beca.institucion, "nivel": beca.nivel, "ambito": beca.ambito,
        "carrera": beca.carrera, "anio_cursada": beca.anio_cursada,
    }
    return [k for k in CAMPOS_OBLIGATORIOS if datos[k] in (None, "")]


def _pendientes_cierre(beca: BtuBeca) -> list[str]:
    """Lo que falta para poder cerrar el año de una beca activa."""
    if beca.estado != "activa":
        return []
    p = []
    if beca.continua_anio_siguiente is None:
        p.append("continua")
    elif beca.continua_anio_siguiente is False and not beca.motivo_baja:
        p.append("motivo")
    if not beca.espacio_educativo and not beca.componente_plan:
        p.append("vinculo")
    if not any(pg.mes == 12 for pg in beca.pagos):
        p.append("diciembre")
    return p


def _edad(fecha: Optional[date]) -> Optional[int]:
    if not fecha:
        return None
    hoy = date.today()
    return hoy.year - fecha.year - ((hoy.month, hoy.day) < (fecha.month, fecha.day))


def _beca_out(beca: BtuBeca) -> dict:
    p = beca.persona
    pagos = {pg.mes: pg for pg in beca.pagos}
    return {
        "id": beca.id, "persona_id": p.id, "emaus_id": beca.emaus_id,
        "emaus": beca.emaus.nombre if beca.emaus else None, "anio": beca.anio, "nro": beca.nro,
        "dni": p.dni, "apellido_nombres": p.apellido_nombres, "sexo": p.sexo,
        "fecha_nacimiento": p.fecha_nacimiento.isoformat() if p.fecha_nacimiento else None,
        "edad": _edad(p.fecha_nacimiento),
        "institucion": beca.institucion, "nivel": beca.nivel, "ambito": beca.ambito,
        "carrera": beca.carrera, "rama": beca.rama, "duracion_carrera": beca.duracion_carrera,
        "anio_inicio_carrera": beca.anio_inicio_carrera, "anio_inicio_beca": beca.anio_inicio_beca,
        "anio_cursada": beca.anio_cursada, "percibe_progresar": beca.percibe_progresar,
        "espacio_educativo": beca.espacio_educativo, "componente_plan": beca.componente_plan,
        "mes_inicio": beca.mes_inicio, "mes_fin": beca.mes_fin, "estado": beca.estado,
        "motivo_baja": beca.motivo_baja, "continua_anio_siguiente": beca.continua_anio_siguiente,
        "observaciones": beca.observaciones, "certificado_url": beca.certificado_url,
        "certificado_estado": beca.certificado_estado, "revisar": beca.revisar,
        "reemplaza_a_beca_id": beca.reemplaza_a_beca_id, "origen": beca.origen,
        "faltantes": _faltantes(beca), "pendientes_cierre": _pendientes_cierre(beca),
        "pagos": {m: {"pagado": pagos[m].pagado,
                      "monto": float(pagos[m].monto) if pagos[m].monto is not None else None,
                      "observacion": pagos[m].observacion}
                  for m in sorted(pagos)},
    }


def _cupo(db: Session, emaus_id: int, anio: int) -> Optional[BtuCupo]:
    return db.query(BtuCupo).filter_by(emaus_id=emaus_id, anio=anio).first()


def _activas(db: Session, emaus_id: int, anio: int) -> int:
    return db.query(func.count(BtuBeca.id)).filter(
        BtuBeca.emaus_id == emaus_id, BtuBeca.anio == anio, BtuBeca.estado == "activa").scalar()


def _get_beca(db: Session, beca_id: int) -> BtuBeca:
    beca = (db.query(BtuBeca).options(joinedload(BtuBeca.persona), joinedload(BtuBeca.pagos),
                                     joinedload(BtuBeca.emaus))
            .filter(BtuBeca.id == beca_id).first())
    if not beca:
        raise HTTPException(status_code=404, detail="Beca no encontrada")
    return beca


def _limpiar_dni(dni: Optional[str]) -> Optional[str]:
    if dni is None:
        return None
    d = "".join(c for c in str(dni) if c.isdigit())
    return d or None


# ---------------------------------------------------------------------------
# Schemas
# ---------------------------------------------------------------------------

class BecaIn(BaseModel):
    emaus_id: Optional[int] = None
    anio: Optional[int] = None
    dni: Optional[str] = None
    apellido_nombres: Optional[str] = None
    sexo: Optional[str] = None
    fecha_nacimiento: Optional[date] = None
    institucion: Optional[str] = None
    nivel: Optional[str] = None
    ambito: Optional[str] = None
    carrera: Optional[str] = None
    duracion_carrera: Optional[int] = None
    anio_inicio_carrera: Optional[int] = None
    anio_inicio_beca: Optional[int] = None
    anio_cursada: Optional[int] = None
    percibe_progresar: Optional[bool] = None
    espacio_educativo: Optional[str] = None
    componente_plan: Optional[str] = None
    mes_inicio: Optional[int] = Field(None, ge=2, le=12)
    observaciones: Optional[str] = None
    certificado_url: Optional[str] = None
    certificado_estado: Optional[str] = None
    continua_anio_siguiente: Optional[bool] = None
    motivo_baja: Optional[str] = None  # motivo previsto, si no continúa el año siguiente
    revisar: Optional[bool] = None
    reemplaza_a_beca_id: Optional[int] = None


class BajaIn(BaseModel):
    motivo_baja: str
    mes_fin: int = Field(..., ge=2, le=12, description="Último mes cobrado")
    observaciones: Optional[str] = None


class PagoItem(BaseModel):
    beca_id: int
    pagado: bool
    monto: Optional[float] = None
    observacion: Optional[str] = None


class RendicionIn(BaseModel):
    emaus_id: int
    anio: int
    mes: int = Field(..., ge=2, le=12)
    pagos: list[PagoItem]


class CupoIn(BaseModel):
    emaus_id: int
    anio: int
    cupo: int = Field(..., ge=0)
    monto_mensual: Optional[float] = None
    observaciones: Optional[str] = None


class DecisionCierre(BaseModel):
    beca_id: int
    accion: str  # continua | egresa | baja
    motivo_baja: Optional[str] = None


class CierreIn(BaseModel):
    anio_origen: int
    emaus_id: int
    decisiones: list[DecisionCierre]
    cupo: Optional[int] = None
    monto_mensual: Optional[float] = None


# ---------------------------------------------------------------------------
# Catálogos
# ---------------------------------------------------------------------------

@router.get("/catalogos")
def catalogos(db: Session = Depends(get_db), user: Usuario = Depends(acceso)):
    emaus = (db.query(Emaus.id, Emaus.nombre, Diocesis.region)
             .join(Diocesis, Diocesis.id == Emaus.diocesis_id)
             .filter(Emaus.activo == True).order_by(Emaus.nombre).all())
    anios = [r[0] for r in db.query(BtuBeca.anio).distinct().order_by(BtuBeca.anio).all()]
    anio_actual = date.today().year
    for a in (anio_actual, anio_actual + 1):
        if a not in anios:
            anios.append(a)
    carreras = [r[0] for r in db.query(BtuBeca.carrera).filter(BtuBeca.carrera.isnot(None))
                .distinct().order_by(BtuBeca.carrera).limit(1000).all()]
    instituciones = [r[0] for r in db.query(BtuBeca.institucion).filter(BtuBeca.institucion.isnot(None))
                     .distinct().order_by(BtuBeca.institucion).limit(1000).all()]
    return {
        "emaus": [{"id": e.id, "nombre": e.nombre, "region": e.region} for e in emaus],
        "anios": sorted(anios),
        "meses": MESES,
        "motivos_baja": MOTIVOS_BAJA,
        "sin_ee": SIN_EE,
        "componentes_plan": COMPONENTES_PLAN,
        "carreras": carreras,
        "instituciones": instituciones,
    }


@router.get("/espacios-educativos")
def espacios_educativos(emaus_id: int, db: Session = Depends(get_db), user: Usuario = Depends(acceso)):
    rows = (db.query(EspacioEducativo.nombre).filter(EspacioEducativo.emaus_id == emaus_id)
            .order_by(EspacioEducativo.nombre).all())
    return [r[0] for r in rows]


# ---------------------------------------------------------------------------
# Resumen (reemplaza CONTROL INFO BTU)
# ---------------------------------------------------------------------------

@router.get("/resumen")
def resumen(anio: int, db: Session = Depends(get_db), user: Usuario = Depends(acceso)):
    becas = (db.query(BtuBeca).options(joinedload(BtuBeca.persona), joinedload(BtuBeca.pagos))
             .filter(BtuBeca.anio == anio).all())
    cupos = {c.emaus_id: c for c in db.query(BtuCupo).filter(BtuCupo.anio == anio).all()}
    emaus = (db.query(Emaus.id, Emaus.nombre, Diocesis.region)
             .join(Diocesis, Diocesis.id == Emaus.diocesis_id).all())

    por_emaus: dict[int, dict] = {}
    for e in emaus:
        if e.id in cupos:
            por_emaus[e.id] = None
    for b in becas:
        por_emaus.setdefault(b.emaus_id, None)

    filas = []
    for e in emaus:
        if e.id not in por_emaus:
            continue
        bs = [b for b in becas if b.emaus_id == e.id]
        activas = [b for b in bs if b.estado == "activa"]
        meses_pagados = [pg.mes for b in bs for pg in b.pagos if pg.pagado]
        c = cupos.get(e.id)
        pend = Counter(x for b in activas for x in _pendientes_cierre(b))
        filas.append({
            "sin_continua": pend["continua"], "sin_motivo": pend["motivo"],
            "sin_vinculo": pend["vinculo"], "sin_diciembre": pend["diciembre"],
            "listas_cierre": sum(1 for b in activas if not _pendientes_cierre(b)),
            "emaus_id": e.id, "emaus": e.nombre, "region": e.region,
            "cupo": c.cupo if c else None,
            "monto_mensual": float(c.monto_mensual) if c and c.monto_mensual is not None else None,
            "activas": len(activas),
            "bajas": sum(1 for b in bs if b.estado == "baja"),
            "egresadas": sum(1 for b in bs if b.estado == "egresada"),
            "total": len(bs),
            "diferencia": (c.cupo - len(activas)) if c else None,
            "certificados_faltantes": sum(1 for b in bs if b.certificado_estado in ("pendiente", "rechazado")),
            "datos_incompletos": sum(1 for b in activas if b.revisar or _faltantes(b)),
            "rendido_hasta": max(meses_pagados) if meses_pagados else None,
        })
    filas.sort(key=lambda f: f["emaus"])
    totales = {
        "cupo": sum(f["cupo"] or 0 for f in filas),
        "activas": sum(f["activas"] for f in filas),
        "certificados_faltantes": sum(f["certificados_faltantes"] for f in filas),
        "datos_incompletos": sum(f["datos_incompletos"] for f in filas),
        **{k: sum(f[k] for f in filas) for k in
           ("sin_continua", "sin_motivo", "sin_vinculo", "sin_diciembre", "listas_cierre")},
    }
    return {"anio": anio, "filas": filas, "totales": totales}


# ---------------------------------------------------------------------------
# Becas de un Emaús en un año
# ---------------------------------------------------------------------------

@router.get("/becas")
def listar_becas(emaus_id: int, anio: int, db: Session = Depends(get_db),
                 user: Usuario = Depends(acceso)):
    becas = (db.query(BtuBeca)
             .options(joinedload(BtuBeca.persona), joinedload(BtuBeca.pagos), joinedload(BtuBeca.emaus))
             .filter(BtuBeca.emaus_id == emaus_id, BtuBeca.anio == anio).all())
    orden_estado = {"activa": 0, "baja": 1, "egresada": 2}
    becas.sort(key=lambda b: (orden_estado.get(b.estado, 9), b.nro or 9999,
                              b.persona.apellido_nombres.lower()))
    c = _cupo(db, emaus_id, anio)
    emaus = db.get(Emaus, emaus_id)
    return {
        "emaus_id": emaus_id, "emaus": emaus.nombre if emaus else None, "anio": anio,
        "cupo": c.cupo if c else None,
        "monto_mensual": float(c.monto_mensual) if c and c.monto_mensual is not None else None,
        "activas": sum(1 for b in becas if b.estado == "activa"),
        "becas": [_beca_out(b) for b in becas],
    }


@router.get("/becas/{beca_id}")
def detalle_beca(beca_id: int, db: Session = Depends(get_db), user: Usuario = Depends(acceso)):
    beca = _get_beca(db, beca_id)
    historia = (db.query(BtuBeca).options(joinedload(BtuBeca.emaus))
                .filter(BtuBeca.persona_id == beca.persona_id).order_by(BtuBeca.anio).all())
    log = (db.query(BtuHistorial, Usuario)
           .outerjoin(Usuario, Usuario.id == BtuHistorial.usuario_id)
           .filter(BtuHistorial.persona_id == beca.persona_id)
           .order_by(BtuHistorial.fecha.desc(), BtuHistorial.id.desc()).limit(50).all())
    out = _beca_out(beca)
    out["historia"] = [{"beca_id": b.id, "anio": b.anio, "emaus": b.emaus.nombre if b.emaus else None,
                        "carrera": b.carrera, "anio_cursada": b.anio_cursada, "estado": b.estado,
                        "motivo_baja": b.motivo_baja} for b in historia]
    out["historial"] = [{"fecha": h.fecha.isoformat() if h.fecha else None, "accion": h.accion,
                         "detalle": h.detalle,
                         "usuario": f"{u.nombre} {u.apellido}" if u else None} for h, u in log]
    return out


@router.get("/personas/buscar")
def buscar_persona(dni: str, db: Session = Depends(get_db), user: Usuario = Depends(acceso)):
    d = _limpiar_dni(dni)
    if not d:
        raise HTTPException(status_code=422, detail="Ingresá un DNI válido")
    p = db.query(BtuPersona).filter(BtuPersona.dni == d).first()
    if not p:
        return None
    ultima = (db.query(BtuBeca).options(joinedload(BtuBeca.emaus))
              .filter(BtuBeca.persona_id == p.id).order_by(BtuBeca.anio.desc()).first())
    return {
        "persona_id": p.id, "dni": p.dni, "apellido_nombres": p.apellido_nombres, "sexo": p.sexo,
        "fecha_nacimiento": p.fecha_nacimiento.isoformat() if p.fecha_nacimiento else None,
        "becas": [{"anio": b.anio, "emaus_id": b.emaus_id, "estado": b.estado} for b in p.becas],
        "ultima_beca": _beca_out(ultima) if ultima else None,
    }


CAMPOS_PERSONA = ("apellido_nombres", "sexo", "fecha_nacimiento")
CAMPOS_BECA = ("institucion", "nivel", "ambito", "carrera", "duracion_carrera", "anio_inicio_carrera",
               "anio_inicio_beca", "anio_cursada", "percibe_progresar", "espacio_educativo",
               "componente_plan", "mes_inicio", "observaciones", "certificado_url",
               "certificado_estado", "continua_anio_siguiente", "revisar", "reemplaza_a_beca_id")


@router.post("/becas", status_code=status.HTTP_201_CREATED)
def alta_beca(body: BecaIn, db: Session = Depends(get_db), user: Usuario = Depends(acceso)):
    if not body.emaus_id or not body.anio:
        raise HTTPException(status_code=422, detail="Falta el Emaús o el año")
    if not (body.apellido_nombres or "").strip():
        raise HTTPException(status_code=422, detail="Ingresá apellido y nombres")
    dni = _limpiar_dni(body.dni)

    persona = db.query(BtuPersona).filter(BtuPersona.dni == dni).first() if dni else None
    if persona:
        existente = db.query(BtuBeca).filter_by(persona_id=persona.id, anio=body.anio).first()
        if existente:
            em = db.get(Emaus, existente.emaus_id)
            raise HTTPException(
                status_code=409,
                detail=f"Este DNI ya tiene una beca {body.anio} en {em.nombre if em else 'otro Emaús'}")
    else:
        persona = BtuPersona(dni=dni, apellido_nombres=body.apellido_nombres.strip())
        db.add(persona)
    for campo in CAMPOS_PERSONA:
        v = getattr(body, campo)
        if v not in (None, ""):
            setattr(persona, campo, v.strip() if isinstance(v, str) else v)
    db.flush()

    beca = BtuBeca(persona_id=persona.id, emaus_id=body.emaus_id, anio=body.anio, estado="activa",
                   origen="plataforma", mes_inicio=body.mes_inicio or 2)
    for campo in CAMPOS_BECA:
        v = getattr(body, campo)
        if v is not None and campo != "mes_inicio":
            setattr(beca, campo, v)
    if beca.anio_inicio_beca is None:
        beca.anio_inicio_beca = body.anio
    beca.rama = _rama(beca.carrera)
    if beca.certificado_url and beca.certificado_estado == "pendiente":
        beca.certificado_estado = "presentado"
    max_nro = db.query(func.max(BtuBeca.nro)).filter_by(emaus_id=body.emaus_id, anio=body.anio).scalar()
    beca.nro = (max_nro or 0) + 1
    db.add(beca)
    db.flush()

    c = _cupo(db, body.emaus_id, body.anio)
    activas = _activas(db, body.emaus_id, body.anio)
    _log(db, user, "alta", beca, detalle={"anio": body.anio, "mes_inicio": beca.mes_inicio})
    db.commit()
    out = _beca_out(_get_beca(db, beca.id))
    out["aviso"] = (f"El Emaús quedó con {activas} becas activas y el cupo es {c.cupo}"
                    if c and activas > c.cupo else None)
    return out


@router.put("/becas/{beca_id}")
def editar_beca(beca_id: int, body: BecaIn, db: Session = Depends(get_db),
                user: Usuario = Depends(acceso)):
    beca = _get_beca(db, beca_id)
    persona = beca.persona
    datos = body.model_dump(exclude_unset=True)
    cambios = {}

    if "dni" in datos:
        dni = _limpiar_dni(datos["dni"])
        if dni != persona.dni:
            otra = db.query(BtuPersona).filter(BtuPersona.dni == dni, BtuPersona.id != persona.id).first() if dni else None
            if otra:
                raise HTTPException(status_code=409, detail="Ese DNI ya pertenece a otro becado")
            cambios["dni"] = [persona.dni, dni]
            persona.dni = dni
    for campo in CAMPOS_PERSONA:
        if campo in datos:
            v = datos[campo]
            if campo == "apellido_nombres" and not (v or "").strip():
                raise HTTPException(status_code=422, detail="Ingresá apellido y nombres")
            if getattr(persona, campo) != v:
                cambios[campo] = [getattr(persona, campo), v]
                setattr(persona, campo, v)
    for campo in CAMPOS_BECA:
        if campo in datos and getattr(beca, campo) != datos[campo]:
            cambios[campo] = [getattr(beca, campo), datos[campo]]
            setattr(beca, campo, datos[campo])
    # Motivo previsto: solo en becas activas que no continúan (en las bajas se define al dar de baja)
    if beca.estado == "activa":
        motivo = datos.get("motivo_baja", beca.motivo_baja) if beca.continua_anio_siguiente is False else None
        if motivo != beca.motivo_baja:
            if motivo and motivo not in MOTIVOS_BAJA:
                raise HTTPException(status_code=422, detail="Elegí un motivo de la lista")
            cambios["motivo_baja"] = [beca.motivo_baja, motivo]
            beca.motivo_baja = motivo
    if "carrera" in cambios:
        beca.rama = _rama(beca.carrera)
    if "certificado_url" in cambios and beca.certificado_url and beca.certificado_estado == "pendiente":
        beca.certificado_estado = "presentado"
    if cambios:
        _log(db, user, "edicion", beca, detalle=cambios)
    db.commit()
    return _beca_out(_get_beca(db, beca_id))


@router.post("/becas/{beca_id}/baja")
def baja_beca(beca_id: int, body: BajaIn, db: Session = Depends(get_db),
              user: Usuario = Depends(acceso)):
    beca = _get_beca(db, beca_id)
    if beca.estado != "activa":
        raise HTTPException(status_code=409, detail="La beca ya no está activa")
    if body.motivo_baja not in MOTIVOS_BAJA:
        raise HTTPException(status_code=422, detail="Elegí un motivo de baja de la lista")
    if body.mes_fin < beca.mes_inicio:
        raise HTTPException(status_code=422, detail="El último mes cobrado no puede ser anterior al inicio")
    beca.estado = "egresada" if body.motivo_baja == MOTIVO_EGRESO else "baja"
    beca.motivo_baja = body.motivo_baja
    beca.mes_fin = body.mes_fin
    beca.continua_anio_siguiente = False
    if body.observaciones:
        beca.observaciones = ((beca.observaciones + "\n") if beca.observaciones else "") + body.observaciones
    _log(db, user, "baja", beca, detalle={"motivo": body.motivo_baja, "mes_fin": body.mes_fin})
    db.commit()
    out = _beca_out(_get_beca(db, beca_id))
    out["mes_reemplazo"] = body.mes_fin + 1 if body.mes_fin < 12 else None
    return out


@router.post("/becas/{beca_id}/reactivar")
def reactivar_beca(beca_id: int, db: Session = Depends(get_db), user: Usuario = Depends(acceso)):
    beca = _get_beca(db, beca_id)
    if beca.estado == "activa":
        raise HTTPException(status_code=409, detail="La beca ya está activa")
    anterior = {"estado": beca.estado, "motivo": beca.motivo_baja, "mes_fin": beca.mes_fin}
    beca.estado, beca.motivo_baja, beca.mes_fin, beca.continua_anio_siguiente = "activa", None, None, None
    _log(db, user, "reactivacion", beca, detalle=anterior)
    db.commit()
    return _beca_out(_get_beca(db, beca_id))


@router.delete("/becas/{beca_id}", status_code=status.HTTP_204_NO_CONTENT)
def eliminar_beca(beca_id: int, db: Session = Depends(get_db), user: Usuario = Depends(acceso)):
    """Para corregir una carga por error. Una baja real se registra con /baja."""
    beca = _get_beca(db, beca_id)
    _log(db, user, "eliminacion", beca, detalle={"anio": beca.anio, "emaus_id": beca.emaus_id,
                                                  "apellido_nombres": beca.persona.apellido_nombres})
    persona = beca.persona
    db.delete(beca)
    db.flush()
    if not db.query(BtuBeca).filter_by(persona_id=persona.id).first():
        db.delete(persona)
    db.commit()


# ---------------------------------------------------------------------------
# Rendiciones (pagos por mes)
# ---------------------------------------------------------------------------

@router.post("/rendiciones")
def registrar_rendicion(body: RendicionIn, db: Session = Depends(get_db),
                        user: Usuario = Depends(acceso)):
    ids = [p.beca_id for p in body.pagos]
    becas = {b.id: b for b in db.query(BtuBeca).filter(BtuBeca.id.in_(ids)).all()} if ids else {}
    c = _cupo(db, body.emaus_id, body.anio)
    monto_default = float(c.monto_mensual) if c and c.monto_mensual is not None else None
    n = 0
    for item in body.pagos:
        beca = becas.get(item.beca_id)
        if not beca or beca.emaus_id != body.emaus_id or beca.anio != body.anio:
            raise HTTPException(status_code=422, detail=f"La beca {item.beca_id} no es de este Emaús y año")
        pago = db.query(BtuPago).filter_by(beca_id=beca.id, mes=body.mes).first()
        if not pago:
            pago = BtuPago(beca_id=beca.id, mes=body.mes)
            db.add(pago)
        pago.pagado = item.pagado
        pago.monto = (item.monto if item.monto is not None else monto_default) if item.pagado else None
        pago.observacion = item.observacion
        pago.usuario_id = user.id
        n += 1
    _log(db, user, "rendicion", detalle={"emaus_id": body.emaus_id, "anio": body.anio,
                                         "mes": body.mes, "registros": n,
                                         "pagados": sum(1 for p in body.pagos if p.pagado)})
    db.commit()
    return {"registrados": n}


# ---------------------------------------------------------------------------
# Cupos
# ---------------------------------------------------------------------------

@router.put("/cupos")
def guardar_cupo(body: CupoIn, db: Session = Depends(get_db), user: Usuario = Depends(acceso)):
    c = _cupo(db, body.emaus_id, body.anio)
    if not c:
        c = BtuCupo(emaus_id=body.emaus_id, anio=body.anio)
        db.add(c)
    c.cupo, c.monto_mensual = body.cupo, body.monto_mensual
    if body.observaciones is not None:
        c.observaciones = body.observaciones
    _log(db, user, "cupo", detalle=body.model_dump())
    db.commit()
    return {"emaus_id": c.emaus_id, "anio": c.anio, "cupo": c.cupo,
            "monto_mensual": float(c.monto_mensual) if c.monto_mensual is not None else None}


# ---------------------------------------------------------------------------
# Cierre de año (reemplaza el instructivo "cerrar solapa / abrir solapa")
# ---------------------------------------------------------------------------

@router.get("/cierre/preview")
def cierre_preview(anio_origen: int, emaus_id: int, db: Session = Depends(get_db),
                   user: Usuario = Depends(acceso)):
    anio_dest = anio_origen + 1
    becas = (db.query(BtuBeca).options(joinedload(BtuBeca.persona), joinedload(BtuBeca.pagos))
             .filter(BtuBeca.emaus_id == emaus_id, BtuBeca.anio == anio_origen,
                     BtuBeca.estado == "activa").all())
    becas.sort(key=lambda b: b.persona.apellido_nombres.lower())
    ya_abiertas = {r[0] for r in db.query(BtuBeca.persona_id)
                   .filter(BtuBeca.anio == anio_dest).all()}
    c_origen = _cupo(db, emaus_id, anio_origen)
    c_dest = _cupo(db, emaus_id, anio_dest)
    candidatos = []
    for b in becas:
        cobro_dic = any(p.mes == 12 and p.pagado for p in b.pagos)
        ultimo_anio = bool(b.duracion_carrera and b.anio_cursada and b.anio_cursada >= b.duracion_carrera)
        if b.motivo_baja == MOTIVO_EGRESO:
            sugerida = "egresa"
        elif b.continua_anio_siguiente is False:
            sugerida = "egresa" if ultimo_anio and not b.motivo_baja else "baja"
        elif b.continua_anio_siguiente is True:
            sugerida = "continua"
        else:
            sugerida = "egresa" if ultimo_anio else "continua"
        candidatos.append({
            "beca_id": b.id, "apellido_nombres": b.persona.apellido_nombres, "dni": b.persona.dni,
            "carrera": b.carrera, "anio_cursada": b.anio_cursada, "duracion_carrera": b.duracion_carrera,
            "cobro_diciembre": cobro_dic, "continua_anio_siguiente": b.continua_anio_siguiente,
            "motivo_baja": b.motivo_baja, "observaciones": b.observaciones,
            "ultimo_anio": ultimo_anio, "pendientes_cierre": _pendientes_cierre(b),
            "ya_abierta": b.persona_id in ya_abiertas, "accion_sugerida": sugerida,
        })
    return {
        "anio_origen": anio_origen, "anio_destino": anio_dest, "emaus_id": emaus_id,
        "cupo_origen": c_origen.cupo if c_origen else None,
        "monto_origen": float(c_origen.monto_mensual) if c_origen and c_origen.monto_mensual is not None else None,
        "cupo_destino": c_dest.cupo if c_dest else None,
        "monto_destino": float(c_dest.monto_mensual) if c_dest and c_dest.monto_mensual is not None else None,
        "becas_destino": db.query(func.count(BtuBeca.id)).filter_by(emaus_id=emaus_id, anio=anio_dest).scalar(),
        "candidatos": candidatos,
    }


@router.post("/cierre")
def cierre_ejecutar(body: CierreIn, db: Session = Depends(get_db), user: Usuario = Depends(acceso)):
    anio_dest = body.anio_origen + 1
    ids = [d.beca_id for d in body.decisiones]
    becas = {b.id: b for b in db.query(BtuBeca).options(joinedload(BtuBeca.persona))
             .filter(BtuBeca.id.in_(ids)).all()} if ids else {}
    resultado = {"continuan": 0, "egresan": 0, "bajas": 0, "omitidas": 0}

    for d in body.decisiones:
        b = becas.get(d.beca_id)
        if not b or b.emaus_id != body.emaus_id or b.anio != body.anio_origen:
            raise HTTPException(status_code=422, detail=f"La beca {d.beca_id} no es de este Emaús y año")
        if d.accion not in ("continua", "egresa", "baja"):
            raise HTTPException(status_code=422, detail=f"Acción inválida: {d.accion}")
        if b.estado != "activa":
            resultado["omitidas"] += 1
            continue

        if d.accion == "continua":
            b.continua_anio_siguiente, b.motivo_baja = True, None
            if db.query(BtuBeca).filter_by(persona_id=b.persona_id, anio=anio_dest).first():
                resultado["omitidas"] += 1
                continue
            nueva = BtuBeca(
                persona_id=b.persona_id, emaus_id=b.emaus_id, anio=anio_dest,
                institucion=b.institucion, nivel=b.nivel, ambito=b.ambito, carrera=b.carrera,
                rama=b.rama, duracion_carrera=b.duracion_carrera,
                anio_inicio_carrera=b.anio_inicio_carrera, anio_inicio_beca=b.anio_inicio_beca,
                anio_cursada=(b.anio_cursada + 1) if b.anio_cursada else None,
                percibe_progresar=b.percibe_progresar, espacio_educativo=b.espacio_educativo,
                componente_plan=b.componente_plan, mes_inicio=2, estado="activa",
                certificado_estado="pendiente", revisar=True, origen="plataforma",
            )
            db.add(nueva)
            db.flush()
            _log(db, user, "apertura_anio", nueva, detalle={"desde_beca_id": b.id})
            resultado["continuan"] += 1
        else:
            motivo = MOTIVO_EGRESO if d.accion == "egresa" else d.motivo_baja
            if d.accion == "baja" and motivo not in MOTIVOS_BAJA:
                raise HTTPException(status_code=422,
                                    detail=f"Elegí el motivo de baja de {b.persona.apellido_nombres}")
            b.estado = "egresada" if d.accion == "egresa" else "baja"
            b.motivo_baja = motivo
            b.mes_fin = b.mes_fin or 12
            b.continua_anio_siguiente = False
            _log(db, user, "cierre_anio", b, detalle={"accion": d.accion, "motivo": motivo})
            resultado["egresan" if d.accion == "egresa" else "bajas"] += 1

    # Numerar las becas del año nuevo por orden alfabético
    nuevas = (db.query(BtuBeca).join(BtuPersona)
              .filter(BtuBeca.emaus_id == body.emaus_id, BtuBeca.anio == anio_dest)
              .order_by(BtuPersona.apellido_nombres).all())
    for i, nb in enumerate(nuevas, start=1):
        nb.nro = i

    if body.cupo is not None:
        c = _cupo(db, body.emaus_id, anio_dest) or BtuCupo(emaus_id=body.emaus_id, anio=anio_dest)
        c.cupo, c.monto_mensual = body.cupo, body.monto_mensual
        db.add(c)
    _log(db, user, "cierre", detalle={"emaus_id": body.emaus_id, "anio_origen": body.anio_origen,
                                      **resultado})
    db.commit()
    resultado["anio_destino"] = anio_dest
    resultado["cupos_libres"] = (body.cupo - resultado["continuan"]) if body.cupo is not None else None
    return resultado
