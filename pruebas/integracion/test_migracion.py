"""Migración desde cero, restricciones, rol sin DDL y semilla (PostgreSQL 17 real)."""

import uuid

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError, IntegrityError, ProgrammingError

from app.migrar import migrar
from pruebas.conftest import CLAVE_APP, CLAVE_PROP, ROL_APP, crear_bd, url

TABLAS = {
    "usuarios", "cuentas", "categorias", "transacciones", "reglas_clasificacion", "presupuestos",
    "perfiles_csv", "importaciones", "importacion_filas", "resumenes", "consejos", "predicciones",
    "respuestas_ia", "consumo_ia_mensual", "consumo_ia",
}


def test_migracion_desde_cero_crea_esquema_completo_y_es_repetible(servidor_pg):
    crear_bd(servidor_pg, "desde_cero")
    prop = url(servidor_pg, "propietario", CLAVE_PROP, "desde_cero")
    migrar(prop, ROL_APP, CLAVE_APP)
    migrar(prop, ROL_APP, CLAVE_APP)  # idempotente: rol, migración, permisos y semilla
    motor = create_engine(prop)
    with motor.connect() as c:
        tablas = {r[0] for r in c.execute(text(
            "SELECT tablename FROM pg_tables WHERE schemaname='public'"))}
        assert TABLAS <= tablas
        assert c.execute(text("SELECT count(*) FROM usuarios")).scalar() == 1
        n = c.execute(text("SELECT count(*) FROM categorias")).scalar()
        assert n == 12
        assert c.execute(text("SELECT version_num FROM alembic_version")).scalar() == "0003"
    motor.dispose()


@pytest.fixture
def bd(limpia, motor_prop):
    return motor_prop


def _ids(c):
    u = c.execute(text("SELECT id FROM usuarios")).scalar()
    cuenta = c.execute(text(
        "INSERT INTO cuentas (usuario_id, nombre, tipo) VALUES (:u,'C','ahorros') RETURNING id"),
        {"u": u}).scalar()
    return u, cuenta


def _tx(c, u, cuenta, **kw):
    campos = {"u": u, "c": cuenta, "f": "2026-03-01", "i": "-10.00", "h": None, "o": None,
              "t": "gasto", "cat": None}
    campos.update(kw)
    return c.execute(text(
        "INSERT INTO transacciones (usuario_id, cuenta_id, categoria_id, fecha, importe, tipo, "
        "descripcion, origen, huella, ocurrencia) VALUES (:u,:c,:cat,:f,:i,:t,'x','manual',:h,:o)"),
        campos)


def test_restricciones_de_transacciones(bd):
    h1, h2 = "a" * 64, "b" * 64
    with bd.connect() as c:
        u, cuenta = _ids(c)
        c.commit()
    casos = [
        ({"i": "0"}, "importe cero"),
        ({"t": "otro"}, "tipo inválido"),
        ({"h": h1}, "huella sin ocurrencia"),
        ({"o": 1}, "ocurrencia sin huella"),
    ]
    for kw, _ in casos:
        with bd.connect() as c, pytest.raises(IntegrityError):
            _tx(c, u, cuenta, **kw)
    with bd.begin() as c:
        _tx(c, u, cuenta, h=h1, o=1)
        _tx(c, u, cuenta, h=h1, o=2)  # misma huella, otra ocurrencia
        _tx(c, u, cuenta, h=h2, o=1)
        _tx(c, u, cuenta)  # sin huella: varias permitidas
        _tx(c, u, cuenta)
    with bd.connect() as c, pytest.raises(IntegrityError):
        _tx(c, u, cuenta, h=h1, o=1)  # (cuenta, huella, ocurrencia) único


def test_fk_compuestas_impiden_cruzar_usuarios(bd):
    with bd.begin() as c:
        u1, cuenta1 = _ids(c)
        u2 = c.execute(text("INSERT INTO usuarios (nombre) VALUES ('B') RETURNING id")).scalar()
        cat2 = c.execute(text(
            "INSERT INTO categorias (usuario_id, nombre, naturaleza) VALUES (:u,'X','gasto') "
            "RETURNING id"), {"u": u2}).scalar()
    with bd.connect() as c, pytest.raises(IntegrityError):  # cuenta de otro usuario
        _tx(c, u2, cuenta1)
    with bd.connect() as c, pytest.raises(IntegrityError):  # categoría de otro usuario
        _tx(c, u1, cuenta1, cat=cat2)
    with bd.connect() as c, pytest.raises(IntegrityError):
        c.execute(text("INSERT INTO presupuestos (usuario_id,categoria_id,mes,importe) "
                       "VALUES (:u,:c,'2026-03-01',1)"), {"u": u1, "c": cat2})


