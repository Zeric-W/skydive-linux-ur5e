"""Cairo drawing primitives and key labels."""
import math
import cairo
from .controls import WIDTH, HEIGHT

INK, PANEL, LINE = '0e161f', '121d29', '2a3948'
TEXT, DIM, MUTED = 'f1f6fa', 'b7c6d3', '8ba1b5'
MINT, ORANGE = '52ebc7', 'ff9458'
MONO, SANS, CJK = 'DejaVu Sans Mono', 'Ubuntu', 'Noto Sans CJK SC'
PI = math.pi


def rgb(h):
    return tuple(v/255 for v in bytes.fromhex(h))


def surface():
    return cairo.ImageSurface(cairo.FORMAT_ARGB32, WIDTH, HEIGHT)


class Pen:
    def __init__(self):
        self.image = surface()
        self.c = cairo.Context(self.image)
        self.c.set_line_join(cairo.LINE_JOIN_ROUND)
        self.c.set_line_cap(cairo.LINE_CAP_ROUND)

    def source(self, color, alpha=1):
        if isinstance(color, str):
            self.c.set_source_rgba(*rgb(color), alpha)
        else:
            self.c.set_source(color)

    def rect(self, x,y,w,h, color, r=0, a=1, stroke=0):
        c = self.c
        if r:
            r = min(r,w/2,h/2)
            c.new_sub_path()
            for i,(px,py) in enumerate([(x+w-r,y+r),(x+w-r,y+h-r),(x+r,y+h-r),(x+r,y+r)]):
                c.arc(px,py,r,(i-1)*PI/2,i*PI/2)
            c.close_path()
        else:
            c.rectangle(x,y,w,h)
        self.source(color,a)
        if stroke:
            c.set_line_width(stroke)
            c.stroke()
        else:
            c.fill()

    def line(self, pts, color, w=1, a=1):
        self.source(color,a)
        self.c.set_line_width(w)
        self.c.move_to(*pts[0])
        for pt in pts[1:]:
            self.c.line_to(*pt)
        self.c.stroke()

    def dot(self, x,y,r,color,a=1,stroke=0):
        self.c.new_sub_path()
        self.c.arc(x,y,r,0,PI*2)
        self.source(color,a)
        if stroke:
            self.c.set_line_width(stroke)
            self.c.stroke()
        else:
            self.c.fill()

    def text(self, x,y, label, size=16, color=TEXT, bold=False, align=0, font=CJK):
        c = self.c
        c.select_font_face(font, cairo.FONT_SLANT_NORMAL, int(bold))
        c.set_font_size(size)
        ext = c.text_extents(label)
        c.move_to(round(x-ext.x_advance*align), round(y-ext.y_bearing-ext.height/2))
        self.source(color)
        c.show_text(label)

    def corners(self, x,y,w,h,l,color,stroke=2,a=1):
        for i in (-1,1):
            for j in (-1,1):
                u,v=x+i*w/2,y+j*h/2
                self.line([(u-l*i,v),(u,v),(u,v-l*j)],color,stroke,a)

    def cross(self, x,y, l,color, w=1,a=1):
        self.line([(x-l,y),(x+l,y)],color,w,a)
        self.line([(x,y-l),(x,y+l)],color,w,a)

    def gradient(self,x,y,u,v,colors):
        g = cairo.LinearGradient(x,y,u,v)
        for i,col in enumerate(colors):
            g.add_color_stop_rgb(i/(len(colors)-1),*rgb(col))
        return g


def keycap(p,x,y,letter,active=False):
    w = 51 if letter == '空格' else 26
    ink, fill = ('11483f','95f4db') if active else (TEXT,'354556')
    p.rect(x,y-13,w,26,fill,5)
    p.rect(x,y-13,w,26,ink,5,.15,1)
    p.text(x+w/2,y,letter,14,ink,True,.5,CJK if w>26 else MONO)
