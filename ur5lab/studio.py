"""Real-time materials for the MuJoCo plant. Uses the active GLFW / EGL context."""
from pathlib import Path
import numpy as np
import moderngl as gl
from PIL import Image
from griplab.controls import VIEW, WIDTH, HEIGHT, BAR, viewport
from . import surfaces
from .plant import assets


SHADERS=Path(__file__).with_name('shaders')
QUAD = """
#version 330
out vec2 uv;
void main(){
    uv = vec2((gl_VertexID<<1)&2,gl_VertexID&2);
    gl_Position=vec4(2.*uv-1.,0.,1.);
}
"""
BLIT = """
#version 330
uniform sampler2D source;
in vec2 uv;
out vec4 pixel;
void main() { pixel=texture(source,uv); }
"""
HUD = """
#version 330
uniform sampler2D panel;
in vec2 uv;
out vec4 pixel;
void main(){pixel=texture(panel,vec2(uv.x,1.-uv.y)).bgra;}
"""


def load(name):
    return (SHADERS/name).read_text()


def projection(scene,width=VIEW,height=HEIGHT-BAR):
    # Both cameras use MuJoCo's mono eye, with their own FOV and viewport.
    left,right=scene.camera[0],scene.camera[1]
    eye=(left.pos+right.pos)*.5
    fwd,up=left.forward,left.up
    basis=np.stack([np.cross(fwd,up),up,-fwd])
    view=np.eye(4)
    view[:3,:3]=basis
    view[:3,3]=-basis@eye
    near,far=left.frustum_near,left.frustum_far
    scale=near/left.frustum_top
    lens=np.array([[scale*height/width,0,0,0],[0,scale,0,0],
                   [0,0,-(far+near)/(far-near),-2*near*far/(far-near)],
                   [0,0,-1.,0]])
    return eye,(lens@view).T.astype('f').copy()


def appearance(seed):
    if not seed:
        return ((-.54,-.37,1.),(.79,.75,.68),1.,(0.,0.))
    rng=np.random.default_rng(seed)
    warmth=rng.uniform(-.09,.09)
    return ((rng.uniform(-.85,.85),rng.uniform(-.6,.15),1.),
            (.79+warmth,.75,.68-warmth),rng.uniform(.83,1.13),rng.random(2))


class LinkBounds:
    """Cull arm links outside the wrist frustum without hiding real occluders."""
    def __init__(self,vertex,index):
        # The index buffer contains runs of triangles in link-local coordinates.
        ids=vertex[index,10].astype(int)
        edges=np.r_[0,np.flatnonzero(np.diff(ids))+1,len(index)]
        self.ranges=list(zip(edges[:-1].tolist(),np.diff(edges).tolist()))
        self.links=ids[edges[:-1]]
        corners=np.array(list(np.ndindex(2,2,2)),bool)
        self.boxes=np.ones((len(self.links),8,4),'f')
        for box,(start,count) in zip(self.boxes,self.ranges):
            xyz=vertex[index[start:start+count],:3]
            box[:,:3]=np.where(corners,xyz.max(0),xyz.min(0))

    def draw(self,batch,links,lens):
        clip=self.boxes @ (links[self.links].transpose(0,2,1) @ lens)
        xyz,w=clip[:,:,:3],clip[:,:,3:]
        outside=np.all(xyz>w,axis=1) | np.all(xyz < -w,axis=1)
        for i in np.flatnonzero(~outside.any(axis=1)):
            start,count=self.ranges[i]
            batch.render(first=start,vertices=count)


