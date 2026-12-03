"""Esquema completo del MVP (arquitectura §3).

Revision ID: 0001
Revises:
"""

from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

TABLAS_CON_ACTUALIZADO = [
    "usuarios", "cuentas", "categorias", "transacciones", "reglas_clasificacion",
    "presupuestos", "perfiles_csv", "importaciones", "importacion_filas", "resumenes",
    "consejos", "predicciones", "respuestas_ia", "consumo_ia",
]

BASE = """
id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
usuario_id uuid NOT NULL REFERENCES usuarios(id),
creado_en timestamptz NOT NULL DEFAULT now(),
actualizado_en timestamptz NOT NULL DEFAULT now(),
UNIQUE (usuario_id, id)
"""

SQL = f"""
CREATE FUNCTION fijar_actualizado_en() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN NEW.actualizado_en = now(); RETURN NEW; END $$;

CREATE TABLE usuarios (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  nombre varchar(80) NOT NULL,
  zona_horaria varchar(50) NOT NULL DEFAULT 'America/Bogota',
  palabras_ocultar text[] NOT NULL DEFAULT '{{}}',
  creado_en timestamptz NOT NULL DEFAULT now(),
  actualizado_en timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE cuentas (
  {BASE},
  nombre varchar(80) NOT NULL,
  tipo varchar(20) NOT NULL CHECK (tipo IN ('ahorros','corriente','tarjeta','efectivo','otra')),
  moneda char(3) NOT NULL DEFAULT 'COP' CHECK (moneda = 'COP'),
  activa boolean NOT NULL DEFAULT true,
  UNIQUE (usuario_id, nombre)
);

CREATE TABLE categorias (
  {BASE},
  nombre varchar(60) NOT NULL,
  naturaleza varchar(10) NOT NULL CHECK (naturaleza IN ('gasto','ingreso')),
  activa boolean NOT NULL DEFAULT true,
  UNIQUE (usuario_id, naturaleza, nombre)
);

CREATE TABLE reglas_clasificacion (
  {BASE},
  categoria_id uuid NOT NULL,
  naturaleza varchar(10) NOT NULL CHECK (naturaleza IN ('gasto','ingreso')),
  tipo_patron varchar(10) NOT NULL CHECK (tipo_patron IN ('exacto','prefijo','contiene')),
  patron varchar(160) NOT NULL,
  prioridad int NOT NULL DEFAULT 100,
  origen varchar(12) NOT NULL CHECK (origen IN ('usuario','correccion')),
  activa boolean NOT NULL DEFAULT true,
  FOREIGN KEY (usuario_id, categoria_id) REFERENCES categorias (usuario_id, id),
  UNIQUE (usuario_id, naturaleza, tipo_patron, patron)
);
CREATE INDEX ix_reglas_activa_prioridad ON reglas_clasificacion (usuario_id, activa, prioridad);

CREATE TABLE perfiles_csv (
  {BASE},
  nombre varchar(80) NOT NULL,
  version int NOT NULL CHECK (version >= 1),
  configuracion jsonb NOT NULL,
  activo boolean NOT NULL DEFAULT true,
  UNIQUE (usuario_id, nombre, version)
);

CREATE TABLE importaciones (
  {BASE},
  cuenta_id uuid NOT NULL,
  perfil_id uuid NOT NULL,
  archivo_sha256 char(64) NOT NULL,
  estado varchar(15) NOT NULL CHECK (estado IN ('previa','confirmada','descartada')),
  total int NOT NULL DEFAULT 0,
  nuevas int NOT NULL DEFAULT 0,
  duplicadas int NOT NULL DEFAULT 0,
  errores int NOT NULL DEFAULT 0,
  expira_en timestamptz NOT NULL,
  confirmada_en timestamptz,
  FOREIGN KEY (usuario_id, cuenta_id) REFERENCES cuentas (usuario_id, id),
  FOREIGN KEY (usuario_id, perfil_id) REFERENCES perfiles_csv (usuario_id, id)
);
CREATE UNIQUE INDEX ux_importaciones_archivo_confirmado
  ON importaciones (cuenta_id, archivo_sha256) WHERE estado = 'confirmada';
CREATE INDEX ix_importaciones_estado_expira ON importaciones (estado, expira_en);

CREATE TABLE transacciones (
  {BASE},
  cuenta_id uuid NOT NULL,
  categoria_id uuid,
  importacion_id uuid,
  fecha date NOT NULL,
  importe numeric(18,2) NOT NULL CHECK (importe <> 0),
  tipo varchar(15) NOT NULL CHECK (tipo IN ('gasto','ingreso','transferencia')),
  descripcion varchar(300) NOT NULL,
  comercio_normalizado varchar(160) NOT NULL DEFAULT '',
  origen varchar(10) NOT NULL CHECK (origen IN ('manual','csv')),
  origen_categoria varchar(10) NOT NULL DEFAULT 'ninguno'
    CHECK (origen_categoria IN ('manual','regla','ia','ninguno')),
  confianza numeric(4,3) CHECK (confianza BETWEEN 0 AND 1),
  regla_id uuid,
  categoria_sugerida_id uuid,
  confianza_sugerida numeric(4,3) CHECK (confianza_sugerida BETWEEN 0 AND 1),
  huella char(64),
  ocurrencia int CHECK (ocurrencia >= 1),
  anulada_en timestamptz,
  FOREIGN KEY (usuario_id, cuenta_id) REFERENCES cuentas (usuario_id, id),
  FOREIGN KEY (usuario_id, categoria_id) REFERENCES categorias (usuario_id, id),
  FOREIGN KEY (usuario_id, categoria_sugerida_id) REFERENCES categorias (usuario_id, id),
  FOREIGN KEY (usuario_id, regla_id) REFERENCES reglas_clasificacion (usuario_id, id),
  FOREIGN KEY (usuario_id, importacion_id) REFERENCES importaciones (usuario_id, id),
  CHECK ((huella IS NULL) = (ocurrencia IS NULL)),
  UNIQUE (cuenta_id, huella, ocurrencia)
);
CREATE INDEX ix_tx_usuario_fecha ON transacciones (usuario_id, fecha DESC, id);
CREATE INDEX ix_tx_usuario_categoria_fecha ON transacciones (usuario_id, categoria_id, fecha);
CREATE INDEX ix_tx_usuario_comercio ON transacciones (usuario_id, comercio_normalizado);
CREATE INDEX ix_tx_cuenta_fecha_importe ON transacciones (cuenta_id, fecha, importe);

CREATE TABLE importacion_filas (
  {BASE},
  importacion_id uuid NOT NULL,
  numero int NOT NULL,
  fecha date,
  importe numeric(18,2),
  tipo varchar(15) CHECK (tipo IN ('gasto','ingreso','transferencia')),
  descripcion varchar(300),
  huella char(64),
  ocurrencia int,
  estado varchar(20) NOT NULL CHECK (estado IN ('nueva','duplicada','posible_duplicada','error')),
  accion varchar(15) CHECK (accion IN ('importar','omitir','vincular')),
  transaccion_candidata_id uuid,
  enviar_ia boolean NOT NULL DEFAULT true,
  error_codigo varchar(40),
  FOREIGN KEY (usuario_id, importacion_id) REFERENCES importaciones (usuario_id, id)
    ON DELETE CASCADE,
  FOREIGN KEY (usuario_id, transaccion_candidata_id) REFERENCES transacciones (usuario_id, id),
  UNIQUE (importacion_id, numero)
);

CREATE TABLE presupuestos (
  {BASE},
  categoria_id uuid NOT NULL,
  mes date NOT NULL CHECK (EXTRACT(day FROM mes) = 1),
  importe numeric(18,2) NOT NULL CHECK (importe >= 0),
  FOREIGN KEY (usuario_id, categoria_id) REFERENCES categorias (usuario_id, id),
  UNIQUE (usuario_id, categoria_id, mes)
);

CREATE TABLE respuestas_ia (
  {BASE},
  proposito varchar(20) NOT NULL,
  clave char(64) NOT NULL,
  modelo varchar(60) NOT NULL,
  version_prompt varchar(20) NOT NULL,
  respuesta jsonb NOT NULL,
  UNIQUE (usuario_id, clave)
);

CREATE TABLE resumenes (
  {BASE},
  mes date NOT NULL CHECK (EXTRACT(day FROM mes) = 1),
  datos jsonb NOT NULL,
  datos_hash char(64) NOT NULL,
  plantilla text NOT NULL,
  texto text NOT NULL,
  origen varchar(10) NOT NULL CHECK (origen IN ('ia','plantilla')),
  respuesta_ia_id uuid,
  FOREIGN KEY (usuario_id, respuesta_ia_id) REFERENCES respuestas_ia (usuario_id, id),
  UNIQUE (usuario_id, mes)
);

CREATE TABLE consejos (
  {BASE},
  mes date NOT NULL CHECK (EXTRACT(day FROM mes) = 1),
  regla varchar(40) NOT NULL,
  clave varchar(160) NOT NULL,
  evidencia jsonb NOT NULL,
  evidencia_hash char(64) NOT NULL,
  texto text NOT NULL,
  origen varchar(10) NOT NULL CHECK (origen IN ('ia','plantilla')),
  estado varchar(12) NOT NULL DEFAULT 'activo' CHECK (estado IN ('activo','descartado','obsoleto')),
  respuesta_ia_id uuid,
  FOREIGN KEY (usuario_id, respuesta_ia_id) REFERENCES respuestas_ia (usuario_id, id),
  UNIQUE (usuario_id, mes, regla, clave)
);

CREATE TABLE predicciones (
  {BASE},
  mes date NOT NULL CHECK (EXTRACT(day FROM mes) = 1),
  categoria_id uuid,
  metodo varchar(30) NOT NULL,
  valor numeric(18,2),
  minimo numeric(18,2),
  maximo numeric(18,2),
  meses_historia int NOT NULL,
  advertencias jsonb NOT NULL DEFAULT '[]',
  mae_modelo numeric(18,2),
  mae_base numeric(18,2),
  datos_hash char(64) NOT NULL,
  FOREIGN KEY (usuario_id, categoria_id) REFERENCES categorias (usuario_id, id),
  UNIQUE NULLS NOT DISTINCT (usuario_id, mes, categoria_id)
);

CREATE TABLE consumo_ia_mensual (
  mes date PRIMARY KEY CHECK (EXTRACT(day FROM mes) = 1),
  reservado_usd numeric(12,8) NOT NULL DEFAULT 0 CHECK (reservado_usd >= 0),
  gastado_usd numeric(12,8) NOT NULL DEFAULT 0 CHECK (gastado_usd >= 0)
);

CREATE TABLE consumo_ia (
  {BASE},
  mes date NOT NULL REFERENCES consumo_ia_mensual (mes),
  proposito varchar(20) NOT NULL,
  modelo varchar(60) NOT NULL,
  version_prompt varchar(20) NOT NULL,
  estado varchar(12) NOT NULL CHECK (estado IN ('reservado','completado','fallido','incierto')),
  reserva_usd numeric(12,8) NOT NULL,
  costo_usd numeric(12,8),
  precio_entrada numeric(12,6) NOT NULL,
  precio_salida numeric(12,6) NOT NULL,
  tokens_entrada int,
  tokens_salida int,
  id_solicitud varchar(100),
  error_codigo varchar(40)
);
CREATE INDEX ix_consumo_usuario_mes ON consumo_ia (usuario_id, mes);
CREATE INDEX ix_consumo_estado_creado ON consumo_ia (estado, creado_en);
"""


def upgrade() -> None:
    op.execute(SQL)
    for tabla in TABLAS_CON_ACTUALIZADO:
        op.execute(
            f"CREATE TRIGGER tg_{tabla}_actualizado BEFORE UPDATE ON {tabla} "
            "FOR EACH ROW EXECUTE FUNCTION fijar_actualizado_en()"
        )


def downgrade() -> None:
    raise NotImplementedError("La migración inicial no se revierte; restaurar desde respaldo.")
