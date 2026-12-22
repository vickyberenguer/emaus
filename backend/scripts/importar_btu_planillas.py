"""
Importación inicial del módulo BTU desde las planillas de Drive.

Lee la planilla "0 - <EMAÚS> BTU ..." de cada carpeta de la carpeta BTU
(hojas por año) y carga btu_persona / btu_beca / btu_pago. Con --cupos lee
además CONTROL INFO BTU para cargar btu_cupo.

Las columnas se detectan por el texto del encabezado (no por posición): la hoja
2026 agregó "Espacio Educativo" y "Componente del Plan" y corrió las demás.

Es re-ejecutable: actualiza las becas que vinieron de planilla y NO toca las
que ya se editaron/crearon en la plataforma (origen = 'plataforma').

    python scripts/importar_btu_planillas.py --anios 2024,2025,2026 --cupos --dry-run
    python scripts/importar_btu_planillas.py --anios 2026 --diocesis Esquel
    python scripts/importar_btu_planillas.py --anios 2024,2025,2026 --cupos

Genera reporte_importacion_btu.txt con las inconsistencias a revisar.
"""
import argparse
import re
import time
import sys
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path
from typing import Dict, List, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from scripts.scraper_btu_becarios import (  # noqa: E402  (carga también el .env)
    normalizar_texto, normalizar_diocesis, clasificar_rama, parsear_fecha,
    listar_carpetas_diocesis, descubrir_unidades,
)
from scripts.scraper_control import build_services  # noqa: E402
from sqlalchemy import insert, create_engine  # noqa: E402
from sqlalchemy.exc import OperationalError  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402

from app.models.btu import BtuPersona, BtuBeca, BtuPago, BtuCupo, BtuHistorial  # noqa: E402
from app.models.emaus import Emaus  # noqa: E402

CONTROL_INFO_ID = "154D5iZe6oidBhIy4ZViqhgycjz4BmYC2hAs1BawsD5o"
MOTIVO_EGRESO = "Egreso / Finalización de cursada"

# Nombres de CONTROL INFO BTU / carpetas que no coinciden con emaus.nombre
ALIAS_EXTRA = {
    "iguazu": "puerto iguazu",
    "concepcion (gchu)": "concepcion del uruguay",
    "la quiaca (hca)": "la quiaca",
    "humahuaca": "prelatura de humahuaca",
    "laferrere": "gregorio de laferrere",
    "s. carlos de bariloche": "bariloche",
    "san roque saenz pena": "roque saenz pena",
    "san roque gancedo pinedo": "pinedo gancedo",
    # "San Roque" a secas (planilla 2026 de toda la diócesis) NO se asigna: no dice de qué Emaús es cada beca
}


# Planillas que no se pueden asignar a un único Emaús (se cargan a mano o con una regla acordada).
SIN_ASIGNAR = {
    "san roque": "planilla 2026 de toda la diócesis (Pinedo Gancedo + Roque Sáenz Peña) sin indicar el Emaús de cada beca",
}

# Hojas que existen pero no corresponden a becas vigentes ese año (emaus normalizado, año).
SIN_BTU = {
    ("salta", 2026): "sin BTU en 2026 (la hoja repite la lista 2025) — confirmado 22/12/2026",
}


def buscar_emaus(nombre: str, emaus_por_clave: Dict):
    """Prueba el nombre completo, el texto entre paréntesis y el nombre sin paréntesis
    (ej. 'San Francisco (Las Varillas)' -> Las Varillas, 'Santiago (La Banda)' -> La Banda)."""
    crudo = " ".join(normalizar_texto((nombre or "").strip()).replace("-", " ").split())
    candidatos = []
    if crudo in ALIAS_EXTRA:
        candidatos.append(ALIAS_EXTRA[crudo])
    m = re.search(r"\((.*?)\)", crudo)
    if m:
        candidatos.append(m.group(1))
    candidatos.append(crudo)
    for cand in candidatos:
        hit = emaus_por_clave.get(clave_emaus(cand))
        if hit:
            return hit
    return None


