import unittest,sys,json,tempfile,struct,subprocess,ctypes.util
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from core import *
class Contracts(unittest.TestCase):
 def fixture(self):return json.loads((Path(__file__).resolve().parents[1]/'assets/example.json').read_text())
 def test_fixture_valid(self):validate(self.fixture())
 def test_duplicate_parts_rejected(self):
  c=self.fixture();c['parts'].append(c['parts'][0]);self.assertRaises(ValueError,validate,c)
 def test_escaping_id_rejected(self):
  c=self.fixture();c['stages'][0]['id']='../escape';self.assertRaises(ValueError,validate,c)
 def test_negative_fps_rejected(self):
  c=self.fixture();c['fps']=-1;self.assertRaises(ValueError,validate,c)
 def test_odd_dimensions_rejected(self):
  c=self.fixture();c['width']=961;self.assertRaises(ValueError,validate,c)
 def test_unknown_stage_rejected(self):
  c=self.fixture();c['parts'][1]['keys'][0]['stage']='absent';self.assertRaises(ValueError,validate,c)
 def test_negation_stays_with_instruction(self):
  text='Insert the shaft. Do not add a washer here.'
  self.assertEqual(sentence_groups(text),['Insert the shaft.','Do not add a washer here.'])
  self.assertEqual(caption_at(text,1),'Do not add a washer here.')
 def test_word_weighted_caption(self):self.assertEqual(caption_at('One. Two three four five.',.3),'Two three four five.')
 def test_pose_interpolates_and_holds(self):
  s=[{'id':'move','start_frame':0,'frames':11}];p={'location':[0,0,0],'keys':[{'stage':'move','u':1,'location':[0,0,10]}]}
  self.assertEqual(part_pose(p,5,s)['location'],[0,0,5]);self.assertEqual(part_pose(p,20,s)['location'],[0,0,10])
 def test_keys_hold_until_declared_start(self):
  s=[{'id':'wait','start_frame':0,'frames':10},{'id':'move','start_frame':10,'frames':11}];p={'location':[0,0,10],'keys':[{'stage':'move','u':0,'location':[0,0,10]},{'stage':'move','u':1,'location':[0,0,0]}]}
  self.assertEqual(part_pose(p,9,s)['location'],[0,0,10])
 def test_stale_source_rejected(self):
  with tempfile.TemporaryDirectory() as td:
   p=Path(td)/'key';bind_fingerprint(p,'a');bind_fingerprint(p,'a');self.assertRaises(ValueError,bind_fingerprint,p,'b')
 def test_png_truncation_rejected(self):
  with tempfile.TemporaryDirectory() as td:
   p=Path(td)/'frame.png';p.write_bytes(b'\x89PNG\r\n\x1a\nshort');self.assertFalse(png_complete(p));self.assertFalse(png_complete(p.with_name('absent')))
 def test_fingerprint_changes_with_asset(self):self.assertNotEqual(fingerprint({}, {'a':'hash1'},{}),fingerprint({}, {'a':'hash2'},{}))
 def test_last_frame_stage(self):self.assertEqual(stage_at([{'id':'a','start_frame':0},{'id':'b','start_frame':4}],4)['id'],'b')
class InputIdentity(unittest.TestCase):
 def job(self,root):
  run=root/'run';run.mkdir();code=root/'code';code.mkdir();(run/'mesh.stl').write_bytes(b'synthetic');(code/'render.py').write_text('pass')
  data={'config':{'title':'fixture'},'assets':{'mesh.stl':digest(run/'mesh.stl')},'scripts':{'render.py':digest(code/'render.py')}};data['fingerprint']=fingerprint(data['config'],data['assets'],data['scripts']);return run,code,data
 def test_changed_material_rejected(self):
  with tempfile.TemporaryDirectory() as td:
   run,code,data=self.job(Path(td));verify_inputs(run,data,code);(run/'mesh.stl').write_bytes(b'changed');self.assertRaises(ValueError,verify_inputs,run,data,code)
 def test_changed_settings_rejected(self):
  with tempfile.TemporaryDirectory() as td:
   run,code,data=self.job(Path(td));data['config']['title']='edited';self.assertRaises(ValueError,verify_inputs,run,data,code)
 def test_changed_code_rejected(self):
  with tempfile.TemporaryDirectory() as td:
   run,code,data=self.job(Path(td));(code/'render.py').write_text('edited');self.assertRaises(ValueError,verify_inputs,run,data,code)

class MediaInputs(unittest.TestCase):
 def test_synthetic_stl_closed_edges_and_size(self):
  from create_fixture import create
  with tempfile.TemporaryDirectory() as td:
   p=Path(td)/'fixture.stl';n=create(p);raw=p.read_bytes();self.assertEqual(len(raw),84+n*50);edges={}
   for i in range(n):
    values=struct.unpack_from('<12fH',raw,84+i*50);vs=[tuple(round(v,5) for v in values[j:j+3]) for j in (3,6,9)]
    for a,b in zip(vs,vs[1:]+vs[:1]):
     edge=tuple(sorted((a,b)));edges[edge]=edges.get(edge,0)+1
   self.assertTrue(all(v==2 for v in edges.values()))
 @unittest.skipUnless(ctypes.util.find_library('espeak-ng') or ctypes.util.find_library('espeak'),'Local speech library unavailable')
 def test_multiple_spoken_chapters_return_audio(self):
  script=Path(__file__).resolve().parents[1]/'scripts'
  code='import sys;sys.path.insert(0,sys.argv[1]);from pipeline import speech;a=speech("First instruction.","en",155);b=speech("Second instruction.","en",155);assert a[0]==b[0] and len(a[1])>100 and len(b[1])>100'
  subprocess.run([sys.executable,'-c',code,str(script)],check=True,timeout=10)
if __name__=='__main__':unittest.main()
