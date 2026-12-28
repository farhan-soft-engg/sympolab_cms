"""Create initial CMS database schema."""
from alembic import op
import sqlalchemy as sa

revision = "0001_initial_schema"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "cms_items",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("resource", sa.String(length=50), nullable=False),
        sa.Column("data", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_cms_items_id", "cms_items", ["id"], unique=False)
    op.create_index("ix_cms_items_resource", "cms_items", ["resource"], unique=False)

    op.create_table(
        "inquiries",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("email", sa.String(length=254), nullable=False),
        sa.Column("phone", sa.String(length=40), nullable=True),
        sa.Column("service", sa.String(length=160), nullable=False),
        sa.Column("project_details", sa.String(length=10000), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_inquiries_id", "inquiries", ["id"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_inquiries_id", table_name="inquiries")
    op.drop_table("inquiries")
    op.drop_index("ix_cms_items_resource", table_name="cms_items")
    op.drop_index("ix_cms_items_id", table_name="cms_items")
    op.drop_table("cms_items")
