"""Modelos ORM de las tablas usadas hasta t6. El esquema real lo define la migración."""

import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    ForeignKeyConstraint,
    Integer,
    Numeric,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


def _fk(*cols_destino: str, local: str) -> ForeignKeyConstraint:
    tabla = cols_destino[0]
    return ForeignKeyConstraint(["usuario_id", local], [f"{tabla}.usuario_id", f"{tabla}.id"])


class Usuario(Base):
    __tablename__ = "usuarios"
    id: Mapped[uuid.UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True)
    nombre: Mapped[str] = mapped_column(String(80))
    zona_horaria: Mapped[str] = mapped_column(String(50))
    palabras_ocultar: Mapped[list[str]] = mapped_column(ARRAY(Text))


class _Propio:
    id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    usuario_id: Mapped[uuid.UUID] = mapped_column(PGUUID(as_uuid=True))
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    actualizado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class Cuenta(_Propio, Base):
    __tablename__ = "cuentas"
    nombre: Mapped[str] = mapped_column(String(80))
    tipo: Mapped[str] = mapped_column(String(20))
    moneda: Mapped[str] = mapped_column(String(3), default="COP")
    activa: Mapped[bool] = mapped_column(Boolean, default=True)


class Categoria(_Propio, Base):
    __tablename__ = "categorias"
    nombre: Mapped[str] = mapped_column(String(60))
    naturaleza: Mapped[str] = mapped_column(String(10))
    activa: Mapped[bool] = mapped_column(Boolean, default=True)


class PerfilCsv(_Propio, Base):
    __tablename__ = "perfiles_csv"
    nombre: Mapped[str] = mapped_column(String(80))
    version: Mapped[int] = mapped_column(Integer)
    configuracion: Mapped[dict] = mapped_column(JSONB)
    activo: Mapped[bool] = mapped_column(Boolean, default=True)


class Importacion(_Propio, Base):
    __tablename__ = "importaciones"
    cuenta_id: Mapped[uuid.UUID] = mapped_column(PGUUID(as_uuid=True))
    perfil_id: Mapped[uuid.UUID] = mapped_column(PGUUID(as_uuid=True))
    archivo_sha256: Mapped[str] = mapped_column(String(64))
    estado: Mapped[str] = mapped_column(String(15))
    total: Mapped[int] = mapped_column(Integer, default=0)
    nuevas: Mapped[int] = mapped_column(Integer, default=0)
    duplicadas: Mapped[int] = mapped_column(Integer, default=0)
    errores: Mapped[int] = mapped_column(Integer, default=0)
    expira_en: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    confirmada_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    __table_args__ = (
        _fk("cuentas", local="cuenta_id"),
        _fk("perfiles_csv", local="perfil_id"),
    )


class Transaccion(_Propio, Base):
    __tablename__ = "transacciones"
    cuenta_id: Mapped[uuid.UUID] = mapped_column(PGUUID(as_uuid=True))
    categoria_id: Mapped[uuid.UUID | None] = mapped_column(PGUUID(as_uuid=True))
    importacion_id: Mapped[uuid.UUID | None] = mapped_column(PGUUID(as_uuid=True))
    fecha: Mapped[date] = mapped_column(Date)
    importe: Mapped[Decimal] = mapped_column(Numeric(18, 2))
    tipo: Mapped[str] = mapped_column(String(15))
    descripcion: Mapped[str] = mapped_column(String(300))
    comercio_normalizado: Mapped[str] = mapped_column(String(160), default="")
    origen: Mapped[str] = mapped_column(String(10))
    origen_categoria: Mapped[str] = mapped_column(String(10), default="ninguno")
    confianza: Mapped[Decimal | None] = mapped_column(Numeric(4, 3))
    regla_id: Mapped[uuid.UUID | None] = mapped_column(PGUUID(as_uuid=True))
    categoria_sugerida_id: Mapped[uuid.UUID | None] = mapped_column(PGUUID(as_uuid=True))
    confianza_sugerida: Mapped[Decimal | None] = mapped_column(Numeric(4, 3))
    huella: Mapped[str | None] = mapped_column(String(64))
    ocurrencia: Mapped[int | None] = mapped_column(Integer)
    anulada_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    __table_args__ = (
        _fk("cuentas", local="cuenta_id"),
        _fk("categorias", local="categoria_id"),
        _fk("importaciones", local="importacion_id"),
    )


class ImportacionFila(_Propio, Base):
    __tablename__ = "importacion_filas"
    importacion_id: Mapped[uuid.UUID] = mapped_column(PGUUID(as_uuid=True))
    numero: Mapped[int] = mapped_column(Integer)
    fecha: Mapped[date | None] = mapped_column(Date)
    importe: Mapped[Decimal | None] = mapped_column(Numeric(18, 2))
    tipo: Mapped[str | None] = mapped_column(String(15))
    descripcion: Mapped[str | None] = mapped_column(String(300))
    huella: Mapped[str | None] = mapped_column(String(64))
    ocurrencia: Mapped[int | None] = mapped_column(Integer)
    estado: Mapped[str] = mapped_column(String(20))
    accion: Mapped[str | None] = mapped_column(String(15))
    transaccion_candidata_id: Mapped[uuid.UUID | None] = mapped_column(PGUUID(as_uuid=True))
    enviar_ia: Mapped[bool] = mapped_column(Boolean, default=True)
    error_codigo: Mapped[str | None] = mapped_column(String(40))
    __table_args__ = (_fk("importaciones", local="importacion_id"),)


