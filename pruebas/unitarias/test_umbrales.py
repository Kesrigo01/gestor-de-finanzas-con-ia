"""Los umbrales se leen de un archivo y se validan; un archivo roto no arranca."""

from decimal import Decimal

import pytest

from app.umbrales import ARCHIVO, cargar, umbrales_por_defecto


def test_valores_iniciales_son_los_de_la_arquitectura():
    u = umbrales_por_defecto()
    assert (u.exceso.razon_pct, u.exceso.diferencia_min, u.exceso.meses_base) == (
        Decimal(120), Decimal(50000), 3)
    assert (u.suscripcion.min_cargos, u.suscripcion.dias_min, u.suscripcion.dias_max,
            u.suscripcion.tolerancia_pct) == (3, 25, 35, Decimal(10))
    assert (u.subida.min_cargos_previos, u.subida.subida_pct) == (3, Decimal(10))
    assert "mil" in u.numerales and "un" not in u.numerales


def test_archivo_alternativo(tmp_path):
    t = ARCHIVO.read_text().replace('razon_pct = 120 ', 'razon_pct = 150 ')
    f = tmp_path / "u.toml"
    f.write_text(t)
    assert cargar(f).exceso.razon_pct == Decimal(150)


@pytest.mark.parametrize("de,a", [
    ("dias_min = 25", "dias_min = 40"),
    ('diferencia_min = "50000"', 'diferencia_min = "abc"'),
    ("min_cargos = 3", "min_cargos = 0"),
    ("meses_base = 3 ", "meses_base = 99 "),
])
def test_archivo_invalido_falla(tmp_path, de, a):
    texto = ARCHIVO.read_text()
    assert de in texto
    f = tmp_path / "u.toml"
    f.write_text(texto.replace(de, a))
    with pytest.raises(ValueError):
        cargar(f)


def test_archivo_incompleto_falla(tmp_path):
    f = tmp_path / "u.toml"
    f.write_text("[texto]\nnumerales = []\n")
    with pytest.raises(ValueError, match="incompleto"):
        cargar(f)


@pytest.mark.parametrize("de,a", [
    ("razon_pct = 120 ", "razon_pct = 99 "),
    ('diferencia_min = "50000"', 'diferencia_min = "0"'),
    ("tolerancia_pct = 10      # cada", "tolerancia_pct = 51      # cada"),
    ("subida_pct = 10          #", "subida_pct = 5           #"),
])
def test_rangos_de_los_umbrales(tmp_path, de, a):
    texto = ARCHIVO.read_text()
    assert de in texto
    f = tmp_path / "u.toml"
    f.write_text(texto.replace(de, a))
    with pytest.raises(ValueError):
        cargar(f)


def test_limites_validos_se_aceptan(tmp_path):
    t = ARCHIVO.read_text().replace("razon_pct = 120 ", "razon_pct = 100 ").replace(
        "tolerancia_pct = 10      # cada", "tolerancia_pct = 50      # cada").replace(
        "subida_pct = 10          #", "subida_pct = 50          #")
    f = tmp_path / "u.toml"
    f.write_text(t)
    assert cargar(f).exceso.razon_pct == 100


@pytest.mark.parametrize("valor", ["[]", '"mil"', '["uno", 3]', '["uno", " "]'])
def test_numerales_debe_ser_lista_no_vacia_de_cadenas(tmp_path, valor):
    texto = ARCHIVO.read_text()
    inicio = texto.index("numerales = [")
    fin = texto.index("\n]\n", inicio) + 3
    f = tmp_path / "u.toml"
    f.write_text(texto[:inicio] + f"numerales = {valor}\n" + texto[fin:])
    with pytest.raises(ValueError, match="numerales"):
        cargar(f)


def test_toml_roto_da_un_mensaje_claro(tmp_path):
    f = tmp_path / "u.toml"
    f.write_text("[texto\nnumerales = ")
    with pytest.raises(ValueError, match="no es un TOML válido"):
        cargar(f)
    with pytest.raises(ValueError, match="no se pudo leer"):
        cargar(tmp_path / "no-existe.toml")
