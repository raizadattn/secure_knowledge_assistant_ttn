"""Authentication and privacy-preserving JSON audit records."""
import hashlib
import hmac
import json
import logging
import os
from datetime import datetime, timezone
from app.core import TEAMS

class Auth:
    def __init__(self, keys):
        if set(keys)!=set(TEAMS) or any(not k or len(k)<16 for k in keys.values()) or len(set(keys.values()))!=len(keys):
            raise ValueError('Configure three distinct API keys (minimum 16 characters)')
        self.digests={team:hashlib.sha256(key.encode()).digest() for team,key in keys.items()}
    @classmethod
    def from_env(cls): return cls({t:os.environ.get(t.upper()+'_API_KEY','') for t in TEAMS})
    def resolve(self,key):
        if not key: return None
        digest=hashlib.sha256(key.encode()).digest()
        return next((team for team,expected in self.digests.items() if hmac.compare_digest(digest,expected)),None)
    def from_headers(self,headers):
        return self.resolve(headers.get('x-api-key'))

class Audit:
    def __init__(self, secret):
        if len(secret)<16: raise ValueError('Configure AUDIT_HMAC_KEY (minimum 16 characters)')
        self.secret=secret.encode()
    def log(self,team,tool,query,outcome):
        # Never store free text: a caller could paste a secret or restricted document.
        # HMAC permits correlation of repeat queries without exposing their contents.
        entry={'time':datetime.now(timezone.utc).isoformat(),'team':team or 'unauthenticated','tool':tool,
               'query':{'redacted':True,'hmac_sha256':hmac.new(self.secret,query.encode(),hashlib.sha256).hexdigest(),'length':len(query)},'outcome':outcome}
        logging.getLogger('knowledge.audit').info(json.dumps(entry,separators=(',',':')))
