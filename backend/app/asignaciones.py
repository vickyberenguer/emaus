"""Historial de referentes: compara lo asignado hoy con lo registrado."""
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.models.emaus import ResponsableEmaus
from app.models.seguimiento import SegAsignacion


def reconciliar(db: Session, emaus_ids, quien: int | None = None) -> None:
    hoy = datetime.now(timezone(timedelta(hours=-3))).date()
    for eid in emaus_ids:
        actuales = {r.responsable_id for r in db.query(ResponsableEmaus).filter_by(emaus_id=eid)}
        filas = db.query(SegAsignacion).filter_by(emaus_id=eid).all()
        abiertas = {f.usuario_id: f for f in filas if f.hasta is None}
        for uid, fila in abiertas.items():
            if uid not in actuales:
                fila.hasta, fila.cambiado_por = hoy, quien
        for uid in actuales - set(abiertas):
            db.add(SegAsignacion(emaus_id=eid, usuario_id=uid, desde=hoy if filas else None,
                                 cambiado_por=quien))
    db.commit()
