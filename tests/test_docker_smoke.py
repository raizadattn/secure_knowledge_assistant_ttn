"""Optional smoke test against a running Compose stack on loopback."""
import os

import httpx
import pytest

pytestmark = pytest.mark.skipif(
    os.environ.get('RUN_DOCKER_SMOKE') != '1',
    reason='Set RUN_DOCKER_SMOKE=1 with docker compose up',
)


def test_compose_health_and_ask():
    base = os.environ.get('SMOKE_BASE_URL', 'http://127.0.0.1:8000')
    key = os.environ.get('ENGINEERING_API_KEY', 'demo-engineering-key-001')
    health = httpx.get(f'{base}/health', timeout=5)
    assert health.status_code == 200 and health.json()['status'] == 'ok'
    ask = httpx.post(
        f'{base}/ask',
        headers={'X-API-Key': key},
        json={'question': 'What is the PTO allowance?'},
        timeout=10,
    )
    assert ask.status_code == 200
    body = ask.json()
    assert body['status'] == 'answered' and '20 days' in body['answer']