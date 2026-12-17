"""Pixel coordinates shared by the two views and desktop input."""
WIDTH, HEIGHT, VIEW, BAR = 1280, 800, 952, 68


def viewport(w, h):
    s = min(w / WIDTH, h / HEIGHT)
    return (w - WIDTH * s) / 2, (h - HEIGHT * s) / 2, s


def logical(u, v, w, h):
    x, y, scale = viewport(w, h)
    return (u-x)/scale, (v-y)/scale
