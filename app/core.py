"""Section ingestion, isolated indexes, ranking and evidence checks."""
import json
import re
from dataclasses import dataclass, asdict
from pathlib import Path
from sklearn.feature_extraction.text import TfidfVectorizer

TEAMS = ('engineering', 'hr', 'finance')
UNKNOWN = "I don't know based on the available documents."
NOT_FOUND = {'status': 'not_found', 'message': 'Not found'}
STOP = set('a an the is are was were be been being do does did can could should would must may might i we you me our my your their they it of for to in on at by from with and or what which how when where who whom many much often please tell about policy company employee employees standard allowed'.split())

def terms(text):
    words = re.findall(r'[a-z0-9]+', text.lower())
    return {w[:-1] if len(w)>4 and w.endswith('s') and not w.endswith('ss') else w for w in words if w not in STOP}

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
    def citation(self):
        return {k:v for k,v in asdict(self).items() if k != 'text' and k != 'team'}
    def result(self):
        return {**self.citation(), 'text': self.text}

@dataclass(frozen=True)
class Hit:
    section: Section
    score: float
    coverage: float


def load_sections(directory):
    sections=[]; ids=set()
    for path in sorted(Path(directory).glob('*.md')):
        meta, body = path.read_text(encoding='utf-8').split('\n',1)
        m=json.loads(meta)
        if m['team'] not in ('public', *TEAMS) or m['id'] in ids:
            raise ValueError('Invalid document metadata')
        ids.add(m['id'])
        for n, match in enumerate(re.finditer(r'^## ([^\n]+)\n(.*?)(?=^## |\Z)',body,re.M|re.S),1):
            heading, text = match.group(1), match.group(2).strip()
            if text:
                sections.append(Section(m['id'],m['title'],f's{n}',heading,m['team'],m['date'],m['version'],text))
    if not sections: raise ValueError('No document sections')
    return sections

class Knowledge:
    def __init__(self, directory):
        sections=load_sections(directory)
        self._indexes={}
        # Independent vectorizers ensure even IDF statistics do not include restricted text.
        for team in TEAMS:
            allowed=tuple(s for s in sections if s.team in ('public',team))
            vec=TfidfVectorizer(ngram_range=(1,2),sublinear_tf=True,stop_words='english')
            matrix=vec.fit_transform([s.document+' '+s.section+' '+s.text for s in allowed])
            self._indexes[team]=(allowed,vec,matrix)
    def search(self, team, query, k=5):
        allowed,vec,matrix=self._indexes[team]
        q=terms(query)
        if not q: return []
        scores=(matrix @ vec.transform([query]).T).toarray().ravel()
        candidates=sorted(range(len(allowed)),key=lambda i:(-scores[i],i))[:15]
        hits=[]
        for i in candidates:
            s=allowed[i]
            coverage=len(q & terms(s.document+' '+s.section+' '+s.text))/len(q)
            if scores[i] <= 0: continue
            # Separate lexical reranking stage; weighted coverage favours complete questions.
            score=.45*float(scores[i])+.55*coverage
            hits.append(Hit(s,score,coverage))
        return sorted(hits,key=lambda h:(-h.score,h.section.document_id,h.section.section_id))[:k]
    def get(self,team,document_id,section_id):
        allowed,_,_=self._indexes[team]
        return next((s for s in allowed if s.document_id==document_id and s.section_id==section_id),None)
    def sources(self,team):
        allowed,_,_=self._indexes[team]
        return list({s.document_id:{'document_id':s.document_id,'document':s.document,'date':s.date,'version':s.version} for s in allowed}.values())


def rewrite(query):
    for pattern,replacement in [
        (r'\bPTO\b','annual leave'),(r'\bWFH\b','remote work'),(r'\bwork from home\b','remote work'),
        (r'\bvacation\b','annual leave'),(r'\bmaximum\b','limit'),(r'\bceiling\b','cap'),
        (r'\bMFA\b','multi factor authentication'),(r'\block duration\b','lock inactivity'),
        (r'\bscreen lock time\b','screen lock inactivity'),
    ]:
        query=re.sub(pattern,replacement,query,flags=re.I)
    return query


def sufficient(hit, query):
    # Deliberately conservative: all meaningful query terms must be covered.
    # Never answer a related but unsupported question (e.g. a weekend exception).
    if not hit or hit.coverage < 1.0 or hit.score < .56: return False
    text=hit.section.text.lower()
    q=query.lower()
    if re.search(r'\b(how many|how much|how long|what percentage)\b',q) and not re.search(r'\d|\b(twice|once|annually|monthly|quarterly)\b',text): return False
    return True


def unknown():
    return {'status':'unknown','answer':UNKNOWN,'citations':[]}


def answer(hit):
    s=hit.section
    return {'status':'answered','answer':f'{s.text} [{s.document}, {s.section}]','citations':[s.citation()]}
