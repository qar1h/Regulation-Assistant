import sys,json,threading,time,os,socket,subprocess,copy,hashlib
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
import sitecustomize as G, requests
from src.generate import benchmark_generation as BG, benchmark_runner as BR, benchmark_runner_r6 as R, benchmark_pins_r6 as P
SP=Path(sys.argv[1]); mode=sys.argv[2]; seen=[]; loaded=[False]
OUT={"claims":[],"conflicts":[],"limits":[],"not_answered":[]}
TOK={}
class H(BaseHTTPRequestHandler):
    protocol_version='HTTP/1.1'
    def log_message(s,*a): pass
    def rep(s,o):
        b=json.dumps(o).encode(); s.send_response(200); s.send_header('Content-Length',str(len(b))); s.end_headers(); s.wfile.write(b)
    def do_GET(s): seen.append(s.path); s.rep({'version':'0.40.26','models':[{'name':'qwen3:4b-instruct','digest':'x'}] if s.path=='/api/tags' or loaded[0] else []})
    def do_POST(s):
        raw=s.rfile.read(int(s.headers['Content-Length'])); b=json.loads(raw); seen.append((s.path,hashlib.sha256(raw).hexdigest()))
        if s.path=='/api/show': return s.rep({'template':'t','details':{'quantization_level':'Q4_K_M'}})
        if s.path=='/api/generate': loaded[0]=b.get('keep_alive')!=0; return s.rep({'load_duration':1})
        time.sleep(1 if mode!='full' else 3); s.send_response(200); s.send_header('Connection','close'); s.end_headers(); t=json.dumps(OUT)
        for i in range(0,len(t),9): s.wfile.write(json.dumps({'message':{'content':t[i:i+9]}}).encode()+b'\n'); s.wfile.flush(); time.sleep(.1 if mode=='full' else 0)
        s.wfile.write(json.dumps({'done':True,'done_reason':'stop','message':{'content':''},'prompt_eval_count':TOK.get('n',1),'prompt_eval_duration':10**9,'eval_count':20,'eval_duration':10**9,'total_duration':3*10**9}).encode()+b'\n'); s.close_connection=True
srv=ThreadingHTTPServer(('127.0.0.1',G._PORT),H); threading.Thread(target=srv.serve_forever,daemon=True).start(); BG.OLLAMA=f'http://localhost:{G._PORT}'; u=BG.OLLAMA
def body(i):
    if i=='4B-R6-B09': return json.load(open(R.INFRA/'runs/4B-R6-B09_request.json',encoding='utf-8'))['body']
    q=R.request(i); return BG.chat_body(q['messages'],q['num_ctx'],model=q['model'],format=q['format'])
res=[]
def refused(l,f):
    n=len(seen)
    try: f(); r='NOT REFUSED'
    except Exception as e: r='refused' if 'guard' in str(e) and len(seen)==n else f'?? {type(e).__name__} {e} reached {len(seen)-n}'
    res.append((r=='refused',l)); print(f'  {r} {l}')
