"""Aufruf: python3 engine/make.py stories/002.json videos/002.mp4 [--stills]"""
import sys, json, math, os, subprocess, tempfile, wave, glob, pickle, multiprocessing as mp
import numpy as np
import cairocffi as cairo
from world import *

FPS = 30
VOICE = os.environ.get('VOICE_DIR', os.path.expanduser('~/.voices/vits-piper-en_US-john-medium'))
# Jede Szene: {"shot":..., "text":..., optional "hero","villain","crowd","banner","hit","wind","mood"}
# night: true = Nachthimmel mit Mond und Sternen (in jedem shot).
# rain: true = Regen ueber der Szene (in jedem shot).
# snow: true = Schneefall ueber der Szene (in jedem shot).
# fog: true = treibende Nebelschwaden ueber der Szene (in jedem shot).
# fireworks: true = Feuerwerk am Himmel hinter den Haeusern (in jedem shot).
# dawn: true = Sonnenaufgang (oranger Himmel, Sonne mit Strahlen; night hat Vorrang).
# hearts: true = aufsteigende Herzen ueber der Szene (in jedem shot).
# Schilder am Bildrand werden nach innen geschoben, damit nichts abgeschnitten wird.
# hero/villain: Text auf dem Schild, "!" davor = rot. crowd: feste Liste oder null (keine Schilder).
SHOTS = ('street', 'faces', 'hero', 'stage', 'party', 'reveal', 'stare', 'alone', 'climb', 'shock', 'leave', 'finale')
GOOD, BAD = hx('7dffa0'), RED

def validate(story):
    assert 8 <= len(story['scenes']) <= 22, '8 bis 22 Szenen'
    for s in story['scenes']:
        assert s['shot'] in SHOTS, 'unbekannter shot ' + s['shot']
        assert s['text'].strip()
        for key in ('hero', 'villain'):
            assert len(s.get(key, '').lstrip('!')) <= 8, key + ': hoechstens 8 Zeichen'
    assert story['caption'].strip()

# ---------- Ton ----------
def whisper(x, sr, order=28):
    rng = np.random.default_rng(0); n = int(.025*sr); hop = n//4; win = np.hanning(n)
    x = np.append(x[0], x[1:]-.9*x[:-1]); x = np.pad(x, (n, n)); y = np.zeros(len(x))
    for i in range(0, len(x)-n, hop):
        s = x[i:i+n]*win; r = np.correlate(s, s, 'full')[n-1:n+order]
        if r[0] < 1e-9: continue
        r[0] *= 1.0001
        a = np.linalg.solve(r[np.abs(np.subtract.outer(np.arange(order), np.arange(order)))], r[1:])
        e = np.sqrt(max(r[0]-a@r[1:], 0))
        N = np.fft.rfft(rng.standard_normal(n)*win, 2048)/np.sqrt((win**2).sum())
        y[i:i+n] += np.fft.irfft(N/np.fft.rfft(np.r_[1, -a], 2048)*e)[:n]*win
    y = y[n:-n]; out = np.zeros(len(y)); p = 0.0
    for k in range(len(y)):
        p = y[k] + .6*p; out[k] = p
    return out

def narrate(story):
    from piper import PiperVoice
    f = glob.glob(VOICE + '/*.onnx')[0]; V = PiperVoice.load(f, f+'.json'); sr = V.config.sample_rate
    audio, times, caps, t = [], [], [], 0.0
    for i, sc in enumerate(story['scenes']):
        a = np.concatenate([c.audio_float_array for c in V.synthesize(sc['text'])]).astype(float)
        w = whisper(a, sr); w *= np.sqrt((a**2).mean()/(w**2).mean()); a = .7*w + .3*a
        a *= .9/np.abs(a).max()
        nz = np.where(np.abs(a) > .012)[0]; a = a[max(0, nz[0]-200): nz[-1]+1500]
        lead = .5 if sc['shot'] in ('reveal', 'shock') else .1
        tail = 1.6 if i == len(story['scenes'])-1 else .25
        a = np.concatenate([np.zeros(int(sr*lead)), a, np.zeros(int(sr*tail))]); dur = len(a)/sr
        words = sc['text'].split()
        weight = [len(x)+2+(6 if x[-1] in ':.,!?' else 0) for x in words]
        acc, span = t+lead, dur-lead-tail
        for x, g in zip(words, weight):
            d = span*g/sum(weight); caps.append((acc, acc+d, x.strip('.,:').upper())); acc += d
        times.append((t, t+dur)); audio.append(a); t += dur
    return np.concatenate(audio), sr, times, caps, t

