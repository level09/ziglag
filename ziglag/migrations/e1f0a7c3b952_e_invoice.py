"""e-invoice"""

import sqlalchemy as sa
from alembic import op

revision = "e1f0a7c3b952"
down_revision = "8b66aaa47d56"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("business_settings") as batch_op:
        batch_op.add_column(sa.Column("postcode", sa.String(length=20), nullable=True))
        batch_op.add_column(sa.Column("city", sa.String(length=100), nullable=True))
        batch_op.add_column(sa.Column("country", sa.String(length=2), nullable=True))
        batch_op.add_column(sa.Column("iban", sa.String(length=34), nullable=True))
        batch_op.add_column(
            sa.Column(
                "e_invoice", sa.Boolean(), server_default=sa.false(), nullable=False
            )
        )
    with op.batch_alter_table("client") as batch_op:
        batch_op.add_column(sa.Column("postcode", sa.String(length=20), nullable=True))
        batch_op.add_column(sa.Column("city", sa.String(length=100), nullable=True))
        batch_op.add_column(sa.Column("country", sa.String(length=2), nullable=True))
    with op.batch_alter_table("invoice") as batch_op:
        batch_op.add_column(
            sa.Column(
                "e_invoice", sa.Boolean(), server_default=sa.false(), nullable=False
            )
        )
    with op.batch_alter_table("invoice_item") as batch_op:
        batch_op.add_column(
            sa.Column("unit", sa.String(length=3), server_default="C62", nullable=False)
        )


def downgrade() -> None:
    with op.batch_alter_table("invoice_item") as batch_op:
        batch_op.drop_column("unit")
    with op.batch_alter_table("invoice") as batch_op:
        batch_op.drop_column("e_invoice")
    with op.batch_alter_table("client") as batch_op:
        batch_op.drop_column("country")
        batch_op.drop_column("city")
        batch_op.drop_column("postcode")
    with op.batch_alter_table("business_settings") as batch_op:
        batch_op.drop_column("e_invoice")
        batch_op.drop_column("iban")
        batch_op.drop_column("country")
        batch_op.drop_column("city")
        batch_op.drop_column("postcode")
