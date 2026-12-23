"""Módulo Seguimiento (migración 026): actividades, mensajes, contactos, metas y acciones."""
from sqlalchemy import Column, Integer, SmallInteger, String, Boolean, Date, DateTime, Text
from sqlalchemy.sql import func
from app.database import Base


class SegActividad(Base):
    __tablename__ = "seg_actividad"

    id = Column(Integer, primary_key=True)
    emaus_id = Column(Integer, nullable=True, index=True)  # null queda para proyectos
    tipo = Column(String(30), nullable=False)
    fecha = Column(Date, nullable=False)
    con_quien = Column(String(300))
    temas = Column(Text, nullable=False)
    creado_por = Column(Integer, nullable=False)
    creado_en = Column(DateTime, server_default=func.now())


class SegMensaje(Base):
    __tablename__ = "seg_mensaje"

    id = Column(Integer, primary_key=True)
    tipo = Column(String(10), nullable=False)  # tarea | alerta | novedad
    titulo = Column(String(200), nullable=False)
    detalle = Column(Text)
    tema = Column(String(40))
    vence = Column(Date)
    urgente = Column(Boolean, nullable=False, default=False)
    solo_nacional = Column(Boolean, nullable=False, default=False)
    para = Column(String(12), nullable=False)  # todos | algunos | referentes | personas
    creado_por = Column(Integer, nullable=False)
    creado_en = Column(DateTime, server_default=func.now())


class SegDestino(Base):
    """Una parte del mensaje: de un Emaús o de una persona. Cada una se cumple por separado."""
    __tablename__ = "seg_destino"

    id = Column(Integer, primary_key=True)
    mensaje_id = Column(Integer, nullable=False, index=True)
    emaus_id = Column(Integer, nullable=True, index=True)
    usuario_id = Column(Integer, nullable=True, index=True)
    asignado = Column(String(200))  # persona de Contactos a cargo de la tarea
    cumplido = Column(Boolean, nullable=False, default=False)  # hecha (tarea) o resuelta (alerta)
    cumplido_por = Column(Integer)
    cumplido_en = Column(DateTime)


class SegRespuesta(Base):
    __tablename__ = "seg_respuesta"

    id = Column(Integer, primary_key=True)
    mensaje_id = Column(Integer, nullable=False, index=True)
    usuario_id = Column(Integer, nullable=False)
    texto = Column(Text, nullable=False)
    creado_en = Column(DateTime, server_default=func.now())


class SegVisto(Base):
    __tablename__ = "seg_visto"

    mensaje_id = Column(Integer, primary_key=True)
    usuario_id = Column(Integer, primary_key=True)


class SegContacto(Base):
    __tablename__ = "seg_contacto"

    id = Column(Integer, primary_key=True)
    emaus_id = Column(Integer, nullable=False, index=True)
    nombre = Column(String(200), nullable=False)
    rol = Column(String(60), nullable=False)
    telefono = Column(String(30))
    mail = Column(String(200))
    activo = Column(Boolean, nullable=False, default=True)


class SegMeta(Base):
    __tablename__ = "seg_meta"

    id = Column(Integer, primary_key=True)
    emaus_id = Column(Integer, nullable=False, index=True)
    anio = Column(SmallInteger, nullable=False)
    semestre = Column(String(1), nullable=False)
    texto = Column(Text, nullable=False)
    cumplida = Column(Boolean, nullable=True)  # null = sin evaluar
    creado_por = Column(Integer, nullable=False)


class SegAccion(Base):
    """Acción mensual que todos los Emaús tienen que hacer (calendario del año)."""
    __tablename__ = "seg_accion"

    id = Column(Integer, primary_key=True)
    texto = Column(String(200), nullable=False)
    meses = Column(String(40), nullable=False)  # "1,2,3"
    desde_anio = Column(SmallInteger, nullable=False)
    desde_mes = Column(SmallInteger, nullable=False)
    activa = Column(Boolean, nullable=False, default=True)


class SegAccionEstado(Base):
    __tablename__ = "seg_accion_estado"

    accion_id = Column(Integer, primary_key=True)
    emaus_id = Column(Integer, primary_key=True)
    anio = Column(SmallInteger, primary_key=True)
    mes = Column(SmallInteger, primary_key=True)
    estado = Column(String(10), nullable=False)  # hecha | no_aplica
    usuario_id = Column(Integer, nullable=False)
