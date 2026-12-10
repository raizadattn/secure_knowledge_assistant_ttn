"""Run with installed dependencies, including the real HTTP MCP protocol."""
import json
import os
import pytest
from fastapi.testclient import TestClient

pytest.importorskip('langgraph')
pytest.importorskip('mcp')
from app.main import create_app

GEN = {'X-API-Key': 'demo-general-key-0000001'}
HR = {'X-API-Key': 'demo-hr-key-00000001'}
FIN = {'X-API-Key': 'demo-finance-key-00001'}


@pytest.fixture(scope='module')
def client():
    os.environ.update(
        GENERAL_API_KEY=GEN['X-API-Key'],
        HR_API_KEY=HR['X-API-Key'],
        FINANCE_API_KEY=FIN['X-API-Key'],
        AUDIT_HMAC_KEY='demo-audit-key-local-only',
    )
    with TestClient(create_app(), base_url='http://localhost:8000') as c:
        yield c


def ask(client, headers, question):
    return client.post('/ask', headers=headers, json={'question': question})


def test_http_auth_and_validation(client):
    assert ask(client, {}, 'Office hours').status_code == 401
    assert ask(client, {'X-API-Key': 'bad'}, 'Office hours').status_code == 401
    assert client.post('/ask', headers=GEN, json={'question': 'hi', 'team': 'hr'}).status_code == 422


def test_http_graph(client):
    r = ask(client, GEN, 'What are the office hours?').json()
    assert r['status'] == 'answered' and '9:30' in r['answer']
    denied = ask(client, {**GEN, 'X-Team': 'hr'}, 'What is the salary range for Band C?').json()
    absent = ask(client, GEN, 'What is the dress code?').json()
    assert denied == absent and denied['status'] == 'unknown'
    hr = ask(client, HR, 'How many days of annual leave do employees get?').json()
    assert hr['status'] == 'answered' and '24 days' in hr['answer']


def rpc(client, headers, method, params=None):
    payload = {'jsonrpc': '2.0', 'id': 1, 'method': method}
    if params is not None:
        payload['params'] = params
    r = client.post(
        '/mcp',
        headers={
            **headers,
            'Accept': 'application/json, text/event-stream',
            'MCP-Protocol-Version': '2025-06-18',
        },
        json=payload,
    )
    assert r.status_code == 200, r.text
    data = r.json()
    assert 'error' not in data, data
    return data['result']


def tool(client, headers, name, arguments):
    result = rpc(client, headers, 'tools/call', {'name': name, 'arguments': arguments})
    assert not result.get('isError'), result
    return result.get('structuredContent') or json.loads(result['content'][0]['text'])


def test_mcp_contract_and_isolation(client):
    assert client.post('/mcp', json={}).status_code == 401
    rpc(
        client,
        GEN,
        'initialize',
        {
            'protocolVersion': '2025-06-18',
            'capabilities': {},
            'clientInfo': {'name': 'test', 'version': '1'},
        },
    )
    tools = rpc(client, GEN, 'tools/list')['tools']
    assert {t['name'] for t in tools} == {'search_knowledge', 'get_document_section', 'list_sources'}
    assert all('team' not in t['inputSchema'].get('properties', {}) for t in tools)
    assert len(tool(client, GEN, 'list_sources', {})['sources']) == 5
    assert len(tool(client, HR, 'list_sources', {})['sources']) == 8
    args = {'document_id': 'hr-salary-bands', 'section_id': 'band-structure'}
    assert tool(client, FIN, 'get_document_section', args) == tool(
        client, FIN, 'get_document_section', {**args, 'document_id': 'does-not-exist'}
    )
    assert '130,000' in tool(client, HR, 'get_document_section', args)['result']['text']
    assert tool(client, FIN, 'search_knowledge', {'query': 'salary bands Band C'})['status'] == 'not_found'