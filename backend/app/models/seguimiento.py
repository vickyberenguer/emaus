"""Módulo Seguimiento (migraciones 026 y 027)."""
from sqlalchemy import Column, Integer, SmallInteger, String, Boolean, Date, DateTime, Float, Text
from sqlalchemy.sql import func
from app.database import Base


class SegActividad(Base):
    __tablename__ = "seg_actividad"

    id = Column(Integer, primary_key=True)
    emaus_id = Column(Integer, nullable=True, index=True)  # null si es de un proyecto
    proyecto_id = Column(Integer, nullable=True, index=True)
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
    """Una parte del mensaje: de un Emaús, un proyecto o una persona. Cada una se cumple por separado."""
    __tablename__ = "seg_destino"

    id = Column(Integer, primary_key=True)
    mensaje_id = Column(Integer, nullable=False, index=True)
    emaus_id = Column(Integer, nullable=True, index=True)
    usuario_id = Column(Integer, nullable=True, index=True)
    proyecto_id = Column(Integer, nullable=True, index=True)
    asignado = Column(String(200))  # persona de Contactos a cargo de la tarea
    solo_atl = Column(Boolean, nullable=False, default=False)  # va al ATL del Emaús: al referente no se le avisa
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
    emaus_id = Column(Integer, nullable=True, index=True)
    proyecto_id = Column(Integer, nullable=True, index=True)
    nombre = Column(String(200), nullable=False)
    rol = Column(String(60), nullable=False)
    telefono = Column(String(30))
    mail = Column(String(200))
    activo = Column(Boolean, nullable=False, default=True)


class SegMeta(Base):
    __tablename__ = "seg_meta"

    id = Column(Integer, primary_key=True)
    emaus_id = Column(Integer, nullable=True, index=True)
    proyecto_id = Column(Integer, nullable=True, index=True)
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


class SegEEUbicacion(Base):
    """Coordenadas de un Espacio Educativo. No toca espacio_educativo: la sincronización no las pisa."""
    __tablename__ = "seg_ee_ubicacion"

    ee_id = Column(Integer, primary_key=True, autoincrement=False)
    lat = Column(Float(53))   # null = el link no se pudo leer
    lng = Column(Float(53))
    fuente = Column(String(12), nullable=False)  # manual | link | planillas | aprox
    link = Column(String(500))
    actualizado_por = Column(Integer)
    actualizado_en = Column(DateTime, server_default=func.now())


class SegAsignacion(Base):
    """Historial de referentes de cada Emaús."""
    __tablename__ = "seg_asignacion"

    id = Column(Integer, primary_key=True)
    emaus_id = Column(Integer, nullable=False, index=True)
    usuario_id = Column(Integer, nullable=False)
    desde = Column(Date)  # null = desde antes de que se registrara
    hasta = Column(Date)
    cambiado_por = Column(Integer)


class SegPriorizacion(Base):
    __tablename__ = "seg_priorizacion"

    id = Column(Integer, primary_key=True)
    nombre = Column(String(80), nullable=False)
    activa = Column(Boolean, nullable=False, default=True)


class SegProyecto(Base):
    __tablename__ = "seg_proyecto"

    id = Column(Integer, primary_key=True)
    diocesis_id = Column(Integer, nullable=False, index=True)
    nombre = Column(String(200), nullable=False)
    referente_id = Column(Integer)
    admin_id = Column(Integer)  # quién lo sigue desde coordinación (opcional)
    priorizaciones = Column(String(100))  # ids separados por coma
    responsable_local = Column(String(200))
    inicio = Column(Date)
    fin = Column(Date)
    estado = Column(String(12), nullable=False, default="en curso")
    presupuesto = Column(String(100))
    participantes = Column(Integer)
    descripcion = Column(Text)
    activo = Column(Boolean, nullable=False, default=True)


class SegHito(Base):
    """Etapa o rendición de un proyecto, con su fecha prevista."""
    __tablename__ = "seg_hito"

    id = Column(Integer, primary_key=True)
    proyecto_id = Column(Integer, nullable=False, index=True)
    tipo = Column(String(10), nullable=False)  # etapa | rendicion
    texto = Column(String(200), nullable=False)
    fecha = Column(Date)
    hecho = Column(Boolean, nullable=False, default=False)


class SegAdjunto(Base):
    """Archivo guardado en S3: de una actividad o de un proyecto."""
    __tablename__ = "seg_adjunto"

    id = Column(Integer, primary_key=True)
    actividad_id = Column(Integer, index=True)
    proyecto_id = Column(Integer, index=True)
    nombre = Column(String(200), nullable=False)
    clave = Column(String(300), nullable=False)
    tipo = Column(String(100), nullable=False)
    tamano = Column(Integer, nullable=False)
    subido = Column(Boolean, nullable=False, default=False)
    creado_por = Column(Integer, nullable=False)
    creado_en = Column(DateTime, server_default=func.now())


