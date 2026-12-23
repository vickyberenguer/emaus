"""Seguimiento · Espacios Educativos: mapa, ubicación, alta, baja y reactivación."""
import logging
import re
import urllib.error
import urllib.parse
import urllib.request

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.emaus import Emaus
from app.models.espacio_educativo import EspacioEducativo
from app.models.seguimiento import SegDestino, SegEEUbicacion, SegMensaje
from app.models.usuario import Usuario
from app.routers import admin_ee
from app.routers.seguimiento import (Contexto, ahora, aviso_externo, emaus_propio, nombre, rol_de,
                                     texto, usuario_panel)

router = APIRouter(prefix="/seguimiento", tags=["seguimiento"])

HOSTS_CORTOS = {"maps.app.goo.gl", "goo.gl"}
_N = r"(-?\d{1,3}\.\d+)"
# Solo formas que señalan el lugar. "@lat,lng" es el centro de la vista y, al abrir un link corto,
# puede ser la posición de quien consulta.
_DEL_LUGAR = [rf"!3d{_N}!4d{_N}", rf"[?&](?:q|query|ll)={_N}(?:,|%2C)(?:\+|%20)?{_N}",
              rf"/(?:search|place|dir)/{_N},(?:\+|%20)?{_N}", rf"^\s*{_N}\s*[,; ]\s*{_N}\s*$"]


def en_argentina(lat: float, lng: float) -> bool:
    return -56 <= lat <= -21 and -74 <= lng <= -53


def leer_coordenadas(valor: str) -> tuple[float, float] | None:
    for forma in _DEL_LUGAR:
        m = re.search(forma, valor or "", re.I)
        if m:
            lat, lng = float(m.group(1)), float(m.group(2))
            return (lat, lng) if en_argentina(lat, lng) else None
    return None


