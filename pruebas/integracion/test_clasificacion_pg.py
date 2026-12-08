"""Clasificación contra PostgreSQL real: bloqueos, revalidación, caché pagada, mes y plazos."""

import json
import threading
import time
from datetime import date
from decimal import Decimal
from uuid import UUID

import pytest
from sqlalchemy import text

from app.config import Config
from app.db import crear_fabrica, crear_motor
from app.modulos.ia.proveedor import ErrorProveedor, IAFalsa
from app.modulos.ia.servicio import ServicioIA
from pruebas.api.helpers_ia import aprobacion, categorias, clasificador, crear_tx, tx
from pruebas.conftest import hacer_cliente
from pruebas.integracion.test_importacion_pg import _concurrente
from pruebas.integracion.test_tope_pg import _estado, _maximo, _pedir

A = "/api/v1"


@pytest.fixture
def cuenta_ia(cliente_ia):
    return cliente_ia.post(f"{A}/cuentas", json={"nombre": "Principal", "tipo": "ahorros"}).json()


# ---------------------------------------------------------------- orden único de bloqueo


def _ronda(limpia, cuenta, cats, cliente_base, ronda, n=8):
    ids = [crear_tx(cliente_base, cuenta, f"Comercio R{ronda} {chr(65 + i)}{chr(66 + i)}Z",
                    fecha="2026-11-10")["id"] for i in range(n)]
    pendientes = [crear_tx(cliente_base, cuenta, f"Pendiente R{ronda} {chr(65 + i)}{chr(75 + i)}Q")["id"]
                  for i in range(n)]

    def corrige(i):
        def f(c):
            return c.patch(f"{A}/transacciones/{ids[i]}",
                           json={"categoria_id": cats["Alimentación" if i % 2 else "Transporte"]})
        return f

    def regla(c):
        return c.post(f"{A}/reglas", json={"categoria_id": cats["Ropa"], "tipo_patron": "prefijo",
                                           "patron": f"PENDIENTE R{ronda}"})

    def ejecuta(c):
        return c.post(f"{A}/clasificacion/ejecutar", json={"ids": pendientes + ids})

    return _concurrente(limpia, [corrige(i) for i in range(n)] + [regla, ejecuta, ejecuta])


def test_correcciones_reglas_y_ejecutar_concurrentes_no_se_interbloquean(
        limpia, cliente, cuenta, motor_prop):
    cats = categorias(cliente)
    # calienta las rutas (se construyen de forma perezosa y los routers se comparten)
    crear_tx(cliente, cuenta, "Calentar")
    cliente.post(f"{A}/clasificacion/ejecutar", json={"ids": [crear_tx(cliente, cuenta, "Otro")["id"]]})
    cliente.post(f"{A}/reglas", json={"categoria_id": cats["Salud"], "tipo_patron": "exacto", "patron": "ZZ"})
    inicio = time.time()
    for ronda in range(4):
        resultados = _ronda(limpia, cuenta, cats, cliente, ronda)
        estados = [r.status_code for r in resultados]
        assert all(e in (200, 201) for e in estados), (ronda, estados, [r.text for r in resultados
                                                                          if r.status_code >= 400])
    assert time.time() - inicio < 60
    with motor_prop.connect() as c:  # nada quedó bloqueado
        assert c.execute(text("SELECT count(*) FROM pg_locks WHERE locktype='advisory'")).scalar() == 0


# ------------------------------------------------------------- revalidación al aplicar


def _durante_la_llamada(ia_falsa, accion, mapa):
    responder = clasificador(mapa)

    def f(solicitud):
        accion()
        return responder(solicitud)

    ia_falsa.por_defecto = f


def _sql(motor_prop, sentencia, **par):
    with motor_prop.begin() as c:
        c.execute(text(sentencia), par)


CASOS = {
    "anulada": ("UPDATE transacciones SET anulada_en = now() WHERE descripcion = 'Tienda Rev'", None),
    "manual": ("UPDATE transacciones SET categoria_id = :salud, origen_categoria = 'manual', confianza = 1 "
               "WHERE descripcion = 'Tienda Rev'", "salud"),
    "tipo_distinto": ("UPDATE transacciones SET tipo = 'ingreso', importe = abs(importe) "
                      "WHERE descripcion = 'Tienda Rev'", None),
    "descripcion_distinta": ("UPDATE transacciones SET descripcion = 'Otra Cosa Distinta', "
                             "comercio_normalizado = 'OTRA COSA DISTINTA' WHERE descripcion = 'Tienda Rev'",
                             None),
    "categoria_inactiva": ("UPDATE categorias SET activa = false WHERE nombre = 'Alimentación'", None),
    "categoria_cambia_de_naturaleza": ("UPDATE categorias SET naturaleza = 'ingreso' "
                                       "WHERE nombre = 'Alimentación'", None),
    "regla_nueva_gana": ("INSERT INTO reglas_clasificacion (usuario_id, categoria_id, naturaleza, tipo_patron, "
                         "patron, origen) SELECT usuario_id, id, 'gasto', 'contiene', 'TIENDA REV', 'usuario' "
                         "FROM categorias WHERE nombre = 'Salud'", "salud_regla"),
}


