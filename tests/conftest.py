import asyncio
import os

import pytest

os.environ.setdefault("META_APP_SECRET", "test-secret")
os.environ.setdefault("META_VERIFY_TOKEN", "test-verify")

DEMO_BUSINESS_ID = "00000000-0000-0000-0000-00000000b001"
DEMO_PHONE_NUMBER_ID = "111111111111111"


def _db_available() -> bool:
    try:
        import asyncpg

        async def probe() -> None:
            conn = await asyncpg.connect(
                os.environ.get("DATABASE_URL",
                               "postgresql://postgres:postgres@localhost:5432/munshi"),
                timeout=3,
            )
            await conn.close()

        asyncio.new_event_loop().run_until_complete(probe())
        return True
    except Exception:
        return False


DB_AVAILABLE = _db_available()

requires_db = pytest.mark.skipif(
    not DB_AVAILABLE, reason="DATABASE_URL not reachable (integration test)"
)


@pytest.fixture(autouse=True)
async def _reset_singleton_clients():
    """Global asyncpg/redis clients must not leak across pytest event loops."""
    yield
    try:
        from munshi_api.redis_client import close_redis

        await close_redis()
    except Exception:
        pass


@pytest.fixture
async def db_pool():
    from munshi_api import db

    pool = await db.get_pool()
    yield pool
    await db.close_pool()


@pytest.fixture
async def demo_business(db_pool):
    from munshi_api import db

    row = await db.fetchrow("select * from businesses where id = $1", DEMO_BUSINESS_ID)
    assert row is not None, "run supabase/seed.sql first"
    # clean transient state between tests
    await db.execute("delete from bookings where business_id = $1", DEMO_BUSINESS_ID)
    await db.execute("delete from waitlist where business_id = $1", DEMO_BUSINESS_ID)
    await db.execute(
        "delete from conversations where business_id = $1 and customer_id in "
        "(select id from customers where business_id = $1 and wa_phone like '+92300555%')",
        DEMO_BUSINESS_ID,
    )
    await db.execute(
        "delete from customers where business_id = $1 and wa_phone like '+92300555%'",
        DEMO_BUSINESS_ID,
    )
    return dict(row)
