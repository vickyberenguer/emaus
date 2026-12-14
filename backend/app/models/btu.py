"""Módulo BTU — gestión de Becas Terciario Universitarias (migración 024)."""
from sqlalchemy import (
    Column, BigInteger, Integer, SmallInteger, String, Boolean, Date, Text,
    Numeric, ForeignKey, UniqueConstraint, DateTime,
)
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from app.database import Base

# BIGINT no es autoincremental en SQLite (tests locales); en MySQL/TiDB sí.
PK = BigInteger().with_variant(Integer, "sqlite")


class BtuPersona(Base):
    __tablename__ = "btu_persona"

    id = Column(PK, primary_key=True)
    dni = Column(String(20), unique=True, nullable=True)
    apellido_nombres = Column(String(200), nullable=False)
    sexo = Column(String(1))
    fecha_nacimiento = Column(Date)
    creado_en = Column(DateTime, server_default=func.now())
    actualizado_en = Column(DateTime, server_default=func.now(), onupdate=func.now())

    becas = relationship("BtuBeca", back_populates="persona", order_by="BtuBeca.anio")


class BtuBeca(Base):
    __tablename__ = "btu_beca"
    __table_args__ = (UniqueConstraint("persona_id", "anio", name="uq_btu_beca_persona_anio"),)

    id = Column(PK, primary_key=True)
    persona_id = Column(PK, ForeignKey("btu_persona.id"), nullable=False)
    emaus_id = Column(Integer, ForeignKey("emaus.id"), nullable=False)
    anio = Column(SmallInteger, nullable=False)
    nro = Column(SmallInteger)
    institucion = Column(String(250))
    nivel = Column(String(20))
    ambito = Column(String(20))
    carrera = Column(String(250))
    rama = Column(String(50))
    duracion_carrera = Column(SmallInteger)
    anio_inicio_carrera = Column(SmallInteger)
    anio_inicio_beca = Column(SmallInteger)
    anio_cursada = Column(SmallInteger)
    percibe_progresar = Column(Boolean)
    espacio_educativo = Column(String(200))
    componente_plan = Column(String(100))
    mes_inicio = Column(SmallInteger, nullable=False, default=2)
    mes_fin = Column(SmallInteger)
    estado = Column(String(20), nullable=False, default="activa")
    motivo_baja = Column(String(200))
    continua_anio_siguiente = Column(Boolean)
    observaciones = Column(Text)
    certificado_url = Column(String(500))
    certificado_estado = Column(String(20), nullable=False, default="pendiente")
    revisar = Column(Boolean, nullable=False, default=False)
    reemplaza_a_beca_id = Column(PK, nullable=True)
    origen = Column(String(20), nullable=False, default="plataforma")
    creado_en = Column(DateTime, server_default=func.now())
    actualizado_en = Column(DateTime, server_default=func.now(), onupdate=func.now())

    persona = relationship("BtuPersona", back_populates="becas")
    emaus = relationship("Emaus")
    pagos = relationship("BtuPago", back_populates="beca", cascade="all, delete-orphan")


class BtuPago(Base):
    __tablename__ = "btu_pago"
    __table_args__ = (UniqueConstraint("beca_id", "mes", name="uq_btu_pago_beca_mes"),)

    id = Column(PK, primary_key=True)
    beca_id = Column(PK, ForeignKey("btu_beca.id", ondelete="CASCADE"), nullable=False)
    mes = Column(SmallInteger, nullable=False)
    pagado = Column(Boolean, nullable=False, default=True)
    monto = Column(Numeric(12, 2))
    observacion = Column(String(250))
    usuario_id = Column(Integer)
    registrado_en = Column(DateTime, server_default=func.now())

    beca = relationship("BtuBeca", back_populates="pagos")


class BtuCupo(Base):
    __tablename__ = "btu_cupo"
    __table_args__ = (UniqueConstraint("emaus_id", "anio", name="uq_btu_cupo_emaus_anio"),)

    id = Column(Integer, primary_key=True)
    emaus_id = Column(Integer, ForeignKey("emaus.id"), nullable=False)
    anio = Column(SmallInteger, nullable=False)
    cupo = Column(SmallInteger, nullable=False, default=0)
    monto_mensual = Column(Numeric(12, 2))
    observaciones = Column(Text)


class BtuHistorial(Base):
    __tablename__ = "btu_historial"

    id = Column(PK, primary_key=True)
    beca_id = Column(PK)
    persona_id = Column(PK)
    usuario_id = Column(Integer)
    accion = Column(String(40), nullable=False)
    detalle = Column(Text)
    fecha = Column(DateTime, server_default=func.now())
