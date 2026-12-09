"""t6: ámbito y detalle de las predicciones, y restricciones de coherencia.

El total usa `categoria_id` nulo y «Sin categoría» no puede compartir ese valor: `ambito` los
distingue (`total`, `categoria`, `sin_categoria`) y entra en la clave única.

Revision ID: 0003
Revises: 0002
"""

from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
ALTER TABLE predicciones ADD COLUMN ambito varchar(15) NOT NULL DEFAULT 'categoria';
UPDATE predicciones SET ambito = 'total' WHERE categoria_id IS NULL;
ALTER TABLE predicciones ALTER COLUMN ambito DROP DEFAULT;
ALTER TABLE predicciones ADD COLUMN detalle jsonb NOT NULL DEFAULT '{}';
ALTER TABLE predicciones ADD CONSTRAINT ck_predicciones_ambito CHECK (
  ambito IN ('total','categoria','sin_categoria') AND ((ambito = 'categoria') = (categoria_id IS NOT NULL)));
ALTER TABLE predicciones ADD CONSTRAINT ck_predicciones_cifras CHECK (
  meses_historia BETWEEN 0 AND 24
  AND (valor IS NULL OR valor >= 0) AND (minimo IS NULL OR minimo >= 0)
  AND (mae_modelo IS NULL OR mae_modelo >= 0) AND (mae_base IS NULL OR mae_base >= 0)
  AND (minimo IS NULL OR valor IS NULL OR minimo <= valor)
  AND (maximo IS NULL OR valor IS NULL OR valor <= maximo));
ALTER TABLE predicciones DROP CONSTRAINT predicciones_usuario_id_mes_categoria_id_key;
ALTER TABLE predicciones ADD CONSTRAINT uq_predicciones_ambito
  UNIQUE NULLS NOT DISTINCT (usuario_id, mes, ambito, categoria_id);
""")


def downgrade() -> None:
    op.execute("""
DELETE FROM predicciones WHERE ambito = 'sin_categoria';
ALTER TABLE predicciones DROP CONSTRAINT uq_predicciones_ambito;
ALTER TABLE predicciones ADD CONSTRAINT predicciones_usuario_id_mes_categoria_id_key
  UNIQUE NULLS NOT DISTINCT (usuario_id, mes, categoria_id);
ALTER TABLE predicciones DROP CONSTRAINT ck_predicciones_cifras;
ALTER TABLE predicciones DROP CONSTRAINT ck_predicciones_ambito;
ALTER TABLE predicciones DROP COLUMN detalle;
ALTER TABLE predicciones DROP COLUMN ambito;
""")