def clave_emaus(nombre: str) -> str:
    s = normalizar_texto((nombre or "").strip())
    s = " ".join(s.replace("-", " ").split())
    if s in ALIAS_EXTRA:
        s = ALIAS_EXTRA[s]
    s = re.sub(r"\s*\(.*?\)\s*", " ", s).strip()
    return normalizar_diocesis(s)


# ---------------------------------------------------------------------------
# Detección de columnas por encabezado
# ---------------------------------------------------------------------------

# (clave, función que recibe el encabezado normalizado). El orden importa.
REGLAS = [
    ("nro", lambda h: h in ("no", "nº", "n°", "nro", "n") or h.startswith("nº")),
    ("observaciones", lambda h: h.startswith("obs")),
    ("certificado", lambda h: h.startswith("certificado")),
    ("apellido_nombres", lambda h: h.startswith("apellido")),
    ("dni", lambda h: h == "dni"),
    ("sexo_f", lambda h: "sexo" in h and "fem" in h),
    ("sexo_m", lambda h: "sexo" in h and "masc" in h),
    ("fecha_nacimiento", lambda h: h.startswith("fecha de nac")),
    ("edad", lambda h: h == "edad"),
    ("progresar", lambda h: "progresar" in h),
    ("institucion", lambda h: h.startswith("instituto") or "universidad" in h and "nivel" not in h),
    ("nivel_t", lambda h: "nivel" in h and "terciario" in h),
    ("nivel_u", lambda h: "nivel" in h and "universitario" in h),
    ("ambito_pub", lambda h: "ambito" in h and "publico" in h),
    ("ambito_priv", lambda h: "ambito" in h and "privado" in h),
    ("carrera", lambda h: h.startswith("carrera")),
    ("duracion", lambda h: h.startswith("duracion")),
    ("mes_inicio", lambda h: h.startswith("mes en que comenzo")),
    ("mes_fin", lambda h: h.startswith("mes en que dejo")),
    ("anio_inicio_carrera", lambda h: "comenzo la carrera" in h),
    ("anio_inicio_beca", lambda h: "comenzo a cobrar" in h),
    ("anio_cursada", lambda h: "ano de la carrera" in h),
    ("espacio_educativo", lambda h: "espacio educativo" in h),
    ("componente_plan", lambda h: "componente" in h),
    ("continua", lambda h: h.startswith("continua")),
    ("motivo_baja", lambda h: h.startswith("motivo")),
]


SIN_EE = "No pertenece a ningún EE"


def mapear_columnas(encabezado: List[str]) -> Dict[str, int]:
    cols: Dict[str, int] = {}
    for idx, celda in enumerate(encabezado):
        h = " ".join(normalizar_texto(str(celda)).split())
        if not h:
            continue
        for clave, regla in REGLAS:
            if clave not in cols and regla(h):
                cols[clave] = idx
                break
        else:
            # Formosa 2026: la columna del componente quedó con el título del EE repetido
            if "espacio educativo" in h and idx == cols.get("espacio_educativo", -9) + 1:
                cols["componente_plan"] = idx
    if "mes_fin" in cols:
        cols["pagos_desde"] = cols["mes_fin"] + 1
    return cols


def celda(fila: List, idx: Optional[int]) -> str:
    if idx is None or idx >= len(fila):
        return ""
    v = fila[idx]
    return "" if v is None else str(v).strip()


def es_x(v: str) -> bool:
    return v.strip().lower() in ("x", "si", "sí", "1", "true")


def si_no(v: str) -> Optional[bool]:
    v = normalizar_texto(v)
    return True if v in ("si", "s") else (False if v == "no" else None)


def entero(v: str) -> Optional[int]:
    m = re.match(r"^\s*(\d+)", v or "")
    return int(m.group(1)) if m else None


