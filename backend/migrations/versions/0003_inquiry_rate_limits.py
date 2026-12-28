"""Add database-backed public inquiry throttling."""
from alembic import op
import sqlalchemy as sa

revision = "0003_inquiry_rate_limits"
down_revision = "0002_login_attempts"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "inquiry_attempts",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("fingerprint", sa.String(length=64), nullable=False),
        sa.Column("attempted_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_inquiry_attempts_fingerprint", "inquiry_attempts", ["fingerprint"], unique=False)
    op.create_index("ix_inquiry_attempts_attempted_at", "inquiry_attempts", ["attempted_at"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_inquiry_attempts_attempted_at", table_name="inquiry_attempts")
    op.drop_index("ix_inquiry_attempts_fingerprint", table_name="inquiry_attempts")
    op.drop_table("inquiry_attempts")
