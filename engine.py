"""Local ToneHub capture and NAM training backend. All paths are relative to this installation."""
import sys,os,re,struct,base64,hashlib,datetime,json,subprocess,wave,shutil,uuid,traceback
from pathlib import Path
APP=Path(__file__).resolve().parent
HOME=APP.parent
LIB=HOME/'NAM-Library'
VST=Path(os.environ['ProgramFiles'])/'Common Files/VST3'
sys.path.insert(0,str(HOME/'.deps'))
STIM=APP/'stim.wav'
def sha(b):return hashlib.sha256(b).hexdigest()
def scan(path):
    tracks=re.split(r'(?m)^  <TRACK\b',path.read_text(encoding='utf-8-sig'))[1:]
    for index,track in enumerate(tracks,1):
        name=re.search(r'(?m)^    NAME (.*)$',track)
        name=name[1].strip('"') if name else str(index)
        matches=re.findall(r'(?ms)^      BYPASS 0 0 [^\n]*\n      <VST [^\n]*STL ToneHub\.vst3[^\n]*\n(.*?)^      >',track)
        for slot,m in enumerate(matches,1):
            b=b''.join(base64.b64decode(x.strip()) for x in m.splitlines())
            c=b[68:68+struct.unpack_from('<I',b,60)[0]]
            if not c.startswith(b'VstW'):raise ValueError('Unsupported ToneHub state on '+name)
            fields=dict(re.findall(r'"(ProfileName|ProfilePack|TraceName|TraceUserName|TraceAmplifier)"\s*:\s*"([^"]+)"',c.decode(errors='ignore')))
            info=[name,fields.get('ProfilePack') or fields.get('TraceUserName','Custom'),fields.get('ProfileName') or fields.get('TraceName','Custom'),fields.get('TraceAmplifier','')]
            yield f'{index}-{slot}-'+sha(c),[re.sub(r'[\t\r\n]',' ',x) for x in info],c

def check():
    if (group/'stop').exists():raise InterruptedError('Stopped by user')
def audio(folder,plugin,state):
    folder.mkdir()
    src=folder/'state.bin'
    src.write_bytes(state)
    dest=folder/'audio.wav'
    with (folder/'render.log').open('w') as log:
        subprocess.run([APP/'ToneProbe.exe',VST/(plugin+'.vst3'),src,folder,STIM,dest],stdout=log,stderr=subprocess.STDOUT,timeout=180,check=True,creationflags=subprocess.CREATE_NO_WINDOW)
    check()
    data=dest.read_bytes()
    if b'Failed to read DSP' in (folder/'render.log').read_bytes():raise ValueError('DSP failed to load')
    y=np.frombuffer(data,dtype='<f4',offset=data.index(b'data')+8).reshape(-1,2)[:,0].copy()
    if len(y)!=len(x) or not np.isfinite(y).all() or y.std()<.0001 or (y-x).std()<.0001:raise ValueError('Invalid, silent or bypassed render')
    return y