def monto(v: str) -> Optional[float]:
    try:
        return float(v)
    except (TypeError, ValueError):
        d = re.sub(r"[^\d]", "", (v or "").split(",")[0])
        return float(d) if d else None


_hojas_cache: Dict[str, List[str]] = {}


def _reintentar(fn, intentos: int = 6):
    """Ejecuta un pedido a Google reintentando si Google limita la cuota (429) o falla transitoriamente."""
    espera = 15
    for i in range(intentos):
        try:
            return fn()
        except Exception as e:  # googleapiclient.errors.HttpError
            st = getattr(getattr(e, "resp", None), "status", None)
            # OSError incluye cortes de red (SSL EOF, timeout, conexión reiniciada)
            if (st in (429, 500, 502, 503) or isinstance(e, OSError)) and i < intentos - 1:
                time.sleep(espera)
                espera = min(espera * 2, 90)
                continue
            raise


def _ejecutar(req):
    return _reintentar(req.execute)


def _con_db(db, fn, intentos: int = 5):
    """Ejecuta una tanda de grabación completa; si se corta la conexión con la base, deshace,
    se reconecta y la repite entera (es idempotente: actualiza por persona y año)."""
    for i in range(intentos):
        try:
            return fn()
        except OperationalError:
            db.rollback()
            if i == intentos - 1:
                raise
            print("  … se cortó la conexión con la base, reintento", flush=True)
            time.sleep(10 * (i + 1))


NO_COBRO = "NO COBRO"  # marca interna: pago con la celda pintada de rojo en la planilla


def _link(c: Dict) -> Optional[str]:
    """Link de una celda: hipervínculo común o archivo de Drive insertado como chip."""
    if c.get("hyperlink"):
        return c["hyperlink"]
    for x in c.get("chipRuns", []):
        uri = x.get("chip", {}).get("richLinkProperties", {}).get("uri")
        if uri:
            return uri
    return None


def _es_rojo(c: Dict) -> bool:
    b = c.get("effectiveFormat", {}).get("backgroundColor", {})
    r, g, a = (b.get(k, 0) for k in ("red", "green", "blue"))
    return r >= 0.75 and g <= 0.45 and a <= 0.45


def completar_con_formato(sheets_svc, spreadsheet_id: str, anio: int, cols: Dict[str, int],
                          filas: List[List], fila_inicial: int) -> None:
    """Agrega lo que no viene en los valores: el link del certificado y los pagos en rojo (no cobrados)."""
    if not filas:
        return
    resp = _ejecutar(sheets_svc.spreadsheets().get(
        spreadsheetId=spreadsheet_id,
        ranges=[f"'{anio}'!A{fila_inicial}:AZ{fila_inicial + len(filas) - 1}"],
        fields="sheets.data.rowData.values(hyperlink,chipRuns,effectiveFormat.backgroundColor)"))
    grilla = resp["sheets"][0]["data"][0].get("rowData", [])
    c_cert, c_pagos = cols.get("certificado"), cols["pagos_desde"]
    for fila, g in zip(filas, grilla):
        vals = g.get("values", [])
        if c_cert is not None and c_cert < min(len(vals), len(fila)):
            uri = _link(vals[c_cert])
            if uri and len(uri) <= 500:
                fila[c_cert] = uri
        for j in range(c_pagos, min(c_pagos + 11, len(vals), len(fila))):
            if str(fila[j]).strip() and _es_rojo(vals[j]):
                fila[j] = NO_COBRO


def _es_encabezado(r) -> bool:
    return any(normalizar_texto(str(c)).startswith("apellido") for c in r)


