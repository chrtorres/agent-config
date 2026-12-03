"""Run the portable synthetic instructional-video workflow in a fresh output tree."""
from pathlib import Path
import argparse,sys,shutil,subprocess,json,os
p=argparse.ArgumentParser();p.add_argument('--output',required=True,type=Path);p.add_argument('--blender');p.add_argument('--chrome');p.add_argument('--memory',default='4G');p.add_argument('--silent',action='store_true');a=p.parse_args()
root=Path(__file__).resolve().parent.parent;destination=a.output.resolve()
if destination.exists():raise SystemExit('Output must be new')
destination.mkdir(parents=True);source=destination/'bundle';shutil.copytree(root,source,ignore=shutil.ignore_patterns('__pycache__'));run=destination/'run';logs=[]
def execute(command):
    result=subprocess.run(command,text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=300);logs.append({'command':command,'exit_code':result.returncode,'output':result.stdout});(destination/'execution.json').write_text(json.dumps(logs,indent=2))
    if result.returncode:raise SystemExit(result.stdout)
blender=a.blender or shutil.which('blender')
if not blender:raise SystemExit('Blender is required; nothing was installed')
# Exercise real STL input copying/import without embedding a private mesh in the bundle.
execute([sys.executable,str(source/'scripts/create_fixture.py'),'--output',str(destination/'fixture.stl')])
config=json.loads((source/'assets/example.json').read_text());config['parts'][0]['shape']='stl';config['parts'][0]['file']=str(destination/'fixture.stl')
manifest=destination/'fixture.json';manifest.write_text(json.dumps(config,indent=2))
prepare=[sys.executable,str(source/'scripts/pipeline.py'),'prepare','--config',str(manifest),'--run',str(run)]
if a.silent:prepare.append('--silent')
execute(prepare)
render=[blender,'-b','-t','2','--python-exit-code','1','--python',str(source/'scripts/render.py'),'--','--run',str(run)]
# Use the host's existing systemd user manager when available; never install or alter its settings.
if shutil.which('systemd-run') and subprocess.run(['systemctl','--user','show-environment'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL).returncode==0:
    render=['systemd-run','--user','--wait','--pipe','--collect','-p','MemoryMax='+a.memory,'-p','MemorySwapMax=512M']+render
else:
    raise SystemExit('No systemd user memory cap available. Run the documented renderer in an equivalent external memory-limited job.')
execute(render);execute([sys.executable,str(source/'scripts/pipeline.py'),'encode','--run',str(run)])
verify=[sys.executable,str(source/'scripts/pipeline.py'),'verify','--run',str(run)]
if a.chrome:verify+=['--chrome',a.chrome]
execute(verify)
print('Synthetic tutorial verified:',run/'tutorial.mp4')
