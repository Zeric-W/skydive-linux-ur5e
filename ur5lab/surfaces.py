"""Visual meshes in MuJoCo link coordinates. Nothing here enters the contact solver."""
from math import pi
import numpy as np
from griplab.model import Builder, X,Y,Z
from .plant import mj

# Surface IDs used by the fragment shader.
PLASTIC, ALLOY, CAP, SEAL, WOOD, MAT, FLOOR, PAINT, BRIGHT, TAPE, EXTRUSION, PAD = range(12)
STEEL = 'b8bfc4'
GRAPHITE = '34393c'
BLACK = '15171b'


def rotation(q):
    r = np.empty(9)
    mj.mju_quat2Mat(r,q)
    return r.reshape(3,3)


class Geometry(Builder):
    """Packed positions, normals, sRGB, finish and link index, in one indexed batch."""
    def patch(self, points, normals, color, gloss):
        # Builder dimensions are in mm. The solver and shaders both use metres.
        super().patch(points*.001, normals, color, gloss)

    def buffer(self):
        return np.concatenate(self.vertices),np.concatenate([i.ravel() for i in self.indices])

    def robot(self,m,i,fast):
        # The original OBJ has split faces. Smooth the shallow facets on the tubes
        # while keeping the machined shoulders and the sharp creases intact.
        k=m.geom_dataid[i]
        v0,f0,n0=m.mesh_vertadr[k],m.mesh_faceadr[k],m.mesh_normaladr[k]
        sl=slice(f0,f0+m.mesh_facenum[k])
        points=m.mesh_vert[v0+m.mesh_face[sl].ravel()]
        normals=m.mesh_normal[n0+m.mesh_facenormal[sl].ravel()].copy()
        rot=rotation(m.geom_quat[i])
        color,finish={
            'LinkGrey':('c5cacf',ALLOY),'JointGrey':('495057',PLASTIC),
            'URBlue':('75b7d9',CAP),'Black':('171b1e',SEAL)
        }[m.material(m.geom_matid[i]).name]
        if fast and len(points)>8500:
            # Cluster subpixel geometry only on the render side. Average inside
            # the voxel, keeping sharp normals separate along material seams.
            pos=points@rot.T+m.geom_pos[i]
            code=np.rint(pos/.0029).astype('i8')@np.array([1,1<<14,1<<28])
            ids=np.unique(code,return_inverse=True)[1].reshape(-1,3)
            idx=ids[np.all(ids!=np.roll(ids,1,axis=1),axis=1)]
            avg=np.stack([np.bincount(ids.ravel(),x) for x in points.T],axis=1)
            points=avg[idx.ravel()]/np.bincount(ids.ravel())[idx.ravel(),None]
            normals=normals[np.repeat(np.all(ids!=np.roll(ids,1,axis=1),axis=1),3)]
        snapped=np.rint(points*1e5).astype('i4')
        # All coordinates fit in signed 17 bits at 10 micrometres.
        hashed=snapped.astype('i8') @ np.array([1,1<<17,1<<34])
        ids=np.unique(hashed,return_inverse=True)[1].ravel()
        shared=np.zeros((ids.max()+1,3))
        np.add.at(shared,ids,normals)
        shared/=np.maximum(1e-6,np.linalg.norm(shared,axis=1,keepdims=True))
        avg=shared[ids]
        keep=(avg*normals).sum(axis=1)>.89
        normals[keep]=avg[keep]
        # Merge identical vertices for the two rendering passes.
        tag=ids.astype('i8')*(1<<33)+np.rint(normals*400).astype('i8')@np.array([1,1024,1048576])
        _,first,indices=np.unique(tag,return_index=True,return_inverse=True)
        v=np.empty((len(first),11),'f')
        v[:,:3]=points[first]@rot.T+m.geom_pos[i]
        v[:,3:6]=normals[first]@rot.T
        if finish==ALLOY and m.geom_bodyid[i] in (3,4):
            # Radial normals on the straight machined section remove the hard
            # highlight jumps of the faceted source mesh.
            tube=(v[:,2]>.095)&(v[:,2]<.34)
            radial=v[tube,:2]
            v[tube,3:5]=radial/np.linalg.norm(radial,axis=1,keepdims=True)
            v[tube,5]=0.
        v[:,6:9]=np.array(list(bytes.fromhex(color)))/255.
        v[:,9:]=finish,m.geom_bodyid[i]
        self.indices.append(indices.astype('u4')+self.count)
        self.vertices.append(v)
        self.count+=len(v)

    def socket(self,x,y,z,r=5):
        # Captive socket head screws, including a recessed six-sided drive.
        self.cyl((x,y,z),r+1.,1.,'64696b',Z,.4,ALLOY,16)
        self.cyl((x,y,z+.7),r,1.5,'8b959c',Z,.5,ALLOY,16)
        self.cyl((x,y,z+1.45),r*.58,.3,BLACK,Z,.1,SEAL,6)

    def lead(self):
        # Strain-relieved cable from the fixed base to the rear of the cell.
        t=np.linspace(0,1,65)[:,None]
        a,b,c,d=np.array([[-55,480,36],[-210,518,0],[-343,348,50],[-347,526,1]])
        curve=(1-t)**3*a+3*t*(1-t)**2*b+3*t*t*(1-t)*c+t**3*d
        tangents=np.gradient(curve,axis=0)
        tangents/=np.linalg.norm(tangents,axis=1,keepdims=True)
        side=np.cross(tangents,Z)
        side/=np.linalg.norm(side,axis=1,keepdims=True)
        up=np.cross(tangents,side)
        phi=np.linspace(0,2*pi,13)[None,:,None]
        n=np.cos(phi)*side[:,None]+np.sin(phi)*up[:,None]
        self.patch(curve[:,None]+n*7,n,'191c1d',SEAL)
        axis=tangents[0]
        for k in range(7):
            self.cyl(a+(15+k*4.)*axis,12-k*.55,3.8,GRAPHITE,axis,.6,PLASTIC,16)


