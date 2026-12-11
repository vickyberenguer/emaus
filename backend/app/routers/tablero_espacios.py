"""Drill-down del tablero: lista los espacios educativos (Emaús - EE) detrás de una barra, tramo o porción de un gráfico.

El frontend manda la pestaña (`tab`), el gráfico (`dimension`), la categoría tocada (`valor`) y, si hace falta, un dato
extra (`sub`), junto con los mismos filtros que usó el gráfico. Cada handler replica la regla de conteo del endpoint
de esa pestaña, así la cantidad de la lista coincide con la del gráfico.

(Características edilicias tiene su propio endpoint: /tablero/edilicias/espacios.)
"""
from typing import Any, Callable, Dict, List, Optional, Set, Tuple, Union

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import and_, func
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.emaus import Diocesis, Emaus
from app.models.espacio_educativo import (
    EspacioEducativo, RelevamientoEE, RelevamientoEEAccion,
    RelevamientoEEApoyoPrimarioContenido, RelevamientoEEApoyoSecundarioContenido,
    RelevamientoEEBTUAbandonoMotivo, RelevamientoEEGrupoMotorRol,
    RelevamientoEEItineranciaActividad, RelevamientoEEItineranciaEspacio,
    RelevamientoEEItineranciaRol, RelevamientoEEPreocupacionJoven,
)
from app.models.relevamiento import Relevamiento
from app.models.usuario import Usuario
from app.routers.auth import require_rol
from app.routers.control import ANIO_ACTIVO, SEMESTRE_ACTIVO
from app.routers.tablero import emaus_ids_for_tablero

router = APIRouter(prefix="/tablero", tags=["tablero"])

# Un handler devuelve los relevamiento_ee que caen en la categoría:
#   - un set de ids, o
#   - un dict {id: (detalle_texto, clave_numérica_para_ordenar)}
Resultado = Union[Set[int], Dict[int, Tuple[str, Optional[float]]]]
Handler = Callable[[Session, Dict[int, RelevamientoEE], str, str], Resultado]

# Dimensiones donde la lista se ordena de menor a mayor (ranking); en el resto, de mayor a menor.
ORDEN_ASCENDENTE = {("ayj", "situacion")}


def _tri(attr: str) -> Handler:
    """Booleano de tres estados: valor 'Sí' / 'No' / cualquier otro texto = sin dato."""
    def h(db, rees, valor, sub):
        esperado = {"Sí": True, "No": False}.get(valor)
        return {i for i, r in rees.items() if getattr(r, attr) is esperado}
    return h


def _texto(attr: str, sin_dato: str, solo_si: Optional[str] = None) -> Handler:
    """Campo de texto; vacío = `sin_dato`. `solo_si`: restringe a los EE con ese booleano en True."""
    def h(db, rees, valor, sub):
        return {i for i, r in rees.items()
                if (solo_si is None or getattr(r, solo_si) is True)
                and (getattr(r, attr) or sin_dato) == valor}
    return h


def _hijo(modelo, campo: str, base: Optional[Callable[[RelevamientoEE], bool]] = None) -> Handler:
    """EE que tienen una fila hija con `campo == valor` (opcionalmente solo dentro de un subconjunto)."""
    def h(db, rees, valor, sub):
        ids = [i for i, r in rees.items() if base is None or base(r)]
        if not ids:
            return set()
        col = getattr(modelo, campo)
        return {i for (i,) in db.query(modelo.relevamiento_ee_id).filter(
            modelo.relevamiento_ee_id.in_(ids), col == valor).all()}
    return h


def _numero(campos: Dict[str, List[str]], unidad: str = "", mujeres: Optional[Dict[str, str]] = None) -> Handler:
    """EE con cantidad > 0 en la(s) columna(s) elegida(s); el detalle es la cantidad (orden: mayor primero)."""
    def h(db, rees, valor, sub):
        cols = campos.get(valor)
        if not cols:
            raise HTTPException(status_code=400, detail="Categoría desconocida")
        out = {}
        for i, r in rees.items():
            n = sum(getattr(r, c) or 0 for c in cols)
            if n > 0:
                txt = f"{n}{unidad}"
                if mujeres and valor in mujeres:
                    txt += f" · ♀ {getattr(r, mujeres[valor]) or 0}"
                out[i] = (txt, float(n))
        return out
    return h


