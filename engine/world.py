"""Klötzchen-Welt: Kamera, Figuren, Haeuser und 2D-Elemente."""
import math, random
import numpy as np
import cairocffi as cairo

W, H = 1080, 1920
# ---------- 3D ----------
def norm(v): return v/np.linalg.norm(v)
class Cam:
    def __init__(s, pos, tgt, fov=52):
        s.p = np.array(pos, float); f = norm(np.array(tgt, float)-s.p)
        r = norm(np.cross(f, [0,1,0])); u = np.cross(r, f)
        s.R = np.array([r, u, f]); s.F = (W/2)/math.tan(math.radians(fov)/2)
    def view(s, pts): return (pts - s.p) @ s.R.T
    def proj(s, v): return (W/2 + s.F*v[0]/v[2], H*.47 - s.F*v[1]/v[2])

FACES = [((0,1,3,2),(-1,0,0)), ((4,6,7,5),(1,0,0)), ((0,4,5,1),(0,-1,0)),
         ((2,3,7,6),(0,1,0)), ((0,2,6,4),(0,0,-1)), ((1,5,7,3),(0,0,1))]
LIGHT = norm(np.array([.4,.85,.6]))

def clip(poly, near=.3):
    out = []
    for i, a in enumerate(poly):
        b = poly[(i+1) % len(poly)]
        if a[2] >= near: out.append(a)
        if (a[2] >= near) != (b[2] >= near):
            out.append(a + (b-a)*((near-a[2])/(b[2]-a[2])))
    return out

class Box:
    def __init__(s, c, size, col, decals=(), glow=False):
        s.c, s.s, s.col, s.decals, s.glow = c, size, col, decals, glow

class Group:
    def __init__(s, pos=(0,0,0), yaw=0, boxes=()):
        s.pos = np.array(pos, float); s.yaw = yaw; s.boxes = list(boxes); s.bias = 0
    def rot(s):
        c, n = math.cos(s.yaw), math.sin(s.yaw)
        return np.array([[c,0,n],[0,1,0],[-n,0,c]])

def poly(ctx, cam, pts, col, edge=True):
    p = clip(pts)
    if len(p) < 3: return
    ctx.move_to(*cam.proj(p[0]))
    for q in p[1:]: ctx.line_to(*cam.proj(q))
    ctx.close_path(); ctx.set_source_rgb(*col)
    if edge:
        ctx.fill_preserve(); ctx.set_line_width(1.2); ctx.stroke()
    else: ctx.fill()

def draw_group(ctx, cam, g, dim):
    M = g.rot(); faces = []
    for b in g.boxes:
        c = np.array(b.c, float); h = np.array(b.s, float)/2
        loc = np.array([c + h*[x,y,z] for x in (-1,1) for y in (-1,1) for z in (-1,1)])
        wp = loc @ M.T + g.pos; vp = cam.view(wp)
        for idx, nrm in FACES:
            n = M @ nrm; ctr = wp[list(idx)].mean(0)
            if np.dot(n, cam.p-ctr) <= 0: continue
            fv = [vp[i] for i in idx]
            if max(v[2] for v in fv) < .3: continue
            k = .55 + .45*max(0, np.dot(n, LIGHT))
            if b.glow: k = 1
            col = tuple(min(1, x*k*(1 if b.glow else dim)) for x in b.col)
            dec = []
            if nrm == (0,0,1):
                for (dx, dy, dw, dh, dc) in b.decals:
                    q = np.array([[c[0]+dx+sx*dw/2, c[1]+dy+sy*dh/2, c[2]+h[2]+.004] for sx,sy in ((-1,-1),(1,-1),(1,1),(-1,1))])
                    dec.append((cam.view(q @ M.T + g.pos), tuple(x*dim for x in dc)))
            faces.append((np.linalg.norm(ctr-cam.p), fv, col, dec))
    for _, fv, col, dec in sorted(faces, key=lambda f: -f[0]):
        poly(ctx, cam, fv, col)
        for q, dc in dec: poly(ctx, cam, list(q), dc, False)

def hx(s): return tuple(int(s[i:i+2], 16)/255 for i in (0,2,4))
INK = hx('1b1620')
SKINS = [hx(x) for x in ('f2c29b','d99a6c','a8704a','ffd9b8')]
SHIRTS = [hx(x) for x in ('e5484d','3e7bfa','2fb67c','f5a524','8e4ec6','0fb5ba','e93d82','5b6270')]
HAIRS = [hx(x) for x in ('2b1d14','6b3f1d','d8a641','111111','b5472a')]