def leer_hoja(sheets_svc, spreadsheet_id: str, anio: int):
    try:
        if spreadsheet_id not in _hojas_cache:
            meta = _ejecutar(sheets_svc.spreadsheets().get(spreadsheetId=spreadsheet_id, fields="sheets.properties.title"))
            _hojas_cache[spreadsheet_id] = [h["properties"]["title"].strip() for h in meta["sheets"]]
        if str(anio) not in _hojas_cache[spreadsheet_id]:
            return None, f"la planilla no tiene hoja {anio}"
        resp = _ejecutar(sheets_svc.spreadsheets().values().get(
            spreadsheetId=spreadsheet_id, range=f"'{anio}'!A1:AZ600",
            # números sin formato (montos "40,000.00" → 40000, DNI sin puntos); fechas como texto
            valueRenderOption="UNFORMATTED_VALUE", dateTimeRenderOption="FORMATTED_STRING"))
    except Exception as e:
        return None, f"no se pudo leer la hoja {anio}: {str(e)[:120]}"
    rows = resp.get("values", [])
    fila_enc = next((i for i, r in enumerate(rows) if _es_encabezado(r)), None)
    if fila_enc is None:
        return None, f"hoja {anio}: no se encontró el encabezado"
    cols = mapear_columnas(rows[fila_enc])
    faltan = [k for k in ("apellido_nombres", "dni", "mes_fin") if k not in cols]
    if faltan:
        return None, f"hoja {anio}: faltan columnas {faltan}"
    # Algunas hojas tienen pegadas más abajo copias de tablas de otros años (con su propio
    # encabezado "Apellido y Nombres"): se lee solo hasta el segundo encabezado.
    fin = next((i for i in range(fila_enc + 1, len(rows)) if _es_encabezado(rows[i])), len(rows))
    datos = rows[fila_enc + 1:fin]
    # el título "BECAS TERCIARIAS..." de la copia queda unas filas arriba de su encabezado: se descarta
    while datos and not any(str(c).strip() for c in datos[-1]):
        datos.pop()
    try:
        completar_con_formato(sheets_svc, spreadsheet_id, anio, cols, datos, fila_enc + 2)
    except Exception as e:
        return None, f"no se pudo leer el formato de la hoja {anio}: {str(e)[:120]}"
    return (cols, datos), None


