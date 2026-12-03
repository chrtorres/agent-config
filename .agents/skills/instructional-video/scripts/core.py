"""Manifest, timeline, captions and resumable-render contracts (stdlib only)."""
from pathlib import Path
from fractions import Fraction
import hashlib,json,math,re,os

def digest(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def validate(c):
    fps=Fraction(str(c['fps']))
    if fps<=0:raise ValueError('fps must be positive')
    if c['width']<320 or c['height']<240 or c['width']%2 or c['height']%2:raise ValueError('Use even video dimensions, at least 320x240')
    if not c.get('stages') or not c.get('parts'):raise ValueError('Stages and parts required')
    for field in ('stages','parts'):
        names=[r['id'] for r in c[field]]
        if any(not re.fullmatch(r'[a-z][a-z0-9_-]*',n) for n in names):raise ValueError('Use safe lowercase stage/part ids')
        if len(set(names))!=len(names):raise ValueError('Duplicate '+field+' id')
    for stage in c['stages']:
        if not stage.get('narration') or float(stage.get('min_seconds',3))<=0:raise ValueError('Positive stage duration and narration required')
        if stage.get('status','demonstration') not in ('demonstration','verified','trial','schematic'):raise ValueError('Unknown evidence status')
    stages={s['id'] for s in c['stages']}
    for p in c['parts']:
        if p['shape'] not in ('plate','nut','screw','box','stl'):raise ValueError('Unsupported shape')
        if p['shape']=='stl' and not p.get('file'):raise ValueError('STL path required')
        for key in p.get('keys',[]):
            if key['stage'] not in stages or not 0<=key.get('u',0)<=1:raise ValueError('Invalid animation key')
    return c

def sentence_groups(text):
    # Never cut arbitrary word counts: dropping "Do not" reverses an instruction.
    return [s.strip() for s in re.split(r'(?<=[.!?])\s+',text.strip()) if s.strip()]

def caption_at(text,progress):
    groups=sentence_groups(text);total=sum(len(g.split()) for g in groups);at=max(0,min(1,progress))*total;count=0
    for g in groups:
        count+=len(g.split())
        if at<count:return g
    return groups[-1]

def ease(x):x=max(0,min(1,x));return x*x*(3-2*x)

def interpolate(a,b,u):return [x+(y-x)*u for x,y in zip(a,b)]

def key_frame(key,stages):
    s=next(s for s in stages if s['id']==key['stage'])
    return s['start_frame']+round(key.get('u',0)*max(0,s['frames']-1))

def part_pose(part,frame,stages):
    base={'location':part.get('location',[0,0,0]),'rotation_deg':part.get('rotation_deg',[0,0,0])}
    for field in base:
        keys=[(0,base[field])]+[(key_frame(k,stages),k[field]) for k in part.get('keys',[]) if field in k]
        keys.sort(key=lambda x:x[0])
        previous=keys[0]
        for current in keys[1:]:
            if frame<current[0]:
                u=ease((frame-previous[0])/max(1,current[0]-previous[0]));base[field]=interpolate(previous[1],current[1],u);break
            previous=current
        else:base[field]=previous[1]
    return base

def stage_at(stages,frame):return next((s for s in reversed(stages) if frame>=s['start_frame']),stages[0])

def fingerprint(config,assets,scripts):
    payload={'config':config,'assets':assets,'scripts':scripts}
    return hashlib.sha256(json.dumps(payload,sort_keys=True,separators=(',',':')).encode()).hexdigest()

def bind_fingerprint(path,value):
    path=Path(path)
    if path.exists() and path.read_text().strip()!=value:raise ValueError('Stale render: inputs changed; use a fresh output directory')
    path.write_text(value+'\n')

def write_json(path,data):
    path=Path(path);tmp=path.with_suffix(path.suffix+'.tmp');tmp.write_text(json.dumps(data,indent=2)+'\n');os.replace(tmp,path)

def png_complete(path):
    # Structural completeness is checked before resume; Pillow verification follows in the renderer/encoder.
    try:
        with Path(path).open('rb') as f:
            if f.read(8)!=b'\x89PNG\r\n\x1a\n':return False
            f.seek(-12,2);return f.read()==b'\x00\x00\x00\x00IEND\xaeB`\x82'
    except (OSError,ValueError):return False

def verify_inputs(run,data,script_root):
    """Reject changed cached material, prepared settings, or executable sources."""
    run=Path(run).resolve();script_root=Path(script_root).resolve()
    if fingerprint(data['config'],data['assets'],data['scripts'])!=data['fingerprint']:raise ValueError('Prepared settings changed; prepare a fresh run')
    for name,value in data['assets'].items():
        path=(run/name).resolve()
        if not path.is_relative_to(run) or not path.is_file() or digest(path)!=value:raise ValueError('Material input changed: '+name)
    for name,value in data['scripts'].items():
        path=(script_root/name).resolve()
        if not path.is_relative_to(script_root) or not path.is_file() or digest(path)!=value:raise ValueError('Prepared source changed: '+name)
