"""CSV sintéticos (nada proviene de un banco real) y perfiles de prueba."""

import copy

CABECERA = "Fecha;Detalle;Valor;Ref\n"

PERFIL_SIGNO = {
    "codificacion": "utf-8-sig", "delimitador": ";", "comillas": '"', "filas_omitir": 0,
    "tiene_encabezado": True,
    "columnas": {"fecha": "Fecha", "descripcion": "Detalle", "referencia": "Ref"},
    "formato_fecha": "%d/%m/%Y", "separador_decimal": ",", "separador_miles": ".",
    "modo_importe": {"modo": "con_signo", "columna": "Valor", "invertir_signo": False},
    "referencia_unica": False, "patrones_transferencia": ["PAGO TARJETA"],
}

PERFIL_DEBITO_CREDITO = {
    **PERFIL_SIGNO,
    "columnas": {"fecha": "Fecha", "descripcion": "Detalle"},
    "modo_importe": {"modo": "debito_credito", "columna_debito": "Debito",
                     "columna_credito": "Credito"},
}

PERFIL_INDICADOR = {
    **PERFIL_SIGNO,
    "columnas": {"fecha": "Fecha", "descripcion": "Detalle"},
    "modo_importe": {"modo": "importe_indicador", "columna": "Valor",
                     "columna_indicador": "Tipo", "valor_debito": "D", "valor_credito": "C"},
}


def perfil(base=PERFIL_SIGNO, **cambios) -> dict:
    p = copy.deepcopy(base)
    p.update(cambios)
    return p


def csv_signo(filas: list[tuple]) -> bytes:
    """filas: (fecha, detalle, valor, ref) con valor ya formateado como '-45.000,00'."""
    return (CABECERA + "".join(f"{f};{d};{v};{r}\n" for f, d, v, r in filas)).encode()


BASE = [
    ("01/03/2026", "COMPRA SUPERMERCADO NORTE", "-45.000,00", ""),
    ("02/03/2026", "PAGO NOMINA EMPRESA SA", "3.000.000,00", ""),
    ("03/03/2026", "COMPRA CAFE CENTRAL", "-8.500,50", ""),
]
