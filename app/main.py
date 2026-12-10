import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from mcp.server.fastmcp import FastMCP, Context
from starlette.datastructures import Headers
from app.agent import build_graph
from app.core import Knowledge
from app.security import Auth, Audit
from app.service import Service


def create_app():
    logging.basicConfig(level=logging.WARNING)
    logging.getLogger('knowledge.audit').setLevel(logging.INFO)
    # SDK validation diagnostics can contain user input; keep only our safe audit records.
    logging.getLogger('mcp').setLevel(logging.CRITICAL + 1)
    for handler in logging.getLogger().handlers:
        handler.addFilter(lambda record: not record.name.startswith('mcp.'))
    auth=Auth.from_env(); audit=Audit(os.environ.get('AUDIT_HMAC_KEY',''))
    knowledge=Knowledge(Path(__file__).resolve().parents[1]/'documents')
    service=Service(knowledge,audit); graph=build_graph(knowledge)
    mcp=FastMCP('Secure Knowledge Assistant',stateless_http=True,json_response=True)

    def identity(ctx):
        # The SDK injects Context; it is not exposed as a tool argument.
        request=ctx.request_context.request
        return auth.from_headers(request.headers) if request is not None else None

    @mcp.tool()
    def search_knowledge(query: str, ctx: Context) -> dict:
        """Find citable sections available to the authenticated caller."""
        return service.search(identity(ctx),query)

    @mcp.tool()
    def get_document_section(document_id: str, section_id: str, ctx: Context) -> dict:
        """Retrieve one authorized section. Missing and restricted return Not found."""
        return service.get(identity(ctx),document_id,section_id)

    @mcp.tool()
    def list_sources(ctx: Context) -> dict:
        """List only documents visible to the authenticated caller."""
        return service.sources(identity(ctx))

    mcp_app=mcp.streamable_http_app()
    @asynccontextmanager
    async def lifespan(app):
        async with mcp.session_manager.run(): yield

    api=FastAPI(title='Secure Knowledge Assistant',lifespan=lifespan)
    class Ask(BaseModel):
        model_config=ConfigDict(extra='forbid')
        question: str=Field(min_length=1,max_length=1000)

    @api.exception_handler(RequestValidationError)
    async def invalid(request,exc):
        # Default validation output echoes inputs, which may be sensitive.
        audit.log(auth.from_headers(request.headers),'ask','', 'invalid')
        return JSONResponse({'message':'Invalid request'},status_code=422)

    @api.get('/health')
    def health(): return {'status':'ok'}

    @api.post('/ask')
    def ask(body: Ask, request: Request):
        team=auth.from_headers(request.headers)
        return service.call(team,'ask',body.question,lambda:graph.invoke({'question':body.question,'team':team})['result'])

    api.mount('/',mcp_app)

    # Pure ASGI gate authenticates all MCP requests, including initialization.
    # No identity from a question, a tool argument or an arbitrary team header.
    async def protected(scope,receive,send):
        if scope['type']!='http': return await api(scope,receive,send)
        path=scope['path'].rstrip('/')
        if path not in ('/ask','/mcp'): return await api(scope,receive,send)
        team=auth.from_headers(Headers(scope=scope))
        if not team:
            audit.log(None,'ask' if path=='/ask' else 'mcp_transport','', 'unauthorized')
            return await JSONResponse({'message':'Unauthorized'},status_code=401)(scope,receive,send)
        status=500
        async def wrapped(message):
            nonlocal status
            if message['type']=='http.response.start': status=message['status']
            await send(message)
        try:
            await api(scope,receive,wrapped)
        finally:
            if path=='/mcp': audit.log(team,'mcp_transport','',f'http_{status}')
    return protected