class SegPush(Base):
    """Un teléfono o navegador que pidió avisos."""
    __tablename__ = "seg_push"

    id = Column(Integer, primary_key=True)
    usuario_id = Column(Integer, nullable=False, index=True)
    endpoint = Column(String(700), nullable=False, unique=True)
    p256dh = Column(String(100), nullable=False)
    auth = Column(String(50), nullable=False)


class SegAgenda(Base):
    """Reunión o visita programada."""
    __tablename__ = "seg_agenda"

    id = Column(Integer, primary_key=True)
    tipo = Column(String(30), nullable=False)
    titulo = Column(String(200), nullable=False)
    fecha = Column(Date, nullable=False, index=True)
    hora = Column(String(5))  # "HH:MM" de Argentina; vacío = todo el día
    duracion_min = Column(Integer)
    lugar = Column(String(300))
    detalle = Column(Text)
    emaus_id = Column(Integer)
    proyecto_id = Column(Integer)
    participantes = Column(String(500))  # ids de usuarios separados por coma
    invitados = Column(String(1000))  # mails de fuera de la plataforma
    invitados_avisados = Column(String(2000))  # a quiénes se les mandó la invitación
    estado = Column(String(12), nullable=False, default="programada")  # programada | hecha | cancelada
    secuencia = Column(Integer, nullable=False, default=0)
    secuencia_horario = Column(Integer, nullable=False, default=0)  # la del último cambio de día u hora
    actividad_id = Column(Integer)
    creado_por = Column(Integer, nullable=False)
    creado_en = Column(DateTime, server_default=func.now())


class SegArticulacion(Base):
    """Cambios a las articulaciones con establecimientos hechos en la plataforma. La sincronización no los toca."""
    __tablename__ = "seg_articulacion"

    id = Column(Integer, primary_key=True)
    emaus_id = Column(Integer, nullable=False, index=True)
    establecimiento_id = Column(Integer)  # null = cargado a mano, no está en el padrón
    nombre = Column(String(500), nullable=False)
    localidad = Column(String(200))
    activa = Column(Boolean, nullable=False, default=True)
    acciones = Column(String(100))  # claves separadas por coma
    detalle = Column(Text)
    desde = Column(Date)
    hasta = Column(Date)
    actualizado_por = Column(Integer, nullable=False)


class SegTaller(Base):
    __tablename__ = "seg_taller"

    id = Column(Integer, primary_key=True)
    emaus_id = Column(Integer, nullable=False, index=True)
    fecha = Column(Date, nullable=False)
    eje = Column(String(100), nullable=False)
    tematica = Column(String(300), nullable=False)
    participantes = Column(Integer)
    espacio = Column(String(300))
    capacitadores = Column(String(500))
    notas = Column(Text)
    creado_por = Column(Integer, nullable=False)
    creado_en = Column(DateTime, server_default=func.now())


class SegAsistencia(Base):
    """Quién dijo que va (o no) a una reunión o visita."""
    __tablename__ = "seg_asistencia"

    id = Column(Integer, primary_key=True)
    agenda_id = Column(Integer, nullable=False, index=True)
    mail = Column(String(200), nullable=False)
    respuesta = Column(String(8), nullable=False)  # si | no | quizas
    respondido_en = Column(String(16), nullable=False)  # AAAAMMDDTHHMMSSZ: gana la más nueva


class SegCorreoEstado(Base):
    """Hasta dónde se leyó la casilla de la plataforma (una sola fila)."""
    __tablename__ = "seg_correo_estado"

    id = Column(Integer, primary_key=True)
    validez = Column(String(20))  # UIDVALIDITY de la casilla
    ultimo_uid = Column(Integer, nullable=False, default=0)
    revisado_en = Column(DateTime)


class SegPlanilla(Base):
    """Planilla de rendición firmada (BTU) de un Emaús y un mes."""
    __tablename__ = "btu_rendicion_archivo"

    id = Column(Integer, primary_key=True)
    emaus_id = Column(Integer, nullable=False, index=True)
    anio = Column(Integer, nullable=False)
    mes = Column(Integer, nullable=False)
    nombre = Column(String(255), nullable=False)
    clave = Column(String(300), nullable=False)
    tipo = Column(String(100), nullable=False)
    tamano = Column(Integer, nullable=False)
    subido = Column(Boolean, nullable=False, default=False)
    creado_por = Column(Integer, nullable=False)
    creado_en = Column(DateTime, server_default=func.now())


class SegCopia(Base):
    """ATL a quienes se les mandó un mensaje."""
    __tablename__ = "seg_copia"

    id = Column(Integer, primary_key=True)
    mensaje_id = Column(Integer, nullable=False, index=True)
    usuario_id = Column(Integer, nullable=False)
    emaus_id = Column(Integer, nullable=False)


class SegMail(Base):
    """Mail para avisos, cuando no es el mismo con el que la persona ingresa."""
    __tablename__ = "seg_mail"

    usuario_id = Column(Integer, primary_key=True, autoincrement=False)
    mail = Column(String(200), nullable=False)
