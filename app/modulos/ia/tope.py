"""Tope mensual de gasto en IA (arquitectura §9, Tope).

Reserva transaccional corta -> llamada fuera de toda transacción -> conciliación única. Cada paso
usa su propia transacción confirmada, de modo que el consumo queda registrado aunque la petición
que lo originó falle después, y nunca se mantiene un bloqueo mientras se espera al proveedor.
"""

import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import ROUND_UP, Decimal
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy import exists, func, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session, sessionmaker

from app.modelos import ConsumoIA, ConsumoIAMensual

registro = logging.getLogger("gestor.ia")
ZONA = ZoneInfo("America/Bogota")
OCHO = Decimal("0.00000001")
MILLON = Decimal(1_000_000)
MARGEN_TOKENS = 2_000  # cota conservadora: bytes ≥ tokens, más un margen fijo


def mes_actual() -> date:
    return datetime.now(ZONA).date().replace(day=1)


def costo_usd(tokens_entrada: int, tokens_salida: int, p_in: Decimal, p_out: Decimal) -> Decimal:
    return ((Decimal(tokens_entrada) * p_in + Decimal(tokens_salida) * p_out) / MILLON).quantize(
        OCHO, rounding=ROUND_UP)


def reserva_maxima(bytes_totales: int, max_tokens: int, p_in: Decimal, p_out: Decimal) -> Decimal:
    """`(bytes + 2000) × precio_entrada + max_tokens × precio_salida`, por millón, hacia arriba."""
    return costo_usd(bytes_totales + MARGEN_TOKENS, max_tokens, p_in, p_out)


@dataclass(frozen=True)
class Reserva:
    consumo_id: UUID
    mes: date
    monto: Decimal


@dataclass
class EstadoConsumo:
    mes: date
    tope: Decimal
    gastado: Decimal
    reservado: Decimal
    bloqueada_por_sobrecosto: bool

    @property
    def disponible(self) -> Decimal:
        return max(Decimal(0), self.tope - self.gastado - self.reservado)

    @property
    def porcentaje(self) -> int:
        if self.tope <= 0:
            return 0
        return int((self.gastado + self.reservado) * 100 / self.tope)


