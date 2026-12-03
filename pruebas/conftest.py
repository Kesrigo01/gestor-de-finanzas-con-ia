"""PostgreSQL 17 real y efímero: el propio proceso de pruebas lo crea y lo elimina."""

import atexit
import secrets
import subprocess
import time
from uuid import UUID, uuid4

import psycopg
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text

from app.config import Config
from app.main import crear_app
from app.migrar import migrar

IMAGEN = "postgres:17-alpine"
ETIQUETA = "gestor-pruebas=1"
CLAVE_PROP = secrets.token_hex(16)
CLAVE_APP = secrets.token_hex(16)
ROL_APP = "gestor_app"
CABECERAS = {"Origin": "http://localhost:8000", "X-App-Request": "1"}


def _docker(*args: str) -> str:
    r = subprocess.run(["docker", *args], capture_output=True, text=True, check=True)
    return r.stdout.strip()


@pytest.fixture(scope="session")
def servidor_pg():
    cid = _docker(
        "run", "-d", "--rm", "--label", ETIQUETA, "-e", f"POSTGRES_PASSWORD={CLAVE_PROP}",
        "-e", "POSTGRES_USER=propietario", "--tmpfs", "/var/lib/postgresql/data",
        "-p", "127.0.0.1::5432", IMAGEN, "-c", "fsync=off", "-c", "max_connections=200",
    )
    limpiar = lambda: subprocess.run(["docker", "rm", "-f", cid], capture_output=True)  # noqa: E731
    atexit.register(limpiar)
    puerto = _docker("port", cid, "5432/tcp").splitlines()[0].rsplit(":", 1)[1]
    limite = time.time() + 60
    while True:
        try:
            psycopg.connect(
                f"host=127.0.0.1 port={puerto} user=propietario password={CLAVE_PROP} dbname=postgres",
                connect_timeout=2,
            ).close()
            break
        except psycopg.OperationalError:
            if time.time() > limite:
                raise
            time.sleep(0.5)
    yield puerto
    limpiar()


def url(puerto: str, rol: str, clave: str, bd: str) -> str:
    return f"postgresql+psycopg://{rol}:{clave}@127.0.0.1:{puerto}/{bd}"


def crear_bd(puerto: str, nombre: str) -> None:
    motor = create_engine(url(puerto, "propietario", CLAVE_PROP, "postgres"),
                          isolation_level="AUTOCOMMIT")
    with motor.connect() as c:
        c.execute(text(f'CREATE DATABASE "{nombre}"'))
    motor.dispose()


@pytest.fixture(scope="session")
def bd_principal(servidor_pg):
    crear_bd(servidor_pg, "gestor")
    prop = url(servidor_pg, "propietario", CLAVE_PROP, "gestor")
    migrar(prop, ROL_APP, CLAVE_APP)
    return {
        "puerto": servidor_pg,
        "url_prop": prop,
        "url_app": url(servidor_pg, ROL_APP, CLAVE_APP, "gestor"),
    }


@pytest.fixture(scope="session")
def motor_prop(bd_principal):
    m = create_engine(bd_principal["url_prop"], hide_parameters=True)
    yield m
    m.dispose()


@pytest.fixture
def limpia(bd_principal, motor_prop):
    """Deja la base sin datos de prueba y con la semilla del usuario local."""
    from app.semilla import sembrar

    with motor_prop.begin() as c:
        c.execute(text("TRUNCATE usuarios, consumo_ia_mensual CASCADE"))
        sembrar(c)
    return bd_principal


def hacer_cliente(bd: dict, usuario: UUID | None = None, proveedor_ia=None, **extra) -> TestClient:
    campos = {"database_url": bd["url_app"], "entorno": "produccion", **extra}
    if usuario:
        campos["usuario_local_id"] = usuario
    cliente = TestClient(crear_app(Config(**campos), proveedor_ia), base_url="http://localhost",
                         headers=CABECERAS)
    cliente.__enter__()
    return cliente


@pytest.fixture
def cliente(limpia):
    c = hacer_cliente(limpia)
    yield c
    c.__exit__(None, None, None)


@pytest.fixture
def cliente_b(limpia, motor_prop):
    """Segundo usuario de prueba, con su propia aplicación sobre la misma base."""
    uid = uuid4()
    with motor_prop.begin() as c:
        c.execute(text("INSERT INTO usuarios (id, nombre) VALUES (:i, 'B')"), {"i": uid})
    c = hacer_cliente(limpia, uid)
    yield c
    c.__exit__(None, None, None)


@pytest.fixture
def cuenta(cliente):
    r = cliente.post("/api/v1/cuentas", json={"nombre": "Principal", "tipo": "ahorros"})
    assert r.status_code == 201
    return r.json()


@pytest.fixture
def ia_falsa():
    from app.modulos.ia.proveedor import IAFalsa

    return IAFalsa()


@pytest.fixture
def cliente_ia(limpia, ia_falsa):
    """Aplicación con la IA habilitada y el proveedor falso (nunca se llama al real)."""
    c = hacer_cliente(limpia, proveedor_ia=ia_falsa, ia_habilitada=True,
                      ia_espera_reintento_segundos=0)
    yield c
    c.__exit__(None, None, None)
