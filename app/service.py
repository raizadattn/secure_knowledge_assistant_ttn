"""Shared audited tools. Identity is passed only by authenticated adapters."""
from app.core import NOT_FOUND, sufficient

class Service:
    def __init__(self,knowledge,audit): self.knowledge=knowledge; self.audit=audit
    def call(self,team,tool,query,fn):
        outcome='error'
        try:
            if team is None:
                outcome='unauthorized'; return {'status':'unauthorized','message':'Unauthorized'}
            result=fn(); outcome=result['status']; return result
        finally:
            self.audit.log(team,tool,query,outcome)
    def search(self,team,query):
        def run():
            if not 1<=len(query)<=1000: return {'status':'invalid','message':'Invalid query'}
            hits=[h for h in self.knowledge.search(team,query) if sufficient(h,query)]
            return {'status':'ok','results':[h.section.result() for h in hits]} if hits else dict(NOT_FOUND)
        return self.call(team,'search_knowledge',query,run)
    def get(self,team,document_id,section_id):
        def run():
            s=self.knowledge.get(team,document_id,section_id)
            return {'status':'ok','result':s.result()} if s else dict(NOT_FOUND)
        return self.call(team,'get_document_section',document_id+':'+section_id,run)
    def sources(self,team):
        return self.call(team,'list_sources','',lambda:{'status':'ok','sources':self.knowledge.sources(team)})