@pytest.mark.parametrize("caso", list(CASOS))
def test_la_respuesta_se_revalida_bajo_bloqueo(cliente_ia, cuenta_ia, ia_falsa, motor_prop, caso):
    c = cliente_ia
    cats = categorias(c)
    t = crear_tx(c, cuenta_ia, "Tienda Rev")["id"]
    aprob = aprobacion(c, [t])
    sentencia, esperado = CASOS[caso]
    _durante_la_llamada(ia_falsa, lambda: _sql(motor_prop, sentencia, salud=UUID(cats["Salud"])),
                        {"TIENDA REV": ("Alimentación", "alta")})
    r = c.post(f"{A}/clasificacion/ejecutar", json={"ids": [t], "usar_ia": True, **aprob})
    assert r.status_code == 200 and r.json()["textos_enviados"] == 1      # se envió y se pagó
    with motor_prop.connect() as con:
        fila = con.execute(text("SELECT categoria_id, origen_categoria, anulada_en, tipo "
                                "FROM transacciones")).one()
    assert fila.origen_categoria != "ia", caso                              # la IA no se aplicó
    if caso == "regla_nueva_gana":
        assert (str(fila.categoria_id), fila.origen_categoria) == (cats["Salud"], "regla")
        assert r.json()["por_regla"] == 1 and r.json()["por_ia"] == 0
    elif esperado == "salud":
        assert str(fila.categoria_id) == cats["Salud"] and fila.origen_categoria == "manual"
    else:
        assert fila.categoria_id is None, caso
    assert _estado(motor_prop)[1] > 0                                       # el consumo quedó
    with motor_prop.connect() as con:                                       # y la respuesta, guardada
        assert con.execute(text("SELECT count(*) FROM respuestas_ia")).scalar() == 1


def test_sin_cambios_la_respuesta_si_se_aplica(cliente_ia, cuenta_ia, ia_falsa):
    c = cliente_ia
    cats = categorias(c)
    t = crear_tx(c, cuenta_ia, "Tienda Rev")["id"]
    ia_falsa.por_defecto = clasificador({"TIENDA REV": ("Alimentación", "alta")})
    aprob = aprobacion(c, [t])
    assert c.post(f"{A}/clasificacion/ejecutar", json={"ids": [t], "usar_ia": True, **aprob}
                  ).json()["por_ia"] == 1
    assert tx(c, t)["categoria_id"] == cats["Alimentación"]


# ----------------------------------------------- respuesta pagada que falla al aplicarse


def test_la_cache_queda_guardada_antes_de_aplicar(cliente_ia, cuenta_ia, ia_falsa, motor_prop, monkeypatch):
    from app.modulos.clasificacion import servicio

    c = cliente_ia
    cats = categorias(c)
    t = crear_tx(c, cuenta_ia, "Tienda Pagada")["id"]
    ia_falsa.por_defecto = clasificador({"TIENDA PAGADA": ("Ropa", "alta")})
    aprob = aprobacion(c, [t])
    original = servicio._aplicar_grupo

    def falla(*a, **k):
        raise RuntimeError("boom")

    monkeypatch.setattr(servicio, "_aplicar_grupo", falla)
    r = c.post(f"{A}/clasificacion/ejecutar", json={"ids": [t], "usar_ia": True, **aprob})
    assert r.status_code == 500 and len(ia_falsa.solicitudes) == 1
    gastado = _estado(motor_prop)[1]
    assert gastado > 0 and tx(c, t)["categoria_id"] is None
    monkeypatch.setattr(servicio, "_aplicar_grupo", original)
    r = c.post(f"{A}/clasificacion/ejecutar", json={"ids": [t], "usar_ia": True, **aprob})
    assert r.json()["por_cache"] == 1 and r.json()["ia_estado"] == "cache"
    assert len(ia_falsa.solicitudes) == 1 and _estado(motor_prop)[1] == gastado    # no se paga otra vez
    assert tx(c, t)["categoria_id"] == cats["Ropa"]


