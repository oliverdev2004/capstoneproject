"""Add units and status to blood_request, split match status enum

Revision ID: 26bd8180d380
Revises: e214f9e4ac9d
Create Date: 2026-10-17 18:20:11.814743

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '26bd8180d380'
down_revision: Union[str, None] = 'e214f9e4ac9d'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

request_status = sa.Enum('OPEN', 'FULFILLED', 'CANCELLED', name='request_status')


def upgrade() -> None:
    request_status.create(op.get_bind(), checkfirst=True)

    op.add_column(
        'blood_requests',
        sa.Column('units', sa.Integer(), nullable=False, server_default='1'),
    )
    op.add_column(
        'blood_requests',
        sa.Column('status', request_status, nullable=False, server_default='OPEN'),
    )
    op.add_column('blood_requests', sa.Column('required_by', sa.Date(), nullable=True))
    op.create_index(
        op.f('ix_blood_requests_status'), 'blood_requests', ['status'], unique=False
    )

    # defaults were only needed to backfill existing rows
    op.alter_column('blood_requests', 'units', server_default=None)
    op.alter_column('blood_requests', 'status', server_default=None)


def downgrade() -> None:
    op.drop_index(op.f('ix_blood_requests_status'), table_name='blood_requests')
    op.drop_column('blood_requests', 'required_by')
    op.drop_column('blood_requests', 'status')
    op.drop_column('blood_requests', 'units')
    request_status.drop(op.get_bind(), checkfirst=True)