# ── Acciones ────────────────────────────────────────────────────────────────
def _h_accion(db, rees, valor, sub):
    eje, _, accion = (sub or "").partition("||")
    filas = db.query(RelevamientoEEAccion.relevamiento_ee_id, RelevamientoEEAccion.tiene).filter(
        RelevamientoEEAccion.relevamiento_ee_id.in_(list(rees)),
        RelevamientoEEAccion.eje == eje, RelevamientoEEAccion.accion == accion).all()
    si = {i for i, t in filas if t is True}
    no = {i for i, t in filas if t is False}
    if valor == "Sí":
        return si
    if valor == "No":
        return no
    return set(rees) - si - no  # Sin dato


def _h_eje(db, rees, valor, sub):
    si = {i for (i,) in db.query(RelevamientoEEAccion.relevamiento_ee_id).filter(
        RelevamientoEEAccion.relevamiento_ee_id.in_(list(rees)),
        RelevamientoEEAccion.eje == sub, RelevamientoEEAccion.tiene == True).all()}
    return si if valor == "Sí" else set(rees) - si


# ── Grupo Motor ─────────────────────────────────────────────────────────────
def _rango_gm(n: Optional[int]) -> str:
    if n is None:
        return "Sin dato"
    if n == 0:
        return "0"
    if n <= 3:
        return "1-3"
    if n <= 6:
        return "4-6"
    if n <= 10:
        return "7-10"
    return "11+"


def _h_gm_rango(db, rees, valor, sub):
    return {i: (f"{r.grupo_motor_cantidad} integrantes" if r.grupo_motor_cantidad is not None else "",
                float(r.grupo_motor_cantidad or 0))
            for i, r in rees.items() if _rango_gm(r.grupo_motor_cantidad) == valor}


# ── Itinerancia (todo, salvo "realiza", se mide sobre los EE que realizan) ──
def _realiza(r: RelevamientoEE) -> bool:
    return r.itinerancia_realizo is True


# ── BTU: motivos de interrupción ("Otro: …" se agrupa como "Otro") ──────────
def _h_btu_motivo(db, rees, valor, sub):
    m = RelevamientoEEBTUAbandonoMotivo
    filas = db.query(m.relevamiento_ee_id, m.motivo).filter(m.relevamiento_ee_id.in_(list(rees))).all()
    out: Dict[int, Tuple[str, Optional[float]]] = {}
    for i, motivo in filas:
        if valor == "Otro" and (motivo or "").startswith("Otro:"):
            out[i] = ((motivo or "")[5:].strip(), None)  # el texto libre que escribió el ATL
        elif motivo == valor:
            out[i] = ("", None)
    return out


# ── AyJ: situaciones preocupantes ───────────────────────────────────────────
def _h_ayj_situacion(db, rees, valor, sub):
    m = RelevamientoEEPreocupacionJoven
    filas = db.query(m.relevamiento_ee_id, m.ranking).filter(
        m.relevamiento_ee_id.in_(list(rees)), m.preocupacion == valor, m.ranking.isnot(None)).all()
    return {i: (f"puesto {r}", float(r)) for i, r in filas}


def _h_ayj_top1(db, rees, valor, sub):
    m = RelevamientoEEPreocupacionJoven
    return {i for (i,) in db.query(m.relevamiento_ee_id).filter(
        m.relevamiento_ee_id.in_(list(rees)), m.preocupacion == valor, m.ranking == 1).all()}


