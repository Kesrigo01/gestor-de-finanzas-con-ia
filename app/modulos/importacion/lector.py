"""Lector CSV puro (sin base de datos): decodifica, mapea y valida filas según el perfil."""

import csv
import io
import re
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from app.comun import MAX_ABS, fecha_en_rango
from app.errores import ErrorApi
from app.modulos.importacion.perfil import ConfigCsv, ConSigno, DebitoCredito
from app.texto import normalizar_descripcion

_NUM = re.compile(r"^[+-]?\d+(\.\d+)?$")
_ESPACIOS_ANCHOS = re.compile(r"[\s ]+")


@dataclass
class FilaLeida:
    numero: int
    fecha: date | None = None
    importe: Decimal | None = None
    tipo: str | None = None
    descripcion: str | None = None
    referencia: str | None = None
    error: str | None = None


def decodificar(contenido: bytes, codificacion: str) -> str:
    try:
        return contenido.decode(codificacion)
    except UnicodeDecodeError as e:
        raise ErrorApi(422, "codificacion_invalida", "El archivo no coincide con la codificación") from e


def sugerir(contenido: bytes) -> dict:
    """Sugerencia (no vinculante) de codificación y delimitador; el usuario la confirma."""
    try:
        contenido.decode("utf-8-sig")
        codificacion = "utf-8-sig"
    except UnicodeDecodeError:
        codificacion = "cp1252"
    primera = contenido[:4096].decode("latin-1").splitlines()[:1]
    linea = primera[0] if primera else ""
    delim = max([",", ";", "\t", "|"], key=linea.count)
    return {"codificacion": codificacion, "delimitador": delim if linea.count(delim) else ","}


def leer_registros(texto: str, delimitador: str, comillas: str) -> list[list[str]]:
    try:
        lector = csv.reader(io.StringIO(texto, newline=""), delimiter=delimitador, quotechar=comillas)
        return [r for r in lector]
    except csv.Error as e:
        raise ErrorApi(422, "csv_invalido", "El archivo no es un CSV válido con esa configuración") from e


def parsear_importe(texto: str, decimal: str, miles: str | None) -> Decimal:
    t = _ESPACIOS_ANCHOS.sub("", texto)
    if miles:
        t = t.replace(miles, "")
    t = t.replace(decimal, ".")
    if not _NUM.match(t):
        raise ValueError("importe_invalido")
    try:
        d = Decimal(t)
    except InvalidOperation as e:
        raise ValueError("importe_invalido") from e
    if d != d.quantize(Decimal("0.01")) or abs(d) > MAX_ABS:
        raise ValueError("importe_invalido")
    return d.quantize(Decimal("0.01"))


def _resolver(ref: str | int | None, encabezado: list[str] | None) -> int | None:
    if ref is None:
        return None
    if isinstance(ref, int):
        if encabezado is not None and ref >= len(encabezado):
            raise ErrorApi(422, "columna_no_encontrada", "Una columna mapeada no existe")
        return ref
    asignadas = [i for i, n in enumerate(encabezado or []) if n.strip() == ref.strip()]
    if not asignadas:
        raise ErrorApi(422, "columna_no_encontrada", "Una columna mapeada no existe en el encabezado")
    if len(asignadas) > 1:
        raise ErrorApi(422, "columna_ambigua", "El encabezado repite una columna mapeada")
    return asignadas[0]


def _importe(cfg: ConfigCsv, fila: list[str], idx: dict) -> Decimal:
    m, dec, mil = cfg.modo_importe, cfg.separador_decimal, cfg.separador_miles
    if isinstance(m, ConSigno):
        v = parsear_importe(fila[idx["importe"]], dec, mil)
        return -v if m.invertir_signo else v
    if isinstance(m, DebitoCredito):
        deb, cre = fila[idx["debito"]].strip(), fila[idx["credito"]].strip()
        d = abs(parsear_importe(deb, dec, mil)) if deb else Decimal(0)
        c = abs(parsear_importe(cre, dec, mil)) if cre else Decimal(0)
        if d and c:
            raise ValueError("importe_ambiguo")
        if not d and not c:
            raise ValueError("importe_cero")
        return -d if d else c
    v = abs(parsear_importe(fila[idx["importe"]], dec, mil))
    ind = fila[idx["indicador"]].strip()
    if ind == m.valor_debito:
        return -v
    if ind == m.valor_credito:
        return v
    raise ValueError("indicador_invalido")


def leer_csv(contenido: bytes, cfg: ConfigCsv, filas_max: int, descripcion_max: int) -> list[FilaLeida]:
    registros = leer_registros(decodificar(contenido, cfg.codificacion), cfg.delimitador, cfg.comillas)
    registros = registros[cfg.filas_omitir:]
    encabezado = None
    if cfg.tiene_encabezado:
        if not registros:
            raise ErrorApi(422, "archivo_vacio", "El archivo no tiene encabezado")
        encabezado, registros = registros[0], registros[1:]
    datos = [r for r in registros if any(c.strip() for c in r)]
    if not datos:
        raise ErrorApi(422, "archivo_vacio", "El archivo no contiene filas de datos")
    if len(datos) > filas_max:
        raise ErrorApi(422, "demasiadas_filas", "El archivo supera el máximo de filas")

    m = cfg.modo_importe
    idx = {"fecha": _resolver(cfg.columnas.fecha, encabezado),
           "descripcion": _resolver(cfg.columnas.descripcion, encabezado),
           "referencia": _resolver(cfg.columnas.referencia, encabezado)}
    if isinstance(m, ConSigno):
        idx["importe"] = _resolver(m.columna, encabezado)
    elif isinstance(m, DebitoCredito):
        idx["debito"] = _resolver(m.columna_debito, encabezado)
        idx["credito"] = _resolver(m.columna_credito, encabezado)
    else:
        idx["importe"] = _resolver(m.columna, encabezado)
        idx["indicador"] = _resolver(m.columna_indicador, encabezado)
    patrones = [normalizar_descripcion(p) for p in cfg.patrones_transferencia]
    maximo = max(i for i in idx.values() if i is not None)

    salida: list[FilaLeida] = []
    for numero, fila in enumerate(datos, start=1):
        r = FilaLeida(numero=numero)
        salida.append(r)
        if len(fila) <= maximo:
            r.error = "fila_incompleta"
            continue
        desc = _ESPACIOS_ANCHOS.sub(" ", fila[idx["descripcion"]]).strip()
        if not desc:
            r.error = "descripcion_vacia"
            continue
        if len(desc) > descripcion_max:
            r.error = "descripcion_larga"
            continue
        r.descripcion = desc
        try:
            r.fecha = datetime.strptime(fila[idx["fecha"]].strip(), cfg.formato_fecha).date()
        except ValueError:
            r.error = "fecha_invalida"
            continue
        if not fecha_en_rango(r.fecha):  # misma constante que mes_a_fecha y las transacciones
            r.fecha = None
            r.error = "fecha_fuera_de_rango"
            continue
        try:
            r.importe = _importe(cfg, fila, idx)
        except ValueError as e:
            r.error = str(e)
            continue
        if r.importe == 0:
            r.error = "importe_cero"
            continue
        if idx["referencia"] is not None:
            r.referencia = fila[idx["referencia"]].strip() or None
        norm = normalizar_descripcion(desc)
        if any(p in norm for p in patrones):
            r.tipo = "transferencia"
        else:
            r.tipo = "gasto" if r.importe < 0 else "ingreso"
    return salida
