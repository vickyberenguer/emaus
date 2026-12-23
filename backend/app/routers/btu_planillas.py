"""BTU · Planillas de rendición firmadas, por Emaús y mes."""
import uuid

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.emaus import Emaus
from app.models.seguimiento import SegPlanilla
from app.models.usuario import Usuario
from app.routers.auth import get_current_user, require_rol
from app.routers.seguimiento import mis_emaus_ids, puede_entrar, rol_de
from app.routers import seguimiento_adjuntos as adjuntos

router = APIRouter(prefix="/btu/planillas", tags=["btu"])
acceso = require_rol("admin", "btu")


class PlanillaIn(BaseModel):
    emaus_id: int
    anio: int = Field(..., ge=2020, le=2100)
    mes: int = Field(..., ge=2, le=12)
    nombre: str
    tipo: str
    tamano: int


@router.get("")
def listar(emaus_id: int, anio: int, db: Session = Depends(get_db), u: Usuario = Depends(acceso)):
    filas = db.query(SegPlanilla).filter_by(emaus_id=emaus_id, anio=anio, subido=True)
    return [{"id": p.id, "mes": p.mes, "nombre": p.nombre} for p in filas.order_by(SegPlanilla.mes, SegPlanilla.id)]


@router.post("", status_code=201)
def pedir_subida(body: PlanillaIn, db: Session = Depends(get_db), u: Usuario = Depends(acceso)):
    destino = adjuntos.bucket()
    if not db.get(Emaus, body.emaus_id):
        raise HTTPException(404, "Emaús no encontrado")
    if body.tipo not in adjuntos.TIPOS:
        raise HTTPException(400, "Solo se pueden subir imágenes, PDF, Word o Excel")
    if not 0 < body.tamano <= adjuntos.MAXIMO:
        raise HTTPException(400, "El archivo supera los 10 MB")
    nombre, extension = adjuntos.nombre_y_extension(body.nombre)
    p = SegPlanilla(emaus_id=body.emaus_id, anio=body.anio, mes=body.mes, nombre=nombre, tipo=body.tipo,
                    clave=f"btu/planillas/{uuid.uuid4().hex}.{extension}", tamano=body.tamano,
                    subido=False, creado_por=u.id)
    db.add(p)
    db.commit()
    formulario = adjuntos.s3().generate_presigned_post(
        destino, p.clave, Fields={"Content-Type": p.tipo},
        Conditions=[{"Content-Type": p.tipo}, ["content-length-range", 1, adjuntos.MAXIMO]], ExpiresIn=600)
    return {"id": p.id, "url": formulario["url"], "campos": formulario["fields"]}


def _planilla(db: Session, planilla_id: int) -> SegPlanilla:
    p = db.get(SegPlanilla, planilla_id)
    if not p:
        raise HTTPException(404, "Planilla no encontrada")
    return p


@router.post("/{planilla_id}/listo", status_code=204)
def confirmar(planilla_id: int, db: Session = Depends(get_db), u: Usuario = Depends(acceso)):
    p = _planilla(db, planilla_id)
    try:
        adjuntos.s3().head_object(Bucket=adjuntos.bucket(), Key=p.clave)
    except Exception:
        raise HTTPException(400, "El archivo no llegó a subirse")
    p.subido = True
    db.commit()
    return Response(status_code=204)


@router.get("/{planilla_id}")
def abrir(planilla_id: int, db: Session = Depends(get_db), u: Usuario = Depends(get_current_user)):
    """Coordinación y BTU, y el referente del Emaús (desde su ficha, solo para verla)."""
    p = db.get(SegPlanilla, planilla_id)
    permitido = rol_de(u) in ("admin", "btu") or (
        rol_de(u) == "responsable" and puede_entrar(u) and p is not None and p.emaus_id in mis_emaus_ids(db, u))
    if not p or not permitido:
        raise HTTPException(404, "Planilla no encontrada")
    modo = "inline" if p.tipo.startswith("image/") or p.tipo == "application/pdf" else "attachment"
    seguro = p.nombre.encode("ascii", "ignore").decode() or "planilla"
    return {"url": adjuntos.s3().generate_presigned_url("get_object", Params={
        "Bucket": adjuntos.bucket(), "Key": p.clave, "ResponseContentType": p.tipo,
        "ResponseContentDisposition": f'{modo}; filename="{seguro}"'}, ExpiresIn=600)}


@router.delete("/{planilla_id}", status_code=204)
def borrar(planilla_id: int, db: Session = Depends(get_db), u: Usuario = Depends(acceso)):
    p = _planilla(db, planilla_id)
    adjuntos.s3().delete_object(Bucket=adjuntos.bucket(), Key=p.clave)
    db.delete(p)
    db.commit()
    return Response(status_code=204)
