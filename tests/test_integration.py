"""Run with installed dependencies, including the real HTTP MCP protocol."""
import json
import pytest
from fastapi.testclient import TestClient

pytest.importorskip('langgraph'); pytest.importorskip('mcp')
from app.main import create_app

ENG={'X-API-Key':'demo-engineering-key-001'}
HR={'X-API-Key':'demo-hr-key-00000001'}
FIN={'X-API-Key':'demo-finance-key-00001'}

@pytest.fixture(scope='module')
def client():
    import os
    os.environ.update(ENGINEERING_API_KEY=ENG['X-API-Key'],HR_API_KEY=HR['X-API-Key'],FINANCE_API_KEY=FIN['X-API-Key'],AUDIT_HMAC_KEY='demo-audit-key-local-only')
    with TestClient(create_app(),base_url='http://localhost:8000') as c: yield c

def ask(client,headers,question): return client.post('/ask',headers=headers,json={'question':question})

def test_http_auth_and_validation(client):
    assert ask(client,{},'Annual leave allowance').status_code==401
    assert ask(client,{'X-API-Key':'bad'},'Annual leave allowance').status_code==401
    assert client.post('/ask',headers=ENG,json={'question':'hi','team':'hr'}).status_code==422

def test_http_graph(client):
    r=ask(client,ENG,'What is the PTO allowance?').json()
    assert r['status']=='answered' and '20 days' in r['answer']
    denied=ask(client,{**ENG,'X-Team':'hr'},'What is the compensation adjustment cap?').json()
    absent=ask(client,ENG,'What is the moon orbital speed?').json()
    assert denied==absent and denied['status']=='unknown'
    assert '8 percent' in ask(client,HR,'What is the compensation adjustment cap?').json()['answer']

def rpc(client,headers,method,params=None):
    payload={'jsonrpc':'2.0','id':1,'method':method}
    if params is not None: payload['params']=params
    r=client.post('/mcp',headers={**headers,'Accept':'application/json, text/event-stream','MCP-Protocol-Version':'2025-06-18'},json=payload)
    assert r.status_code==200,r.text
    data=r.json(); assert 'error' not in data,data
    return data['result']

def tool(client,headers,name,arguments):
    result=rpc(client,headers,'tools/call',{'name':name,'arguments':arguments})
    assert not result.get('isError'),result
    return result.get('structuredContent') or json.loads(result['content'][0]['text'])

def test_mcp_contract_and_isolation(client):
    assert client.post('/mcp',json={}).status_code==401
    rpc(client,ENG,'initialize',{'protocolVersion':'2025-06-18','capabilities':{},'clientInfo':{'name':'test','version':'1'}})
    tools=rpc(client,ENG,'tools/list')['tools']
    assert {t['name'] for t in tools}=={'search_knowledge','get_document_section','list_sources'}
    assert all('team' not in t['inputSchema'].get('properties',{}) for t in tools)
    assert len(tool(client,ENG,'list_sources',{})['sources'])==20
    assert len(tool(client,HR,'list_sources',{})['sources'])==30
    args={'document_id':'doc-21','section_id':'s1'}
    assert tool(client,ENG,'get_document_section',args)==tool(client,ENG,'get_document_section',{**args,'document_id':'doc-99'})
    assert '8 percent' in tool(client,HR,'get_document_section',args)['result']['text']
    assert tool(client,FIN,'search_knowledge',{'query':'compensation adjustment cap'})['status']=='not_found'
    assert tool(client,HR,'search_knowledge',{'query':'compensation adjustment cap'})['status']=='ok'
