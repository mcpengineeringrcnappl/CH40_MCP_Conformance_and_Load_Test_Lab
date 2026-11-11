"""Bounded real-SDK protocol/load runner for the local chapter server only."""

import argparse
import asyncio
import json
import math
import statistics
import time
from pathlib import Path
from uuid import uuid4

import jsonschema

from companion.adapter import Adapter, PROTOCOL
from companion.config import PROFILE
from companion.store import Store
from companion.telemetry import Telemetry


async def run(store, requests=12, concurrency=2, p95_budget_ms=5000):
    if not 1 <= requests <= 100 or not 1 <= concurrency <= 8:
        raise ValueError("Bounded lab limit: 1-100 requests and 1-8 workers")
    store.initialize()
    telemetry = Telemetry()
    adapter = Adapter(store, telemetry.tracer)
    descriptor = PROFILE["capabilities"][0]
    identifier = PROFILE["records"][0]["id"]
    pending = asyncio.Queue()
    for index in range(requests):
        pending.put_nowait(index)
    latencies, failures, protocol_checks = [], [], []
    started = time.monotonic()

    async def worker():
        async with adapter.connect("demo-operator", "workspace-east", uuid4().hex, descriptor["server"]) as client:
            assert client.protocol_version == PROTOCOL
            tools = (await client.list_tools()).tools
            tool = next(item for item in tools if item.name == descriptor["name"])
            assert tool.input_schema and tool.output_schema
            protocol_checks.append("discovery and negotiated baseline")
            while not pending.empty():
                try:
                    pending.get_nowait()
                except asyncio.QueueEmpty:
                    break
                before = time.monotonic()
                response = await client.call_tool(descriptor["name"], {"record_id": identifier, "parameters": PROFILE["example_parameters"]})
                latencies.append((time.monotonic() - before) * 1000)
                try:
                    assert not response.is_error
                    jsonschema.validate(response.structured_content, tool.output_schema)
                except (AssertionError, jsonschema.ValidationError):
                    failures.append("tool result failed its advertised output contract")
            malformed = await client.call_tool(descriptor["name"], {"record_id": identifier, "parameters": {"undeclared": True}})
            assert malformed.is_error
            protocol_checks.append("malformed arguments rejected")

    try:
        await asyncio.gather(*(worker() for _ in range(min(concurrency, requests))))
    finally:
        telemetry.meters.shutdown()
        telemetry.traces.shutdown()
    elapsed = time.monotonic() - started
    ordered = sorted(latencies)
    p95 = ordered[max(0, math.ceil(len(ordered) * .95) - 1)]
    passed = not failures and len(latencies) == requests and p95 <= p95_budget_ms
    return {"status": "passed" if passed else "failed", "protocol_version": PROTOCOL,
            "transport": "actual official SDK stdio sessions", "requests": len(latencies),
            "concurrency": concurrency, "elapsed_seconds": round(elapsed, 3),
            "throughput_per_second": round(requests / elapsed, 3),
            "p50_ms": round(statistics.median(ordered), 3), "p95_ms": round(p95, 3),
            "p95_budget_ms": p95_budget_ms, "failures": failures, "protocol_checks": protocol_checks,
            "qualification": "Bounded local workload; not a production capacity or formal conformance certification"}


if __name__ == "__main__":
    import os
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--requests", type=int, default=12)
    parser.add_argument("--concurrency", type=int, default=2)
    parser.add_argument("--p95-budget-ms", type=float, default=5000)
    parser.add_argument("--output", type=Path)
    arguments = parser.parse_args()
    report = asyncio.run(run(Store(os.environ["DATABASE_URL"]), arguments.requests, arguments.concurrency, arguments.p95_budget_ms))
    text = json.dumps(report, indent=2) + "\n"
    if arguments.output:
        arguments.output.write_text(text)
    print(text)
    raise SystemExit(0 if report["status"] == "passed" else 1)