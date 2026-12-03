"""Render a manifest in Blender, with atomic PNGs and full-frame state evidence."""
from pathlib import Path
import argparse,sys,json,math,os,resource
import bpy
from mathutils import Vector
from bpy_extras.object_utils import world_to_camera_view
sys.path.insert(0,str(Path(__file__).resolve().parent))
from core import *
p=argparse.ArgumentParser();p.add_argument('--run',required=True,type=Path);p.add_argument('--frames',help='Optional start:end range for recovery');a=p.parse_args(sys.argv[sys.argv.index('--')+1:]);run=a.run.resolve();data=json.loads((run/'prepared.json').read_text());c=data['config'];stages=data['stages'];fps=float(Fraction(str(c['fps'])))
verify_inputs(run,data,Path(__file__).parent)
bind_fingerprint(run/'render.fingerprint',data['fingerprint'])
bpy.ops.wm.read_factory_settings(use_empty=True)
s=bpy.context.scene;s.world=bpy.data.worlds.new('InstructionWorld');s.world.color=(.86,.89,.91)
s.render.engine='BLENDER_WORKBENCH';s.render.resolution_x=c['width'];s.render.resolution_y=c['height'];s.render.resolution_percentage=100;s.render.image_settings.file_format='PNG';s.render.fps=round(fps)
s.display.shading.color_type='OBJECT';s.display.shading.light='STUDIO';s.display.shading.show_cavity=True;s.display.shading.cavity_type='BOTH';s.display.shading.background_type='WORLD';s.view_settings.view_transform='Standard';s.display.render_aa='8'

def ring(name,r,ri,z0,z1,seg=32):
 vs=[]
 for z,rad in ((z0,r),(z1,r),(z0,ri),(z1,ri)):vs.extend((rad*math.cos(i*math.tau/seg),rad*math.sin(i*math.tau/seg),z) for i in range(seg))
 faces=[]
 for i in range(seg):
  j=(i+1)%seg;faces.extend(((i,j,seg+j,seg+i),(2*seg+i,3*seg+i,3*seg+j,2*seg+j),(i,2*seg+i,2*seg+j,j),(seg+i,seg+j,3*seg+j,3*seg+i)))
 me=bpy.data.meshes.new(name);me.from_pydata(vs,[],faces);me.update();o=bpy.data.objects.new(name,me);s.collection.objects.link(o);return o

objects={}
for part in c['parts']:
 name=part['id'];shape=part['shape'];color=part.get('color',[.4,.5,.6,1])
 if shape in ('box','plate'):
  bpy.ops.mesh.primitive_cube_add(size=1);ob=bpy.context.object;ob.scale=part['size'];bpy.ops.object.transform_apply(location=False,rotation=False,scale=True)
  if shape=='plate':
   bpy.ops.mesh.primitive_cylinder_add(vertices=32,radius=part['hole_diameter']/2,depth=part['size'][2]+2);cut=bpy.context.object
   mod=ob.modifiers.new('Clearance bore','BOOLEAN');mod.object=cut;mod.operation='DIFFERENCE';bpy.context.view_layer.objects.active=ob;bpy.ops.object.modifier_apply(modifier=mod.name);bpy.data.objects.remove(cut,do_unlink=True)
 elif shape=='nut':ob=ring(name,part['across_flats']/math.sqrt(3),part['hole_diameter']/2,0,part['thickness'],6)
 elif shape=='screw':
  ob=bpy.data.objects.new(name,None);s.collection.objects.link(ob)
  shaft=ring(name+' shaft',part['shaft_diameter']/2,.01,-part['length'],0,24);shaft.parent=ob;shaft.color=color
  head=ring(name+' socket head',part['head_diameter']/2,part.get('socket_diameter',part['shaft_diameter']*.6)/2,0,part['head_height'],24);head.parent=ob;head.color=color
 else:
  bpy.ops.wm.stl_import(filepath=str(run/part['file']));ob=bpy.context.object
  # Printing flips are caller-declared mesh transforms, separate from the animation track.
  if part.get('mesh_rotation_deg'):
   from mathutils import Euler
   ob.data.transform(Euler(tuple(math.radians(v) for v in part['mesh_rotation_deg'])).to_matrix().to_4x4())
 ob.name=name;ob.color=color;objects[name]=ob
cd=bpy.data.cameras.new('Continuous camera');cam=bpy.data.objects.new('Continuous camera',cd);s.collection.objects.link(cam);cd.type='ORTHO';cd.clip_end=10000;s.camera=cam
frames=run/'frames';frames.mkdir(exist_ok=True);evidence=[];repaired=[]
selected=None
if a.frames:
 start,end=map(int,a.frames.split(':'));selected=range(start,end)
for frame in range(data['frames']):
 stage=stage_at(stages,frame);idx=stages.index(stage)
 for part in c['parts']:
  pose=part_pose(part,frame,stages);ob=objects[part['id']];ob.location=pose['location'];ob.rotation_euler=[math.radians(v) for v in pose['rotation_deg']]
 view=stage['camera'];previous=stages[max(0,idx-1)]['camera'];u=ease((frame-stage['start_frame'])/max(1,min(1.5*fps,stage['frames']*.35)))
 target=Vector(interpolate(previous['target'],view['target'],u));scale=previous['scale']+(view['scale']-previous['scale'])*u
 az=math.radians(previous['azimuth']+(view['azimuth']-previous['azimuth'])*u);el=math.radians(previous['elevation']+(view['elevation']-previous['elevation'])*u)
 cam.location=target+Vector((500*math.sin(az)*math.cos(el),-500*math.cos(az)*math.cos(el),500*math.sin(el)));cam.rotation_euler=(target-cam.location).to_track_quat('-Z','Y').to_euler();cd.ortho_scale=scale
 bpy.context.view_layer.update()
 for check in c.get('checks',[]):
  first=next(q for q in stages if q['id']==check['from_stage'])
  if frame<first['start_frame']:continue
  if check['type']!='coincident_xy':raise ValueError('Unsupported check')
  aa,bb=(objects[v].location for v in check['parts'])
  assert math.hypot(aa.x-bb.x,aa.y-bb.y)<=check.get('tolerance',.01),'Alignment failure'
 labels=[]
 for part in c['parts']:
  if not part.get('label') or stage['id'] not in part.get('label_stages',[stage['id']]):continue
  pos=objects[part['id']].matrix_world@Vector(part.get('label_anchor',[0,0,0]));pt=world_to_camera_view(s,cam,pos)
  labels.append({'text':part['label'],'x':pt.x*c['width'],'y':(1-pt.y)*c['height']})
 evidence.append({'frame':frame,'camera':list(cam.location),'target':list(target),'quaternion':list(cam.rotation_euler.to_quaternion()),'scale':scale,'labels':labels,'positions':{k:list(v.location) for k,v in objects.items()}})
 destination=frames/f'{frame:06d}.png'
 if selected is not None and frame not in selected:continue
 if png_complete(destination):continue
 if destination.exists():repaired.append(frame)
 tmp=frames/f'.pending-{frame:06d}.png';s.render.filepath=str(tmp);bpy.ops.render.render(write_still=True);os.replace(tmp,destination)
 if frame%48==0:print('FRAME',frame,'PEAK_MIB',resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024,flush=True)
# Recompute labels/state even for cached frames; resuming must not lose annotations.
write_json(run/'states.json',evidence)
bpy.ops.wm.save_as_mainfile(filepath=str(run/'scene.blend'))
write_json(run/'render-report.json',{'frames_evaluated':len(evidence),'repaired':repaired,'fingerprint':data['fingerprint'],'checks':'all declared alignment checks passed'})
