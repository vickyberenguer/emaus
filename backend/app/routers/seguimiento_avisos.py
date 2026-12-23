"""Seguimiento · Activar los avisos en el celular."""
from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app import push
from app.config import get_settings
from app.database import get_db
from app.models.seguimiento import SegPush
from app.models.usuario import Usuario
from app.routers.seguimiento import usuario_seg

router = APIRouter(prefix="/seguimiento/push", tags=["seguimiento"])


class SuscripcionIn(BaseModel):
    endpoint: str
    p256dh: str
    auth: str


@router.post("", status_code=204)
def activar(body: SuscripcionIn, db: Session = Depends(get_db), u: Usuario = Depends(usuario_seg)):
    if len(body.endpoint) > 700 or not push.servicio_valido(body.endpoint):
        raise HTTPException(400, "Este navegador no es compatible con los avisos")
    try:
        push.cifrar(b"x", body.p256dh, body.auth)
    except (ValueError, TypeError):
        raise HTTPException(400, "Datos de suscripción no válidos")
    sub = db.query(SegPush).filter_by(endpoint=body.endpoint).first()
    if not sub:
        sub = SegPush(endpoint=body.endpoint)
        db.add(sub)
    # si en ese teléfono ingresa otra persona, los avisos pasan a ser de ella
    sub.usuario_id, sub.p256dh, sub.auth = u.id, body.p256dh[:100], body.auth[:50]
    db.commit()
    return Response(status_code=204)


@router.post("/prueba")
def probar(db: Session = Depends(get_db), u: Usuario = Depends(usuario_seg)):
    link = f"{get_settings().app_url.rstrip('/')}/pages/seguimiento.html"
    return {"enviados": push.avisar(db, [u.id], "CORApp", "Los avisos quedaron activados", link)}
