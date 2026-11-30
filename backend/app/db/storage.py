from collections.abc import Iterator
from contextlib import contextmanager

import duckdb
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError


@contextmanager
def analytical_connection(path: str) -> Iterator[duckdb.DuckDBPyConnection]:
    connection = duckdb.connect(path, read_only=path != ":memory:")
    try:
        connection.execute("SET enable_external_access = false")
        yield connection
    finally:
        connection.close()


def connectivity_query(path: str, value: int = 1) -> int:
    # Only a server-owned query is permitted; no client-supplied SQL interface exists.
    with analytical_connection(path) as connection:
        return connection.execute("SELECT ? + 1", [value]).fetchone()[0]


def make_metadata_engine(url: str) -> Engine | None:
    return (
        create_engine(url, pool_pre_ping=True, connect_args={"connect_timeout": 3}) if url else None
    )


def postgres_ready(engine: Engine | None) -> bool:
    if engine is None:
        return False
    try:
        with engine.connect() as connection:
            return connection.execute(text("SELECT 1")).scalar_one() == 1
    except SQLAlchemyError:
        return False
