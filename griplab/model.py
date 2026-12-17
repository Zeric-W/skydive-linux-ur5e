"""Mesh primitives used by the workbench renderer."""
from math import pi
import numpy as np

X, Y, Z = np.eye(3)


class Builder:
    def __init__(self):
        self.vertices, self.indices = [], []
        self.count = self.part = 0

    def patch(self, points, normals, color, gloss):
        rows, cols = points.shape[:2]
        v = np.empty((rows * cols, 11), 'f')
        v[:, :3] = points.reshape(-1, 3)
        v[:, 3:6] = normals.reshape(-1, 3)
        v[:, 6:9] = np.array(list(bytes.fromhex(color))) / 255
        v[:, 9:] = gloss, self.part
        grid = np.arange(rows*cols).reshape(rows, cols)[:-1, :-1].reshape(-1, 1)
        self.indices.append((grid + [0, 1, cols, cols, 1, cols+1] + self.count).astype('u4'))
        self.count += len(v)
        self.vertices.append(v)

    def box(self, center, size, color, r=1.0, gloss=.25, rot=None):
        """Six subdivided faces projected onto a rounded cuboid."""
        half = np.array(size)/2
        r = max(.01, min(r, min(half)*.999))
        core = half-r
        def samples(length):
            if r < 1.2:
                return [-length, -length+r, length-r, length]
            d = length-r
            return [-length, -d-r*.5, -d, d, d+r*.5, length]
        for i in range(3):
            j, k = (i+1)%3, (i+2)%3
            u, v = np.meshgrid(samples(half[j]), samples(half[k]))
            for sign in (1, -1):
                p = np.empty(u.shape+(3,))
                p[:, :, i], p[:, :, j], p[:, :, k] = half[i]*sign, u, v
                q = np.clip(p, -core, core)
                n = p-q
                n /= np.linalg.norm(n, axis=2, keepdims=True)
                p = q + r*n
                if rot is not None:
                    p, n = p@rot.T, n@rot.T
                self.patch(p + center, n, color, gloss)

    def cyl(self, center, radius, length, color, axis=Z, bevel=1, gloss=.4, sides=40):
        b = min(radius*.45, length*.44, bevel)
        r, h = radius, length/2
        rings = [(0,-h,0,-1), (r-b,-h,0,-1), (r-b*.28,-h+b*.28,.707,-.707),
                 (r,-h+b,1,0), (r,h-b,1,0), (r-b*.28,h-b*.28,.707,.707),
                 (r-b,h,0,1), (0,h,0,1)]
        theta = np.linspace(0, 2*pi, sides+1)[:, None]
        x = Y if abs(axis[0]) > .9 else X
        y = np.cross(axis, x)
        radial = np.cos(theta)*x + np.sin(theta)*y
        pts = np.array([center + radial*a + axis*z for a,z,_,_ in rings])
        ns = np.array([radial*a + axis*z for _,_,a,z in rings])
        self.patch(pts, ns, color, gloss)
