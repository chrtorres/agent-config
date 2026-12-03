"""Check prerequisites without installing; paths are discovered or supplied."""
import argparse,importlib.metadata as m,ctypes.util,shutil,json,re,subprocess
p=argparse.ArgumentParser();p.add_argument('--blender');p.add_argument('--chrome');p.add_argument('--speech-library');a=p.parse_args()
r={'python':{},'blender':a.blender or shutil.which('blender'),'chrome':a.chrome or next((shutil.which(x) for x in ('google-chrome','chromium','chromium-browser') if shutil.which(x)),None),'speech_library':a.speech_library or ctypes.util.find_library('espeak-ng') or ctypes.util.find_library('espeak')};ok=True
for name,minimum in {'av':(17,1,0),'numpy':(2,2,6),'Pillow':(12,3,0),'websocket-client':(1,2,3)}.items():
    try:
        version=m.version(name);numbers=tuple(int(v) for v in re.findall(r'\d+',version)[:3]);meets=numbers>=minimum;r['python'][name]={'version':version,'meets_minimum':meets};ok=ok and meets
    except m.PackageNotFoundError:r['python'][name]={'version':None,'meets_minimum':False};ok=False
if r['blender']:
    try:
        version=subprocess.check_output([r['blender'],'--version'],text=True).splitlines()[0];v=tuple(int(n) for n in re.findall(r'\d+',version)[:2]);r['blender_version']=version;ok=ok and v>=(4,5)
    except (OSError,subprocess.SubprocessError):ok=False
else:ok=False
try:
    import av
    r['codecs']={name:bool(av.codec.Codec(name,'w')) for name in ('libx264','aac')}
except (ImportError,ValueError):r['codecs']={};ok=False
ok=ok and bool(r['speech_library']);r['required_ready']=ok;r['browser_check']='supply/discover a browser for native playback QA' if not r['chrome'] else 'available by path; actual playback still needs testing'
print(json.dumps(r,indent=2));raise SystemExit(0 if ok else 1)