def parsear_becado(cols: Dict[str, int], fila: List, anio: int, anio_actual: int) -> Optional[Dict]:
    nombre = " ".join(celda(fila, cols.get("apellido_nombres")).split())
    if len(nombre) < 3 or nombre.upper().startswith("NUEVOS BECADOS"):
        return None
    obs = celda(fila, cols.get("observaciones"))
    cert = celda(fila, cols.get("certificado"))
    motivo = celda(fila, cols.get("motivo_baja")) or None
    mes_fin = entero(celda(fila, cols.get("mes_fin")))
    mes_ini = entero(celda(fila, cols.get("mes_inicio"))) or 2
    pagos = {}
    desde = cols["pagos_desde"]
    for i in range(11):
        v = celda(fila, desde + i)
        if v:
            pagos[2 + i] = NO_COBRO if v == NO_COBRO else monto(v)

    # "Continúa" a veces trae directamente el motivo en vez de Sí/No
    txt_continua = celda(fila, cols.get("continua"))
    continua = si_no(txt_continua)
    if txt_continua and continua is None:
        continua, motivo = False, motivo or txt_continua

    d = {
        "nro": entero(celda(fila, cols.get("nro"))),
        "apellido_nombres": nombre,
        "dni": re.sub(r"\D", "", re.sub(r"\.0$", "", celda(fila, cols.get("dni")))) or None,
        "sexo": "F" if es_x(celda(fila, cols.get("sexo_f"))) else ("M" if es_x(celda(fila, cols.get("sexo_m"))) else None),
        "fecha_nacimiento": parsear_fecha(celda(fila, cols.get("fecha_nacimiento"))),
        "percibe_progresar": si_no(celda(fila, cols.get("progresar"))),
        "institucion": celda(fila, cols.get("institucion")) or None,
        "nivel": "Terciario" if es_x(celda(fila, cols.get("nivel_t"))) else ("Universitario" if es_x(celda(fila, cols.get("nivel_u"))) else None),
        "ambito": "Publico" if es_x(celda(fila, cols.get("ambito_pub"))) else ("Privado" if es_x(celda(fila, cols.get("ambito_priv"))) else None),
        "carrera": celda(fila, cols.get("carrera")) or None,
        "duracion_carrera": entero(celda(fila, cols.get("duracion"))),
        "anio_inicio_carrera": entero(celda(fila, cols.get("anio_inicio_carrera"))),
        "anio_inicio_beca": entero(celda(fila, cols.get("anio_inicio_beca"))),
        "anio_cursada": entero(celda(fila, cols.get("anio_cursada"))),
        "espacio_educativo": celda(fila, cols.get("espacio_educativo")) or None,
        "componente_plan": celda(fila, cols.get("componente_plan")) or None,
        "continua_anio_siguiente": continua,
        "motivo_baja": motivo, "mes_inicio": mes_ini if 2 <= mes_ini <= 12 else 2,
        "mes_fin": mes_fin if mes_fin and 2 <= mes_fin <= 12 else None,
        "observaciones": obs if obs and obs.lower() not in ("ok", "1") else None,
        "pagos": pagos, "avisos": [],
    }
    if d["espacio_educativo"] and normalizar_texto(d["espacio_educativo"]).startswith("no pert"):
        d["espacio_educativo"] = SIN_EE  # dato completo: distinto de "sin completar" (None)

    certn = normalizar_texto(cert)
    if cert and certn not in ("baja", "0", "no", "falta"):
        d["certificado_url"] = cert if cert.startswith("http") else (cert if not cert.isdigit() else None)
        d["certificado_estado"] = "presentado"
    else:
        d["certificado_url"], d["certificado_estado"] = None, "pendiente"

    # Estado
    ultimo_pagado = max([m for m, v in pagos.items() if v != NO_COBRO], default=None)
    if d["mes_fin"]:
        d["estado"] = "egresada" if motivo and "egreso" in normalizar_texto(motivo) else "baja"
        d["motivo_baja"] = motivo or "Sin motivo cargado"
        if not motivo:
            d["avisos"].append("tiene mes de baja pero no motivo")
        if ultimo_pagado and ultimo_pagado > d["mes_fin"]:
            d["avisos"].append(f"tiene pagos después del mes de baja ({d['mes_fin']})")
    elif re.match(r"baja\b", normalizar_texto(obs or "")):
        # Observaciones "BAJA" = no está activa (criterio confirmado 22/12/2026), aunque falte el mes
        d["estado"] = "egresada" if motivo and "egreso" in normalizar_texto(motivo) else "baja"
        d["mes_fin"] = ultimo_pagado or d["mes_inicio"]
        d["motivo_baja"] = motivo or "Sin motivo cargado"
        d["continua_anio_siguiente"] = False
        d["avisos"].append("dice BAJA sin mes de baja: se tomó el último mes cobrado"
                           + ("" if motivo else "; falta el motivo"))
    elif motivo and anio < anio_actual:
        d["estado"] = "egresada" if "egreso" in normalizar_texto(motivo) else "baja"
        d["mes_fin"] = ultimo_pagado or d["mes_inicio"]
    else:
        d["estado"] = "activa"
        if motivo:
            d["continua_anio_siguiente"] = False  # baja prevista a fin de año
            if not pagos:
                d["avisos"].append("tiene motivo de baja, sin mes de baja ni pagos: confirmar si llegó a cobrar")
    if "baja" in normalizar_texto(obs or "") and d["estado"] == "activa":
        d["revisar"] = True
        d["avisos"].append("menciona una baja en observaciones pero figura activa: revisar")
    if not d["dni"]:
        d["avisos"].append("sin DNI")
    return d


# ---------------------------------------------------------------------------
# Persistencia
# ---------------------------------------------------------------------------

