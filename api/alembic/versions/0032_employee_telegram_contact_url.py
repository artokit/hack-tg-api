import sqlalchemy as sa
from alembic import op


revision = "0032"
down_revision = "0031"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("employees", sa.Column("telegram_contact_url", sa.String(45), nullable=True))


def downgrade() -> None:
    op.drop_column("employees", "telegram_contact_url")
