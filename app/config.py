"""Configuración desde variables de entorno (sin secretos en el código)."""

from functools import lru_cache
from uuid import UUID

from pydantic_settings import BaseSettings, SettingsConfigDict

USUARIO_LOCAL_ID = UUID("00000000-0000-4000-8000-000000000001")


class Config(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore")

    database_url: str
    entorno: str = "produccion"  # "desarrollo" habilita la documentación OpenAPI
    hosts_permitidos: str = "localhost,127.0.0.1"
    origenes_permitidos: str = "http://localhost:8000,http://127.0.0.1:8000"
    usuario_local_id: UUID = USUARIO_LOCAL_ID
    archivo_max_bytes: int = 5 * 1024 * 1024
    filas_max: int = 10_000
    descripcion_max: int = 300
    cuerpo_json_max_bytes: int = 1024 * 1024
    importacion_vigencia_horas: int = 24

    @property
    def hosts(self) -> list[str]:
        return [h.strip() for h in self.hosts_permitidos.split(",") if h.strip()]

    @property
    def origenes(self) -> set[str]:
        return {o.strip() for o in self.origenes_permitidos.split(",") if o.strip()}

    @property
    def es_desarrollo(self) -> bool:
        return self.entorno == "desarrollo"


@lru_cache
def obtener_config() -> Config:
    return Config()
