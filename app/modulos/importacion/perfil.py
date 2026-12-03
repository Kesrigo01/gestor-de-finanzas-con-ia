"""Configuración del perfil CSV (arquitectura §5), validada con Pydantic."""

import warnings
from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

Columna = str | int  # nombre de encabezado o índice (desde 0)


class _Estricto(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Columnas(_Estricto):
    fecha: Columna
    descripcion: Columna
    referencia: Columna | None = None


class ConSigno(_Estricto):
    modo: Literal["con_signo"]
    columna: Columna
    invertir_signo: bool = False


class DebitoCredito(_Estricto):
    modo: Literal["debito_credito"]
    columna_debito: Columna
    columna_credito: Columna


class ImporteIndicador(_Estricto):
    modo: Literal["importe_indicador"]
    columna: Columna
    columna_indicador: Columna
    valor_debito: str = Field(min_length=1, max_length=20)
    valor_credito: str = Field(min_length=1, max_length=20)

    @model_validator(mode="after")
    def _distintos(self):
        if self.valor_debito == self.valor_credito:
            raise ValueError("los valores de débito y crédito deben ser distintos")
        return self


ModoImporte = Annotated[ConSigno | DebitoCredito | ImporteIndicador, Field(discriminator="modo")]


class ConfigCsv(_Estricto):
    codificacion: Literal["utf-8-sig", "cp1252", "latin-1"]
    delimitador: str = Field(min_length=1, max_length=1)
    comillas: str = Field(default='"', min_length=1, max_length=1)
    filas_omitir: int = Field(default=0, ge=0, le=1000)
    tiene_encabezado: bool
    columnas: Columnas
    formato_fecha: str = Field(min_length=2, max_length=40)
    separador_decimal: str = Field(min_length=1, max_length=1)
    separador_miles: str | None = Field(default=None, min_length=1, max_length=1)
    modo_importe: ModoImporte
    referencia_unica: bool = False
    patrones_transferencia: list[Annotated[str, Field(min_length=1, max_length=100)]] = Field(
        default_factory=list, max_length=50
    )

    @field_validator("formato_fecha")
    @classmethod
    def _formato_fecha(cls, v: str) -> str:
        # Debe contener día, mes y año explícitos: se comprueba con un viaje de ida y vuelta.
        muestra = date(2031, 12, 29)
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", DeprecationWarning)
                ok = datetime.strptime(muestra.strftime(v), v).date() == muestra
        except ValueError:
            ok = False
        if not ok:
            raise ValueError("el formato de fecha debe incluir día, mes y año explícitos")
        return v

    @model_validator(mode="after")
    def _coherencia(self):
        if self.separador_decimal == self.separador_miles:
            raise ValueError("los separadores decimal y de miles deben ser distintos")
        prohibidos = set("0123456789+-")
        if self.separador_decimal in prohibidos or self.separador_miles in prohibidos:
            raise ValueError("separador no válido")
        if self.delimitador == self.comillas:
            raise ValueError("delimitador y comillas deben ser distintos")
        refs = [self.columnas.fecha, self.columnas.descripcion, self.columnas.referencia]
        m = self.modo_importe
        if isinstance(m, ConSigno):
            refs.append(m.columna)
        elif isinstance(m, DebitoCredito):
            refs += [m.columna_debito, m.columna_credito]
        else:
            refs += [m.columna, m.columna_indicador]
        if not self.tiene_encabezado and any(isinstance(r, str) for r in refs if r is not None):
            raise ValueError("sin encabezado las columnas se indican por índice")
        if any(isinstance(r, int) and (isinstance(r, bool) or r < 0) for r in refs):
            raise ValueError("índice de columna inválido")
        if self.referencia_unica and self.columnas.referencia is None:
            raise ValueError("referencia_unica exige mapear la columna referencia")
        return self
