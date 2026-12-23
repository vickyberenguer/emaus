"""BTU en la ficha del Emaús: solo consulta. Se administra en el módulo BTU."""
from datetime import date

from sqlalchemy.orm import Session, joinedload

from app.models.btu import BtuBeca, BtuCupo
from app.models.seguimiento import SegPlanilla
from app.routers.btu import MESES, _faltantes, _pendientes_cierre


def resumen_btu(db: Session, emaus_id: int, ref: date) -> dict:
    becas = (db.query(BtuBeca).options(joinedload(BtuBeca.persona), joinedload(BtuBeca.pagos))
             .filter(BtuBeca.emaus_id == emaus_id, BtuBeca.anio == ref.year).all())
    becas.sort(key=lambda b: b.persona.apellido_nombres.lower())
    activas = [b for b in becas if b.estado == "activa"]
    cupo = db.query(BtuCupo).filter_by(emaus_id=emaus_id, anio=ref.year).first()
    pendientes = []

    def sumar(clave: str, titulo: str, nombres: list[str]):
        if nombres:
            pendientes.append({"clave": clave, "titulo": titulo, "nombres": nombres})

    quien = lambda b: b.persona.apellido_nombres  # noqa: E731
    # la rendición de un mes llega después: se reclaman hasta el mes anterior
    sin_rendir = []
    for b in activas:
        cargados = {p.mes for p in b.pagos}
        faltan = [m for m in range(b.mes_inicio or 2, min(b.mes_fin or 12, ref.month - 1) + 1)
                  if m in MESES and m not in cargados]
        if faltan:
            sin_rendir.append(f"{quien(b)} ({', '.join(MESES[m].lower() for m in faltan)})")
    sumar("rendiciones", "Meses sin rendición registrada", sin_rendir)
    sumar("certificados", "Certificado sin presentar o rechazado",
          [quien(b) for b in activas if b.certificado_estado in ("pendiente", "rechazado")])
    sumar("datos", "Datos incompletos o a revisar", [quien(b) for b in activas if b.revisar or _faltantes(b)])
    sumar("vinculo", "Sin Espacio Educativo ni componente del Plan",
          [quien(b) for b in activas if not b.espacio_educativo and not b.componente_plan])
    if ref.month >= 11:  # cierre del año
        cierre = {quien(b): _pendientes_cierre(b) for b in activas}
        sumar("continua", "Falta indicar si sigue el año que viene", [n for n, p in cierre.items() if "continua" in p])
        sumar("motivo", "No sigue y falta el motivo", [n for n, p in cierre.items() if "motivo" in p])
        if ref.month == 12:
            sumar("diciembre", "Falta la rendición de diciembre", [n for n, p in cierre.items() if "diciembre" in p])

    planillas = {}
    for p in db.query(SegPlanilla).filter_by(emaus_id=emaus_id, anio=ref.year, subido=True).order_by(SegPlanilla.id):
        planillas.setdefault(p.mes, []).append({"id": p.id, "nombre": p.nombre})
    cargados = {p.mes for b in becas for p in b.pagos}
    sumar("firmas", "Meses rendidos sin la planilla firmada",
          [MESES[m] for m in sorted(cargados) if m in MESES and m not in planillas])

    meses = []
    for m in range(2, ref.month + 1):
        del_mes = [b for b in becas if (b.mes_inicio or 2) <= m <= (b.mes_fin or 12)]
        if m in MESES and del_mes:
            meses.append({"mes": MESES[m], "planillas": planillas.get(m, []), "becas": len(del_mes),
                          "rendidas": sum(any(p.mes == m for p in b.pagos) for b in del_mes)})
    return {
        "cupo": cupo.cupo if cupo else None, "activas": len(activas), "pendientes": pendientes, "meses": meses,
        "becas": [{
            "nombre": quien(b), "institucion": b.institucion, "carrera": b.carrera, "anio_cursada": b.anio_cursada,
            "espacio": b.espacio_educativo, "componente": b.componente_plan, "estado": b.estado,
            "certificado": b.certificado_estado,
            "rendido_hasta": MESES.get(max((p.mes for p in b.pagos if p.pagado), default=0)),
        } for b in becas],
    }