CAMPOS_BECA = ("nro", "institucion", "nivel", "ambito", "carrera", "duracion_carrera",
               "anio_inicio_carrera", "anio_inicio_beca", "anio_cursada", "percibe_progresar",
               "espacio_educativo", "componente_plan", "mes_inicio", "mes_fin", "estado",
               "motivo_baja", "continua_anio_siguiente", "observaciones", "certificado_url",
               "certificado_estado")


def guardar(db, emaus_id: int, anio: int, d: Dict, reporte: List[str], etiqueta: str) -> str:
    persona = None
    if d["dni"]:
        persona = db.query(BtuPersona).filter_by(dni=d["dni"]).first()
    if not persona:
        persona = (db.query(BtuPersona).join(BtuBeca)
                   .filter(BtuBeca.emaus_id == emaus_id, BtuPersona.apellido_nombres == d["apellido_nombres"])
                   .first())
        if persona and d["dni"] and not persona.dni:
            persona.dni = d["dni"]
    if not persona:
        persona = BtuPersona(dni=d["dni"], apellido_nombres=d["apellido_nombres"])
        db.add(persona)
        db.flush()
    persona.apellido_nombres = d["apellido_nombres"]
    persona.sexo = d["sexo"] or persona.sexo
    persona.fecha_nacimiento = d["fecha_nacimiento"] or persona.fecha_nacimiento

    beca = db.query(BtuBeca).filter_by(persona_id=persona.id, anio=anio).first()
    if beca and beca.emaus_id != emaus_id:
        reporte.append(f"{etiqueta}: DNI {d['dni']} ({d['apellido_nombres']}) ya tiene beca {anio} en otro Emaús (id {beca.emaus_id}) — no se importó")
        return "omitida"
    if beca and beca.origen == "plataforma":
        return "omitida"
    if beca and (db.query(BtuHistorial.id).filter(BtuHistorial.beca_id == beca.id).first()
                 or db.query(BtuPago.id).filter(BtuPago.beca_id == beca.id, BtuPago.usuario_id.isnot(None)).first()):
        reporte.append(f"{etiqueta}: {d['apellido_nombres']} ya se modificó en la plataforma — no se pisó")
        return "omitida"
    nueva = beca is None
    if nueva:
        beca = BtuBeca(persona_id=persona.id, emaus_id=emaus_id, anio=anio, origen="planilla")
        db.add(beca)
    for campo in CAMPOS_BECA:
        setattr(beca, campo, d.get(campo))
    beca.rama = clasificar_rama(d["carrera"]) if d["carrera"] else None
    beca.revisar = bool(d.get("revisar"))
    db.flush()
    db.query(BtuPago).filter_by(beca_id=beca.id).delete()
    filas = [{"beca_id": beca.id, "mes": mes, "pagado": v != NO_COBRO, "monto": None if v == NO_COBRO else v}
             for mes, v in d["pagos"].items()]
    if filas:
        db.execute(insert(BtuPago), filas)  # un solo INSERT por beca
    for a in d["avisos"]:
        reporte.append(f"{etiqueta}: {d['apellido_nombres']} — {a}")
    return "nueva" if nueva else "actualizada"


