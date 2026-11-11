"""Chapter 40 domain computation; owned by this backend."""
import hashlib
import ipaddress
import json
import re
import statistics
import time
from collections import deque
from datetime import datetime, timezone
from urllib.parse import urlsplit
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from jsonschema import Draft202012Validator

def result(summary, facts, allowed=True, patch=None):
    return {'allowed': bool(allowed), 'summary': summary, 'facts': facts, 'proposed_patch': patch or {}}

def evaluate(record, parameters):
    schema = record['data']['schema']
    cases = record['data']['cases']
    validator = Draft202012Validator(schema)
    observations = []
    timings = []
    for case in cases:
        began = time.perf_counter()
        valid = validator.is_valid(case['input'])
        timings.append((time.perf_counter() - began) * 1000)
        observations.append({'name': case['name'], 'valid': valid, 'passed': valid == case['expected_valid']})
    timings.sort()
    return result('Deterministic schema/fuzz fixtures executed locally with measured validation latency.', {'cases': observations, 'validation_p95_ms': round(timings[min(len(timings) - 1, int(len(timings) * 0.95))], 4), 'sample_count': len(timings), 'load_plan': {'concurrency': parameters.get('concurrency', 4), 'requests': 100, 'scope': 'local bounded lab'}, 'formal_conformance': False}, all((item['passed'] for item in observations)))
