"""t5: plantilla del consejo, estado de IA del resumen, regla acotada e índice de consejos.

Revision ID: 0002
Revises: 0001
"""

from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
ALTER TABLE consejos ADD COLUMN plantilla text NOT NULL DEFAULT '';
ALTER TABLE consejos ADD CONSTRAINT ck_consejos_regla CHECK (
  regla IN ('exceso_categoria','presupuesto_superado','suscripcion','subida_recurrente'));
CREATE INDEX ix_consejos_usuario_mes_estado ON consejos (usuario_id, mes, estado);
ALTER TABLE resumenes ADD COLUMN ia_estado varchar(20)
  CHECK (ia_estado IN ('usada','cache','deshabilitada','tope_agotado','bloqueada',
                       'no_disponible','respuesta_invalida'));
""")


def downgrade() -> None:
    op.execute("""
DROP INDEX ix_consejos_usuario_mes_estado;
ALTER TABLE consejos DROP CONSTRAINT ck_consejos_regla;
ALTER TABLE consejos DROP COLUMN plantilla;
ALTER TABLE resumenes DROP COLUMN ia_estado;
""")
