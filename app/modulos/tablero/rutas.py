from datetime import date
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.comun import mes_a_fecha
from app.db import obtener_sesion
from app.dependencias import obtener_usuario_actual
from app.modulos.tablero import servicio
from app.modulos.tablero.esquemas import CalendarioOut, DashboardOut, EvolucionOut, RealPrevistoOut

router = APIRouter(tags=["tablero"])
Ses = Annotated[Session, Depends(obtener_sesion, scope="function")]
Usr = Annotated[UUID, Depends(obtener_usuario_actual)]
MesOpc = Annotated[str | None, Query(description="AAAA-MM")]


def _rango(desde: str | None, hasta: str | None) -> tuple[date, date]:
    return servicio.rango_meses(
        mes_a_fecha(desde) if desde else None, mes_a_fecha(hasta) if hasta else None
    )


@router.get("/dashboard", response_model=DashboardOut)
def dashboard(sesion: Ses, usuario: Usr, mes: MesOpc = None):
    m = mes_a_fecha(mes) if mes else servicio.mes_actual()
    return servicio.dashboard(sesion, usuario, m)


@router.get("/graficos/evolucion", response_model=EvolucionOut)
def evolucion(sesion: Ses, usuario: Usr, desde: MesOpc = None, hasta: MesOpc = None):
    d, h = _rango(desde, hasta)
    return servicio.evolucion(sesion, usuario, d, h)


@router.get("/graficos/real-vs-previsto", response_model=RealPrevistoOut)
def real_vs_previsto(sesion: Ses, usuario: Usr, desde: MesOpc = None, hasta: MesOpc = None):
    d, h = _rango(desde, hasta)
    return servicio.real_vs_previsto(sesion, usuario, d, h)


@router.get("/graficos/calendario", response_model=CalendarioOut)
def calendario(sesion: Ses, usuario: Usr, mes: MesOpc = None):
    m = mes_a_fecha(mes) if mes else servicio.mes_actual()
    return servicio.calendario(sesion, usuario, m)
