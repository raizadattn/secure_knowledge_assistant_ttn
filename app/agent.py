"""The graph and its node functions; no user-supplied team is accepted by the API."""
from typing import TypedDict
from app.core import Hit, answer, sufficient, rewrite, terms, unknown

class State(TypedDict, total=False):
    question: str
    team: str
    query: str
    attempts: int
    hits: list[Hit]
    supported: bool
    result: dict

class Nodes:
    def __init__(self, knowledge): self.knowledge=knowledge
    def route(self,s): return {'query':s['question'],'attempts':0}
    def retrieve(self,s): return {'hits':self.knowledge.search(s['team'],s['query'])}
    def check(self,s):
        hits=s['hits']
        return {'supported':bool(hits and sufficient(hits[0],s['query']))}
    def rewrite(self,s): return {'query':rewrite(s['query']),'attempts':s['attempts']+1}
    def answer(self,s): return {'result':answer(s['hits'][0])}
    def refuse(self,s): return {'result':unknown()}
    def next_route(self,s): return 'retrieve' if terms(s['query']) else 'refuse'
    def next_check(self,s): return 'answer' if s['supported'] else ('rewrite' if s['attempts']==0 else 'refuse')


def build_graph(knowledge):
    from langgraph.graph import StateGraph, START, END
    n=Nodes(knowledge); g=StateGraph(State)
    for name in ('route','retrieve','check','rewrite','answer','refuse'):
        g.add_node(name,getattr(n,name))
    g.add_edge(START,'route')
    g.add_conditional_edges('route',n.next_route,{'retrieve':'retrieve','refuse':'refuse'})
    g.add_edge('retrieve','check')
    g.add_conditional_edges('check',n.next_check,{'answer':'answer','rewrite':'rewrite','refuse':'refuse'})
    g.add_edge('rewrite','retrieve'); g.add_edge('answer',END); g.add_edge('refuse',END)
    return g.compile()


def run_core_only(knowledge, team, question):
    """Offline evaluator only: exercise identical nodes without the graph dependency."""
    n=Nodes(knowledge); s={'team':team,'question':question}; name='route'
    while True:
        s.update(getattr(n,name)(s))
        if name in ('answer','refuse'): return s
        name={'route':lambda:n.next_route(s),'retrieve':lambda:'check','check':lambda:n.next_check(s),'rewrite':lambda:'retrieve'}[name]()