class _SinSeguir(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


def destino_de(link: str) -> str | None:
    """A dónde apunta un link corto de Google Maps. Solo lee el encabezado, y solo de esos dominios."""
    partes = urllib.parse.urlsplit(link.strip())
    if partes.scheme != "https" or partes.hostname not in HOSTS_CORTOS:
        return None
    try:
        urllib.request.build_opener(_SinSeguir).open(link.strip(), timeout=4)
    except urllib.error.HTTPError as e:
        return e.headers.get("Location")
    except (OSError, ValueError):
        return None
    return None


def resolver(valor: str) -> tuple[float, float] | None:
    punto = leer_coordenadas(valor)
    if punto:
        return punto
    link = re.search(r"https://\S+", valor or "")
    destino = destino_de(link.group(0)) if link else None
    return leer_coordenadas(destino) if destino else None


@router.get("/emaus/{emaus_id}/mapa")
def mapa(emaus_id: int, db: Session = Depends(get_db), u: Usuario = Depends(usuario_panel)):
    """Ubicación de cada EE (activos y dados de baja). Los links se leen una vez y se guardan."""
    emaus_propio(db, u, emaus_id)
    ees = db.query(EspacioEducativo).filter_by(emaus_id=emaus_id).order_by(EspacioEducativo.nombre).all()
    guardadas = {x.ee_id: x for x in db.query(SegEEUbicacion)
                 .filter(SegEEUbicacion.ee_id.in_([e.id for e in ees]))}
    salida, abiertos = [], 0
    for e in ees:
        ubic = guardadas.get(e.id)
        link = (e.geolocalizacion or "").strip()[:500]
        # lo cargado a mano o desde las planillas manda; lo leído de un link se relee si el link cambió
        releer = ubic is None or (ubic.fuente == "link" and ubic.link != link)
        if e.activo and releer and link:
            punto = leer_coordenadas(link)
            if not punto and abiertos < 8:  # tope para no demorar la pantalla
                abiertos += 1
                punto = resolver(link)
            elif not punto:
                salida.append({"id": e.id, "nombre": e.nombre, "activo": True, "lat": None, "lng": None,
                               "fuente": None, "pendiente": True})
                continue
            if ubic is None:
                ubic = SegEEUbicacion(ee_id=e.id)
                db.add(ubic)
            ubic.lat, ubic.lng = punto if punto else (None, None)
            ubic.fuente, ubic.link, ubic.actualizado_en = "link", link, ahora()
        salida.append({"id": e.id, "nombre": e.nombre, "activo": bool(e.activo),
                       "lat": ubic.lat if ubic else None, "lng": ubic.lng if ubic else None,
                       "fuente": ubic.fuente if ubic else None, "pendiente": False})
    db.commit()
    return salida


def ee_propio(db: Session, u: Usuario, ee_id: int) -> EspacioEducativo:
    e = db.get(EspacioEducativo, ee_id)
    if not e:
        raise HTTPException(404, "Espacio Educativo no encontrado")
    emaus_propio(db, u, e.emaus_id)
    return e


class UbicacionIn(BaseModel):
    texto: str | None = None  # link o coordenadas pegadas
    lat: float | None = None
    lng: float | None = None


@router.put("/ee/{ee_id}/ubicacion")
def guardar_ubicacion(ee_id: int, body: UbicacionIn, db: Session = Depends(get_db),
                      u: Usuario = Depends(usuario_panel)):
    ee_propio(db, u, ee_id)
    if body.lat is not None and body.lng is not None:
        punto = (body.lat, body.lng) if en_argentina(body.lat, body.lng) else None
    else:
        punto = resolver(texto(body.texto, 1000, "el link o las coordenadas"))
    if not punto:
        raise HTTPException(400, "No encontré un punto en Argentina. Marcalo en el mapa o pegá las coordenadas.")
    ubic = db.get(SegEEUbicacion, ee_id)
    if not ubic:
        ubic = SegEEUbicacion(ee_id=ee_id)
        db.add(ubic)
    ubic.lat, ubic.lng, ubic.fuente = round(punto[0], 6), round(punto[1], 6), "manual"
    ubic.actualizado_por, ubic.actualizado_en = u.id, ahora()
    db.commit()
    return {"lat": ubic.lat, "lng": ubic.lng}


def avisar_coordinacion(db: Session, u: Usuario, emaus_id: int, ee: str, hecho: str, planilla: str) -> None:
    """Alerta automática a los administradores (menos quien hizo el cambio).

    La firma CORApp (creado_por 0): quien hizo el cambio no puede borrarla ni darla por resuelta.
    El cambio ya quedó guardado, así que un error acá no lo frena.
    """
    try:
        admins = [x.id for x in db.query(Usuario).filter(Usuario.activo == True)  # noqa: E712
                  if rol_de(x) == "admin" and x.id != u.id]
        if not admins:
            return
        m = SegMensaje(
            tipo="alerta", titulo=f"{hecho} de Espacio Educativo: {ee} — {db.get(Emaus, emaus_id).nombre}"[:200],
            detalle=f"La hizo {nombre(u)}.\nPlanilla: {planilla}", tema="Otro", urgente=False,
            solo_nacional=True, para="personas", creado_por=0, creado_en=ahora(),
        )
        db.add(m)
        db.flush()
        db.add_all([SegDestino(mensaje_id=m.id, usuario_id=i) for i in admins])
        db.commit()
        aviso_externo(Contexto(db, u), m, por_mail=True)
    except Exception:
        db.rollback()
        logging.exception("No se pudo avisar el cambio de Espacio Educativo")


class AltaIn(BaseModel):
    nombre: str


@router.post("/emaus/{emaus_id}/ee", status_code=201)
def alta(emaus_id: int, body: AltaIn, db: Session = Depends(get_db), u: Usuario = Depends(usuario_panel)):
    """Misma alta que en Admin: crea el EE y su hoja en la planilla del Emaús."""
    emaus_propio(db, u, emaus_id)
    nombre_ee = texto(body.nombre, 150, "el nombre")
    hoja = nombre_ee if nombre_ee.upper().startswith("EE ") else f"EE {nombre_ee}"
    res = admin_ee.alta_ee(admin_ee.AltaEEBody(emaus_id=emaus_id, nombre=nombre_ee, nombre_hoja=hoja[:100]),
                           db=db, current_user=u)
    avisar_coordinacion(db, u, emaus_id, res["nombre"], "Alta", res["sheets"])
    return res


@router.patch("/ee/{ee_id}/baja")
def baja(ee_id: int, db: Session = Depends(get_db), u: Usuario = Depends(usuario_panel)):
    emaus_id = ee_propio(db, u, ee_id).emaus_id
    res = admin_ee.baja_ee(ee_id, db=db, current_user=u)
    avisar_coordinacion(db, u, emaus_id, res["nombre"], "Baja", res["sheets"])
    return res


@router.patch("/ee/{ee_id}/reactivar", status_code=200)
def reactivar(ee_id: int, db: Session = Depends(get_db), u: Usuario = Depends(usuario_panel)):
    e = ee_propio(db, u, ee_id)
    if e.activo:
        raise HTTPException(400, "El EE ya está activo")
    e.activo = True
    db.commit()
    emaus = db.get(Emaus, e.emaus_id)
    aviso = "Sin planilla asociada: reactivado solo en la base"
    if emaus.spreadsheet_id and e.nombre_hoja:
        try:
            sheets = admin_ee._build_sheets()
            hoja = admin_ee._get_sheet_id(sheets, emaus.spreadsheet_id, e.nombre_hoja)
            if hoja is None:
                aviso = "No se encontró su hoja en la planilla"
            else:
                sheets.spreadsheets().batchUpdate(spreadsheetId=emaus.spreadsheet_id, body={"requests": [
                    {"updateSheetProperties": {"properties": {"sheetId": hoja, "hidden": False},
                                               "fields": "hidden"}}]}).execute()
                aviso = "Hoja visible otra vez en la planilla"
        except Exception as error:
            aviso = f"Error en Sheets: {error}"
    res = {"id": e.id, "sheets": aviso}
    avisar_coordinacion(db, u, e.emaus_id, e.nombre, "Reactivación", aviso)
    return res