def importar_cupos(sheets_svc, db, anios: List[int], emaus_por_clave, reporte, dry_run) -> Dict:
    cupos: Dict = {}
    for anio in anios:
        try:
            hoja = "Hoja 1" if anio == 2024 else str(anio)  # la hoja 2024 nunca se renombró
            rows = _ejecutar(sheets_svc.spreadsheets().values().get(
                spreadsheetId=CONTROL_INFO_ID, range=f"'{hoja}'!A1:K80")).get("values", [])
        except Exception as e:
            reporte.append(f"CONTROL INFO BTU {anio}: no se pudo leer ({str(e)[:80]})")
            continue
        enc = next((i for i, r in enumerate(rows) if any(normalizar_texto(str(c)).startswith("diocesis") for c in r)), None)
        if enc is None:
            reporte.append(f"CONTROL INFO BTU {anio}: no se encontró el encabezado")
            continue
        h = [normalizar_texto(str(c)) for c in rows[enc]]
        c_dioc = next(i for i, x in enumerate(h) if x.startswith("diocesis"))
        c_cant = next((i for i, x in enumerate(h) if x.startswith("cant")), None)
        if c_cant is None:
            continue
        n = 0
        for r in rows[enc + 1:]:
            nombre, cant = celda(r, c_dioc), entero(celda(r, c_cant))
            if not nombre or cant is None:
                continue
            if normalizar_texto(nombre.strip()) in SIN_ASIGNAR:
                reporte.append(f"CONTROL INFO BTU {anio}: '{nombre}' ({cant}) no se asigna — {SIN_ASIGNAR[normalizar_texto(nombre.strip())]}")
                continue
            m = buscar_emaus(nombre, emaus_por_clave)
            if not m:
                reporte.append(f"CONTROL INFO BTU {anio}: '{nombre}' no coincide con ningún Emaús")
                continue
            if not dry_run:
                c = db.query(BtuCupo).filter_by(emaus_id=m[0], anio=anio).first() or BtuCupo(emaus_id=m[0], anio=anio)
                c.cupo = cant
                db.add(c)
            cupos[(m[0], anio)] = cant
            n += 1
        print(f"Cupos {anio}: {n} Emaús")
    return cupos


