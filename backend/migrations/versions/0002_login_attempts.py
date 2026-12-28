"""Add database-backed login throttling."""
from alembic import op
import sqlalchemy as sa

revision = "0002_login_attempts"
down_revision = "0001_initial_schema"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "login_attempts",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("fingerprint", sa.String(length=64), nullable=False),
        sa.Column("attempted_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_login_attempts_fingerprint", "login_attempts", ["fingerprint"], unique=False)
    op.create_index("ix_login_attempts_attempted_at", "login_attempts", ["attempted_at"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_login_attempts_attempted_at", table_name="login_attempts")
    op.drop_index("ix_login_attempts_fingerprint", table_name="login_attempts")
    op.drop_table("login_attempts")
