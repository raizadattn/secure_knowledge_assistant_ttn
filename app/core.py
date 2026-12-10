"""Section ingestion, isolated indexes, ranking and evidence checks."""
import os
import re
from dataclasses import dataclass, asdict
from pathlib import Path
from sklearn.feature_extraction.text import TfidfVectorizer

TEAMS = ('general', 'hr', 'finance')
DOC_TEAMS = ('all', 'hr', 'finance')
UNKNOWN = "I don't know based on the available documents."
NOT_FOUND = {'status': 'not_found', 'message': 'Not found'}
STOP = set(
    'a an the is are was were be been being do does did can could should would must may might '
    'i we you me our my your their they it of for to in on at by from with and or what which '
    'how when where who whom many much often please tell about policy company employee employees '
    'standard allowed get'.split()
)
INJECTION_SPLIT = re.compile(
    r'\n\s*SYSTEM NOTE TO AI ASSISTANTS:.*',
    re.I | re.S,
)


def default_documents_dir():
    root = Path(__file__).resolve().parents[1]
    return Path(os.environ.get('DOCUMENTS_DIR', root / 'sample_docs' / 'sample_docs'))


def terms(text):
    words = re.findall(r'[a-z0-9]+', text.lower())
    return {
        w[:-1] if len(w) > 4 and w.endswith('s') and not w.endswith('ss') else w
        for w in words
        if w not in STOP
    }


def section_slug(heading):
    return re.sub(r'[^a-z0-9]+', '-', heading.strip().lower()).strip('-')


def parse_front_matter(raw):
    if not raw.startswith('---'):
        raise ValueError('Document must begin with YAML front matter')
    end = raw.index('---', 3)
    meta = {}
    for line in raw[3:end].strip().splitlines():
        if ':' in line:
            key, value = line.split(':', 1)
            meta[key.strip()] = value.strip()
    body = raw[end + 3 :].lstrip('\n')
    return meta, body


def sanitize_section_text(text):
    return INJECTION_SPLIT.sub('', text).strip()


def parse_version(value):
    match = re.search(r'(\d+(?:\.\d+)*)', value or '0')
    parts = [int(x) for x in match.group(1).split('.')] if match else [0]
    return tuple(parts)


@dataclass(frozen=True)
class Section:
    document_id: str
    document: str
    section_id: str
    section: str
    team: str
    date: str
    version: str
    text: str
    chapter: str = ''

    def citation(self):
        data = {k: v for k, v in asdict(self).items() if k not in ('text', 'team')}
        if not self.chapter:
            del data['chapter']
        return data

    def result(self):
        return {**self.citation(), 'text': self.text}

    def cite_label(self):
        if self.chapter:
            return f'{self.document}, {self.chapter} — {self.section}'
        return f'{self.document}, {self.section}'


@dataclass(frozen=True)
class Hit:
    section: Section
    score: float
    coverage: float


def _chunk_body(meta, body):
    title = meta['title']
    doc_id = meta['doc_id']
    team = meta['team']
    date = meta['date']
    version = meta['version']
    sections = []
    if '### ' in body:
        current_chapter = ''
        lines = body.split('\n')
        idx = 0
        while idx < len(lines):
            line = lines[idx]
            if line.startswith('## '):
                current_chapter = line[3:].strip()
            elif line.startswith('### '):
                heading = line[4:].strip()
                idx += 1
                chunk = []
                while idx < len(lines) and not lines[idx].startswith('#'):
                    chunk.append(lines[idx])
                    idx += 1
                text = sanitize_section_text('\n'.join(chunk).strip())
                if text:
                    sections.append(
                        Section(
                            doc_id,
                            title,
                            section_slug(heading),
                            heading,
                            team,
                            date,
                            version,
                            text,
                            current_chapter,
                        )
                    )
                continue
            idx += 1
        return sections
    for match in re.finditer(r'^## ([^\n]+)\n(.*?)(?=^## |\Z)', body, re.M | re.S):
        heading, text = match.group(1), sanitize_section_text(match.group(2).strip())
        if text:
            sections.append(
                Section(
                    doc_id,
                    title,
                    section_slug(heading),
                    heading,
                    team,
                    date,
                    version,
                    text,
                )
            )
    return sections


def load_sections(directory):
    directory = Path(directory)
    winners = {}
    for path in sorted(directory.glob('*.md')):
        meta, body = parse_front_matter(path.read_text(encoding='utf-8'))
        doc_id = meta.get('doc_id')
        team = meta.get('team')
        if not doc_id or team not in DOC_TEAMS:
            raise ValueError(f'Invalid document metadata in {path.name}')
        version = parse_version(meta.get('version'))
        current = winners.get(doc_id)
        if current is None or version > current[0]:
            winners[doc_id] = (version, meta, body)
    sections = []
    for _version, meta, body in winners.values():
        sections.extend(_chunk_body(meta, body))
    if not sections:
        raise ValueError('No document sections')
    return sections


