import pytest

from companion.config import load_entry
from companion.store import Store


@pytest.mark.asyncio
async def test_real_mcp_concurrency_and_result_contracts():
    import os
    report = await load_entry("benchmark").run(Store(os.environ["TEST_DATABASE_URL"]), requests=4, concurrency=2)
    assert report["status"] == "passed"
    assert report["requests"] == 4
    assert report["concurrency"] == 2
    assert report["p95_ms"] >= 0
    assert report["transport"] == "actual official SDK stdio sessions"


@pytest.mark.asyncio
async def test_load_parameters_cannot_create_unbounded_work():
    with pytest.raises(ValueError):
        await load_entry("benchmark").run(None, requests=1000000, concurrency=1000)