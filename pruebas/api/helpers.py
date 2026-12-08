from pruebas.datos.csvs import PERFIL_SIGNO

A = "/api/v1"


def crear_perfil(c, cfg=PERFIL_SIGNO, nombre="Banco X"):
    r = c.post(f"{A}/perfiles-csv", json={"nombre": nombre, "configuracion": cfg})
    assert r.status_code == 201, r.text
    return r.json()


def subir(c, cuenta, perfil, contenido: bytes):
    return c.post(f"{A}/importaciones", data={"cuenta_id": cuenta["id"], "perfil_id": perfil["id"]},
                  files={"archivo": ("cualquiera.csv", contenido, "text/csv")})


def previa(c, cuenta, perfil, contenido: bytes) -> dict:
    r = subir(c, cuenta, perfil, contenido)
    assert r.status_code == 201, r.text
    return r.json()


def filas(c, imp_id, **q):
    r = c.get(f"{A}/importaciones/{imp_id}/filas", params={"limite": 200, **q})
    assert r.status_code == 200, r.text
    return r.json()["items"]


def confirmar(c, imp_id, **cuerpo):
    return c.post(f"{A}/importaciones/{imp_id}/confirmar", json=cuerpo or None)


def transacciones(c, **q):
    r = c.get(f"{A}/transacciones", params={"limite": 200, **q})
    return r.json()["items"]
