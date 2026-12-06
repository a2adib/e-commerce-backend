import asyncio
import os
import sys
from logging.config import fileConfig

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import pool
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import async_engine_from_config
from alembic import context
from sqlmodel import SQLModel

from src.config import settings
from src.database import normalize_database_url

# Import all models so SQLModel.metadata is populated
from src.common.mixins import TimestampMixin, IDMixin, CommonFieldMixin
from src.auth.models import User
from src.categories.models import Category
from src.products.models import Product
from src.cart.models import Cart, CartItem
from src.wishlist.models import WishlistItem
from src.addresses.models import Address
from src.orders.models import Order, OrderItem, OrderStatusHistory
from src.home.models import HomePage
from src.settings.models import StoreSettings
from src.coupons.models import Coupon
from src.reviews.models import Review
from src.media.models import MediaAsset

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = SQLModel.metadata


def run_migrations_offline() -> None:
    url = settings.DATABASE_URL
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection: Connection) -> None:
    context.configure(connection=connection, target_metadata=target_metadata)

    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    db_url, connect_args = normalize_database_url(settings.DATABASE_URL, settings.DB_SSL_CA_CERT)
    configuration = config.get_section(config.config_ini_section, {})
    configuration["sqlalchemy.url"] = db_url
    connectable = async_engine_from_config(
        configuration,
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
        connect_args=connect_args,
    )

    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)

    await connectable.dispose()


def run_migrations_online() -> None:
    asyncio.run(run_async_migrations())


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()