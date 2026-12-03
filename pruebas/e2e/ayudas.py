"""Utilidades de los E2E: datos sintéticos y pasos repetidos del asistente."""

from pruebas.datos.csvs import CABECERA, PERFIL_SIGNO


def csv_signo(filas) -> bytes:
    """filas: (fecha, detalle, valor[, ref]) con el valor ya formateado como '-45.000,00'."""
    return (CABECERA + "".join(f"{f[0]};{f[1]};{f[2]};\n" for f in filas)).encode()


def sembrar_cuenta_y_perfil(api, nombre_perfil="Banco sintético"):
    cuenta = api.post("/cuentas", json={"nombre": "Cuenta Prueba", "tipo": "ahorros"}).json()
    perfil = api.post("/perfiles-csv", json={"nombre": nombre_perfil, "configuracion": PERFIL_SIGNO}).json()
    return cuenta, perfil


def manual(api, cuenta, fecha, importe, descripcion):
    r = api.post("/transacciones", json={"cuenta_id": cuenta["id"], "fecha": fecha, "importe": importe,
                                          "descripcion": descripcion})
    assert r.status_code == 201, r.text
    return r.json()


def subir(p, contenido: bytes, perfil: str | None = None, cuenta="Cuenta Prueba"):
    """Paso 1 del asistente: cuenta, archivo y delimitador; con `perfil` salta al paso 3."""
    p.goto(f"{p.base}/importar")
    p.get_by_label("Cuenta de destino").select_option(label=cuenta)
    p.locator("#i-archivo").set_input_files(
        files=[{"name": "extracto.csv", "mimeType": "text/csv", "buffer": contenido}])
    p.locator("#i-delim").fill(";")
    if perfil:
        p.get_by_label("Perfil CSV").select_option(label=perfil)
    p.get_by_role("button", name="Continuar").click()


def transacciones(api, **q):
    return api.get("/transacciones", params={"limite": 200, **q}).json()["items"]
