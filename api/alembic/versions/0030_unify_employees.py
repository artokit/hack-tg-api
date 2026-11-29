import sqlalchemy as sa
from alembic import op


revision = "0030"
down_revision = "0029"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("LOCK TABLE one_c_employees IN ACCESS EXCLUSIVE MODE")
    op.alter_column("employees", "telegram_id", existing_type=sa.BigInteger(), nullable=True)
    op.add_column("employees", sa.Column("one_c_id", sa.Uuid(), nullable=True))
    op.add_column("employees", sa.Column("one_c_name", sa.String(255), nullable=True))
    op.create_index("ix_employees_one_c_id", "employees", ["one_c_id"], unique=True)
    op.create_check_constraint(
        "ck_employees_one_c_fields", "employees", "(one_c_id IS NULL) = (one_c_name IS NULL)"
    )
    op.create_check_constraint(
        "ck_employees_identity", "employees", "telegram_id IS NOT NULL OR one_c_id IS NOT NULL"
    )
    op.execute(
        "INSERT INTO employees (id, one_c_id, one_c_name) "
        "SELECT gen_random_uuid(), external_id, name FROM one_c_employees"
    )
    op.drop_table("one_c_employees")


def downgrade() -> None:
    op.execute("LOCK TABLE employees IN ACCESS EXCLUSIVE MODE")
    op.create_table(
        "one_c_employees",
        sa.Column("external_id", sa.Uuid(), primary_key=True),
        sa.Column("name", sa.String(255), nullable=False),
    )
    op.execute(
        "INSERT INTO one_c_employees (external_id, name) "
        "SELECT one_c_id, one_c_name FROM employees WHERE one_c_id IS NOT NULL"
    )
    op.execute("DELETE FROM employees WHERE telegram_id IS NULL")
    op.drop_constraint("ck_employees_identity", "employees", type_="check")
    op.drop_constraint("ck_employees_one_c_fields", "employees", type_="check")
    op.drop_index("ix_employees_one_c_id", table_name="employees")
    op.drop_column("employees", "one_c_name")
    op.drop_column("employees", "one_c_id")
    op.alter_column("employees", "telegram_id", existing_type=sa.BigInteger(), nullable=False)
