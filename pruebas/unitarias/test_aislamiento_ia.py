"""Estructura: solo el módulo `ia` importa el SDK; la clave solo llega al servicio `app`."""

import re
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]


def test_solo_el_modulo_ia_importa_anthropic():
    fuera = []
    for f in (RAIZ / "app").rglob("*.py"):
        if (RAIZ / "app/modulos/ia") in f.parents:
            continue
        if re.search(r"^\s*(import|from)\s+anthropic\b", f.read_text(), re.MULTILINE):
            fuera.append(str(f.relative_to(RAIZ)))
    assert fuera == []
    dentro = [f.name for f in (RAIZ / "app/modulos/ia").glob("*.py")
              if re.search(r"^\s*(import|from)\s+anthropic\b", f.read_text(), re.MULTILINE)]
    assert dentro == ["proveedor.py"]


def _servicios(compose: str) -> dict[str, str]:
    bloques, nombre = {}, None
    for linea in compose.splitlines():
        m = re.match(r"^  ([a-z_]+):\s*(?:#.*)?$", linea)
        if m:
            nombre = m.group(1)
            bloques[nombre] = ""
        elif nombre and not re.match(r"^\S", linea):
            bloques[nombre] += linea + "\n"
        elif re.match(r"^\S", linea):
            nombre = None
    return bloques


def test_la_clave_y_las_variables_ia_solo_llegan_a_app():
    servicios = _servicios((RAIZ / "compose.yaml").read_text())
    for nombre in ("db", "migracion"):
        assert "ANTHROPIC_API_KEY" not in servicios[nombre] and "IA_" not in servicios[nombre]
    assert "ANTHROPIC_API_KEY: ${ANTHROPIC_API_KEY:-}" in servicios["app"]
    assert "IA_HABILITADA: ${IA_HABILITADA:-false}" in servicios["app"]
    assert "IA_TOPE_USD_MENSUAL" in servicios["app"] and "IA_MODELO" in servicios["app"]


def test_env_example_sin_clave_y_ia_apagada():
    ejemplo = (RAIZ / ".env.example").read_text()
    assert re.search(r"^ANTHROPIC_API_KEY=$", ejemplo, re.MULTILINE)
    assert re.search(r"^IA_HABILITADA=false$", ejemplo, re.MULTILINE)
    assert re.search(r"^IA_TOPE_USD_MENSUAL=10\.00$", ejemplo, re.MULTILINE)
    assert "sk-ant" not in ejemplo