def train(y,steps,seed,warm):
    t.manual_seed(seed)
    X,Y=[t.tensor(a,device='cuda') for a in (x,y)]
    net=t.nn.LSTM(1,32,2).cuda()
    head=t.nn.Linear(32,1).cuda()
    with t.no_grad():
        net.weight_ih_l0.mul_(30)
        net.bias_ih_l0[32:64].fill_(1.8)
    if warm:
        a,b,*_=t.load(warm,map_location='cpu',weights_only=True)
        net.load_state_dict(a)
        head.load_state_dict(b)
    opt=t.optim.Adam([*net.parameters(),*head.parameters()],lr=.0004 if warm else .004,fused=True)
    def run(a):return head(net(a.unsqueeze(-1))[0]).squeeze(-1)
    best=float('inf')
    # Reserve two seconds from the original DI section. Quiet repeats use only the first ten seconds.
    val_start=88*48000
    for j in range(steps+1):
        if j%100==0:check()
        if j in (steps*11//30,steps*21//30,steps*27//30):opt.param_groups[0]['lr']*=.4
        start=t.randint(48000,96*48000-768,(48,),device='cuda')
        start=t.where(start>=val_start-768,start+3*48000,start)
        k=start+t.arange(768,device='cuda')[:,None]
        a,b=X[k],Y[k]
        a[:,:2]=0
        b[:,:2]=0
        e=run(a)[192:]-b[192:]
        loss=100*(e.square().mean()+2*e.diff(dim=0).square().mean()+.25*e[-100:,:2].square().mean())
        opt.zero_grad()
        loss.backward()
        t.nn.utils.clip_grad_norm_(net.parameters(),1)
        opt.step()
        if j%1000==0 or j==steps:
            with t.no_grad():
                v,r=[z[val_start:val_start+96000].reshape(16,-1).T for z in (X,Y)]
                dc=run(t.zeros(3000,1,device='cuda'))[-1,0]
                score=float((run(v)[1500:]-dc-r[1500:]).square().mean()/r[1500:].square().mean())
                if score<best:
                    best=score
                    t.save((net.state_dict(),head.state_dict(),score,j),job/'best.pt')
                print(f'Step {j}/{steps}    Validation ESR {score:.4f}    Best {best:.4f}',flush=True)
    return t.load(job/'best.pt',map_location='cpu',weights_only=True)

def export(model,name):
    n,d,score,step=model
    net=t.nn.LSTM(1,32,2)
    net.load_state_dict(n)
    with t.no_grad():_,(hs,cs)=net(t.zeros(5000,1,1))
    w=[]
    for j in range(2):
        a,g,u,v=[n[f'{k}_l{j}'] for k in ['weight_ih','weight_hh','bias_ih','bias_hh']]
        for z in [t.cat([a,g],1),u+v,hs[j],cs[j]]:w.extend(z.flatten().tolist())
    w+=d['weight'].flatten().tolist()+(-(d['weight']@hs[-1,0])).tolist()
    p=job/(name+'.nam')
    p.write_text(json.dumps(dict(version='0.5.4',metadata={'name':name},architecture='LSTM',config=dict(input_size=1,hidden_size=32,num_layers=2),sample_rate=48000,weights=w),allow_nan=False))
    return p

def qualifies(esr,quiet,level,peak):
    return esr<.25 and quiet<.001 and abs(level)<3 and peak<1

def process(key,info,c,steps,seed,warm,trial):
    global job
    check()
    job=group/key[:12]
    job.mkdir()
    label=re.sub('[^a-zA-Z0-9+-]+','-',info[1]+'-'+info[2]).strip('-')[:64] or 'Custom'
    name=label+'-'+group.name+'-'+key.split('-')[0]+'-'+key.split('-')[1]
    print('Rendering '+label,flush=True)
    y=audio(job/'reference','STL ToneHub',c)
    model=train(y,steps,seed,warm)
    p=export(model,name)
    print('Testing export in Neural Amp Modeler',flush=True)
    s=str(p).encode()
    state=struct.pack('<I',22)+b'###NeuralAmpModeler###'+struct.pack('<I',6)+b'0.7.13'+struct.pack('I',len(s))+s+struct.pack('<I12dI',0,0,-80,5,5,5,0,0,0,0,0,12,0,0)
    z=audio(job/'NAM','NeuralAmpModeler',state)
    if s not in (job/'NAM/measured-component.bin').read_bytes():raise ValueError('NAM did not retain the model path')
    a,b=[v[-624000:-48000] for v in (y,z)]
    r=float(np.corrcoef(a,b)[0,1])
    esr=float(np.mean((a-b)**2)/np.mean(a*a))
    level=float(20*np.log10(b.std()/a.std()))
    peak=float(abs(z[-24000:]).max())
    summary=f'Correlation {r:.2%}   ESR {esr:.4f}   Level {level:+.2f} dB   Silence {peak:.2g}'
    print(summary,flush=True)
    with wave.open(str(job/'AB.wav'),'wb') as w:
        w.setparams((1,3,48000,0,'NONE','NONE'))
        pair=np.concatenate([a,np.zeros(24000),b])
        w.writeframes((pair.clip(-.99999,.99999)*8388608).astype('<i4').view('u1').reshape(-1,4)[:,:3].tobytes())
    accepted=not trial and qualifies(esr,peak,level,abs(z).max())
    status='Library' if accepted else 'Review only'
    meta=dict(version='1.0',source=str(project),track=info,key=key,seed=seed,steps=steps,warm=warm,selected=model[3],validation=model[2],correlation=r,esr=esr,level_db=level,silence_peak=peak,model=p.name,sha256=sha(p.read_bytes()),stimulus=sha(STIM.read_bytes()),status=status)
    (job/'run.json').write_text(json.dumps(meta,indent=2,allow_nan=False))
    if accepted:
        (LIB/'Current').mkdir(exist_ok=True,parents=True)
        with (LIB/'Current'/p.name).open('xb') as f:f.write(p.read_bytes())
    if not trial:
        with (LIB/'NAM-Retraining-Log.md').open('a',encoding='utf8') as log:
            log.write(f'\n\n## {group.name} | {label}\n\n{status} | {steps} steps | seed {seed} | selected {model[3]} | {summary}\n\nModel `{p.name}` | Details `Runs/{group.name}/{job.name}/run.json`\n')
    print(status+'   '+p.name,flush=True)
    for d in ['reference','NAM']:(job/d/'audio.wav').unlink()

if __name__=='__main__':
    sys.stdout.reconfigure(encoding='utf8',line_buffering=True)
    project=Path(sys.argv[2])
    choices=list(scan(project))
    if sys.argv[1]=='scan':
        for key,info,c in choices:print('\t'.join([key,*info]))
        sys.exit()
    import numpy as np,torch as t
    if not t.cuda.is_available():raise RuntimeError('NVIDIA CUDA unavailable. Check the driver and .deps folder.')
    steps,seed=map(int,sys.argv[3:5])
    trial=sys.argv[1]=='test'
    group=job=Path(sys.argv[5])
    warm='' if sys.argv[6]=='-' else sys.argv[6]
    keys=sys.argv[7:]
    queue=[v for v in choices if v[0] in keys]
    if not queue or len(queue)!=len(keys):raise ValueError('Saved project changed. Rescan before training.')
    if not STIM.exists() or not (APP/'stim.sha256').exists():
        raise ValueError('Run prepare_audio.py with six DI files first. See BUILD.md.')
    with wave.open(str(STIM),'rb') as f:
        assert f.getparams()[:4]==(1,3,48000,5472000)
        a=np.frombuffer(f.readframes(f.getnframes()),dtype='u1').reshape(-1,3)
        x=(a[:,2].view('i1').astype('f')*65536+a[:,1].astype('f')*256+a[:,0])/8388608
    if sha(STIM.read_bytes())!=(APP/'stim.sha256').read_text().strip():
        raise ValueError('Expected the matching stimulus. Restore both stim.wav and stim.sha256 before training.')
    print(t.cuda.get_device_name(0))
    failed=0
    for key,info,c in queue:
        job=group
        try:process(key,info,c,steps,seed,warm,trial)
        except InterruptedError:sys.exit(2)
        except Exception:
            traceback.print_exc()
            failed+=1
    sys.exit(int(bool(failed)))
