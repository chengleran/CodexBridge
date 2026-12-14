import asyncio, json, ssl, socket, gzip, logging
import hashlib
import aiohttp, truststore, zstandard
from aiohttp import web
from settings import read_key, local
conf=local()
prefix='/'+conf['token']+'/v1/'
ds_models={'deepseek-flash','deepseek-v4-pro'}
hop={'host','content-length','transfer-encoding','connection','upgrade','keep-alive','proxy-authorization','proxy-authenticate','trailer','te','cookie','set-cookie','location'}
def body_json(raw,enc):
    if enc=='zstd':
        with zstandard.ZstdDecompressor().stream_reader(raw) as f:
            raw=f.read(128*1024**2)
    elif enc=='gzip':
        raw=gzip.decompress(raw)
    elif enc not in ('','identity'):
        raise ValueError()
    return json.loads(raw)

def deepseek_data(data):
    out={k:v for k,v in data.items() if k in ('model','instructions','input','tools','tool_choice','parallel_tool_calls','reasoning','stream','max_output_tokens','text')}
    out['store']=False
    if isinstance(out.get('input'),list):
        out['input']=[x for x in out['input'] if x.get('type') not in ('compaction','item_reference') and 'encrypted_content' not in x]
    return json.dumps(out,ensure_ascii=False).encode()

async def handle(req):
    if req.remote!='127.0.0.1' or req.host!='127.0.0.1:'+str(conf['port']) or 'Origin' in req.headers or not req.path.startswith(prefix):
        raise web.HTTPNotFound()
    tail=req.path[len(prefix):]
    if tail=='health':
        return web.json_response({'router':'CodexBridge/1','proof':hashlib.sha256(conf['token'].encode()).hexdigest()})
    if tail=='shutdown' and req.method=='POST':
        asyncio.get_running_loop().call_later(0.3, req.app['stop'].set)
        return web.json_response({'ok':True})
    if 'Upgrade' in req.headers:
        raise web.HTTPUpgradeRequired()
    if req.method not in ('GET','POST') or tail not in ('models','responses','responses/compact','responses/lite','compact','responses/compact/remote','memories/trace_summarize','responses/input_tokens'):
        raise web.HTTPNotFound()
    raw=await req.read()
    try:
        doc=body_json(raw,req.headers.get('Content-Encoding','')) if raw else {}
        model=doc.get('model','')
    except Exception:
        raise web.HTTPBadRequest()
    if not isinstance(model,str):raise web.HTTPBadRequest()
    ds=model in ds_models
    if not ds and model.startswith('deepseek'):
        raise web.HTTPBadRequest()
    if ds and tail!='responses':
        raise web.HTTPBadRequest(text='Unsupported DeepSeek route')
    try:
        if ds:
            url='https://api.deepseek.com/responses'
            raw=deepseek_data(doc)
            headers={'Authorization':'Bearer '+read_key(),'Content-Type':'application/json','Accept':'text/event-stream' if doc.get('stream') else 'application/json','Accept-Encoding':'identity'}
        else:
            url='https://chatgpt.com/backend-api/codex/'+tail
            if req.query_string:
                url+='?'+req.rel_url.raw_query_string
            headers={k:v for k,v in req.headers.items() if k.lower() not in hop}
            items=doc.get('input')
            if isinstance(items,list):
                # DeepSeek emits plain reasoning. ChatGPT only accepts its own encrypted reasoning.
                kept=[x for x in items if x.get('type')!='reasoning' or not x.get('content')]
                if len(kept)!=len(items):
                    doc['input']=kept
                    raw=json.dumps(doc,ensure_ascii=False).encode()
                    headers={k:v for k,v in headers.items() if k.lower()!='content-encoding'}
        async with req.app['client'].request(req.method,url,headers=headers,data=raw or None,allow_redirects=False) as res:
            response=web.StreamResponse(status=res.status,headers={k:v for k,v in res.headers.items() if k.lower() not in hop})
            await response.prepare(req)
            async for block in res.content.iter_any():
                await response.write(block)
            await response.write_eof()
            return response
    except Exception as exc:
        raise web.HTTPBadGateway(text='Router: '+type(exc).__name__) from None

async def client(app):
    ctx=truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    async with aiohttp.ClientSession(connector=aiohttp.TCPConnector(ssl=ctx),trust_env=True,auto_decompress=False,cookie_jar=aiohttp.DummyCookieJar(),timeout=aiohttp.ClientTimeout(total=None,sock_connect=25,sock_read=600)) as session:
        app['client']=session
        yield

async def serve():
    logging.disable(logging.CRITICAL)
    listener=socket.socket()
    listener.setsockopt(socket.SOL_SOCKET,socket.SO_EXCLUSIVEADDRUSE,1)
    listener.bind(('127.0.0.1',conf['port']))
    app=web.Application(client_max_size=128*1024**2,handler_args={'auto_decompress':False})
    app.cleanup_ctx.append(client)
    app.router.add_route('*','/{tail:.*}',handle)
    app['stop']=asyncio.Event()
    runner=web.AppRunner(app,access_log=None,handler_cancellation=True,shutdown_timeout=5)
    await runner.setup()
    try:
        await web.SockSite(runner,listener).start()
        await app['stop'].wait()
    finally:
        await runner.cleanup()