def mixdown(story, voice, sr, times, total, path):
    n = len(voice); tt = np.arange(n)/sr; m = np.zeros(n); rng = np.random.default_rng(1)
    def add(at, sig):
        i = max(0, int(at*sr)); j = min(n, i+len(sig))
        if j > i: m[i:j] += sig[:j-i]
    def x(d): return np.arange(int(d*sr))/sr
    swell = .5 + .5*np.clip(tt/(total*.8), 0, 1)
    for f, g in ((55, .05), (82.4, .03), (110.6, .02), (116.5, .012)):
        m += g*swell*np.sin(2*np.pi*f*tt)*(.8+.2*np.sin(2*np.pi*.23*tt+f))
    for k in range(int(total/.25)):
        q = x(.22); add(k*.25, .022*np.sin(2*np.pi*(220, 261.6, 329.6, 311.1)[k % 4]*q)*np.exp(-q*18))
    for sc, (a, b) in zip(story['scenes'], times):
        if sc['shot'] in ('stare', 'climb', 'alone') or sc.get('wind'):
            q = x(.18); beat = .14*np.sin(2*np.pi*55*q)*np.exp(-q*22); u = a
            while u < b-.3: add(u, beat); add(u+.2, beat*.7); u += .62
        if sc.get('hit'):
            q = x(.9); add(a-.9, .09*rng.standard_normal(len(q))*(q/.9)**3)
            q = x(1.2); add(a+.1, .42*np.sin(2*np.pi*(65*q-12*q*q))*np.exp(-q*3.5) + .12*rng.standard_normal(len(q))*np.exp(-q*14))
    mix = np.clip(voice*.95/np.abs(voice).max() + m*.5, -1, 1)
    with wave.open(path, 'wb') as f:
        f.setnchannels(1); f.setsampwidth(2); f.setframerate(sr); f.writeframes((mix*32767).astype(np.int16).tobytes())

# ---------- Bild ----------
def label(c, cam, g, txt, size, up, **kw):
    if not txt: return
    red = txt.startswith('!')
    size *= min(1, 5.5/max(1, len(txt.lstrip('!'))))
    head_badge(c, cam, g, txt.lstrip('!'), size, BAD if red else GOOD, up, red=red, **kw)

def villain(pos, yaw, T, **kw):
    b = person(pos, yaw, **BOSS, t=T, **kw); b.boxes.append(Box((0, 1.3, .27), (.16, .7, .04), RED)); b.bias = -.5
    return b

def fans(T, mood='smile', party=False):
    out = []
    for i, d in enumerate(CROWD[:16]):
        f = person((d['p'][0]*1.05, 0, d['p'][1]*.4+1.5), math.pi+d['yaw'], d['shirt'], d['skin'], d['hair'], T*1.2+d['ph'] if party else 0,
                   arms=1 if party and i % 3 else 0, hat=d['hat'] if party else None, mood=mood)
        if f.pos[2] > -6.5 and abs(f.pos[0]) > 1.3: out.append(f)
    return out

def walkers(T, mood='smile'):
    return [person((d['p'][0], 0, d['p'][1]), d['yaw'], d['shirt'], d['skin'], d['hair'], T+d['ph'], walk=.6, mood=mood) for d in CROWD]

def crowd_labels(c, cam, gs, words):
    if not words: return
    for i, (g, d) in enumerate(sorted(zip(gs, CROWD), key=lambda z: z[1]['p'][1])):
        head_badge(c, cam, g, words[i % len(words)], .6)

def night_sky(c, T):
    sky(c, hx('05071c'), hx('26305e'))
    rng = np.random.default_rng(7)
    for _ in range(90):
        x, y, r, ph = rng.random()*W, rng.random()*H*.42, 2+rng.random()*3, rng.random()*6.3
        c.arc(x, y, r, 0, 2*math.pi); c.set_source_rgba(1, 1, .92, .65+.35*math.sin(T*3+ph)); c.fill()
    for r, a in ((135, .08), (105, .12), (78, 1)):
        c.arc(880, 250, r, 0, 2*math.pi); c.set_source_rgba(1, .95, .75, a); c.fill()

