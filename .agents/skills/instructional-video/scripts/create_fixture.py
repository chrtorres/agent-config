"""Generate an explicitly synthetic watertight plate-with-bore binary STL."""
from pathlib import Path
import math,struct,argparse

def create(destination):
    count=32;outer=[];inner=[]
    for i in range(count):
        a=math.tau*i/count;x,y=math.cos(a),math.sin(a);r=min(30/max(abs(x),1e-9),15/max(abs(y),1e-9));outer.append((r*x,r*y));inner.append((2.3*x,2.3*y))
    rings=[[(x,y,z) for x,y in points] for z,points in ((-3,outer),(3,outer),(-3,inner),(3,inner))];verts=sum(rings,[]);triangles=[]
    for i in range(count):
        j=(i+1)%count
        for face in ((i,j,count+j,count+i),(2*count+i,3*count+i,3*count+j,2*count+j),(i,2*count+i,2*count+j,j),(count+i,count+j,3*count+j,3*count+i)):
            triangles.extend([(face[0],face[1],face[2]),(face[0],face[2],face[3])])
    raw=bytearray(b'SYNTHETIC instructional-video fixture; generated locally'.ljust(80,b' '));raw.extend(struct.pack('<I',len(triangles)))
    for indexes in triangles:
        points=[verts[i] for i in indexes];aa=[points[1][k]-points[0][k] for k in range(3)];bb=[points[2][k]-points[0][k] for k in range(3)];normal=[aa[1]*bb[2]-aa[2]*bb[1],aa[2]*bb[0]-aa[0]*bb[2],aa[0]*bb[1]-aa[1]*bb[0]];length=math.sqrt(sum(v*v for v in normal));normal=[v/length for v in normal]
        raw.extend(struct.pack('<12fH',*normal,*sum((list(p) for p in points),[]),0))
    destination=Path(destination);destination.parent.mkdir(parents=True,exist_ok=True);destination.write_bytes(raw);return len(triangles)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--output',required=True,type=Path);a=p.parse_args();print(create(a.output))