# ── Participantes: cantidades de personas por EE ───────────────────────────
_EDADES = {k: [f"asistentes_{k}"] for k in ("0_6", "7_14", "15_24", "25_35", "35_50", "mas_50")}
_MUJERES = {k: f"asistentes_mujeres_{k}" for k in _EDADES}


def _iti_personas(db, rees) -> Dict[int, float]:
    m = RelevamientoEEItineranciaRol
    return {i: float(n or 0) for i, n in db.query(m.relevamiento_ee_id, func.sum(m.cantidad)).filter(
        m.relevamiento_ee_id.in_(list(rees))).group_by(m.relevamiento_ee_id).all()}


def _personas_mixto(campos_ee: Dict[str, str], con_iti: bool = False) -> Handler:
    """valor → columna de RelevamientoEE (o 'itinerancia' = suma de roles de itinerancia)."""
    def h(db, rees, valor, sub):
        if valor == "itinerancia" and con_iti:
            iti = _iti_personas(db, rees)
            return {i: (f"{int(n)}", n) for i, n in iti.items() if n > 0}
        col = campos_ee.get(valor)
        if not col:
            raise HTTPException(status_code=400, detail="Categoría desconocida")
        return {i: (f"{getattr(r, col)}", float(getattr(r, col))) for i, r in rees.items() if (getattr(r, col) or 0) > 0}
    return h


HANDLERS: Dict[Tuple[str, str], Handler] = {
    ("acciones", "accion"): _h_accion,
    ("acciones", "eje"): _h_eje,

    ("apoyo_escolar", "frecuencia_primaria"): _texto("apoyo_primario_frecuencia", "Sin respuesta"),
    ("apoyo_escolar", "frecuencia_secundaria"): _texto("apoyo_secundario_frecuencia", "Sin respuesta"),
    ("apoyo_escolar", "contenido_primaria"): _hijo(
        RelevamientoEEApoyoPrimarioContenido, "contenido", lambda r: r.apoyo_primario_frecuencia is not None),
    ("apoyo_escolar", "contenido_secundaria"): _hijo(
        RelevamientoEEApoyoSecundarioContenido, "contenido", lambda r: r.apoyo_secundario_frecuencia is not None),

    ("internet", "acceso"): _tri("internet_acceso"),
    ("internet", "motivo"): _texto("internet_falta_motivo", "\0"),

    ("grupo_motor", "frecuencia"): _texto("grupo_motor_frecuencia", "Sin dato"),
    ("grupo_motor", "rango"): _h_gm_rango,
    ("grupo_motor", "rol"): _hijo(RelevamientoEEGrupoMotorRol, "rol"),

    ("itinerancia", "realiza"): _tri("itinerancia_realizo"),
    ("itinerancia", "frecuencia"): _texto("itinerancia_frecuencia", "Sin dato", solo_si="itinerancia_realizo"),
    ("itinerancia", "actividad"): _hijo(RelevamientoEEItineranciaActividad, "actividad", _realiza),
    ("itinerancia", "espacio"): _hijo(RelevamientoEEItineranciaEspacio, "espacio", _realiza),
    ("itinerancia", "rol"): _hijo(RelevamientoEEItineranciaRol, "rol", _realiza),

    ("btu", "motivo"): _h_btu_motivo,

    ("ayj", "situacion"): _h_ayj_situacion,
    ("ayj", "situacion_top1"): _h_ayj_top1,

    ("becas_familiares", "nivel"): _numero(
        {"Nivel Inicial": ["bf_nivel_inicial"], "Escuela Primaria": ["bf_primaria"], "Escuela Secundaria": ["bf_secundaria"]},
        unidad=" miembros"),

    ("participantes", "asistentes_edad"): _numero(_EDADES, unidad=" asistentes", mujeres=_MUJERES),
    ("participantes", "colaboradores"): _personas_mixto({"grupo_motor": "grupo_motor_cantidad"}, con_iti=True),
    ("participantes", "voluntarios"): _personas_mixto(
        {"grupo_motor": "grupo_motor_cantidad", "alfabetizadores": "alfa_alfabetizadores",
         "educadores_dale": "dale_educadores"}, con_iti=True),
    ("participantes", "apoyo_escolar"): _personas_mixto(
        {"primaria": "apoyo_primario_ninos", "secundaria": "apoyo_secundario_adolescentes"}),
    ("participantes", "alfabetizacion"): _personas_mixto(
        {"6_9": "alfa_6_9", "10_14": "alfa_10_14", "15_24": "alfa_15_24", "25_mas": "alfa_25_mas",
         "alfabetizadores": "alfa_alfabetizadores"}),
    ("participantes", "dale"): _personas_mixto(
        {"6_9": "dale_6_9", "10_14": "dale_10_14", "15_24": "dale_15_24", "25_mas": "dale_25_mas",
         "educadores": "dale_educadores"}),
}