def person(pos, yaw, shirt, skin, hair, t=0, walk=0, arms=0, hat=None, mood='smile'):
    eyes = [(-.17,.07,.11,.15,INK), (.17,.07,.11,.15,INK)]
    if mood == 'smile': mouth = [(0,-.17,.3,.07,INK), (-.17,-.12,.07,.07,INK), (.17,-.12,.07,.07,INK)]
    elif mood == 'o':   mouth = [(0,-.18,.16,.17,INK)]
    elif mood == 'evil':mouth = [(0,-.18,.34,.07,INK), (.2,-.12,.08,.07,INK)]; eyes += [(-.17,.2,.18,.05,INK),(.17,.2,.18,.05,INK)]
    else:               mouth = [(0,-.18,.2,.06,INK)]
    sw = math.sin(t*7)*.18*walk; bob = abs(math.sin(t*6))*.12*(1 if arms else walk*.4)
    b = [Box((-.22,.4,sw),(.38,.8,.4),hx('2c3355')), Box((.22,.4,-sw),(.38,.8,.4),hx('2c3355')),
         Box((0,1.28+bob,0),(.92,.96,.5),shirt)]
    for side in (-1,1):
        if arms:
            a = math.sin(t*9+side)*.1
            b += [Box((side*.64,1.95+bob+a,0),(.28,.8,.3),shirt), Box((side*.64,2.45+bob+a,0),(.29,.22,.31),skin)]
        else:
            b += [Box((side*.62,1.38+bob,-sw*side*.6),(.28,.76,.3),shirt), Box((side*.62,.9+bob,-sw*side*.6),(.29,.22,.31),skin)]
    b += [Box((0,2.16+bob,0),(.84,.76,.72),skin, eyes+mouth), Box((0,2.62+bob,-.02),(.92,.2,.82),hair),
          Box((0,2.25+bob,-.4),(.92,.7,.12),hair)]
    if hat: b += [Box((0,2.84+bob,0),(.42,.24,.42),hat), Box((0,3.05+bob,0),(.24,.2,.24),hat), Box((0,3.21+bob,0),(.1,.12,.1),(1,.9,.4),glow=True)]
    return Group(pos, yaw, b)

