from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.errores import ErrorApi
from app.modulos.importacion.lector import leer_csv, parsear_importe
from app.modulos.importacion.perfil import ConfigCsv
from pruebas.datos.csvs import (
    PERFIL_DEBITO_CREDITO,
    PERFIL_INDICADOR,
    PERFIL_SIGNO,
    csv_signo,
    perfil,
)


def leer(contenido: bytes, cfg: dict):
    return leer_csv(contenido, ConfigCsv.model_validate(cfg), 10_000, 300)


def test_modo_con_signo_separadores_es():
    filas = leer(csv_signo([("01/03/2026", "COMPRA A", "-1.234.567,89", ""),
                            ("02/03/2026", "ABONO B", "10,5", "")]), PERFIL_SIGNO)
    assert [f.importe for f in filas] == [Decimal("-1234567.89"), Decimal("10.50")]
    assert [f.tipo for f in filas] == ["gasto", "ingreso"]
    assert str(filas[0].fecha) == "2026-03-01"


def test_invertir_signo():
    cfg = perfil(modo_importe={"modo": "con_signo", "columna": "Valor", "invertir_signo": True})
    filas = leer(csv_signo([("01/03/2026", "TARJETA X", "100,00", "")]), cfg)
    assert filas[0].importe == Decimal("-100.00")


def test_modo_debito_credito():
    datos = "Fecha;Detalle;Debito;Credito\n01/03/2026;COMPRA A;50,00;\n02/03/2026;ABONO B;;75,25\n"
    datos += "03/03/2026;DOBLE;1,00;2,00\n04/03/2026;NADA;;\n"
    f = leer(datos.encode(), PERFIL_DEBITO_CREDITO)
    assert f[0].importe == Decimal("-50.00") and f[1].importe == Decimal("75.25")
    assert f[2].error == "importe_ambiguo" and f[3].error == "importe_cero"


def test_modo_importe_indicador():
    datos = "Fecha;Detalle;Valor;Tipo\n01/03/2026;COMPRA A;50,00;D\n02/03/2026;ABONO;75,00;C\n"
    datos += "03/03/2026;RARA;5,00;X\n"
    f = leer(datos.encode(), PERFIL_INDICADOR)
    assert f[0].importe == Decimal("-50.00") and f[1].importe == Decimal("75.00")
    assert f[2].error == "indicador_invalido"


def test_transferencia_por_patron_literal():
    f = leer(csv_signo([("01/03/2026", "Pago   tarjeta visa", "-500,00", "")]), PERFIL_SIGNO)
    assert f[0].tipo == "transferencia"


def test_errores_por_fila_y_filas_vacias_ignoradas():
    datos = "Fecha;Detalle;Valor;Ref\n31/02/2026;MAL FECHA;1,00;\n01/03/2026;;1,00;\n\n"
    datos += "01/03/2026;MAL IMPORTE;abc;\n01/03/2026;CERO;0,00;\n01/03/2026;TRES DEC;1,005;\n"
    datos += "01/03/2026;CORTA\n"
    f = leer(datos.encode(), PERFIL_SIGNO)
    assert [x.error for x in f] == [
        "fecha_invalida", "descripcion_vacia", "importe_invalido", "importe_cero",
        "importe_invalido", "fila_incompleta",
    ]
    assert [x.numero for x in f] == [1, 2, 3, 4, 5, 6]


def test_descripcion_larga_y_limite_de_filas():
    f = leer(csv_signo([("01/03/2026", "X" * 301, "1,00", "")]), PERFIL_SIGNO)
    assert f[0].error == "descripcion_larga"
    cuerpo = csv_signo([("01/03/2026", f"C{i}", "1,00", "") for i in range(5)])
    with pytest.raises(ErrorApi) as e:
        leer_csv(cuerpo, ConfigCsv.model_validate(PERFIL_SIGNO), 4, 300)
    assert e.value.codigo == "demasiadas_filas"


def test_codificacion_cp1252_y_error_de_decodificacion():
    datos = csv_signo([("01/03/2026", "CAFÉ ÑANDÚ", "1,00", "")]).decode().encode("cp1252")
    f = leer(datos, perfil(codificacion="cp1252"))
    assert f[0].descripcion == "CAFÉ ÑANDÚ"
    with pytest.raises(ErrorApi) as e:
        leer(datos, PERFIL_SIGNO)
    assert e.value.codigo == "codificacion_invalida"


def test_sin_encabezado_filas_omitir_e_indices():
    cfg = perfil(
        tiene_encabezado=False, filas_omitir=2,
        columnas={"fecha": 0, "descripcion": 1, "referencia": 3},
        modo_importe={"modo": "con_signo", "columna": 2, "invertir_signo": False},
    )
    datos = b"Banco X;\nExportado hoy;\n01/03/2026;COMPRA A;-5,00;R1\n"
    f = leer(datos, cfg)
    assert len(f) == 1 and f[0].referencia == "R1" and f[0].importe == Decimal("-5.00")


def test_columna_inexistente_es_error_de_configuracion():
    cfg = perfil(columnas={"fecha": "Fecha", "descripcion": "NoExiste"})
    with pytest.raises(ErrorApi) as e:
        leer(csv_signo([("01/03/2026", "A", "1,00", "")]), cfg)
    assert e.value.codigo == "columna_no_encontrada"


def test_archivo_sin_filas():
    with pytest.raises(ErrorApi) as e:
        leer(b"Fecha;Detalle;Valor;Ref\n", PERFIL_SIGNO)
    assert e.value.codigo == "archivo_vacio"


@pytest.mark.parametrize("texto,dec,mil,esperado", [
    ("1.234,50", ",", ".", "1234.50"), ("1,234.50", ".", ",", "1234.50"),
    ("-45000", ",", None, "-45000.00"), (" 12 345,6 ", ",", " ", "12345.60"),
])
def test_parsear_importe(texto, dec, mil, esperado):
    assert parsear_importe(texto, dec, mil) == Decimal(esperado)


@pytest.mark.parametrize("texto", ["", "1e5", "1,2,3", "$5", "--5", "1,005"])
def test_parsear_importe_invalido(texto):
    with pytest.raises(ValueError):
        parsear_importe(texto, ",", ".")


@pytest.mark.parametrize("cambios", [
    {"separador_decimal": ",", "separador_miles": ","},
    {"formato_fecha": "%d/%m"},
    {"formato_fecha": "%Y-%m"},
    {"tiene_encabezado": False},  # columnas por nombre sin encabezado
    {"delimitador": '"'},
    {"referencia_unica": True, "columnas": {"fecha": "Fecha", "descripcion": "Detalle"}},
    {"codificacion": "utf-16"},
])
def test_config_invalida(cambios):
    with pytest.raises(ValidationError):
        ConfigCsv.model_validate(perfil(**cambios))


def test_config_no_adivina_formato_fecha():
    ConfigCsv.model_validate(perfil(formato_fecha="%m/%d/%y"))
    ConfigCsv.model_validate(perfil(formato_fecha="%d-%b-%Y"))


def test_perfil_sin_separador_de_miles_es_valido():
    from app.modulos.importacion.perfil import ConfigCsv
    from pruebas.datos.csvs import PERFIL_SIGNO

    cfg = ConfigCsv.model_validate({**PERFIL_SIGNO, "separador_miles": None})
    assert cfg.separador_miles is None
