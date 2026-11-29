from alembic import op


revision = "0031"
down_revision = "0030"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_constraint("ck_employees_identity", "employees", type_="check")


def downgrade() -> None:
    op.create_check_constraint(
        "ck_employees_identity", "employees", "telegram_id IS NOT NULL OR one_c_id IS NOT NULL"
    )
