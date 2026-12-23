"""Confirmar asistencia desde el link de la invitación. No pide usuario: vale el código firmado."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app import asistencia
from app.database import get_db
from app.models.seguimiento import SegAgenda, SegAsistencia

router = APIRouter(prefix="/asistencia", tags=["asistencia"])


class Pedido(BaseModel):
    codigo: str
    respuesta: str | None = None  # si | no | quizas; vacío = solo mirar


@router.post("")
def responder(body: Pedido, db: Session = Depends(get_db)):
    datos = asistencia.leer_codigo(body.codigo[:600])
    ev = db.get(SegAgenda, datos[0]) if datos else None
    mail = datos[1] if datos else ""
    if not ev or mail not in (ev.invitados_avisados or "").split(","):
        raise HTTPException(404, "Esta invitación ya no está vigente")
    if body.respuesta:
        if body.respuesta not in ("si", "no", "quizas"):
            raise HTTPException(400, "Respuesta no válida")
        if ev.estado != "programada":
            raise HTTPException(400, "Ya no se puede contestar: se canceló o ya pasó")
        asistencia.anotar(db, ev, mail, body.respuesta, asistencia.sello())
    mia = db.query(SegAsistencia).filter_by(agenda_id=ev.id, mail=mail).first()
    return {"titulo": ev.titulo, "tipo": ev.tipo, "fecha": ev.fecha.isoformat(), "hora": ev.hora,
            "lugar": ev.lugar, "estado": ev.estado, "respuesta": mia.respuesta if mia else None}
