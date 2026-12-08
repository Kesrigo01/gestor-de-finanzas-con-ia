from datetime import date
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Request
from pydantic import PlainSerializer
from sqlalchemy.orm import Session

from app.comun import Esquema, fecha_a_mes, mes_a_fecha
from app.db import obtener_sesion

router = APIRouter(prefix="/ia", tags=["ia"])
Ses = Annotated[Session, Depends(obtener_sesion, scope="function")]
OCHO = Decimal("0.00000001")
Usd = Annotated[Decimal, PlainSerializer(lambda d: format(d.quantize(OCHO), "f"), return_type=str)]


class ConsumoOut(Esquema):
    mes: str
    modelo: str
    ia_habilitada: bool
    estado: Literal["deshabilitada", "activa", "tope_agotado", "bloqueada"]
    motivo: str | None
    tope_usd: Usd
    gastado_usd: Usd
    reservado_usd: Usd
    disponible_usd: Usd
    porcentaje_usado: int
    aviso_80: bool


@router.get("/consumo", response_model=ConsumoOut)
def consumo(request: Request, sesion: Ses, mes: str | None = None):
    """Tope, gastado, reservado, disponible y estado. Solo lee: no llama a la IA."""
    fecha: date | None = mes_a_fecha(mes) if mes else None
    datos = request.app.state.ia.consumo(sesion, fecha)
    datos["mes"] = fecha_a_mes(datos["mes"])
    return datos
