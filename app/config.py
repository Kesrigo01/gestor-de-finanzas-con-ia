"""Configuración desde variables de entorno (sin secretos en el código)."""

from decimal import Decimal
from functools import lru_cache
from uuid import UUID

from pydantic import SecretStr, model_validator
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
    # IA (arquitectura §9). Apagada por defecto; la clave solo llega al contenedor `app`.
    ia_habilitada: bool = False
    ia_modelo: str = "claude-haiku-5-5"
    ia_tope_usd_mensual: Decimal = Decimal("10.00")  # 0 desactiva la IA
    ia_timeout_segundos: float = 30.0  # por llamada
    ia_timeout_total_segundos: float = 75.0  # llamada + espera + reintento, en conjunto
    ia_timeout_operacion_segundos: float = 180.0  # toda la operación, con varios lotes
    ia_espera_reintento_segundos: float = 1.0
    ia_reserva_vieja_minutos: int = 10
    anthropic_api_key: SecretStr = SecretStr("")
    umbrales_archivo: str = ""  # vacío = app/umbrales.toml (umbrales de consejos y numerales)

    @model_validator(mode="after")
    def _plazos_de_ia(self):
        # La recuperación de reservas (10 min por defecto) no puede alcanzar a una operación viva.
        if not 0 < self.ia_timeout_total_segundos <= self.ia_reserva_vieja_minutos * 60 / 4:
            raise ValueError("ia_timeout_total_segundos debe ser > 0 y ≤ 1/4 de la recuperación")
        if not 0 < self.ia_timeout_operacion_segundos <= 3600:
            raise ValueError("ia_timeout_operacion_segundos fuera de rango")
        if self.ia_timeout_segundos <= 0 or self.ia_espera_reintento_segundos < 0:
            raise ValueError("plazos de IA inválidos")
        return self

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