def test_restricciones_varias(bd):
    with bd.begin() as c:
        u, cuenta = _ids(c)
        cat = c.execute(text("SELECT id FROM categorias WHERE naturaleza='gasto' LIMIT 1")).scalar()

    def falla(sql, **p):
        with bd.connect() as c, pytest.raises(IntegrityError):
            c.execute(text(sql), {"u": u, **p})

    falla("INSERT INTO cuentas (usuario_id,nombre,tipo,moneda) VALUES (:u,'M','ahorros','USD')")
    falla("INSERT INTO cuentas (usuario_id,nombre,tipo) VALUES (:u,'C','ahorros')")  # nombre único
    falla("INSERT INTO cuentas (usuario_id,nombre,tipo) VALUES (:u,'Z','plastico')")
    falla("INSERT INTO presupuestos (usuario_id,categoria_id,mes,importe) VALUES (:u,:c,'2026-03-15',1)", c=cat)
    falla("INSERT INTO presupuestos (usuario_id,categoria_id,mes,importe) VALUES (:u,:c,'2026-03-01',-1)", c=cat)
    falla("INSERT INTO categorias (usuario_id,nombre,naturaleza) VALUES (:u,'Vivienda','gasto')")
    with bd.begin() as c:
        c.execute(text("INSERT INTO presupuestos (usuario_id,categoria_id,mes,importe) "
                       "VALUES (:u,:c,'2026-03-01',5)"), {"u": u, "c": cat})
    falla("INSERT INTO presupuestos (usuario_id,categoria_id,mes,importe) VALUES (:u,:c,'2026-03-01',6)", c=cat)


def test_unico_parcial_de_archivo_confirmado(bd):
    with bd.begin() as c:
        u, cuenta = _ids(c)
        perfil = c.execute(text(
            "INSERT INTO perfiles_csv (usuario_id,nombre,version,configuracion) "
            "VALUES (:u,'p',1,'{}') RETURNING id"), {"u": u}).scalar()

    def imp(estado):
        c = bd.connect()
        try:
            c.execute(text(
                "INSERT INTO importaciones (usuario_id,cuenta_id,perfil_id,archivo_sha256,estado,"
                "expira_en) VALUES (:u,:c,:p,:s,:e, now())"),
                {"u": u, "c": cuenta, "p": perfil, "s": "f" * 64, "e": estado})
            c.commit()
        finally:
            c.close()

    imp("previa")
    imp("previa")
    imp("confirmada")
    imp("descartada")
    with pytest.raises(IntegrityError):
        imp("confirmada")


def test_trigger_actualizado_en(bd):
    with bd.begin() as c:
        u, cuenta = _ids(c)
        antes = c.execute(text("SELECT actualizado_en FROM cuentas WHERE id=:i"),
                          {"i": cuenta}).scalar()
    with bd.begin() as c:
        c.execute(text("UPDATE cuentas SET nombre='Otra' WHERE id=:i"), {"i": cuenta})
        despues = c.execute(text("SELECT actualizado_en FROM cuentas WHERE id=:i"),
                            {"i": cuenta}).scalar()
    assert despues > antes


def test_rol_de_aplicacion_sin_ddl(bd_principal):
    motor = create_engine(bd_principal["url_app"])
    with motor.connect() as c:
        c.execute(text("SELECT count(*) FROM usuarios"))
        c.execute(text("INSERT INTO usuarios (id, nombre) VALUES (:i,'dml')"), {"i": uuid.uuid4()})
        c.commit()
    for ddl in ("CREATE TABLE intruso (x int)", "DROP TABLE cuentas",
                "ALTER TABLE cuentas ADD COLUMN x int", "CREATE INDEX ix_x ON cuentas (nombre)",
                "DROP SCHEMA public CASCADE",
                "SELECT * FROM alembic_version"):
        with motor.connect() as c, pytest.raises((ProgrammingError, DBAPIError)):
            c.execute(text(ddl))
    motor.dispose()


def test_semilla_idempotente(limpia, motor_prop):
    from app.semilla import sembrar

    with motor_prop.begin() as c:
        sembrar(c)
        sembrar(c)
        assert c.execute(text("SELECT count(*) FROM usuarios")).scalar() == 1
        assert c.execute(text("SELECT count(*) FROM categorias")).scalar() == 12