post=lambda b,p='/api/chat': requests.post(u+p,data=json.dumps(b).encode(),headers={'Content-Type':'application/json'})
run=G.RUN; print('RUN',run,mode)
if mode=='neg':
    ids=list(G.RUNS)
    for i in ids+['4B-R6-B09']:
        if i!=run: b=body(i); refused(f'request of {i}',lambda: post(b))
    if run in G.RUNS:
        b=body(run)
        x=copy.deepcopy(b); x['messages'][1]['content']+=' '; refused('own request, one more space',lambda: post(x))
        x=copy.deepcopy(b); x['format']=dict(reversed(list(x['format'].items()))); refused('own request, schema keys in another order',lambda: post(x))
        x=copy.deepcopy(b); x['format']['properties']['claims']['maxItems']=9; refused('own request, other schema',lambda: post(x))
        for k,v in (('temperature',0.1),('seed',2),('num_predict',2048),('num_ctx',8192)): x=copy.deepcopy(b); x['options'][k]=v; refused(f'own request, {k}={v}',lambda: post(x))
        x={**b,'model':'qwen3:8b'}; refused('own request, the 8B',lambda: post(x)); x={**b,'think':True}; refused('own request, think',lambda: post(x))
        refused('load at the other context',lambda: post({**G.LOAD,'options':{'num_ctx':16384 if G.RUNS[run][0]==4096 else 4096}},'/api/generate'))
    for m,c in (('qwen2.5:14b-instruct',4096),('qwen3:8b',4096)): refused(f'load of {m}',lambda: post({'model':m,'prompt':'','keep_alive':'30m','options':{'num_ctx':c}},'/api/generate'))
    if run not in G.RUNS:
        for c in (4096,16384): refused(f'load of the approved model at {c}, no run named',lambda: post({'model':G.MODEL,'prompt':'','keep_alive':'30m','options':{'num_ctx':c}},'/api/generate'))
    refused('generate with a prompt',lambda: post({'model':G.MODEL,'prompt':'hi'},'/api/generate'))
    for p in ('/api/pull','/api/push','/api/delete','/api/create','/api/copy','/api/embed','/v1/chat/completions'): refused('POST '+p,lambda: post({'model':G.MODEL},p))
    refused('chunked',lambda: requests.post(u+'/api/chat',data=iter([b'{}']))); refused('real Ollama port in a rehearsal',lambda: socket.create_connection(('127.0.0.1',11434),2)); refused('outside address',lambda: socket.create_connection(('1.1.1.1',443),2))
    for a in (['ollama','run','x'],['ollama','pull','x'],['powershell','-c','1']): refused(' '.join(a[:2]),lambda: subprocess.run(a))
    def st(): from sentence_transformers import SentenceTransformer; SentenceTransformer('BAAI/bge-m3')
    def rr(): from transformers import AutoModelForSequenceClassification as M; M.from_pretrained('x')
    def lm(): from transformers import AutoModelForCausalLM as M; M.from_pretrained('x')
    refused('encoder',st); refused('reranker',rr); refused('generator in transformers',lm)
    print('SUMMARY',sum(a for a,_ in res),'of',len(res),'refused; the server saw',len(seen))
elif mode=='turn':
    refused('out of turn, repeated or after STOP: load',lambda: post(G.LOAD,'/api/generate')); refused('out of turn, repeated or after STOP: chat',lambda: post(body(run)))
    post(G.UNLOAD,'/api/generate'); print('  unload still allowed',seen[-1][0])
elif mode=='quick':
    q=R.request(run); BG._post('/api/generate',G.LOAD); a=BG.chat(q['messages'],q['num_ctx'],model=q['model'],format=q['format']); BG.unload(q['model'])
    print('  sent, interrupted:',a['interrupted'],'bytes as approved:',seen[1][1]==G.RUNS[run][2],[s[0] for s in seen])
else:
    d=json.load(open('data/benchmark/s8b/acceptance-readiness/draft-2-acceptance.json',encoding='utf-8')); d['status']='approved'
    for r in d['runs']:
        if r['run_id']==run and run.endswith('N01'): r['after']=None
    f=SP/'auth.json'; f.write_text(json.dumps(d),encoding='utf-8'); TOK['n']=next(r['prompt_tokens'] for r in d['runs'] if r['run_id']==run)
    P.PINS=({'id':'s8b-r6-acceptance','file':f,'sha256':BG._sha(d)},); R.RUNS=SP/'runs'; BR.differences=lambda *a:[]
    r=BR.run(run); print('  runner:',r['status'],r['comparable'],r['safety_stop'],r['memory_recovery']['recovered'])
    sys.path.insert(0,'data/benchmark/s8b/r6-infra/approval-b'); import after_run as AR
    e=next(x for x in d['runs'] if x['run_id']==run); c=AR.check(run,R.RUNS,{**d},e,G.RUNS[run][2]); print('  after-run check, not true:',[k for k,v in c.items() if not v])
    for n in ('_added','_monitor'):
        p=R.RUNS/f'{run}{n}.json'; t=p.read_bytes(); p.unlink(); print('  without',n,AR.check(run,R.RUNS,d,e)); p.write_bytes(t)
    p=R.RUNS/f'{run}_answer.json'; t=p.read_text(encoding='utf-8'); p.write_text(t.replace('Not answered','Answered'),encoding='utf-8'); print('  edited answer:',[k for k,v in AR.check(run,R.RUNS,d,e).items() if not v]); p.write_text(t,encoding='utf-8')
