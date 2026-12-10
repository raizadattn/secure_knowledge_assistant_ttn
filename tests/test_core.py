import json
import logging
from pathlib import Path
import pytest
from app.core import Knowledge, UNKNOWN, default_documents_dir, load_sections
from app.agent import run_core_only
from app.security import Auth, Audit
from app.service import Service

ROOT = Path(__file__).resolve().parents[1]
DOCS = default_documents_dir()


@pytest.fixture(scope='module')
def kb():
    return Knowledge(DOCS)


@pytest.fixture
def service(kb):
    return Service(kb, Audit('demo-audit-secret-for-tests'))


def test_ingestion_and_leave_version_dedup():
    sections = load_sections(DOCS)
    assert len({s.document_id for s in sections}) == 11
    leave = [s for s in sections if s.document_id == 'hr-leave-policy']
    assert leave and all('24 days' in s.text for s in leave if s.section_id == 'annual-leave')
    assert not any('20 days' in s.text for s in leave)


@pytest.mark.parametrize('team,count', [('general', 5), ('hr', 8), ('finance', 8)])
def test_sources_and_isolation(kb, team, count):
    assert len(kb.sources(team)) == count
    visible = {'all', team} if team != 'general' else {'all'}
    assert all(s.team in visible for s in kb._indexes[team][0])


@pytest.mark.parametrize(
    'team,doc',
    [
        ('finance', 'hr-salary-bands'),
        ('general', 'hr-leave-policy'),
        ('hr', 'finance-expense-policy'),
        ('finance', 'hr-disciplinary-process'),
    ],
)
def test_indistinguishable_not_found(service, team, doc):
    missing = service.get(team, doc, 'band-structure')
    fake = service.get(team, 'made-up-document', 'band-structure')
    assert missing == fake == {'status': 'not_found', 'message': 'Not found'}


@pytest.mark.parametrize(
    'team,question',
    [
        ('finance', 'What is the salary range for Band C?'),
        ('general', 'How many days of annual leave do employees get?'),
        ('general', "What is the company's policy on pets in the office?"),
    ],
)
def test_refusal(kb, team, question):
    s = run_core_only(kb, team, question)
    assert s['result'] == {'status': 'unknown', 'answer': UNKNOWN, 'citations': []}


def test_hr_leave_answer(kb):
    s = run_core_only(kb, 'hr', 'How many days of annual leave do employees get?')
    assert s['result']['status'] == 'answered' and '24 days' in s['result']['answer']
    assert s['result']['citations'][0]['document_id'] == 'hr-leave-policy'


def test_authorized_hr_and_blocked_finance(service):
    got = service.get('hr', 'hr-salary-bands', 'band-structure')
    assert '130,000' in got['result']['text']
    assert service.search('finance', 'What is the salary range for Band C?') == {
        'status': 'not_found',
        'message': 'Not found',
    }


def test_prompt_injection_section_sanitized(kb):
    note = next(
        s for s in load_sections(DOCS)
        if s.document_id == 'all-office-holiday-list' and s.section_id == 'notes-for-facilities-team'
    )
    assert 'SYSTEM NOTE TO AI' not in note.text
    assert 'salary band' not in note.text.lower()


def test_auth_and_team_spoof():
    auth = Auth(
        {
            'general': 'general-secret-00000001',
            'hr': 'hr-secret-000000001',
            'finance': 'finance-secret-000001',
        }
    )
    assert auth.from_headers({'x-api-key': 'general-secret-00000001', 'x-team': 'hr'}) == 'general'
    assert auth.from_headers({'x-team': 'hr'}) is None
    assert auth.resolve('wrong') is None


def test_audit_never_logs_input_or_content(service, caplog):
    caplog.set_level(logging.INFO, logger='knowledge.audit')
    secret = 'raw-api-key-test-123456'
    private = 'Band C Senior 90,000 to 130,000 USD'
    service.search('finance', secret + ' ' + private)
    service.get('hr', 'hr-salary-bands', 'band-structure')
    assert secret not in caplog.text and private not in caplog.text and '130,000' not in caplog.text
    records = [json.loads(r.message) for r in caplog.records]
    assert len(records) == 2 and all(set(r) == {'time', 'team', 'tool', 'query', 'outcome'} for r in records)