def bench(m):
    b=Geometry()
    b.box((0,120,-28),(1068,932,52),'d9ab75',6,WOOD)
    b.box((0,-20,-1.),(828,510,2),'414c51',.95,MAT)
    b.box((0,120,-60),(1076,940,12),STEEL,4,ALLOY)
    b.box((0,120,-71),(1020,900,10),BLACK,3,SEAL)
    b.box((0,120,-159),(980,860,174),'61666b',7,PLASTIC)
    b.box((0,455,0),(212,204,5),'5b6267',2.4,ALLOY)
    for x in (-85,85):
        for y in (375,535):
            b.socket(x,y,3,8)
    b.cyl((-347,526,-1),23,3,GRAPHITE,Z,1,PLASTIC)
    b.cyl((-347,526,.7),16,2,BLACK,Z,.5,SEAL)
    b.lead()
    for s in (-1,1):
        x=s*480
        b.box((x,120,1),(26,926,7),STEEL,2.2,EXTRUSION)
        for u in [-9.,9.]:
            b.box((x+u,120,4.5),(1.8,920,.55),'545658',.22,ALLOY)
        for y in np.linspace(-300,540,9):
            b.socket(x,y,4.8,5)
        # Small protective end covers on both sides of each rail.
        for y in (-341,581):
            b.box((x,y,1),(27,7,9),GRAPHITE,1.4,SEAL)
        b.box((s*456,120,-2.),(2,921,.25),'584e41',.12,SEAL)
    # Visual film lies on the existing target. Its transform is refreshed on reset.
    b.part=m.nbody
    b.box((0,0,0),(157,77,.25),'167260',.1,TAPE)
    b.part=0
    # The floor is drawn last to exploit early depth rejection.
    b.box((0,0,-290),(7000,7000,80),'919491',2,FLOOR)
    return b.buffer()


def moving(m,fast=False):
    b=Geometry()
    for i in range(m.ngeom):
        g=m.geom(i)
        name=g.name
        b.part=int(m.geom_bodyid[i])
        if b.part==0 or g.group[0]==3:
            continue
        kind=m.geom_type[i]
        if kind==mj.mjtGeom.mjGEOM_MESH:
            b.robot(m,i,fast)
            continue
        if name=='workpiece':
            col,finish='fd6a19',PAINT
        elif name.startswith('pad'):
            col,finish='2f3234',PAD
        elif name.startswith('hole'):
            col,finish=BLACK,SEAL
        elif name.startswith(('finger_shaft','hub','housing','camera_case','camera_lens')):
            col,finish='252b31',PLASTIC
        elif name=='stripe':
            col,finish='fff4d2',PLASTIC
        elif name in ('tool_led','heading'):
            col,finish='56ffd5',BRIGHT
        else:
            col,finish=STEEL,ALLOY
        pos=g.pos*1000
        h=g.size*1000
        if kind==mj.mjtGeom.mjGEOM_BOX:
            bevel={'workpiece':2.6,'housing':3.5,'slide':1.2}.get(name,1.)
            b.box(pos,2*h,col,bevel,finish,rot=rotation(g.quat))
        elif kind==mj.mjtGeom.mjGEOM_CYLINDER:
            b.cyl(pos,h[0],h[1]*2,col,rotation(g.quat)[:,2],1.,finish,6 if name.startswith('hole') else 32)
    b.part=m.body('right_hand').id
    for y in (-49,49):
        for x in (-15,15):
            b.cyl((x,y,38),3.4,1.7,'85919a',Z,.4,ALLOY,16)
            b.cyl((x,y,37),1.9,.5,BLACK,Z,.2,SEAL,6)
        b.box((0,y,37.9),(8,11,1),'50595f',.4,ALLOY)
    for sign,suffix in ((-1,'a'),(1,'b')):
        b.part=m.body('finger_'+suffix).id
        for z in (115,146):
            b.cyl((0,sign*13,z),3.1,1.6,STEEL,Y,.4,ALLOY,16)
            b.cyl((0,sign*14,z),1.6,.55,BLACK,Y,.2,PLASTIC,6)
    return b.buffer()


def casters(m):
    """Physically aligned low-poly arm hulls and exact tool volumes for shadows."""
    b=Geometry()
    for i in range(m.ngeom):
        g=m.geom(i)
        b.part=int(m.geom_bodyid[i])
        if not b.part or not g.contype[0]:
            continue
        k=m.geom_dataid[i]
        if m.geom_type[i]==mj.mjtGeom.mjGEOM_MESH:
            v=np.zeros((m.mesh_vertnum[k],11),'f')
            a=m.mesh_vertadr[k]
            v[:,:3]=m.mesh_vert[a:a+len(v)]@rotation(g.quat).T+g.pos
            v[:,10]=b.part
            b.vertices.append(v)
            a=m.mesh_faceadr[k]
            b.indices.append((m.mesh_face[a:a+m.mesh_facenum[k]]+b.count).astype('u4'))
            b.count+=len(v)
        elif m.geom_type[i]==mj.mjtGeom.mjGEOM_BOX:
            b.box(g.pos*1000,g.size*2000,BLACK,.05)
        else:
            b.cyl(g.pos*1000,g.size[0]*1000,g.size[1]*2000,BLACK,Z,.5,0,16)
    vertices,indices=b.buffer()
    return vertices[:,[0,1,2,10]].copy(),indices
