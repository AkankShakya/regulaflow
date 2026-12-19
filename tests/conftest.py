import os

import psycopg
import pytest
from psycopg.conninfo import make_conninfo

from regulaflow import db

TEST_DB = "regulaflow_test"


@pytest.fixture(scope="session")
def test_dsn():
    """A throwaway database, so tests never touch your development data."""
    admin_dsn = os.environ.get("REGULAFLOW_DSN", db.DEFAULT_DSN)
    try:
        admin = psycopg.connect(admin_dsn, autocommit=True, connect_timeout=3)
    except psycopg.OperationalError as e:
        pytest.skip(f"Postgres is not reachable: {e}")
    with admin:
        admin.execute(f"DROP DATABASE IF EXISTS {TEST_DB}")
        admin.execute(f"CREATE DATABASE {TEST_DB}")
    yield make_conninfo(admin_dsn, dbname=TEST_DB)
    with psycopg.connect(admin_dsn, autocommit=True) as admin:
        admin.execute(f"DROP DATABASE {TEST_DB}")


@pytest.fixture
def conn(test_dsn):
    with psycopg.connect(test_dsn) as c:
        db.reset(c)
        c.commit()
        yield c
        c.rollback()
