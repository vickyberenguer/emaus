from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.config import get_settings
from app import models  # noqa: F401 — registra los modelos en el mapper de SQLAlchemy
from app.routers import auth, relevamientos, pastoral_pi, espacios_educativos, talleres, establecimientos, admin, catalogos, control, tablero, tablero_espacios, admin_ee, btu, seguimiento, seguimiento_ee, seguimiento_proyectos, seguimiento_adjuntos, seguimiento_avisos, seguimiento_territorio, seguimiento_agenda, asistencia, btu_planillas

settings = get_settings()

app = FastAPI(
    title="Emaús — API de Relevamiento",
    version="1.0.0",
    # En producción deshabilitar docs para no exponer la API públicamente
    docs_url="/docs" if settings.environment == "development" else None,
    redoc_url=None,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(relevamientos.router)
app.include_router(pastoral_pi.router)
app.include_router(espacios_educativos.router)
app.include_router(talleres.router)
app.include_router(establecimientos.router)
app.include_router(admin.router)
app.include_router(catalogos.router)
app.include_router(control.router)
app.include_router(tablero.router)
app.include_router(tablero_espacios.router)
app.include_router(admin_ee.router)
app.include_router(btu.router)
app.include_router(seguimiento.router)
app.include_router(seguimiento_ee.router)
app.include_router(seguimiento_proyectos.router)
app.include_router(seguimiento_adjuntos.router)
app.include_router(seguimiento_avisos.router)
app.include_router(seguimiento_territorio.router)
app.include_router(seguimiento_agenda.router)
app.include_router(asistencia.router)
app.include_router(btu_planillas.router)


@app.get("/health")
def health():
    return {"status": "ok"}
