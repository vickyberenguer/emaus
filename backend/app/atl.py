"""Los ATL reciben mails desde Seguimiento, aunque no entran a la plataforma de seguimiento."""
from sqlalchemy.orm import Session

from app import correo
from app.config import get_settings
from app.models.seguimiento import SegMail, SegMensaje
from app.models.usuario import Usuario

POR_ENVIO = 50  # van en copia oculta, de a grupos: así "todos los ATL" no tarda ni se ven entre sí


def rol(u: Usuario) -> str:
    return u.rol.value if hasattr(u.rol, "value") else u.rol


def atls_de(db: Session, emaus_ids: set[int]) -> list[Usuario]:
    filas = db.query(Usuario).filter(Usuario.rol == "atl", Usuario.activo == True,  # noqa: E712
                                     Usuario.emaus_id.in_(emaus_ids))
    return sorted(filas, key=lambda u: f"{u.nombre} {u.apellido}".lower())


def mails(db: Session) -> dict[int, str]:
    """Mails para avisos cargados aparte: no cambian con qué mail ingresa el ATL."""
    return {x.usuario_id: x.mail for x in db.query(SegMail)}


def permitidos_en_prueba(db: Session, direcciones: list[str]) -> list[str]:
    """Mientras Seguimiento esté cerrado, solo se manda a direcciones de administradores."""
    if get_settings().seguimiento_abierto:
        return direcciones
    admins = {u.email.lower() for u in db.query(Usuario) if rol(u) == "admin"}
    return [x for x in direcciones if x in admins]


def texto_del_mail(m: SegMensaje, autor: str) -> str:
    etiqueta = {"tarea": "Tarea", "alerta": "Alerta", "novedad": "Novedad"}[m.tipo]
    partes = [f"{etiqueta}{' urgente' if m.urgente else ''}: {m.titulo}"]
    if m.detalle:
        partes.append(m.detalle)
    if m.tipo == "tarea":
        partes.append("Quedaste a cargo." + (f" Fecha límite: {m.vence:%d/%m/%Y}." if m.vence else ""))
    partes.append(f"De: {autor}. Si respondés este mail, le llega a esa persona.")
    return "\n\n".join(partes)


def avisar(db: Session, m: SegMensaje, usuarios: list[Usuario], autor: Usuario, nombre_autor: str) -> tuple[list[str], str]:
    """Manda el mensaje completo a los ATL. Devuelve a qué direcciones salió y el texto."""
    propios = mails(db)
    direcciones = list(dict.fromkeys((propios.get(u.id) or u.email).lower() for u in usuarios))
    direcciones = permitidos_en_prueba(db, direcciones)
    etiqueta = {"tarea": "Tarea", "alerta": "Alerta", "novedad": "Novedad"}[m.tipo]
    cuerpo = texto_del_mail(m, nombre_autor)
    enviados = []
    for i in range(0, len(direcciones), POR_ENVIO):
        enviados += correo.enviar_en_copia_oculta(direcciones[i:i + POR_ENVIO], f"[CORApp] {etiqueta}: {m.titulo}",
                                                  cuerpo, responder_a=autor.email)
    return enviados, cuerpo