def dawn_sky(c, T):
    sky(c, hx('4a5fb0'), hx('ffb36b'))
    x, y = 230, 520
    c.set_line_width(12); c.set_line_cap(cairo.LINE_CAP_ROUND); c.set_source_rgba(1, .9, .55, .45)
    for j in range(14):
        q = j*math.tau/14 + T*.15
        c.move_to(x+math.cos(q)*135, y+math.sin(q)*135); c.line_to(x+math.cos(q)*210, y+math.sin(q)*210)
    c.stroke()
    for r, a in ((140, .2), (100, 1)):
        c.arc(x, y, r, 0, 2*math.pi); c.set_source_rgba(1, .87, .4, a); c.fill()

def fireworks(c, T):
    cols = [hx(x) for x in ('ff5a7a', 'ffd23f', '5ce1ff', '7dffa0', 'c58bff')]
    c.set_line_width(7); c.set_line_cap(cairo.LINE_CAP_ROUND)
    for k in range(5):
        u = T*.7 + k*.37; n = int(u); a = u-n
        rng = np.random.default_rng(100+n*5+k)
        x, y, R = 120+rng.random()*(W-240), 180+rng.random()*430, 150+rng.random()*110
        r = R*(1-(1-a)**3); col = cols[int(rng.integers(len(cols)))]
        c.set_source_rgba(*col[:3], 1-a*a)
        for j in range(18):
            q = j*math.tau/18
            c.move_to(x+math.cos(q)*r*.7, y+math.sin(q)*r*.7+60*a*a); c.line_to(x+math.cos(q)*r, y+math.sin(q)*r+90*a*a)
        c.stroke()

def rain(c, T):
    rng = np.random.default_rng(11)
    c.set_line_width(4); c.set_source_rgba(.75, .85, 1, .45)
    for x, y, v, l in zip(rng.random(170)*(W+300), rng.random(170)*H, 1900+rng.random(170)*900, 45+rng.random(170)*55):
        y = (y+v*T) % (H+200)-100; x -= y*.14
        c.move_to(x, y); c.line_to(x-l*.14, y+l)
    c.stroke()

def snow(c, T):
    rng = np.random.default_rng(13)
    c.set_source_rgba(1, 1, 1, .8)
    for x, y, v, r, ph in zip(rng.random(190)*W, rng.random(190)*H, 140+rng.random(190)*180, 3+rng.random(190)*6, rng.random(190)*6.3):
        y = (y+v*T) % (H+40)-20
        c.new_sub_path(); c.arc(x+28*math.sin(T*1.4+ph), y, r, 0, 2*math.pi)
    c.fill()

def fog(c, T):
    rng = np.random.default_rng(17)
    for x, y, v, r in zip(rng.random(16)*(W+800), H*.3+rng.random(16)*H*.6, 25+rng.random(16)*55, 260+rng.random(16)*260):
        c.save(); c.translate((x+v*T) % (W+800)-400, y); c.scale(1, .38)
        g = cairo.RadialGradient(0, 0, 0, 0, 0, r)
        g.add_color_stop_rgba(0, .86, .88, .95, .3); g.add_color_stop_rgba(1, .86, .88, .95, 0)
        c.set_source(g); c.arc(0, 0, r, 0, 2*math.pi); c.fill(); c.restore()

def hearts(c, T):
    rng = np.random.default_rng(19)
    for x, y, v, r, ph in zip(rng.random(26)*W, rng.random(26)*H, 130+rng.random(26)*170, 18+rng.random(26)*24, rng.random(26)*6.3):
        x += 30*math.sin(T*1.7+ph); y = (y-v*T) % (H+160)-80
        c.move_to(x, y+r)
        c.curve_to(x-r*1.8, y-r*.2, x-r*.8, y-r*1.4, x, y-r*.45)
        c.curve_to(x+r*.8, y-r*1.4, x+r*1.8, y-r*.2, x, y+r)
        c.set_source_rgba(1, .35, .5, .75); c.fill()