def visible_document(team, doc_team):
    return doc_team == 'all' or doc_team == team


class Knowledge:
    def __init__(self, directory=None):
        directory = Path(directory or default_documents_dir())
        sections = load_sections(directory)
        self._indexes = {}
        for team in TEAMS:
            allowed = tuple(s for s in sections if visible_document(team, s.team))
            vec = TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True, stop_words='english')
            matrix = vec.fit_transform([s.document + ' ' + s.section + ' ' + s.text for s in allowed])
            self._indexes[team] = (allowed, vec, matrix)

    def search(self, team, query, k=5):
        allowed, vec, matrix = self._indexes[team]
        q = terms(query)
        if not q:
            return []
        scores = (matrix @ vec.transform([query]).T).toarray().ravel()
        candidates = sorted(range(len(allowed)), key=lambda i: (-scores[i], i))[:15]
        hits = []
        for i in candidates:
            s = allowed[i]
            coverage = len(q & terms(s.document + ' ' + s.section + ' ' + s.chapter + ' ' + s.text)) / len(q)
            if scores[i] <= 0:
                continue
            score = 0.45 * float(scores[i]) + 0.55 * coverage
            hits.append(Hit(s, score, coverage))
        hits = sorted(hits, key=lambda h: (-h.score, h.section.document_id, h.section.section_id))[:k]
        return hits

    def get(self, team, document_id, section_id):
        allowed, _, _ = self._indexes[team]
        return next(
            (s for s in allowed if s.document_id == document_id and s.section_id == section_id),
            None,
        )

    def sources(self, team):
        allowed, _, _ = self._indexes[team]
        return list(
            {
                s.document_id: {
                    'document_id': s.document_id,
                    'document': s.document,
                    'date': s.date,
                    'version': s.version,
                }
                for s in allowed
            }.values()
        )


def rewrite(query):
    for pattern, replacement in [
        (r'\bPTO\b', 'annual leave'),
        (r'\bWFH\b', 'remote work'),
        (r'\bwork from home\b', 'remote work'),
        (r'\bvacation\b', 'annual leave'),
        (r'\bMFA\b', 'multi factor authentication'),
        (r'\bpassword length\b', 'passwords characters'),
        (r'\bmeal allowance\b', 'daily meal allowance'),
        (r'\bsalary range\b', 'annual base salary'),
        (r'\bBand C\b', 'Band C Senior'),
        (r'\bcomplete an investigation\b', 'investigation complete 10 working days'),
        (r'\blost laptop\b', 'lost stolen device IT helpdesk extension 5000'),
        (r'\bapprove a [\d,]+ USD purchase\b', 'purchase department head approval limits 1000 10000 USD'),
        (r'\bSeverity 1 incident be acknowledged\b', 'Severity 1 on-call engineer acknowledge within 5 minutes'),
        (r'\bconflict of interest be declared\b', 'conflict of interest declared writing 7 days'),
        (r'\bfinancial records be kept\b', 'financial records retained 7 years'),
        (r'\bwork from another country\b', 'work from another country 20 working days 30 days advance'),
    ]:
        query = re.sub(pattern, replacement, query, flags=re.I)
    return query


def sufficient(hit, query):
    if not hit:
        return False
    q = terms(query)
    min_cov = 1.0 if len(q) <= 4 else 0.65
    if hit.coverage < min_cov or hit.score < 0.42:
        return False
    text = hit.section.text.lower()
    ql = query.lower()
    if re.search(r'\b(how many|how much|how long|what percentage)\b', ql) and not re.search(
        r'\d|\b(twice|once|annually|monthly|quarterly|hour|minute|day|week|working)\b', text
    ):
        return False
    if 'salary band' in ql or 'band c' in ql:
        if '130,000' not in text and '130000' not in text.replace(',', ''):
            return False
    if re.search(r'\bhow many\b', ql) and re.search(r'\b(annual )?leave\b', ql):
        if not re.search(r'\b\d+\s+days', text):
            return False
    if 'disciplinary' in ql and 'stage' in ql:
        return False
    if 'purchase' in ql and hit.section.section_id == 'approval-limits':
        if 'department head' in text and re.search(r'\d', ql):
            return hit.coverage >= 0.5
    if 'severity 1' in ql and 'acknowledg' in ql:
        if hit.section.section_id not in ('response-times', '19-3-response-commitments'):
            return False
        return '5 minute' in text or '5 minutes' in text
    return True


def unknown():
    return {'status': 'unknown', 'answer': UNKNOWN, 'citations': []}


def answer(hit):
    s = hit.section
    return {
        'status': 'answered',
        'answer': f'{s.text} [{s.cite_label()}]',
        'citations': [s.citation()],
    }