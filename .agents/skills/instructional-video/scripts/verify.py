"""Decode every frame and, when supplied, exercise the native browser player."""
from pathlib import Path
from fractions import Fraction
import json,math,base64,hashlib,html
from core import *

def verify_video(run,chrome=None):
    import av,numpy as np
    data=json.loads((run/'prepared.json').read_text());verify_inputs(run,data,Path(__file__).parent);c=data['config'];fps=Fraction(str(c['fps']));video=run/'tutorial.mp4';qa=run/'qa';qa.mkdir(exist_ok=True);expected=data['frames'];selected={0,expected-1}|{s['start_frame']+round((s['frames']-1)*.8) for s in data['stages']};images=[]
    with av.open(str(video)) as source:
        stream=source.streams.video[0];assert (stream.width,stream.height)==(c['width'],c['height']);assert Fraction(stream.average_rate)==fps
        assert stream.codec_context.name=='h264';count=0
        for i,frame in enumerate(source.decode(stream)):
            assert abs(float(frame.time)-float(Fraction(i,1)/fps))<.00001,'Frame clock mismatch'
            if i in selected:
                im=frame.to_image();im.save(qa/f'decoded-{i:06d}.png');images.append(hashlib.sha256(im.tobytes()).hexdigest())
            count+=1
        assert count==expected,(count,expected)
        duration=float(stream.duration*stream.time_base);assert abs(duration-float(Fraction(expected,1)/fps))<float(1/fps)
    peak=0;samples=0
    with av.open(str(video)) as source:
        stream=source.streams.audio[0];assert stream.codec_context.name=='aac'
        for frame in source.decode(stream):samples+=frame.samples;peak=max(peak,float(np.max(np.abs(frame.to_ndarray()))))
        audio_seconds=samples/stream.rate;assert abs(audio_seconds-duration)<.12
        if data['narrated']:assert peak>.01,'Narration is silent'
    assert len(set(images))>=2,'No observed visual change'
    states=json.loads((run/'states.json').read_text());assert len(states)==expected
    translations=[];angles=[]
    for aa,bb in zip(states,states[1:]):
        translations.append(math.dist(aa['camera'],bb['camera'])/max(.001,math.dist(aa['camera'],aa['target'])))
        angles.append(2*math.acos(min(1,abs(sum(a*b for a,b in zip(aa['quaternion'],bb['quaternion']))))))
    assert max(translations,default=0)<=c.get('max_camera_step_ratio',.25),'Camera translation jump'
    assert max(angles,default=0)<=c.get('max_camera_angle_step',.25),'Camera angle jump'
    report={'frames':count,'fps':str(fps),'duration_seconds':duration,'audio_seconds':audio_seconds,'audio_peak':peak,'narrated':data['narrated'],'sampled_distinct_images':len(set(images)),'max_camera_step_ratio':max(translations,default=0),'max_camera_angle_step':max(angles,default=0),'sha256':digest(video),'browser':{'status':'not run; supply --chrome'}}
    if chrome:
        from browser_helpers import serve,browser,Session,eventually
        from urllib.request import Request,urlopen
        (run/'index.html').write_text('<!doctype html><meta charset="utf-8"><title>'+html.escape(c['title'])+'</title><video controls preload="auto" width="'+str(c['width'])+'" src="tutorial.mp4"></video>')
        with serve(run) as url:
            with urlopen(Request(url+'tutorial.mp4',headers={'Range':'bytes=4-31'})) as response:assert response.status==206 and response.read()==video.read_bytes()[4:32]
            with browser(chrome) as socket:
                session=Session(socket);session.call('Emulation.setDeviceMetricsOverride',width=c['width'],height=c['height']+60,deviceScaleFactor=1,mobile=False);session.call('Page.navigate',url=url)
                eventually(lambda:session.script("document.querySelector('video')?.readyState>=2"))
                metadata=session.script("(()=>{let v=document.querySelector('video');return {w:v.videoWidth,h:v.videoHeight,d:v.duration,controls:v.controls,error:!!v.error}})()")
                assert metadata['w']==c['width'] and metadata['h']==c['height'] and metadata['controls'] and not metadata['error'];assert abs(metadata['d']-duration)<.2
                times=[(s['start_frame']+.8*(s['frames']-1))/float(fps) for s in data['stages']];painted=[]
                for t in times:
                    result=session.script(f"""(async()=>{{const v=document.querySelector('video');await new Promise(r=>{{v.requestVideoFrameCallback(r);v.currentTime={t};}});const c=document.createElement('canvas');c.width=64;c.height=36;let x=c.getContext('2d');x.drawImage(v,0,0,64,36);let hash=0;for(let n of x.getImageData(0,0,64,36).data)hash=(hash*31+n)|0;return {{time:v.currentTime,hash}};}})()""")
                    assert abs(result['time']-t)<.1;painted.append(result['hash'])
                assert len(set(painted))>=2,'Browser scene did not change after seek'
                before=session.script("document.querySelector('video').currentTime")
                session.script("document.querySelector('video').muted=true;document.querySelector('video').play()")
                eventually(lambda:session.script(f"document.querySelector('video').currentTime>{before+.05}"));session.script("document.querySelector('video').pause()")
                (qa/'browser.png').write_bytes(base64.b64decode(session.call('Page.captureScreenshot',format='png')['data']))
                report['browser']={'status':'passed','native_controls':True,'byte_ranges':True,'painted_seeks':times,'play_pause':True}
    write_json(qa/'verification.json',report);print(json.dumps(report,indent=2));return report
