"""Local single-operator web interface for KEDU v2."""
import os, re, threading, secrets, base64
from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.types import Command
from state import create_initial_state
from workflow import build_workflow

ROOT=Path(__file__).resolve().parent.parent
LOCK=threading.Lock()
@asynccontextmanager
async def lifespan(app):
    os.umask(0o077)
    from config.settings import RUNTIME_DIR, OUTPUT_DIR, LOG_DIR
    if not os.getenv('KEDU_WEB_PASSWORD') or len(os.environ['KEDU_WEB_PASSWORD']) < 16: raise RuntimeError('Set KEDU_WEB_PASSWORD (16+ characters)')
    folder=RUNTIME_DIR/'checkpoints'; folder.mkdir(parents=True,exist_ok=True)
    OUTPUT_DIR.mkdir(parents=True,exist_ok=True); LOG_DIR.mkdir(parents=True,exist_ok=True)
    with SqliteSaver.from_conn_string(str(folder/'kedu_web.sqlite')) as saver:
        saver.setup(); app.state.saver=saver
        app.state.graph=build_workflow(checkpointer=saver)
        yield
app=FastAPI(lifespan=lifespan)
@app.get('/healthz')
def health(): return {'status':'ok'}
@app.middleware('http')
async def protect(request:Request, call_next):
    from starlette.responses import JSONResponse
    if request.url.path == '/healthz': return await call_next(request)
    try:
        scheme, token = request.headers.get('authorization','').split(' ',1)
        user, password = base64.b64decode(token,validate=True).decode().split(':',1)
        valid = scheme.lower() == 'basic' and secrets.compare_digest(user.encode(),os.getenv('KEDU_WEB_USER','teacher').encode()) and secrets.compare_digest(password.encode(),os.environ['KEDU_WEB_PASSWORD'].encode())
    except Exception: valid=False
    if not valid: return JSONResponse({'detail':'Authentication required'},401,headers={'WWW-Authenticate':'Basic realm="KEDU", charset="UTF-8"','Cache-Control':'no-store'})
    if request.method not in ('GET','HEAD','OPTIONS'):
        origin=request.headers.get('origin','')
        expected=os.getenv('KEDU_PUBLIC_ORIGIN','').rstrip('/') or ('https://'+os.environ['RAILWAY_PUBLIC_DOMAIN'] if os.getenv('RAILWAY_PUBLIC_DOMAIN') else '')
        if not expected or origin != expected: return JSONResponse({'detail':'Origin rejected'},403)
    response=await call_next(request)
    response.headers['Cache-Control']='no-store'
    response.headers['X-Content-Type-Options']='nosniff'
    response.headers['X-Frame-Options']='DENY'
    return response
class Start(BaseModel):
    instruction:str=Field(min_length=1,max_length=10000)
    learner_id:str=Field(default='learner_001',pattern=r'^[A-Za-z0-9_-]{1,80}$')
class Reply(BaseModel):
    interrupt_id:str
    response:dict

def cfg(sid):
    if not re.fullmatch(r'[a-f0-9-]{36}',sid): raise HTTPException(400,'Invalid session ID')
    return {'configurable':{'thread_id':sid},'recursion_limit':1000}
def snapshot(sid):
    c=cfg(sid)
    if app.state.saver.get_tuple(c) is None: raise HTTPException(404,'Session not found')
    return app.state.graph.get_state(c)
def pending(s):
    return [i for t in s.tasks for i in t.interrupts]
def view(sid):
    s=snapshot(sid); v=s.values; p=pending(s)
    history=[{'objective_id':h.get('objective_id'),'mode':h.get('assessment_mode'),'score':h.get('task_score'),'metrics':h.get('evaluation_result',{}).get('metrics')} for h in v.get('learning_history',[])]
    return dict(session_id=sid,learner_id=v.get('learner_id'),level=v.get('level'),plan=v.get('learning_plan'),completed=v.get('completed_objectives',[]),objective=v.get('current_objective'),mode=v.get('assessment_mode'),next_action=v.get('next_action'),next_nodes=list(s.next),finished=v.get('session_completed',False),evaluation=v.get('evaluation_result'),task=v.get('current_task'),review=v.get('concept_explanation'),sources=coaching_sources(v),history=history,report=v.get('final_report'),interrupt={'id':p[0].id,'payload':p[0].value} if len(p)==1 else None)
def invoke(sid,value):
    try: app.state.graph.invoke(value,config=cfg(sid))
    except Exception as e:
        # Detailed traceback stays in server terminal.
        import traceback; traceback.print_exc()
        raise HTTPException(500,detail={'session_id':sid,'message':'Agent execution failed; inspect private server logs.'}) from e
    return view(sid)
@app.get('/')
def index(): return FileResponse(ROOT/'web/index.html')
@app.get('/api/sessions')
def sessions():
    with LOCK:
        return list(dict.fromkeys(x.config['configurable']['thread_id'] for x in app.state.saver.list(None)))
@app.post('/api/sessions')
def start(body:Start):
    with LOCK:
        if not body.instruction.strip(): raise HTTPException(400,'Empty instruction')
        initial=create_initial_state(body.instruction,learner_id=body.learner_id)
        return invoke(initial['session_id'],initial)
@app.get('/api/sessions/{sid}')
def get(sid:str):
    with LOCK: return view(sid)
@app.post('/api/sessions/{sid}/reply')
def reply(sid:str,body:Reply):
    with LOCK:
        p=pending(snapshot(sid))
        if len(p)!=1 or p[0].id!=body.interrupt_id: raise HTTPException(409,'Refresh: interrupt changed')
        return invoke(sid,Command(resume=body.response))
@app.post('/api/sessions/{sid}/retry')
def retry(sid:str):
    with LOCK:
        s=snapshot(sid)
        if pending(s) or not s.next: raise HTTPException(409,'No failed node to retry')
        return invoke(sid,None)
@app.get('/api/sessions/{sid}/report/{kind}')
def download(sid:str,kind:str):
    with LOCK:
        v=snapshot(sid).values; r=v.get('final_report',{})
        if kind not in ('pdf','json') or not v.get('session_completed') or r.get('status')!='approved': raise HTTPException(404,'Report unavailable')
        from config.settings import REPORT_DIR
        p=(Path(REPORT_DIR)/v['learner_id']/sid/f'final_report.{kind}').resolve()
        if not p.is_relative_to(Path(REPORT_DIR).resolve()) or not p.is_file(): raise HTTPException(404,'Report unavailable')
        return FileResponse(p,filename=p.name)


# Both paths remain behind the original authentication and origin checks.
from coaching.host import install_coaching
install_coaching(app, ROOT, snapshot, LOCK)
app.mount("/assets-kedu", StaticFiles(directory=ROOT/"web"), name="kedu-ui")

def coaching_sources(values):
    ids=set(values.get("current_task",{}).get("items",[{}])[0].get("source_chunk_ids",[]) if values.get("current_task",{}).get("items") else [])
    ids.update(c.get("concept_id") for c in values.get("concept_explanation",{}).get("concept_explanations",[]))
    return [x for x in app.state.coaching.state.service.corpus.textbooks if x["id"] in ids]