def draw(c, sc, t, k, T):
    shot = sc['shot']; mood = sc.get('mood')
    if sc.get('night'): night_sky(c, T)
    elif sc.get('dawn'): dawn_sky(c, T)
    elif shot in ('stare', 'alone'): sky(c, hx('12081e'), hx('4a2150'))
    elif shot in ('hero', 'reveal', 'stage'): sky(c, hx('3f8fe0'), hx('bfe6ff'))
    else: sky(c, hx('17113f'), hx('6a4a98'))
    if sc.get('fireworks'): fireworks(c, T)
    h, v, e = sc.get('hero', ''), sc.get('villain', ''), smooth(k)
    if shot in ('street', 'faces'):
        cam = Cam(lerp((0,10,13), (0,5.2,7), e), lerp((0,1,-9), (0,2.2,-8), e)) if shot == 'street' else Cam(lerp((-2.6,3.4,5.2), (2.6,3.2,4.4), e), (0,2.4,-4))
        gs = walkers(T, mood or 'smile'); world(c, cam, gs, .92); bunting(c, cam, -6, T); crowd_labels(c, cam, gs, sc.get('crowd'))
    elif shot in ('hero', 'alone'):
        cam = Cam(lerp((0,3.6,9), (0,2.9,5.2), e), (0,2.5,0))
        me = person((0,0,0), 0, **ME, t=T, mood=mood or 'flat')
        others = [person((x,0,z), 0, SHIRTS[i], SKINS[i%4], HAIRS[i%5], T+i) for i, (x, z) in enumerate([(-2.6,-3), (2.5,-3.5), (-1.2,-6), (1.9,-7)])] if shot == 'hero' else []
        world(c, cam, others+[me], .95 if shot == 'hero' else .7); crowd_labels(c, cam, others, sc.get('crowd')); label(c, cam, me, h, .85, 3.65)
    elif shot in ('stage', 'party'):
        boss = villain((0,1.07,-9), 0, T, arms=1 if shot == 'party' else 0, mood=mood or 'smile')
        cam = Cam(lerp((-3,5.5,4), (0,4.4,-.5), e), (0,3.2,-9)) if shot == 'stage' else Cam(lerp((5,6.5,7), (-3,5.5,6), e), (0,2.6,-8))
        world(c, cam, stage([boss])+fans(T, party=shot == 'party'), .95)
        if shot == 'party': bunting(c, cam, -7, T); confetti(c, T)
        if sc.get('banner'):
            x, y = cam.proj(cam.view(np.array([0,7.2,-10], float))); v2 = cam.view(np.array([0,7.2,-10], float))
            badge(c, x, y, cam.F*.7/v2[2], sc['banner'].upper()[:18], hx('ffcc33'))
        label(c, cam, boss, v, 1.1, 3.9)
    elif shot == 'reveal':
        boss = villain((0,1.07,-9), 0, T, mood=mood or 'o')
        cam = Cam((0, 4.3, -1.5-1.6*e), (0,4.1,-9), 46); world(c, cam, stage([boss]), .95)
        if sc.get('wind'):
            for i in range(14):
                y = 180+i*110; x = ((t*1500+i*397) % (W+500))-300
                c.move_to(x, y); c.line_to(x+210, y-12); c.set_source_rgba(1,1,1,.55); c.set_line_width(7); c.stroke()
        label(c, cam, boss, v, 1.3, 3.9, angle=math.sin(t*17)*.22*smooth(k*2) if sc.get('wind') else 0)
    elif shot == 'stare':
        cam = Cam(lerp((.9,2.7,4.6), (.2,2.45,2.5), e), (0,2.3,0), 46)
        boss = villain((0,0,0), math.sin(t)*.05, 0, mood=mood or 'evil'); world(c, cam, [boss], .7); label(c, cam, boss, v, .55, 3.15)
    elif shot == 'climb':
        me = person((-4+2.5*e, 1.07*smooth((k-.45)/.35), -8.6), .5, **ME, t=T, walk=1 if k < .8 else 0, mood=mood or 'flat'); me.bias = -.8
        boss = villain((0,1.07,-9), 0, T)
        cam = Cam(lerp((3.5,5,2), (1.5,4.6,0), e), (-.5,3,-9)); world(c, cam, stage([boss, me])+fans(T, party=True), .9); confetti(c, T)
        label(c, cam, me, h, .65, 3.55); label(c, cam, boss, v, 1.0, 3.9)
    elif shot == 'shock':
        cam = Cam(lerp((-2,4.6,2.5), (1,6.8,6), e), (0,3,-9))
        me = person((-1.6,1.07,-8.6), .3, **ME, t=0, mood='flat'); me.bias = -.8
        boss = villain((0,1.07,-9), 0, 0, mood=mood or 'o')
        world(c, cam, stage([boss, me])+fans(0, 'o'), .75); label(c, cam, boss, v, 1.5, 4.1); label(c, cam, me, h, .6, 3.55)
    elif shot == 'leave':
        b = villain((0,0,-3-11*k), math.pi, T, walk=1, mood='flat')
        cam = Cam(lerp((2.2,3.6,3), (1.5,4.4,4), e), (0,2,-9))
        side = [person((s*3.4,0,-4-i*3), -s*1.2, SHIRTS[i], SKINS[i%4], HAIRS[i%5], mood='flat') for i, s in enumerate((1,-1,1,-1))]
        world(c, cam, [b]+side, .75); label(c, cam, b, v, .8, 3.55)
    else:
        cam = Cam(lerp((0,2.9,4.4), (0,4.2,8.5), e), (0,2.5,-1), 48)
        me = person((0,0,0), 0, **ME, t=T*.4, mood=mood or 'smile')
        back = [g for g in walkers(T) if abs(g.pos[0]) > 1.4]
        for g in back: g.pos[2] = g.pos[2]*.6-3
        world(c, cam, back+[me], .9); bunting(c, cam, -7, T); label(c, cam, me, h, .85, 3.6)

