from pydantic_settings import BaseSettings
from functools import lru_cache
from pathlib import Path
import certifi

REPO_ROOT_ENV = Path(__file__).resolve().parents[2] / ".env"


class Settings(BaseSettings):
    # Base de datos
    db_host: str
    db_port: int = 4000
    db_user: str
    db_password: str
    db_name: str = "emaus"

    # JWT
    jwt_secret_key: str
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 480

    # App
    environment: str = "development"
    cors_origins: str = "http://localhost:3000"

    # Seguimiento: mientras sea False solo entran los admin y solo a ellos se les avisa
    seguimiento_abierto: bool = False
    app_url: str = "https://relevamientoemaus.netlify.app"

    # Mail de la plataforma (contraseña de aplicación de Gmail, nunca la de la cuenta)
    smtp_user: str = ""
    smtp_password: str = ""
    # Alternativa sin contraseña de aplicación: script publicado en la cuenta (apps_script_correo.gs)
    mail_script_url: str = ""
    mail_script_token: str = ""
    # Bucket propio para adjuntos de Seguimiento (vacío = adjuntos desactivados)
    s3_bucket_adjuntos: str = ""

    # Google / Drive (opcionales — solo las usa el scraper, no el backend)
    gcp_service_account_json_path: str = ""
    gcp_service_account_json: str = ""
    drive_folder_id: str = ""
    model_spreadsheet_id: str = ""
    btu_spreadsheet_id: str = ""
    bf_spreadsheet_id: str = ""

    @property
    def database_url(self) -> str:
        return (
            f"mysql+pymysql://{self.db_user}:{self.db_password}"
            f"@{self.db_host}:{self.db_port}/{self.db_name}"
            f"?ssl_ca={certifi.where()}"
        )

    @property
    def cors_origins_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",")]

    class Config:
        env_file = str(REPO_ROOT_ENV)
        env_file_encoding = "utf-8"
        protected_namespaces = ("settings_",)


@lru_cache
def get_settings() -> Settings:
    return Settings()
