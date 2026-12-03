"""Sync StoreSettings delivery_charge and missing feature tables

Revision ID: c7a1d8e2f301
Revises: 56b576c1c650
Create Date: 2026-12-03 16:08:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c7a1d8e2f301'
down_revision: Union[str, None] = '56b576c1c650'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_tables = set(inspector.get_table_names())

    if 'store_settings' not in existing_tables:
        op.create_table(
            'store_settings',
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('public_id', sa.String(length=11), nullable=False),
            sa.Column('created_at', sa.DateTime(), server_default=sa.text('now()'), nullable=False),
            sa.Column('updated_at', sa.DateTime(), server_default=sa.text('now()'), nullable=False),
            sa.Column('brand_name', sa.String(), nullable=False),
            sa.Column('logo_url', sa.String(), nullable=True),
            sa.Column('delivery_charge', sa.Float(), server_default='50.0', nullable=False),
            sa.PrimaryKeyConstraint('id'),
        )
        op.create_index(op.f('ix_store_settings_public_id'), 'store_settings', ['public_id'], unique=True)
    else:
        cols = {c['name'] for c in inspector.get_columns('store_settings')}
        if 'delivery_charge' not in cols:
            op.add_column(
                'store_settings',
                sa.Column('delivery_charge', sa.Float(), server_default='50.0', nullable=False),
            )

    if 'coupons' not in existing_tables:
        op.create_table(
            'coupons',
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('public_id', sa.String(length=11), nullable=False),
            sa.Column('created_at', sa.DateTime(), server_default=sa.text('now()'), nullable=False),
            sa.Column('updated_at', sa.DateTime(), server_default=sa.text('now()'), nullable=False),
            sa.Column('is_active', sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column('code', sa.String(length=50), nullable=False),
            sa.Column('discount_type', sa.String(length=20), nullable=False),
            sa.Column('discount_value', sa.Float(), nullable=False),
            sa.Column('min_order_amount', sa.Float(), nullable=False),
            sa.Column('max_discount_amount', sa.Float(), nullable=True),
            sa.Column('usage_limit', sa.Integer(), nullable=True),
            sa.Column('used_count', sa.Integer(), nullable=False),
            sa.Column('valid_until', sa.DateTime(), nullable=True),
            sa.Column('description', sa.String(length=255), nullable=True),
            sa.PrimaryKeyConstraint('id'),
        )
        op.create_index(op.f('ix_coupons_public_id'), 'coupons', ['public_id'], unique=True)
        op.create_index(op.f('ix_coupons_code'), 'coupons', ['code'], unique=True)
        op.create_index(op.f('ix_coupons_is_active'), 'coupons', ['is_active'], unique=False)

    if 'reviews' not in existing_tables:
        op.create_table(
            'reviews',
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('public_id', sa.String(length=11), nullable=False),
            sa.Column('created_at', sa.DateTime(), server_default=sa.text('now()'), nullable=False),
            sa.Column('updated_at', sa.DateTime(), server_default=sa.text('now()'), nullable=False),
            sa.Column('is_active', sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column('product_id', sa.Integer(), nullable=False),
            sa.Column('user_id', sa.Integer(), nullable=False),
            sa.Column('rating', sa.Integer(), nullable=False),
            sa.Column('title', sa.String(length=150), nullable=True),
            sa.Column('comment', sa.String(length=2000), nullable=False),
            sa.Column('is_verified_purchase', sa.Boolean(), nullable=False),
            sa.ForeignKeyConstraint(['product_id'], ['products.id']),
            sa.ForeignKeyConstraint(['user_id'], ['users.id']),
            sa.PrimaryKeyConstraint('id'),
        )
        op.create_index(op.f('ix_reviews_public_id'), 'reviews', ['public_id'], unique=True)
        op.create_index(op.f('ix_reviews_product_id'), 'reviews', ['product_id'], unique=False)
        op.create_index(op.f('ix_reviews_user_id'), 'reviews', ['user_id'], unique=False)
        op.create_index(op.f('ix_reviews_is_active'), 'reviews', ['is_active'], unique=False)

    if 'orders' in existing_tables:
        order_cols = {c['name'] for c in inspector.get_columns('orders')}
        if 'coupon_code' not in order_cols:
            op.add_column('orders', sa.Column('coupon_code', sa.String(length=50), nullable=True))

    if 'media_assets' not in existing_tables:
        op.create_table(
            'media_assets',
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('public_id', sa.String(length=11), nullable=False),
            sa.Column('created_at', sa.DateTime(), server_default=sa.text('now()'), nullable=False),
            sa.Column('updated_at', sa.DateTime(), server_default=sa.text('now()'), nullable=False),
            sa.Column('is_active', sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column('filename', sa.String(length=512), nullable=False),
            sa.Column('url', sa.String(length=1024), nullable=False),
            sa.Column('mime_type', sa.String(length=128), nullable=False),
            sa.Column('size_bytes', sa.Integer(), nullable=False),
            sa.Column('uploaded_by', sa.Integer(), nullable=True),
            sa.ForeignKeyConstraint(['uploaded_by'], ['users.id']),
            sa.PrimaryKeyConstraint('id'),
        )
        op.create_index(op.f('ix_media_assets_public_id'), 'media_assets', ['public_id'], unique=True)
        op.create_index(op.f('ix_media_assets_url'), 'media_assets', ['url'], unique=True)
        op.create_index(op.f('ix_media_assets_is_active'), 'media_assets', ['is_active'], unique=False)


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_tables = set(inspector.get_table_names())

    if 'store_settings' in existing_tables:
        cols = {c['name'] for c in inspector.get_columns('store_settings')}
        if 'delivery_charge' in cols:
            op.drop_column('store_settings', 'delivery_charge')