def render_range(job):
    story, times, caps, lo, hi, out = job
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H); c = cairo.Context(surf)
    p = subprocess.Popen(['ffmpeg','-v','error','-y','-f','rawvideo','-pix_fmt','bgra','-s',f'{W}x{H}','-r',str(FPS),'-i','-',
        '-c:v','libx264','-preset','veryfast','-crf','26','-pix_fmt','yuv420p',out], stdin=subprocess.PIPE)
    for i in range(lo, hi):
        frame(c, story, times, caps, i/FPS); surf.flush(); p.stdin.write(bytes(surf.get_data()))
    p.stdin.close(); assert p.wait() == 0

def frame(c, story, times, caps, T):
    idx = next((i for i, (a, b) in enumerate(times) if a <= T < b), len(times)-1)
    sc, (a, b) = story['scenes'][idx], times[idx]
    c.save()
    age = T-a-.1 if sc.get('hit') else -1
    z = 1 + .03*(T-a)/(b-a) + (.12*math.exp(-age*5) if age >= 0 else 0); sh = 18*math.exp(-age*6) if age >= 0 else 0
    c.translate(W/2+math.sin(T*90)*sh, H*.45+math.cos(T*77)*sh); c.scale(z, z); c.translate(-W/2, -H*.45)
    draw(c, sc, T-a, (T-a)/(b-a), T)
    if sc.get('rain'): rain(c, T)
    if sc.get('snow'): snow(c, T)
    if sc.get('fog'): fog(c, T)
    if sc.get('hearts'): hearts(c, T)
    c.restore()
    g = cairo.RadialGradient(W/2, H*.45, 500, W/2, H*.45, 1250)
    g.add_color_stop_rgba(0,0,0,0,0); g.add_color_stop_rgba(1,0,0,0,.72); c.set_source(g); c.paint()
    for s0, s1, w in caps:
        if s0 <= T < s1:
            text(c, w, W/2, 1360, 104*(1+.25*(1-smooth((T-s0)/.12))), outline=20, maxw=980)

def main():
    story = json.load(open(sys.argv[1])); validate(story); out = sys.argv[2]
    voice, sr, times, caps, total = narrate(story)
    tmp = tempfile.mkdtemp()
    if '--stills' in sys.argv:
        surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H); c = cairo.Context(surf)
        for i, (a, b) in enumerate(times):
            frame(c, story, times, caps, a+(b-a)*.75); surf.write_to_png(f'{tmp}/s{i:02d}.png')
        rows = (len(times)+5)//6
        subprocess.run(['ffmpeg','-v','error','-y','-framerate','1','-i',f'{tmp}/s%02d.png','-vf',f'scale=270:480,tile=6x{rows}','-frames:v','1',out], check=True)
        return
    mixdown(story, voice, sr, times, total, f'{tmp}/a.wav')
    n = int(total*FPS); cpus = os.cpu_count() or 1
    jobs = [(story, times, caps, n*i//cpus, n*(i+1)//cpus, f'{tmp}/p{i}.mp4') for i in range(cpus)]
    with mp.Pool(cpus) as pool: pool.map(render_range, jobs)
    open(f'{tmp}/l.txt','w').write(''.join(f"file p{i}.mp4\n" for i in range(cpus)))
    subprocess.run(['ffmpeg','-v','error','-y','-f','concat','-i',f'{tmp}/l.txt','-i',f'{tmp}/a.wav','-c:v','copy','-c:a','aac','-b:a','160k','-shortest','-movflags','+faststart',out], check=True)
    print(round(total, 1), 's')

if __name__ == '__main__': main()