# ------------------------------------------------------------- cambio de mes y plazos


def _servicio(bd, proveedor, mes=None, **extra) -> ServicioIA:
    config = Config(database_url=bd["url_app"], ia_habilitada=True, **extra)
    kw = {"mes": mes} if mes else {}
    return ServicioIA(crear_fabrica(crear_motor(config.database_url)), config, proveedor,
                      dormir=lambda s: None, **kw)


def test_cambio_de_mes_entre_reserva_y_conciliacion(limpia, motor_prop):
    reloj = {"mes": date(2026, 12, 1)}

    def cambia_de_mes(s):
        reloj["mes"] = date(2027, 1, 1)          # medianoche en mitad de la llamada
        return "{}"

    ia = _servicio(limpia, IAFalsa(por_defecto=cambia_de_mes), mes=lambda: reloj["mes"])
    assert _pedir(ia).estado == "usada"
    with motor_prop.connect() as c:
        meses = {f[0]: (f[1], f[2]) for f in c.execute(text(
            "SELECT mes, reservado_usd, gastado_usd FROM consumo_ia_mensual"))}
        consumo = c.execute(text("SELECT mes, estado FROM consumo_ia")).one()
    # el costo y la liberación van al mes de la RESERVA (por fecha de reserva, §9)
    assert meses == {date(2026, 12, 1): (0, Decimal("0.00020000"))}
    assert (consumo.mes, consumo.estado) == (date(2026, 12, 1), "completado")
    assert _pedir(ia).estado == "usada"          # y lo siguiente cuenta en el mes nuevo
    with motor_prop.connect() as c:
        assert c.execute(text("SELECT gastado_usd FROM consumo_ia_mensual WHERE mes = '2027-01-01'")
                         ).scalar_one() == Decimal("0.00020000")


def test_el_plazo_total_corta_el_reintento_y_acota_cada_llamada(limpia, motor_prop):
    lenta = IAFalsa(latencia=1.0, por_defecto=lambda s: ErrorProveedor("servidor", seguro=True,
                                                                       reintentable=True))
    ia = _servicio(limpia, lenta, ia_timeout_total_segundos=1.5)
    inicio = time.monotonic()
    assert _pedir(ia).estado == "no_disponible"
    assert len(lenta.solicitudes) == 1                      # no quedó plazo para el reintento
    assert lenta.solicitudes[0].timeout <= 1.5 and time.monotonic() - inicio < 5

    rapida = IAFalsa(por_defecto=lambda s: ErrorProveedor("limite_tasa", seguro=True, reintentable=True))
    ia2 = _servicio(limpia, rapida, ia_timeout_total_segundos=60, ia_timeout_segundos=30)
    assert _pedir(ia2).estado == "no_disponible"
    primera, segunda = rapida.solicitudes
    assert primera.timeout == 30 and segunda.timeout <= 60 and segunda.timeout > 0


def test_plazos_totales_siempre_muy_por_debajo_de_la_recuperacion():
    defecto = Config(database_url="postgresql+psycopg://x/y")
    # llamada + espera + reintento nunca pasan de 75 s; la recuperación es a los 600 s
    assert defecto.ia_timeout_total_segundos <= defecto.ia_reserva_vieja_minutos * 60 / 4
    assert 2 * defecto.ia_timeout_segundos + defecto.ia_espera_reintento_segundos < \
        defecto.ia_reserva_vieja_minutos * 60 / 4 + 1
    for malo in ({"ia_timeout_total_segundos": 151}, {"ia_timeout_total_segundos": 0},
                 {"ia_timeout_total_segundos": 40, "ia_reserva_vieja_minutos": 2},
                 {"ia_timeout_segundos": 0}):
        with pytest.raises(ValueError):
            Config(database_url="postgresql+psycopg://x/y", **malo)


def test_una_reserva_viva_no_se_recupera_durante_una_llamada_lenta(limpia, motor_prop):
    espera = threading.Event()
    falsa = IAFalsa(espera=espera, por_defecto=lambda s: "{}")
    ia = _servicio(limpia, falsa)
    hilo = threading.Thread(target=lambda: _pedir(ia))
    hilo.start()
    assert falsa.entro.wait(10)
    assert ia.tope.recuperar_viejas() == 0                 # la reserva en vuelo es reciente
    assert _estado(motor_prop)[0] == _maximo()
    espera.set()
    hilo.join(10)
    assert _estado(motor_prop) == (0, Decimal("0.00020000"))