@router.get("/espacios")
def espacios_de_categoria(
    tab: str,
    dimension: str,
    valor: str,
    sub: Optional[str] = None,
    anio: int = ANIO_ACTIVO,
    semestre: str = SEMESTRE_ACTIVO,
    region: Optional[List[str]] = Query(None),
    provincia: Optional[List[str]] = Query(None),
    emaus_id: Optional[List[int]] = Query(None),
    ee_id: Optional[List[int]] = Query(None),
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(require_rol("admin", "responsable", "tablero")),
):
    handler = HANDLERS.get((tab, dimension))
    if handler is None:
        raise HTTPException(status_code=400, detail="Gráfico desconocido")
    allowed_ids = emaus_ids_for_tablero(current_user, db)

    q = (
        db.query(RelevamientoEE, EspacioEducativo, Emaus, Diocesis)
        .join(Relevamiento, and_(
            Relevamiento.id == RelevamientoEE.relevamiento_id,
            Relevamiento.anio == anio,
            Relevamiento.semestre == semestre,
        ))
        .join(Emaus, and_(Emaus.id == Relevamiento.emaus_id, Emaus.activo == True))
        .join(Diocesis, Diocesis.id == Emaus.diocesis_id)
        .join(EspacioEducativo, and_(
            EspacioEducativo.id == RelevamientoEE.espacio_educativo_id,
            EspacioEducativo.activo == True,
        ))
    )
    if allowed_ids is not None:
        q = q.filter(Relevamiento.emaus_id.in_(allowed_ids))
    if region:
        q = q.filter(Diocesis.region.in_(region))
    if provincia:
        q = q.filter(Diocesis.provincia.in_(provincia))
    if emaus_id:
        q = q.filter(Relevamiento.emaus_id.in_(emaus_id))
    if ee_id:
        q = q.filter(RelevamientoEE.espacio_educativo_id.in_(ee_id))
    filas = q.all()
    if not filas:
        return {"tab": tab, "dimension": dimension, "valor": valor, "total": 0, "items": []}

    rees = {f[0].id: f[0] for f in filas}
    res = handler(db, rees, valor, sub or "")
    match: Dict[int, Tuple[str, Optional[float]]] = (
        res if isinstance(res, dict) else {i: ("", None) for i in res})

    con_clave = any(c is not None for _, c in match.values())
    asc = (tab, dimension) in ORDEN_ASCENDENTE
    items = []
    for ree, ee, em, dio in filas:
        if ree.id in match:
            detalle, clave = match[ree.id]
            items.append((clave, {"emaus": em.nombre, "ee": ee.nombre, "provincia": dio.provincia, "detalle": detalle}))
    if con_clave:
        items.sort(key=lambda t: ((t[0] if t[0] is not None else (float("inf") if asc else -1.0)) * (1 if asc else -1),
                                  (t[1]["emaus"] or "").lower(), (t[1]["ee"] or "").lower()))
    else:
        items.sort(key=lambda t: ((t[1]["emaus"] or "").lower(), (t[1]["ee"] or "").lower()))
    return {"tab": tab, "dimension": dimension, "valor": valor, "total": len(items), "items": [t[1] for t in items]}