class Tope:
    def __init__(self, fabrica: sessionmaker[Session], tope_usd: Decimal, *,
                 reserva_vieja_minutos: int = 10, mes: Callable[[], date] = mes_actual):
        self.fabrica, self.tope = fabrica, tope_usd
        self.vieja = timedelta(minutes=reserva_vieja_minutos)
        self.mes = mes

    # -- recuperación -------------------------------------------------------------------------
    def _recuperar(self, s: Session) -> int:
        """Reservas con más de N minutos pasan a `incierto` y cargan su reserva completa.

        Bloquea todas las filas mensuales en orden (mismo orden que el resto de operaciones: sin
        interbloqueos) antes de tocar los consumos.
        """
        s.execute(select(ConsumoIAMensual.mes).order_by(ConsumoIAMensual.mes).with_for_update())
        filas = s.execute(
            update(ConsumoIA)
            .where(ConsumoIA.estado == "reservado", ConsumoIA.creado_en < func.now() - self.vieja)
            .values(estado="incierto", error_codigo="reserva_vieja")
            .returning(ConsumoIA.mes, ConsumoIA.reserva_usd)
        ).all()
        por_mes: dict[date, Decimal] = {}
        for mes, monto in filas:
            por_mes[mes] = por_mes.get(mes, Decimal(0)) + monto
        for mes, total in por_mes.items():
            s.execute(update(ConsumoIAMensual).where(ConsumoIAMensual.mes == mes).values(
                reservado_usd=ConsumoIAMensual.reservado_usd - total,
                gastado_usd=ConsumoIAMensual.gastado_usd + total))
        return len(filas)

    def recuperar_viejas(self) -> int:
        with self.fabrica.begin() as s:
            return self._recuperar(s)

    # -- reserva ------------------------------------------------------------------------------
    def reservar(self, usuario_id: UUID, proposito: str, modelo: str, version_prompt: str,
                 maximo: Decimal, p_in: Decimal, p_out: Decimal) -> Reserva | None:
        """Admite solo si `gastado + reservado + máximo ≤ tope` y no hay bloqueo por sobrecosto.
        Devuelve `None` si no cabe. Transacción corta: el bloqueo de la fila mensual se libera al
        confirmar, antes de llamar al proveedor."""
        mes = self.mes()
        with self.fabrica.begin() as s:
            s.execute(pg_insert(ConsumoIAMensual).values(mes=mes).on_conflict_do_nothing())
            self._recuperar(s)
            fila = s.execute(
                select(ConsumoIAMensual).where(ConsumoIAMensual.mes == mes)
                .with_for_update().execution_options(populate_existing=True)
            ).scalar_one()
            if self._hay_sobrecosto(s, mes):
                return None
            if fila.gastado_usd + fila.reservado_usd + maximo > self.tope:
                return None
            consumo = ConsumoIA(
                usuario_id=usuario_id, mes=mes, proposito=proposito, modelo=modelo,
                version_prompt=version_prompt, estado="reservado", reserva_usd=maximo,
                precio_entrada=p_in, precio_salida=p_out)
            s.add(consumo)
            fila.reservado_usd = fila.reservado_usd + maximo
            s.flush()
            return Reserva(consumo.id, mes, maximo)

    @staticmethod
    def _hay_sobrecosto(s: Session, mes: date) -> bool:
        return bool(s.scalar(select(exists().where(
            ConsumoIA.mes == mes, ConsumoIA.costo_usd > ConsumoIA.reserva_usd))))

    # -- conciliación única ---------------------------------------------------------------------
    def conciliar(self, r: Reserva, estado: str, *, costo: Decimal | None = None,
                  tokens_entrada: int | None = None, tokens_salida: int | None = None,
                  id_solicitud: str | None = None, error_codigo: str | None = None) -> bool:
        """`completado` mueve el costo real a gastado; `fallido` (rechazo seguro) libera la reserva;
        `incierto` carga la reserva completa. Solo actúa sobre una reserva aún `reservado`: una
        segunda conciliación (o una reserva ya recuperada) no cambia nada y devuelve False."""
        with self.fabrica.begin() as s:
            s.execute(select(ConsumoIAMensual).where(ConsumoIAMensual.mes == r.mes).with_for_update())
            cargo = {"completado": costo or Decimal(0), "fallido": Decimal(0),
                     "incierto": r.monto}[estado]
            hecho = s.execute(
                update(ConsumoIA)
                .where(ConsumoIA.id == r.consumo_id, ConsumoIA.estado == "reservado")
                .values(estado=estado, costo_usd=costo if estado != "incierto" else None,
                        tokens_entrada=tokens_entrada, tokens_salida=tokens_salida,
                        id_solicitud=id_solicitud, error_codigo=error_codigo)
            ).rowcount
            if not hecho:
                return False
            s.execute(update(ConsumoIAMensual).where(ConsumoIAMensual.mes == r.mes).values(
                reservado_usd=ConsumoIAMensual.reservado_usd - r.monto,
                gastado_usd=ConsumoIAMensual.gastado_usd + cargo))
            if estado == "completado" and costo is not None and costo > r.monto:
                registro.error("IA bloqueada este mes: el costo real superó la reserva")
            return True

    # -- consulta -----------------------------------------------------------------------------
    def estado(self, s: Session, mes: date) -> EstadoConsumo:
        fila = s.get(ConsumoIAMensual, mes)
        return EstadoConsumo(
            mes=mes, tope=self.tope, gastado=fila.gastado_usd if fila else Decimal(0),
            reservado=fila.reservado_usd if fila else Decimal(0),
            bloqueada_por_sobrecosto=self._hay_sobrecosto(s, mes))
