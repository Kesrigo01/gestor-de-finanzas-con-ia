from datetime import date
from decimal import Decimal
from uuid import UUID

from app.comun import Dinero, Esquema
from app.modulos.importacion.huella import asignar_ocurrencias, calcular_huella
from app.texto import comercio_normalizado, normalizar_descripcion

CUENTA = UUID("11111111-1111-4111-8111-111111111111")
OTRA = UUID("22222222-2222-4222-8222-222222222222")


def h(desc="COMPRA A", importe="-10.00", ref=None, unica=False, cuenta=CUENTA, fecha=date(2026, 3, 1)):
    return calcular_huella(cuenta, fecha, Decimal(importe), desc, ref, unica)


def test_huella_estable_y_normalizada():
    assert h() == h()
    assert len(h()) == 64
    assert h("compra   a") == h("COMPRA A")
    assert h("COMPRA A") != h("COMPRA B")
    assert h(importe="-10.00") != h(importe="-10.01")
    assert h(cuenta=CUENTA) != h(cuenta=OTRA)
    assert h(fecha=date(2026, 3, 2)) != h()


def test_no_se_quitan_digitos_en_la_huella():
    assert h("TRANSFERENCIA 12345") != h("TRANSFERENCIA 99999")
    assert normalizar_descripcion("a  1234 b") == "A 1234 B"


def test_referencia_unica_ignora_fecha_importe_y_descripcion():
    a = h("X", "-1.00", "R1", True, fecha=date(2026, 1, 1))
    b = h("Y", "-9.00", "R1", True, fecha=date(2026, 2, 2))
    assert a == b
    assert h("X", "-1.00", "R1", False) != h("X", "-1.00", "R2", False)
    assert h("X", "-1.00", None, True) == h("X", "-1.00", None, False)


def test_ocurrencias_dentro_del_archivo():
    assert asignar_ocurrencias(["a", "b", "a", "a", None], [False] * 5) == [
        (1, False), (1, False), (2, False), (3, False), (None, False)]


def test_ocurrencias_con_referencia_unica_marcan_repetidas():
    assert asignar_ocurrencias(["a", "a"], [True, True]) == [(1, False), (1, True)]


def test_comercio_normalizado():
    assert comercio_normalizado("Compra  Café  12345 Ñandú") == "COMPRA CAFE NANDU"


def test_dinero_rechaza_float_y_exceso_de_decimales():
    class M(Esquema):
        v: Dinero

    assert M(v="-45000.00").model_dump(mode="json") == {"v": "-45000.00"}
    for malo in (1.5, 10, None, "1.234", "abc", "NaN", "1e3x"):
        try:
            M(v=malo)
        except ValueError:
            continue
        raise AssertionError(f"debió rechazar {malo!r}")
