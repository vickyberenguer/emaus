"""Los ATL reciben mails desde Seguimiento, aunque no entran a la plataforma de seguimiento."""
import re

from sqlalchemy import func
from sqlalchemy.orm import Session

from app import correo
from app.config import get_settings
from app.models.seguimiento import SegContacto, SegMail, SegMensaje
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


FORMATO = re.compile(r"[^@\s<>\"',;:]+@[^@\s<>\"',;:]+\.[a-z]{2,}")


def cambiar_ingreso(db: Session, x: Usuario, mail: str) -> None:
    """El mail del ATL es el de su usuario: con ese ingresa y ahí le llegan los avisos."""
    mail = mail.strip().lower()
    if not FORMATO.fullmatch(mail) or len(mail) > 200:
        raise ValueError("Ese mail no parece válido")
    if db.query(Usuario).filter(func.lower(Usuario.email) == mail, Usuario.id != x.id).first():
        raise ValueError("Ese mail ya lo usa otro usuario")
    anterior = x.email
    x.email = mail
    sincronizar(db, x, anterior)


def sincronizar(db: Session, x: Usuario, anterior: str) -> None:
    """Tras cambiar el ingreso: se descarta el mail de avisos viejo y se actualizan los contactos ATL que lo tenían."""
    viejos = {anterior.strip().lower()}
    fila = db.get(SegMail, x.id)
    if fila:
        viejos.add(fila.mail)
        db.delete(fila)
    for c in db.query(SegContacto).filter(SegContacto.emaus_id == x.emaus_id, func.upper(SegContacto.rol) == "ATL"):
        if (c.mail or "").strip().lower() in viejos:
            c.mail = x.email


def permitidos_en_prueba(db: Session, direcciones: list[str]) -> list[str]:
    """Mientras Seguimiento esté cerrado, solo se manda a direcciones de administradores."""
    if get_settings().seguimiento_abierto:
        return direcciones
    def casilla(direccion: str) -> str:
        usuario, _, dominio = direccion.lower().partition("@")
        return f"{usuario.split('+')[0]}@{dominio}"

    admins = {casilla(u.email) for u in db.query(Usuario) if rol(u) == "admin"}
    return [x for x in direcciones if casilla(x) in admins]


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