class Studio:
    def __init__(self,plant,fast,seed,inset):
        self.plant=plant
        gl.init_context()
        self.c=c=gl.get_context()
        self.owned=[]
        def own(item):
            self.owned.append(item)
            return item

        def fragment(name):
            code=load(name)
            return code.replace('#version 330','#version 330\n#define FAST') if fast else code

        self.fast=fast
        self.main=main=own(c.program(vertex_shader=load('scene.vert'),fragment_shader=fragment('scene.frag')))
        self.ground=ground=own(c.program(vertex_shader=QUAD,fragment_shader=fragment('ground.frag')))
        self.pass_bench=own(c.vertex_array(ground,[]))
        ground['backdrop']=0
        ground['depth']=1
        ground['lightDepth']=2
        def backdrop(size):
            rgb=own(c.texture(size,4))
            depth=own(c.depth_texture(size))
            depth.compare_func=''
            return own(c.framebuffer(rgb,depth))
        self.inset=inset.left,inset.bottom,inset.width,inset.height
        self.cached=backdrop((VIEW,HEIGHT-BAR))
        self.wrist_bench=backdrop(self.inset[2:])
        self.last_layout=None
        self.static_aa=None
        if c.max_samples>=4:
            self.static_aa=own(c.simple_framebuffer(self.cached.size,components=4,samples=4))
        self.cast=cast=own(c.program(vertex_shader=load('shadow.vert'),
                                    fragment_shader='#version 330\nvoid main(){}'))
        self.light=own(c.depth_texture((768,768) if fast else (1536,1536)))
        self.light.repeat_x=self.light.repeat_y=False
        self.light.compare_func='<='
        self.mask=own(c.framebuffer(depth_attachment=self.light))
        self.textures=[]
        directory=assets().parents[1]/'textures'
        for i,(key,name) in enumerate([('wood','light-wood'), ('grain','steel-brushed'),
                        ('scuffs','steel-scratched'), ('stone','gray-plaster'), ('felt','gray-felt')]):
            with Image.open(directory/(name+'.png')) as src:
                tex=own(c.texture(src.size,3,src.convert('RGB').tobytes()))
            tex.build_mipmaps()
            tex.filter=gl.LINEAR_MIPMAP_LINEAR,gl.LINEAR
            self.textures.append(tex)
            main[key]=i
        if 'lightDepth' in main:
            main['lightDepth']=len(self.textures)
        self.textures.append(self.light)

        sun,tone,exposure,offset=appearance(seed)
        cast['slope']=tuple(sun[:2])
        main['sun']=ground['sun']=tuple(sun/np.linalg.norm(sun))
        main['lightColor']=tuple(tone)
        main['offset']=tuple(offset)
        main['stock']=seed%3
        main['exposure']=float(exposure)
        self.links=np.tile(np.eye(4,dtype='f'),(16,1,1))
        def batch(vertex,index):
            vbo,ibo=own(c.buffer(vertex)),own(c.buffer(index))
            return own(c.vertex_array(main,[(vbo,'3f 3f 3f f f','pos','normal',
                                     'color','material','body')],ibo))
        moving=surfaces.moving(plant.model,fast)
        self.bounds=LinkBounds(*moving)
        self.moving=batch(*moving)
        self.bench=batch(*surfaces.bench(plant.model))
        proxy,idx=surfaces.casters(plant.model)
        self.occluders=own(c.vertex_array(cast,[(own(c.buffer(proxy)),'3f f','pos','body')],
                                         own(c.buffer(idx))))

        # Compose in a fixed-size FBO in both desktop and offscreen mode.
        self.output=own(c.texture((WIDTH,HEIGHT),4))
        self.frame=own(c.framebuffer(self.output,own(c.depth_renderbuffer((WIDTH,HEIGHT)))))
        if not fast:
            size=VIEW,HEIGHT-BAR
            self.color=own(c.texture(size,4))
            self.z=own(c.depth_texture(size))
            self.z.compare_func=''
            self.color.repeat_x=self.color.repeat_y=False
            self.z.repeat_x=self.z.repeat_y=False
            self.photo=own(c.framebuffer(self.color,self.z))
            lens=own(c.program(vertex_shader=QUAD,fragment_shader=load('lens.frag')))
            lens['rgbFrame']=0
            lens['zFrame']=1
            self.resolve=own(c.vertex_array(lens,[]))
        self.gui=own(c.texture((WIDTH,HEIGHT),4))
        self.gui.filter=gl.NEAREST,gl.NEAREST
        self.hud=own(c.vertex_array(own(c.program(vertex_shader=QUAD,fragment_shader=HUD)),[]))
        self.blit=own(c.vertex_array(own(c.program(vertex_shader=QUAD,fragment_shader=BLIT)),[]))

    def render(self,scene,wrist_scene,panel):
        c=self.c
        m,d=self.plant.model,self.plant.data
        self.links[:m.nbody,:3,:3]=d.xmat.reshape(-1,3,3)
        self.links[:m.nbody,:3,3]=d.xpos
        self.links[m.nbody,:3,:3]=d.geom('goal0').xmat.reshape(3,3)
        self.links[m.nbody,:3,3]=d.geom('goal0').xpos
        palette=self.links.transpose(0,2,1).copy()
        self.main['links'].write(palette)
        self.cast['links'].write(palette)
        self.ground['blockInv'].write(np.linalg.inv(self.links[m.body('part').id]).T.copy())
        self.ground['tcp']=tuple(d.site('tcp').xpos)
        c.enable_only(gl.DEPTH_TEST)
        self.mask.use()
        self.mask.clear()
        self.occluders.render()
        dst=self.frame if self.fast else self.photo
        dst.use()
        dst.clear()
        self.draw_camera(scene,dst,(0,0,VIEW,HEIGHT-BAR),self.cached)
        c.disable(gl.DEPTH_TEST)
        if not self.fast:
            self.frame.use()
            c.viewport=0,0,VIEW,HEIGHT-BAR
            self.color.use(0)
            self.z.use(1)
            self.resolve.render(vertices=3)
        c.viewport=0,0,WIDTH,HEIGHT
        self.gui.write(panel.image.get_data())
        self.gui.use(0)
        for rect in [(0,HEIGHT-BAR,WIDTH,BAR),(VIEW,0,WIDTH-VIEW,HEIGHT-BAR)]:
            c.scissor=rect
            self.hud.render(vertices=3)
        c.scissor=None

        # A moving eye needs a fresh depth buffer and bench every frame.
        c.enable(gl.DEPTH_TEST)
        self.frame.clear(.15,.18,.21,1.,viewport=self.inset)
        self.draw_camera(wrist_scene,self.frame,self.inset,self.wrist_bench)
        c.disable(gl.DEPTH_TEST)

    def draw_camera(self,scene,dst,rect,bench):
        eye,lens=projection(scene,*rect[2:])
        self.main['camera'].write(lens)
        self.main['eye']=tuple(eye)
        self.ground['unproject'].write(np.linalg.inv(lens).copy())
        fixed=bench is self.cached
        layout=(lens.tobytes(),self.links[self.plant.model.nbody].tobytes())
        if not fixed or self.last_layout!=layout:
            target=self.static_aa if fixed and self.static_aa else bench
            target.use()
            target.clear(.15,.18,.21,1.)
            for i,tex in enumerate(self.textures):
                tex.use(i)
            self.bench.render()
            if target is not bench:
                self.c.copy_framebuffer(bench,target)
            if fixed:
                self.last_layout=layout
        dst.use()
        self.c.viewport=rect
        bench.color_attachments[0].use(0)
        bench.depth_attachment.use(1)
        self.light.use(2)
        self.pass_bench.render(vertices=3)
        for i,tex in enumerate(self.textures):
            tex.use(i)
        if fixed:
            self.moving.render()
        else:
            self.bounds.draw(self.moving,self.links,lens)

    def present(self,w,h):
        c=self.c
        c.screen.use()
        c.screen.clear(.03,.05,.07)
        x,y,s=viewport(w,h)
        c.viewport=round(x),round(y),round(WIDTH*s),round(HEIGHT*s)
        self.output.use(0)
        self.blit.render(vertices=3)

    def pixels(self):
        return np.frombuffer(self.frame.read(),dtype='u1').reshape(HEIGHT,WIDTH,3)[::-1].copy()

    def close(self):
        for item in reversed(self.owned):
            item.release()
        self.c.release()