def house(x, z, hgt, col, side):
    lit = hx('ffd66b'); off = hx('27305a')
    rnd = random.Random(int(x*31+z*7))
    b = [Box((0,hgt/2,0),(3.4,hgt,3.6),col), Box((0,hgt+.35,0),(3.8,.7,4),hx('46304f')), Box((0,hgt+.95,0),(2.4,.5,2.8),hx('46304f'))]
    for row in range(int((hgt-1.5)//1.5)):
        for k in (-.85,.85):
            b.append(Box((-side*1.72, 2.2+row*1.5, k),(.08,.85,.75), lit if rnd.random()<.6 else off, glow=True))
    b.append(Box((-side*1.72,.8,0),(.08,1.6,.9),hx('5a3826')))
    return Group((x,0,z), 0, b)

HOUSES = []
_r = random.Random(3)
for i in range(11):
    for side in (-1,1):
        HOUSES.append(house(side*7.2, -i*4.2+6, _r.uniform(4.5,8), hx(_r.choice(['6c7bb8','b86c7f','6ca58c','c2925c','8a73b5'])), side))

def crowd(seed, n, x, z):
    r = random.Random(seed); out = []; taken = []
    while len(out) < n:
        p = (r.uniform(*x), r.uniform(*z))
        if any((p[0]-q[0])**2+(p[1]-q[1])**2 < 2.0 for q in taken): continue
        taken.append(p)
        out.append(dict(p=p, shirt=r.choice(SHIRTS), skin=r.choice(SKINS), hair=r.choice(HAIRS), hat=r.choice(SHIRTS), ph=r.random()*9, num=r.randint(3,480), yaw=r.uniform(-.35,.35)))
    return out
CROWD = crowd(5, 22, (-4.6,4.6), (-22,0))

ME = dict(shirt=hx('ffcc33'), skin=SKINS[0], hair=HAIRS[1])
BOSS = dict(shirt=hx('232733'), skin=SKINS[3], hair=hx('cfd3da'))

# ---------- 2D ----------
def rrect(c, x, y, w, h, r):
    c.new_sub_path()
    for cx, cy, a in ((x+w-r,y+r,-90),(x+w-r,y+h-r,0),(x+r,y+h-r,90),(x+r,y+r,180)):
        c.arc(cx, cy, r, math.radians(a), math.radians(a+90))
    c.close_path()

def text(c, s, x, y, size, col=(1,1,1), outline=0, maxw=None):
    c.select_font_face('DejaVu Sans', cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    c.set_font_size(size); e = c.text_extents(s)
    if maxw and e[2] > maxw:
        size *= maxw/e[2]; c.set_font_size(size); e = c.text_extents(s)
    c.move_to(x-e[2]/2-e[0], y-e[1]-e[3]/2); c.text_path(s)
    if outline:
        c.set_source_rgb(0,0,0); c.set_line_width(outline); c.set_line_join(cairo.LINE_JOIN_ROUND); c.stroke_preserve()
    c.set_source_rgb(*col); c.fill()

def badge(c, x, y, s, label, col, angle=0, red=False):
    c.save(); c.translate(x, y); c.rotate(angle)
    w = s*max(1.25, .62*len(label)+.5)
    rrect(c, -w/2, -s/2, w, s, s*.22); c.set_source_rgb(*col); c.fill_preserve()
    c.set_source_rgb(0,0,0); c.set_line_width(max(2, s*.07)); c.stroke()
    text(c, label, 0, 0, s*.72, (1,1,1) if red else INK)
    c.restore()

def head_badge(c, cam, g, label, size=.75, col=(1,1,1), up=3.55, **kw):
    v = cam.view(g.pos + [0,up,0])
    if v[2] < .8: return
    x, y = cam.proj(v); s = min(cam.F*size/v[2], 330)
    if 0 < x < W:  # Schild ganz im Bild halten (Rand 40 px wegen Zoom)
        m = s*max(1.25, .62*len(label)+.5)/2 + 40; x = min(max(x, m), W-m)
    badge(c, x, y, s, label, col, **kw)

RED = hx('e5262f')
def smooth(x): x = min(1,max(0,x)); return x*x*(3-2*x)
def lerp(a, b, k): return [p+(q-p)*k for p, q in zip(a, b)]

def sky(c, top, bot):
    g = cairo.LinearGradient(0,0,0,H); g.add_color_stop_rgb(0,*top); g.add_color_stop_rgb(.55,*bot)
    c.set_source(g); c.paint()

def world(c, cam, groups, dim=1):
    def flat(x0,x1,z0,z1,col,y=0):
        q = np.array([[x0,y,z0],[x1,y,z0],[x1,y,z1],[x0,y,z1]], float)
        poly(c, cam, list(cam.view(q)), tuple(v*dim for v in col))
    flat(-60,60,-90,30,hx('4f7a52'))
    flat(-5.4,5.4,-60,20,hx('7d8299'))
    for i in range(24): flat(-.15,.15,-i*2.6+10,-i*2.6+11.2,hx('e8e4d0'),.01)
    for g in sorted(HOUSES+groups, key=lambda g: -(np.linalg.norm(g.pos+[0,1.5,0]-cam.p)+g.bias)):
        draw_group(c, cam, g, dim)

def stage(extra=()):
    s = Group((0,0,-9), 0, [Box((0,.5,0),(5,1,3),hx('8a5a36')), Box((0,1.03,0),(5.2,.08,3.2),RED)]); s.bias = 2.5
    return [s, *extra]

def bunting(c, cam, z, t):
    for i in range(23):
        x = -5.5+i*.5; y = 6.2 - .9*math.sin(math.pi*i/22)
        v = cam.view(np.array([x,y,z],float))
        if v[2] < 1: continue
        px, py = cam.proj(v); s = cam.F*.22/v[2]
        c.move_to(px-s,py); c.line_to(px+s,py); c.line_to(px, py+2*s); c.close_path()
        c.set_source_rgb(*SHIRTS[i%7]); c.fill()

def confetti(c, t):
    r = random.Random(9)
    for i in range(170):
        x = r.uniform(0,W) + math.sin(t*2+i)*30; y = (r.uniform(0,H) + t*r.uniform(120,330)) % H
        c.save(); c.translate(x,y); c.rotate(t*3+i)
        c.rectangle(-9,-5,18,10); c.set_source_rgb(*SHIRTS[i%7]); c.fill(); c.restore()

def make(d, **kw):
    a = dict(shirt=d['shirt'], skin=d['skin'], hair=d['hair']); a.update(kw); return a