def test_json_de_solicitud_sin_campos_de_usuario():
    """Sanidad: la solicitud real que arma el servicio no contiene nada fuera de lo aprobado."""
    from app.modulos.ia import prompts

    cuerpo = json.loads(prompts.a_json(prompts.entrada_clasificacion("gasto", {"C1": "Ropa"}, {"T1": "X"})))
    assert set(cuerpo) == {"naturaleza", "categorias", "items"}


# ---------------------------------------------- revalidación antes de CADA lote y reintento


def _textos_25(c, cuenta):
    desc = [f"ALFA {chr(65 + i)}{chr(75 + i)}" for i in range(20)] + \
           [f"ZETA PEDRO {chr(65 + i)}{chr(70 + i)}" for i in range(5)]
    return [crear_tx(c, cuenta, d)["id"] for d in desc]


def test_el_lote_2_relee_las_palabras_ocultas_y_no_envia_lo_que_dejo_de_coincidir(
        cliente_ia, cuenta_ia, ia_falsa, motor_prop):
    c = cliente_ia
    ids = _textos_25(c, cuenta_ia)
    aprob = aprobacion(c, ids)
    assert len(aprob["textos"]) == 25
    responder = clasificador({})
    ocultado = []

    def lote_1(solicitud):
        if not ocultado:  # el usuario oculta «pedro» mientras el lote 1 está en vuelo
            ocultado.append(1)
            _sql(motor_prop, "UPDATE usuarios SET palabras_ocultar = ARRAY['pedro']")
        return responder(solicitud)

    ia_falsa.por_defecto = lote_1
    r = c.post(f"{A}/clasificacion/ejecutar", json={"ids": ids, "usar_ia": True, **aprob}).json()
    assert len(ia_falsa.solicitudes) == 1                    # el lote 2 no salió
    enviado = [i["texto"] for s in ia_falsa.solicitudes for i in json.loads(s.usuario)["items"]]
    assert not any("PEDRO" in t for t in enviado)
    assert r["textos_enviados"] == 20 and r["textos_omitidos"] == 5


def test_el_reintento_vuelve_a_comprobar_y_no_reenvia_un_texto_ya_oculto(
        cliente_ia, cuenta_ia, ia_falsa, motor_prop):
    c = cliente_ia
    t = crear_tx(c, cuenta_ia, "Tienda Pedro Sol")["id"]
    aprob = aprobacion(c, [t])

    def primera(solicitud):
        _sql(motor_prop, "UPDATE usuarios SET palabras_ocultar = ARRAY['pedro']")   # durante el envío 1
        return ErrorProveedor("limite_tasa", seguro=True, reintentable=True)

    ia_falsa.respuestas = [primera]
    ia_falsa.por_defecto = clasificador({})
    r = c.post(f"{A}/clasificacion/ejecutar", json={"ids": [t], "usar_ia": True, **aprob}).json()
    assert len(ia_falsa.solicitudes) == 1            # el reintento no salió
    assert r["ia_estado"] == "no_disponible"


def test_plazo_maximo_de_toda_la_operacion_de_varios_lotes(limpia, ia_falsa, motor_prop):
    ia_falsa.latencia = 1.0
    ia_falsa.por_defecto = clasificador({})
    c = hacer_cliente(limpia, proveedor_ia=ia_falsa, ia_habilitada=True, ia_timeout_operacion_segundos=1.5)
    try:
        cu = c.post(f"{A}/cuentas", json={"nombre": "P", "tipo": "ahorros"}).json()
        ids = [crear_tx(c, cu, f"ALFA {chr(65 + i)}{chr(75 + i)}", fecha="2026-11-10")["id"]
               for i in range(25)]
        aprob = aprobacion(c, ids)
        inicio = time.monotonic()
        r = c.post(f"{A}/clasificacion/ejecutar", json={"ids": ids, "usar_ia": True, **aprob}).json()
        assert time.monotonic() - inicio < 4
        assert len(ia_falsa.solicitudes) == 1                  # al agotarse el plazo, deja de enviar
        assert r["ia_estado"] == "no_disponible" and r["textos_enviados"] == 20
        assert r["sin_categoria"] == 25 and r["por_ia"] == 0   # clasificador({}) no asigna
        assert _estado(motor_prop)[0] == 0                     # y no quedan reservas abiertas
    finally:
        c.__exit__(None, None, None)


def test_config_acota_el_plazo_de_la_operacion():
    for malo in (0, -1, 3601):
        with pytest.raises(ValueError):
            Config(database_url="postgresql+psycopg://x/y", ia_timeout_operacion_segundos=malo)
    assert Config(database_url="postgresql+psycopg://x/y").ia_timeout_operacion_segundos == 180


