from alembic import context
from sqlalchemy import engine_from_config, pool

from app.core.config import get_settings

config = context.config
url = get_settings().postgres_url
if not url:
    raise RuntimeError("POSTGRES_URL is required for migrations")

if context.is_offline_mode():
    context.configure(url=url, target_metadata=None, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()
else:
    section = config.get_section(config.config_ini_section) or {}
    section["sqlalchemy.url"] = url
    engine = engine_from_config(section, prefix="sqlalchemy.", poolclass=pool.NullPool)
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=None)
        with context.begin_transaction():
            context.run_migrations()
    engine.dispose()
