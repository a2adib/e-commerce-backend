"""Add stripe_payment_intent_id to orders and google_id to users

Revision ID: d8b2f9a4c102
Revises: c7a1d8e2f301
Create Date: 2026-12-03 21:52:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'd8b2f9a4c102'
down_revision: Union[str, None] = 'c7a1d8e2f301'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_tables = set(inspector.get_table_names())

    if 'orders' in existing_tables:
        order_cols = {c['name'] for c in inspector.get_columns('orders')}
        if 'stripe_payment_intent_id' not in order_cols:
            op.add_column(
                'orders',
                sa.Column('stripe_payment_intent_id', sa.String(length=255), nullable=True),
            )
            op.create_index(
                op.f('ix_orders_stripe_payment_intent_id'),
                'orders',
                ['stripe_payment_intent_id'],
                unique=False,
            )

    if 'users' in existing_tables:
        user_cols = {c['name'] for c in inspector.get_columns('users')}
        if 'google_id' not in user_cols:
            op.add_column(
                'users',
                sa.Column('google_id', sa.String(length=255), nullable=True),
            )
            op.create_index(
                op.f('ix_users_google_id'),
                'users',
                ['google_id'],
                unique=True,
            )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_tables = set(inspector.get_table_names())

    if 'users' in existing_tables:
        user_cols = {c['name'] for c in inspector.get_columns('users')}
        if 'google_id' in user_cols:
            op.drop_index(op.f('ix_users_google_id'), table_name='users')
            op.drop_column('users', 'google_id')

    if 'orders' in existing_tables:
        order_cols = {c['name'] for c in inspector.get_columns('orders')}
        if 'stripe_payment_intent_id' in order_cols:
            op.drop_index(op.f('ix_orders_stripe_payment_intent_id'), table_name='orders')
            op.drop_column('orders', 'stripe_payment_intent_id')