# ------------------------------------------- el bloqueo va ANTES que las filas (SQL real)


def _orden_correcto(sentencias: list[str]) -> bool:
    """En cada transacción que bloquea filas de clasificación, el bloqueo por usuario va primero."""
    for tx_sql in _por_transaccion(sentencias):
        filas = [i for i, q in enumerate(tx_sql) if "FOR UPDATE" in q]
        bloqueo = [i for i, q in enumerate(tx_sql) if "pg_advisory_xact_lock" in q]
        if filas and (not bloqueo or bloqueo[0] > filas[0]):
            return False
    return True


def _por_transaccion(sentencias):
    actual = []
    for q in sentencias:
        if q in ("BEGIN", "COMMIT", "ROLLBACK"):
            if q == "BEGIN":
                actual = []
            else:
                yield actual
            continue
        actual.append(q)


def _capturar_sql(cliente):
    from sqlalchemy import event

    motor = cliente.app.state.fabrica.kw["bind"]
    sentencias: list[str] = []

    def alguardar(conn, cursor, statement, parameters, context, executemany):
        sentencias.append(statement)

    marcas = {"begin": lambda conn: sentencias.append("BEGIN"),
              "commit": lambda conn: sentencias.append("COMMIT"),
              "rollback": lambda conn: sentencias.append("ROLLBACK")}
    event.listen(motor, "before_cursor_execute", alguardar)
    for nombre, f in marcas.items():
        event.listen(motor, nombre, f)

    def quitar():
        event.remove(motor, "before_cursor_execute", alguardar)
        for nombre, f in marcas.items():
            event.remove(motor, nombre, f)

    return motor, sentencias, quitar


def _operaciones(cliente, cuenta):
    cats = categorias(cliente)
    t1 = crear_tx(cliente, cuenta, "Orden Uno")["id"]
    t2 = crear_tx(cliente, cuenta, "Orden Dos", fecha="2026-11-11")["id"]
    return [
        lambda: cliente.patch(f"{A}/transacciones/{t1}", json={"categoria_id": cats["Ropa"]}),
        lambda: cliente.post(f"{A}/reglas", json={"categoria_id": cats["Salud"],
                                                 "tipo_patron": "exacto", "patron": "XY"}),
        lambda: cliente.post(f"{A}/clasificacion/ejecutar", json={"ids": [t2]}),
        lambda: cliente.post(f"{A}/clasificacion/ejecutar", json={"ids": [t2], "reclasificar": True}),
    ]


def test_el_bloqueo_por_usuario_precede_a_los_bloqueos_de_filas(cliente, cuenta):
    motor, sentencias, quitar = _capturar_sql(cliente)
    try:
        for operacion in _operaciones(cliente, cuenta):
            sentencias.clear()
            assert operacion().status_code in (200, 201)
            assert any("pg_advisory_xact_lock" in q for q in sentencias)
            assert any("FOR UPDATE" in q for q in sentencias)
            assert _orden_correcto(sentencias), sentencias
    finally:
        quitar()


def test_la_comprobacion_de_orden_falla_sin_el_arreglo(cliente, cuenta, monkeypatch):
    """Sin el bloqueo previo (o con el bloqueo después de las filas) la misma comprobación falla."""
    from app.modulos.clasificacion import servicio

    assert not _orden_correcto(["BEGIN", "SELECT * FROM transacciones FOR UPDATE",
                                "SELECT pg_advisory_xact_lock(1)", "COMMIT"])
    assert _orden_correcto(["BEGIN", "SELECT pg_advisory_xact_lock(1)",
                            "SELECT * FROM transacciones FOR UPDATE", "COMMIT"])
    original = servicio.bloquear_usuario
    monkeypatch.setattr(servicio, "bloquear_usuario", lambda s, u: None)    # «antes del arreglo»
    motor, sentencias, quitar = _capturar_sql(cliente)
    try:
        operacion = _operaciones(cliente, cuenta)[0]
        sentencias.clear()
        assert operacion().status_code == 200
        assert not _orden_correcto(sentencias)
        # y con un bloqueo tardío (después de tocar las filas) también falla
        def tardio(s, u):
            s.execute(text("SELECT id FROM transacciones WHERE usuario_id = :u FOR UPDATE"), {"u": u})
            original(s, u)
        monkeypatch.setattr(servicio, "bloquear_usuario", tardio)
        sentencias.clear()
        assert _operaciones(cliente, cuenta)[1]().status_code == 201
        assert not _orden_correcto(sentencias)
    finally:
        quitar()
