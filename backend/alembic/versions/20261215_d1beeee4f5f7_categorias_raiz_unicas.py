"""categorias raiz unicas

Revision ID: d1beeee4f5f7
Revises: 86f0b0bc3dc1
Create Date: 2026-12-15 01:18:10.321040

"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "d1beeee4f5f7"
down_revision: str | Sequence[str] | None = "86f0b0bc3dc1"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.drop_constraint("uq_categories_parent_id_name", "categories", type_="unique")
    op.create_unique_constraint(
        "uq_categories_parent_id_name",
        "categories",
        ["parent_id", "name"],
        postgresql_nulls_not_distinct=True,
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint("uq_categories_parent_id_name", "categories", type_="unique")
    op.create_unique_constraint("uq_categories_parent_id_name", "categories", ["parent_id", "name"])