def main():
    ap = argparse.ArgumentParser(description="Importa las planillas BTU de Drive al módulo BTU")
    ap.add_argument("--anios", default="2024,2025,2026")
    ap.add_argument("--diocesis", default=None, help="Solo carpetas cuyo nombre contenga este texto")
    ap.add_argument("--cupos", action="store_true", help="Importar cupos desde CONTROL INFO BTU")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--db-url", default=None, help="Otra base (ej. sqlite:///prueba.db) en vez de la del .env")
    ap.add_argument("--anio-gestion", type=int, default=None, help="Año que todavía no se cerró (por defecto, según la fecha)")
    ap.add_argument("--saltear", default="",
                    help="Para retomar una corrida cortada: 'Emaús:año' ya importados, separados por ;")
    args = ap.parse_args()
    anios = [int(a) for a in args.anios.split(",")]
    saltear = {x.strip() for x in args.saltear.split(";") if x.strip()}
    # Año en gestión: en enero y febrero todavía se está cerrando el anterior, así que un motivo
    # cargado en una beca activa es una baja prevista y no una baja.
    hoy = date.today()
    anio_actual = args.anio_gestion or (hoy.year if hoy.month >= 3 else hoy.year - 1)

    if args.db_url:
        engine = create_engine(args.db_url)
    else:
        from app.database import engine
    Session = sessionmaker(bind=engine)
    sheets_svc, drive_svc = build_services()

    db = Session()
    emaus_por_clave = {clave_emaus(e.nombre): (e.id, e.nombre) for e in db.query(Emaus).all()}
    reporte: List[str] = []
    totales = Counter()
    montos = defaultdict(Counter)
    activas: Dict = {}
    nombres: Dict = {}

    carpetas = _reintentar(lambda: listar_carpetas_diocesis(drive_svc))
    if args.diocesis:
        carpetas = [c for c in carpetas if args.diocesis.lower() in c["name"].lower()]
    print(f"Carpetas: {len(carpetas)}  |  años: {anios}  |  {'DRY RUN' if args.dry_run else 'ESCRIBE'}")

    for carpeta in carpetas:
        unidades = _reintentar(lambda: descubrir_unidades(drive_svc, carpeta))
        if not unidades:
            reporte.append(f"{carpeta['name']}: carpeta sin planilla")
            continue
        for nombre_unidad, planilla in unidades:
            if normalizar_texto(nombre_unidad.strip()) in SIN_ASIGNAR:
                reporte.append(f"{nombre_unidad}: NO se importa — {SIN_ASIGNAR[normalizar_texto(nombre_unidad.strip())]}")
                continue
            m = buscar_emaus(nombre_unidad, emaus_por_clave)
            if not m:
                reporte.append(f"{nombre_unidad}: no coincide con ningún Emaús de la base")
                continue
            emaus_id, emaus_nombre = m
            for anio in anios:
                if (normalizar_texto(emaus_nombre), anio) in SIN_BTU:
                    reporte.append(f"{emaus_nombre} {anio}: NO se importa — {SIN_BTU[(normalizar_texto(emaus_nombre), anio)]}")
                    continue
                if f"{emaus_nombre}:{anio}" in saltear:
                    continue
                datos, err = leer_hoja(sheets_svc, planilla["id"], anio)
                if err:
                    reporte.append(f"{emaus_nombre}: {err}")
                    continue
                cols, filas = datos
                becados = [b for b in (parsear_becado(cols, f, anio, anio_actual) for f in filas) if b]
                vistos = Counter(b["dni"] for b in becados if b["dni"])
                for dni, n in vistos.items():
                    if n > 1:
                        reporte.append(f"{emaus_nombre} {anio}: DNI {dni} repetido {n} veces en la hoja")
                for b in becados:
                    for v in b["pagos"].values():
                        if v and v != NO_COBRO:
                            montos[(emaus_id, anio)][v] += 1

                largo_reporte = len(reporte)

                def grabar_hoja():
                    del reporte[largo_reporte:]
                    res = Counter()
                    ya = set()
                    for b in becados:
                        if args.dry_run:
                            res[b["estado"]] += 1
                            for a in b["avisos"]:
                                reporte.append(f"{emaus_nombre} {anio}: {b['apellido_nombres']} — {a}")
                            continue
                        if b["dni"] and b["dni"] in ya:
                            continue  # DNI repetido en la hoja: se toma la primera fila
                        ya.add(b["dni"])
                        res[guardar(db, emaus_id, anio, b, reporte, f"{emaus_nombre} {anio}")] += 1
                        res[b["estado"]] += 1
                    if not args.dry_run:
                        db.commit()
                    return res

                res = _con_db(db, grabar_hoja)
                activas[(emaus_id, anio)] = res["activa"]
                nombres[emaus_id] = emaus_nombre
                resumen = dict(res)
                totales.update(resumen)
                print(f"  {emaus_nombre:28s} {anio}: {len(becados):3d} filas  {resumen}")

    if args.cupos:
        cupos = _con_db(db, lambda: importar_cupos(sheets_svc, db, anios, emaus_por_clave, reporte, args.dry_run))
        for (eid, anio), act in sorted(activas.items(), key=lambda x: (x[0][1], nombres[x[0][0]])):
            cupo = cupos.get((eid, anio))
            if cupo is None:
                reporte.append(f"CUPO {anio} {nombres[eid]}: {act} activas en la planilla, sin cupo en CONTROL INFO")
            elif cupo != act:
                reporte.append(f"CUPO {anio} {nombres[eid]}: {act} activas en la planilla vs cupo {cupo} en CONTROL INFO")
    if not args.dry_run:
        # monto mensual = el monto más frecuente pagado ese año en ese Emaús
        for (emaus_id, anio), cnt in montos.items():
            c = db.query(BtuCupo).filter_by(emaus_id=emaus_id, anio=anio).first()
            if not c:
                activos = db.query(BtuBeca).filter_by(emaus_id=emaus_id, anio=anio, estado="activa").count()
                c = BtuCupo(emaus_id=emaus_id, anio=anio, cupo=activos)
                db.add(c)
            c.monto_mensual = cnt.most_common(1)[0][0]
        db.commit()
    db.close()

    print(f"\nTotales: {dict(totales)}")
    ruta = Path(__file__).resolve().parent.parent / "reporte_importacion_btu.txt"
    ruta.write_text("Reporte importación BTU\n\n" + "\n".join(reporte) + "\n", encoding="utf-8")
    print(f"{len(reporte)} observaciones — ver {ruta}")


if __name__ == "__main__":
    main()
