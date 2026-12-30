import os
from mangum import Mangum
from app.main import app

_mangum = Mangum(app, lifespan="off")


def handler(event, context):
    # Detectar evento HTTP (API Gateway REST = httpMethod, HTTP API v2 = requestContext.http.method)
    is_http = (
        "httpMethod" in event
        or (
            "requestContext" in event
            and isinstance(event.get("requestContext"), dict)
            and isinstance(event["requestContext"].get("http"), dict)
            and "method" in event["requestContext"]["http"]
        )
    )
    print(f"[handler] source={event.get('source','?')} is_http={is_http} keys={list(event.keys())[:8]}")
    if not is_http:
        # el resumen se manda los lunes; el evento conserva el nombre con el que se creó la regla
        if event.get("tarea") == "resumen_diario":
            from app.database import SessionLocal
            from app.resumen import enviar_resumen
            db = SessionLocal()
            try:
                result = enviar_resumen(db)
            finally:
                db.close()
            print(f"[resumen] {result}")
            return result
        # prueba del anuncio de la plataforma: {"tarea": "probar_anuncio", "para": "mail de un admin"}
        if event.get("tarea") == "probar_anuncio":
            from app.database import SessionLocal
            from app.resumen import probar_anuncio
            db = SessionLocal()
            try:
                result = probar_anuncio(db, event.get("para", ""))
            finally:
                db.close()
            print(f"[anuncio] {result.get('ok')}")
            return result
        from scripts.scraper_control import run_sync
        folder_id = os.getenv("DRIVE_FOLDER_ID", "")
        if not folder_id:
            return {"ok": False, "error": "DRIVE_FOLDER_ID no configurado"}
        anio = event.get("anio", int(os.getenv("ANIO_ACTIVO", "2026")))
        semestre = event.get("semestre", os.getenv("SEMESTRE_ACTIVO", "2"))
        emaus_id = event.get("emaus_id", None)
        apply_reset = event.get("apply_reset", True)
        force = event.get("force", False)
        result = run_sync(folder_id, anio=anio, semestre=semestre, emaus_id=emaus_id,
                           apply_reset=apply_reset, force=force)
        print(f"[sync] source={event.get('source','eventbridge')} result={result}")
        return result

    # Evento HTTP normal (API Gateway)
    return _mangum(event, context)
