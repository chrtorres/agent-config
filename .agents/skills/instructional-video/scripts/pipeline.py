"""Prepare a frame clock and local narration, encode, and verify a tutorial."""
from pathlib import Path
from fractions import Fraction
import argparse,json,sys,ctypes as C,ctypes.util,math,wave,shutil,re
from core import *

_speech_engine=None

def speech(text,voice,rate,library=None):
    global _speech_engine
    # eSpeak's process-wide engine must stay initialized across chapter synthesis.
    # Reinitializing after Terminate can deadlock in some installed runtimes.
    if _speech_engine is None:
        library=library or ctypes.util.find_library('espeak-ng') or ctypes.util.find_library('espeak')
        if not library:raise RuntimeError('Supply --speech-library or install an approved eSpeak runtime; --silent is explicit only')
        lib=C.CDLL(library);lib.espeak_Initialize.argtypes=[C.c_int,C.c_int,C.c_char_p,C.c_int];sr=lib.espeak_Initialize(2,0,None,0)
        if sr<=0:raise RuntimeError('Speech runtime failed to initialize')
        callback_type=C.CFUNCTYPE(C.c_int,C.POINTER(C.c_short),C.c_int,C.c_void_p);chunks=[]
        @callback_type
        def callback(ptr,count,events):
            if count>0:chunks.append(C.string_at(ptr,count*2))
            return 0
        lib.espeak_SetSynthCallback.argtypes=[callback_type];lib.espeak_SetSynthCallback(callback)
        lib.espeak_Synth.argtypes=[C.c_void_p,C.c_size_t,C.c_uint,C.c_int,C.c_uint,C.c_uint,C.c_void_p,C.c_void_p]
        _speech_engine=(lib,sr,callback,chunks)
    lib,sr,callback,chunks=_speech_engine;chunks.clear()
    if lib.espeak_SetVoiceByName(voice.encode())!=0:raise ValueError('Requested voice is unavailable')
    lib.espeak_SetParameter(1,rate,0)
    raw=text.encode()+b'\0';buf=C.create_string_buffer(raw)
    if lib.espeak_Synth(buf,len(raw),0,1,0,1,None,None)!=0:raise RuntimeError('Speech synthesis failed')
    lib.espeak_Synchronize();audio=b''.join(chunks)
    if not audio:raise RuntimeError('Empty narration')
    return sr,audio

def prepare(args):
    source=args.config.resolve();config=validate(json.loads(source.read_text()));run=args.run.resolve()
    if run.exists():raise ValueError('Use a fresh run directory for preparation')
    # Resolve material inputs before making the output tree.
    sources={p['id']:(source.parent/p['file']).resolve() for p in config['parts'] if p['shape']=='stl'}
    for asset in sources.values():
        if not asset.is_file():raise ValueError('Missing STL input: '+str(asset))
    run.mkdir(parents=True);assets={}
    if sources:(run/'inputs').mkdir()
    for part in config['parts']:
        if part['id'] in sources:
            relative='inputs/'+str(len(assets))+'.stl';shutil.copy2(sources[part['id']],run/relative);part['file']=relative;assets[relative]=digest(run/relative)
    fps=Fraction(str(config['fps']));stages=[];frame=0;audio=bytearray();sample_rate=None
    for stage in config['stages']:
        if args.silent:sr,raw=22050,b''
        else:sr,raw=speech(stage['narration'],config.get('voice','en'),config.get('speech_rate',155),args.speech_library)
        if sample_rate is not None and sample_rate!=sr:raise ValueError('Narration sample rates differ')
        sample_rate=sr
        duration=max(stage.get('min_seconds',3),len(raw)/2/sr+1)
        count=math.ceil(Fraction(str(duration))*fps);end=round(float(Fraction(frame+count,1)/fps)*sr);begin=round(float(Fraction(frame,1)/fps)*sr)
        block=b'\0'*(round(.3*sr)*2)+raw;audio.extend(block[:(end-begin)*2].ljust((end-begin)*2,b'\0'))
        stages.append(dict(stage,start_frame=frame,frames=count));frame+=count
    with wave.open(str(run/'narration.wav'),'wb') as w:w.setnchannels(1);w.setsampwidth(2);w.setframerate(sample_rate);w.writeframes(audio)
    scripts={p.name:digest(p) for p in Path(__file__).parent.glob('*.py')}
    result={'config':config,'stages':stages,'frames':frame,'sample_rate':sample_rate,'narrated':not args.silent,'assets':assets,'scripts':scripts,'fingerprint':fingerprint(config,assets,scripts)}
    write_json(run/'prepared.json',result);print(json.dumps({'frames':frame,'seconds':float(Fraction(frame,1)/fps),'narrated':not args.silent}))

def fonts(args):
    from PIL import ImageFont
    def get(explicit,bold=False):
        if explicit:return explicit
        import subprocess
        fc=shutil.which('fc-match')
        if fc:
            return subprocess.check_output([fc,'-f','%{file}','sans-serif:style=Bold' if bold else 'sans-serif'],text=True).strip()
        return 'DejaVuSans-Bold.ttf' if bold else 'DejaVuSans.ttf'
    return get(args.font),get(args.bold_font,True)

