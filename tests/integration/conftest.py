"""Run only against the disposable P0 PostgreSQL database."""

import os
from uuid import uuid4

import pytest


@pytest.fixture
def decision_catalog():
    if os.environ.get("P0_RUN_LIVE_TESTS") != "1":
        pytest.skip("requires disposable PostgreSQL")
    import psycopg
    from sqlalchemy.engine import make_url

    from backend.ingestion.migrations import migrate

    url = os.environ["P0_TEST_DATABASE_URL"]
    parsed = make_url(url)
    assert parsed.username == "p0" and parsed.database == "p0source"
    assert (parsed.host == "127.0.0.1" and not parsed.query) or (
        parsed.host is None and set(parsed.query) == {"host"}
        and parsed.query["host"].startswith("/private/tmp/")
    )
    schema = f"test_decisions_{uuid4().hex}"
    dsn = parsed.set(drivername="postgresql").render_as_string(hide_password=False)
    with psycopg.connect(dsn, autocommit=True) as db:
        db.execute(f"CREATE SCHEMA {schema}")
        try:
            db.execute(f"SET search_path TO {schema}")
            scoped = parsed.update_query_dict({"options": f"-csearch_path={schema}"})
            migrate(scoped.render_as_string(hide_password=False))
            migrate(scoped.render_as_string(hide_password=False))
            yield db, scoped.render_as_string(hide_password=False)
        finally:
            db.execute(f"DROP SCHEMA {schema} CASCADE")
