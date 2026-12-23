"""Invitaciones de calendario (.ics) que se mandan por mail."""
from datetime import date, datetime, timedelta, timezone


def _escapar(v: str) -> str:
    return (v or "").replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\r", "").replace("\n", "\\n")


def _plegar(linea: str) -> str:
    """Ningún renglón puede pasar de 75 bytes."""
    partes, actual, usados = [], "", 0
    for c in linea:
        largo = len(c.encode())
        if usados + largo > 74:
            partes.append(actual)
            actual, usados = "", 0
        actual += c
        usados += largo
    partes.append(actual)
    return "\r\n ".join(partes)


def ics(*, uid: str, secuencia: int, metodo: str, titulo: str, fecha: date, hora: str | None,
        duracion_min: int | None, lugar: str | None, descripcion: str, organizador: str, para: str) -> str:
    """`metodo`: REQUEST (invitación o cambio) o CANCEL. La hora es de Argentina (UTC-3, sin horario de verano)."""
    if hora:
        inicio = datetime.combine(fecha, datetime.strptime(hora, "%H:%M").time()) + timedelta(hours=3)
        fin = inicio + timedelta(minutes=duracion_min or 60)
        cuando = [f"DTSTART:{inicio:%Y%m%dT%H%M%SZ}", f"DTEND:{fin:%Y%m%dT%H%M%SZ}"]
    else:
        cuando = [f"DTSTART;VALUE=DATE:{fecha:%Y%m%d}", f"DTEND;VALUE=DATE:{fecha + timedelta(days=1):%Y%m%d}"]
    lineas = [
        "BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//CORApp//Agenda//ES", f"METHOD:{metodo}",
        "BEGIN:VEVENT", f"UID:{uid}", f"SEQUENCE:{secuencia}",
        f"DTSTAMP:{datetime.now(timezone.utc):%Y%m%dT%H%M%SZ}", *cuando,
        f"SUMMARY:{_escapar(titulo)}",
        *([f"LOCATION:{_escapar(lugar)}"] if lugar else []),
        f"DESCRIPTION:{_escapar(descripcion)}",
        f"ORGANIZER;CN=CORApp:mailto:{organizador}",
        # cada persona solo se ve a sí misma: no se reparten los mails de los demás
        f"ATTENDEE;ROLE=REQ-PARTICIPANT;PARTSTAT=NEEDS-ACTION;RSVP=TRUE:mailto:{para}",
        f"STATUS:{'CANCELLED' if metodo == 'CANCEL' else 'CONFIRMED'}",
        "END:VEVENT", "END:VCALENDAR",
    ]
    return "\r\n".join(_plegar(x) for x in lineas) + "\r\n"