class Presupuesto(_Propio, Base):
    __tablename__ = "presupuestos"
    categoria_id: Mapped[uuid.UUID] = mapped_column(PGUUID(as_uuid=True))
    mes: Mapped[date] = mapped_column(Date)
    importe: Mapped[Decimal] = mapped_column(Numeric(18, 2))
    __table_args__ = (_fk("categorias", local="categoria_id"),)


class Regla(_Propio, Base):
    __tablename__ = "reglas_clasificacion"
    categoria_id: Mapped[uuid.UUID] = mapped_column(PGUUID(as_uuid=True))
    naturaleza: Mapped[str] = mapped_column(String(10))
    tipo_patron: Mapped[str] = mapped_column(String(10))
    patron: Mapped[str] = mapped_column(String(160))
    prioridad: Mapped[int] = mapped_column(Integer, default=100)
    origen: Mapped[str] = mapped_column(String(12))
    activa: Mapped[bool] = mapped_column(Boolean, default=True)
    __table_args__ = (_fk("categorias", local="categoria_id"),)


class RespuestaIA(_Propio, Base):
    __tablename__ = "respuestas_ia"
    proposito: Mapped[str] = mapped_column(String(20))
    clave: Mapped[str] = mapped_column(String(64))
    modelo: Mapped[str] = mapped_column(String(60))
    version_prompt: Mapped[str] = mapped_column(String(20))
    respuesta: Mapped[dict] = mapped_column(JSONB)


class ConsumoIAMensual(Base):
    """Tope global de la instalación: la fila del mes serializa las reservas."""

    __tablename__ = "consumo_ia_mensual"
    mes: Mapped[date] = mapped_column(Date, primary_key=True)
    reservado_usd: Mapped[Decimal] = mapped_column(Numeric(12, 8), default=0)
    gastado_usd: Mapped[Decimal] = mapped_column(Numeric(12, 8), default=0)


class ConsumoIA(_Propio, Base):
    __tablename__ = "consumo_ia"
    mes: Mapped[date] = mapped_column(Date)
    proposito: Mapped[str] = mapped_column(String(20))
    modelo: Mapped[str] = mapped_column(String(60))
    version_prompt: Mapped[str] = mapped_column(String(20))
    estado: Mapped[str] = mapped_column(String(12))
    reserva_usd: Mapped[Decimal] = mapped_column(Numeric(12, 8))
    costo_usd: Mapped[Decimal | None] = mapped_column(Numeric(12, 8))
    precio_entrada: Mapped[Decimal] = mapped_column(Numeric(12, 6))
    precio_salida: Mapped[Decimal] = mapped_column(Numeric(12, 6))
    tokens_entrada: Mapped[int | None] = mapped_column(Integer)
    tokens_salida: Mapped[int | None] = mapped_column(Integer)
    id_solicitud: Mapped[str | None] = mapped_column(String(100))
    error_codigo: Mapped[str | None] = mapped_column(String(40))


class Resumen(_Propio, Base):
    __tablename__ = "resumenes"
    mes: Mapped[date] = mapped_column(Date)
    datos: Mapped[dict] = mapped_column(JSONB)
    datos_hash: Mapped[str] = mapped_column(String(64))
    plantilla: Mapped[str] = mapped_column(Text)
    texto: Mapped[str] = mapped_column(Text)
    origen: Mapped[str] = mapped_column(String(10))
    respuesta_ia_id: Mapped[uuid.UUID | None] = mapped_column(PGUUID(as_uuid=True))
    ia_estado: Mapped[str | None] = mapped_column(String(20))


class Consejo(_Propio, Base):
    __tablename__ = "consejos"
    mes: Mapped[date] = mapped_column(Date)
    regla: Mapped[str] = mapped_column(String(40))
    clave: Mapped[str] = mapped_column(String(160))
    evidencia: Mapped[dict] = mapped_column(JSONB)
    evidencia_hash: Mapped[str] = mapped_column(String(64))
    plantilla: Mapped[str] = mapped_column(Text, default="")
    texto: Mapped[str] = mapped_column(Text)
    origen: Mapped[str] = mapped_column(String(10))
    estado: Mapped[str] = mapped_column(String(12), default="activo")
    respuesta_ia_id: Mapped[uuid.UUID | None] = mapped_column(PGUUID(as_uuid=True))


class Prediccion(_Propio, Base):
    __tablename__ = "predicciones"
    mes: Mapped[date] = mapped_column(Date)
    ambito: Mapped[str] = mapped_column(String(15))  # total, categoria o sin_categoria
    categoria_id: Mapped[uuid.UUID | None] = mapped_column(PGUUID(as_uuid=True))
    metodo: Mapped[str] = mapped_column(String(30))
    valor: Mapped[Decimal | None] = mapped_column(Numeric(18, 2))
    minimo: Mapped[Decimal | None] = mapped_column(Numeric(18, 2))
    maximo: Mapped[Decimal | None] = mapped_column(Numeric(18, 2))
    meses_historia: Mapped[int] = mapped_column(Integer)
    advertencias: Mapped[list] = mapped_column(JSONB, default=list)
    mae_modelo: Mapped[Decimal | None] = mapped_column(Numeric(18, 2))
    mae_base: Mapped[Decimal | None] = mapped_column(Numeric(18, 2))
    datos_hash: Mapped[str] = mapped_column(String(64))
    detalle: Mapped[dict] = mapped_column(JSONB, default=dict)