def encode(args):
    import av,numpy as np
    from PIL import Image,ImageDraw,ImageFont
    run=args.run.resolve();data=json.loads((run/'prepared.json').read_text());verify_inputs(run,data,Path(__file__).parent);c=data['config'];fps=Fraction(str(c['fps']));width,height=c['width'],c['height'];states=json.loads((run/'states.json').read_text());font,bold=fonts(args)
    if len(states)!=data['frames']:raise ValueError('Missing frame evidence')
    # Verify the whole sequence before opening the deliverable, including resumed frames.
    for i in range(data['frames']):
        path=run/'frames'/f'{i:06d}.png'
        if not png_complete(path):raise ValueError('Incomplete PNG; rerun renderer: '+str(i))
        with Image.open(path) as image:image.verify()
    large=ImageFont.truetype(bold,max(15,round(width*.025)));normal=ImageFont.truetype(font,max(12,round(width*.019)));small=ImageFont.truetype(font,max(10,round(width*.014)))
    def wrap(text,draw,selected):
        out=[];line=''
        for word in text.split():
            test=(line+' '+word).strip()
            if draw.textlength(test,font=selected)>width-40 and line:out.append(line);line=word
            else:line=test
        return out+[line] if line else out
    head=round(height*.19);foot=round(height*.23);cache={}
    def captioned(i):
        im=Image.open(run/'frames'/f'{i:06d}.png').convert('RGB');stage=stage_at(data['stages'],i);progress=(i-stage['start_frame'])/max(1,stage['frames']-1);words=caption_at(stage['narration'],progress);key=(stage['id'],words)
        if key not in cache:
            layer=Image.new('RGBA',(width,height),(0,0,0,0));d=ImageDraw.Draw(layer);d.rectangle((0,0,width,head),fill='#123446');d.rectangle((0,height-foot,width,height),fill='#123446')
            title=wrap(stage['title'],d,large);caption=wrap(stage['caption'],d,small);sentences=wrap(words,d,normal)
            if len(title)>1 or len(caption)>2 or len(sentences)>2:raise ValueError('Caption overflow: shorten complete sentences or use a larger layout')
            d.text((20,10),stage['title'],font=large,fill='white')
            for j,line in enumerate(caption):d.text((20,18+large.size+j*(small.size+3)),line,font=small,fill='#a4e7ef')
            for j,line in enumerate(sentences):d.text((20,height-foot+10+j*(normal.size+5)),line,font=normal,fill='white')
            footer=c.get('footer','')+' ['+stage.get('status','demonstration')+']'
            if d.textlength(footer,font=small)>width-40:raise ValueError('Footer overflow')
            d.text((20,height-small.size-12),footer,font=small,fill='#c9dfe6');cache[key]=layer
        im=Image.alpha_composite(im.convert('RGBA'),cache[key]);d=ImageDraw.Draw(im)
        for n,label in enumerate(states[i]['labels']):
            x,y=label['x'],label['y']
            if not 20<x<width-20 or not head+15<y<height-foot-15:continue
            text=label['text'];tw=d.textlength(text,font=small)+16
            if tw>width-40:raise ValueError('Callout overflow')
            tx=max(20,min(width-tw-20,x-100 if n%2==0 else x+25));ty=max(head+5,min(height-foot-30,y-40))
            d.line((x,y,tx+tw/2,ty+12),fill='#174e65',width=2);d.rounded_rectangle((tx,ty,tx+tw,ty+small.size+10),radius=4,fill='white',outline='#174e65');d.text((tx+8,ty+3),text,font=small,fill='#174e65')
        return im.convert('RGB')
    with wave.open(str(run/'narration.wav'),'rb') as w:sr=w.getframerate();audio=np.frombuffer(w.readframes(w.getnframes()),dtype=np.int16).astype(np.float32)/32768
    output=run/'tutorial.mp4';temporary=run/'tutorial.pending.mp4';out=av.open(str(temporary),'w',options={'movflags':'+faststart'});v=out.add_stream('libx264',rate=fps);v.width=width;v.height=height;v.pix_fmt='yuv420p';v.options={'crf':'21','preset':'veryfast'};v.codec_context.thread_count=4;a=out.add_stream('aac',rate=sr);a.layout='mono';a.bit_rate=96000;cursor=0
    try:
        for i in range(data['frames']):
            frame=av.VideoFrame.from_image(captioned(i));frame.pts=i;frame.time_base=1/fps
            for packet in v.encode(frame):out.mux(packet)
            until=min(len(audio),round(float(Fraction(i+1,1)/fps)*sr))
            while cursor+1024<=until or (i==data['frames']-1 and cursor<len(audio)):
                end=min(len(audio),cursor+1024);af=av.AudioFrame.from_ndarray(audio[cursor:end].reshape(1,-1),format='fltp',layout='mono');af.sample_rate=sr;af.pts=cursor;af.time_base=Fraction(1,sr)
                for packet in a.encode(af):out.mux(packet)
                cursor=end
        for packet in v.encode(None):out.mux(packet)
        for packet in a.encode(None):out.mux(packet)
    finally:out.close()
    temporary.replace(output)
    qa=run/'qa';qa.mkdir(exist_ok=True)
    for stage in data['stages']:
        index=stage['start_frame']+round((stage['frames']-1)*.8);captioned(index).save(qa/(stage['id']+'.png'))
    print(str(output))

def verify(args):
    from verify import verify_video
    verify_video(args.run.resolve(),args.chrome)

def main():
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='command',required=True)
    a=sub.add_parser('prepare');a.add_argument('--config',required=True,type=Path);a.add_argument('--run',required=True,type=Path);a.add_argument('--speech-library');a.add_argument('--silent',action='store_true');a.set_defaults(func=prepare)
    a=sub.add_parser('encode');a.add_argument('--run',required=True,type=Path);a.add_argument('--font');a.add_argument('--bold-font');a.set_defaults(func=encode)
    a=sub.add_parser('verify');a.add_argument('--run',required=True,type=Path);a.add_argument('--chrome');a.set_defaults(func=verify)
    args=p.parse_args();args.func(args)
if __name__=='__main__':main()
