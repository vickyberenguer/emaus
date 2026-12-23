"""Seguimiento · Archivos adjuntos. Van directo del navegador a un bucket propio de S3."""
import os
import re
import uuid

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models.seguimiento import SegActividad, SegAdjunto
from app.models.usuario import Usuario
from app.routers.seguimiento import espacio_propio, rol_de, usuario_panel

router = APIRouter(prefix="/seguimiento/adjuntos", tags=["seguimiento"])

MAXIMO = 10 * 1024 * 1024
TIPOS = {
    "image/jpeg", "image/png", "image/webp", "image/gif", "image/heic", "application/pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
}


def bucket() -> str:
    nombre = get_settings().s3_bucket_adjuntos
    if not nombre:
        raise HTTPException(400, "Los adjuntos todavía no están configurados")
    return nombre


def s3():
    import boto3
    from botocore.client import Config
    # SigV4 explícito: con la firma vieja S3 rechaza los links
    return boto3.client("s3", region_name=os.getenv("AWS_REGION", "us-east-1"),
                        config=Config(signature_version="s3v4"))


def de_quien(db: Session, u: Usuario, actividad_id: int | None, proyecto_id: int | None) -> None:
    """Corta si el usuario no puede ver la actividad o el proyecto del archivo."""
    if actividad_id:
        a = db.get(SegActividad, actividad_id)
        if not a:
            raise HTTPException(404, "Actividad no encontrada")
        espacio_propio(db, u, a.emaus_id, a.proyecto_id)
    elif proyecto_id:
        espacio_propio(db, u, None, proyecto_id)
    else:
        raise HTTPException(404, "Archivo no encontrado")


def nombre_y_extension(original: str) -> tuple[str, str]:
    nombre = re.sub(r'[\x00-\x1f"\\/]', "_", original).strip()[-200:] or "archivo"
    extension = re.sub(r"[^a-z0-9]", "", nombre.rsplit(".", 1)[-1].lower())[:5] if "." in nombre else "bin"
    return nombre, extension


class AdjuntoIn(BaseModel):
    actividad_id: int | None = None
    proyecto_id: int | None = None
    nombre: str
    tipo: str
    tamano: int


@router.post("", status_code=201)
def pedir_subida(body: AdjuntoIn, db: Session = Depends(get_db), u: Usuario = Depends(usuario_panel)):
    destino = bucket()
    if bool(body.actividad_id) == bool(body.proyecto_id):
        raise HTTPException(400, "Falta indicar de qué es el archivo")
    de_quien(db, u, body.actividad_id, body.proyecto_id)
    if body.tipo not in TIPOS:
        raise HTTPException(400, "Solo se pueden adjuntar imágenes, PDF, Word o Excel")
    if not 0 < body.tamano <= MAXIMO:
        raise HTTPException(400, "El archivo supera los 10 MB")
    nombre, extension = nombre_y_extension(body.nombre)
    a = SegAdjunto(actividad_id=body.actividad_id, proyecto_id=body.proyecto_id, nombre=nombre,
                   clave=f"seguimiento/{uuid.uuid4().hex}.{extension}", tipo=body.tipo,
                   tamano=body.tamano, subido=False, creado_por=u.id)
    db.add(a)
    db.commit()
    formulario = s3().generate_presigned_post(
        destino, a.clave, Fields={"Content-Type": a.tipo},
        Conditions=[{"Content-Type": a.tipo}, ["content-length-range", 1, MAXIMO]], ExpiresIn=600)
    return {"id": a.id, "url": formulario["url"], "campos": formulario["fields"]}


def adjunto_propio(db: Session, u: Usuario, adjunto_id: int) -> SegAdjunto:
    a = db.get(SegAdjunto, adjunto_id)
    if not a:
        raise HTTPException(404, "Archivo no encontrado")
    de_quien(db, u, a.actividad_id, a.proyecto_id)
    return a


@router.post("/{adjunto_id}/listo", status_code=204)
def confirmar(adjunto_id: int, db: Session = Depends(get_db), u: Usuario = Depends(usuario_panel)):
    a = adjunto_propio(db, u, adjunto_id)
    try:
        s3().head_object(Bucket=bucket(), Key=a.clave)
    except Exception:
        raise HTTPException(400, "El archivo no llegó a subirse")
    a.subido = True
    db.commit()
    return Response(status_code=204)


@router.get("/{adjunto_id}")
def abrir(adjunto_id: int, db: Session = Depends(get_db), u: Usuario = Depends(usuario_panel)):
    a = adjunto_propio(db, u, adjunto_id)
    modo = "inline" if a.tipo.startswith("image/") or a.tipo == "application/pdf" else "attachment"
    seguro = a.nombre.encode("ascii", "ignore").decode() or "archivo"
    url = s3().generate_presigned_url("get_object", Params={
        "Bucket": bucket(), "Key": a.clave, "ResponseContentType": a.tipo,
        "ResponseContentDisposition": f'{modo}; filename="{seguro}"'}, ExpiresIn=600)
    return {"url": url}


@router.delete("/{adjunto_id}", status_code=204)
def borrar(adjunto_id: int, db: Session = Depends(get_db), u: Usuario = Depends(usuario_panel)):
    a = adjunto_propio(db, u, adjunto_id)
    if not (rol_de(u) == "admin" or a.creado_por == u.id):
        raise HTTPException(403, "Solo quien lo subió o coordinación puede borrarlo")
    s3().delete_object(Bucket=bucket(), Key=a.clave)
    db.delete(a)
    db.commit()
    return Response(status_code=204)
