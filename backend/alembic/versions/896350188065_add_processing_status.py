"""add_processing_status

Revision ID: 896350188065
Revises: 6b1187104c86
Create Date: 2026-04-26 13:45:28.792286

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '896350188065'
down_revision: Union[str, Sequence[str], None] = '6b1187104c86'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_new_enum = sa.Enum('pending', 'processing', 'complete', 'failed', name='status_enum')
_old_enum = sa.Enum('pending', 'complete', 'failed', name='status_enum')


def upgrade() -> None:
    # SQLite does not support ALTER COLUMN; use batch migration to rebuild the table.
    with op.batch_alter_table('ingested_documents') as batch_op:
        batch_op.alter_column(
            'status',
            existing_type=_old_enum,
            type_=_new_enum,
            existing_nullable=False,
        )


def downgrade() -> None:
    with op.batch_alter_table('ingested_documents') as batch_op:
        batch_op.alter_column(
            'status',
            existing_type=_new_enum,
            type_=_old_enum,
            existing_nullable=False,
        )
