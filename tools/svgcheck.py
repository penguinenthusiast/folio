"""Geometric check of plan diagrams without a browser.

Node rects and text carry explicit coordinates; text width is estimated from
the font-size implied by the class. Catches label-over-node, label-behind-badge
and out-of-viewBox, which is what the browser check catches.
"""
import re, sys
from pathlib import Path

FONT = {"t-title": 13.5, "t-sub": 11.5, "t-tag": 10.5, "t-edge": 11.5}
WIDTH_FACTOR = 0.55   # IBM Plex Sans, conservative

def boxes(svg):
    rects, badges, texts = [], [], []
    for m in re.finditer(r'<g class="n[^"]*">(.*?)</g>', svg, re.S):
        r = re.search(r'<rect x="([\d.]+)" y="([\d.]+)" width="([\d.]+)" height="([\d.]+)"', m.group(1))
        if r:
            x,y,w,h = map(float, r.groups()); rects.append((x,y,w,h))
    for m in re.finditer(r'<g class="badge"><circle cx="([\d.]+)" cy="([\d.]+)" r="([\d.]+)"', svg):
        cx,cy,rr = map(float, m.groups()); badges.append((cx-rr, cy-rr, 2*rr, 2*rr))
    for m in re.finditer(r'<text class="(t-\w+)" x="([\d.]+)" y="([\d.]+)"[^>]*>(.*?)</text>', svg, re.S):
        cls,x,y,txt = m.group(1), float(m.group(2)), float(m.group(3)), re.sub(r'<[^>]+>','',m.group(4))
        fs = FONT.get(cls, 12)
        w = len(txt)*fs*WIDTH_FACTOR
        texts.append((cls, txt.strip(), x, y-fs*0.8, w, fs))
    return rects, badges, texts

def overlap(a, b):
    ax,ay,aw,ah = a; bx,by,bw,bh = b
    return not (ax+aw<=bx or bx+bw<=ax or ay+ah<=by or by+bh<=ay)

problems = []
for path in sorted(Path('docs/plans').glob('plan-*.html')):
    s = path.read_text(encoding='utf-8')
    for sm in re.finditer(r'<svg viewBox="0 0 ([\d.]+) ([\d.]+)".*?</svg>', s, re.S):
        vw, vh = float(sm.group(1)), float(sm.group(2))
        svg = sm.group(0)
        title = re.search(r'<title[^>]*>(.*?)</title>', svg, re.S)
        label = (title.group(1)[:34] if title else '?').replace('\n',' ')
        rects, badges, texts = boxes(svg)
        for cls, txt, x, y, w, h in texts:
            if cls not in ("t-tag","t-edge"):
                continue
            tb = (x, y, w, h)
            for r in rects:
                if overlap(tb, r):
                    problems.append(f"{path.name}: [{label}] label {txt[:28]!r} overlaps a NODE")
            for b in badges:
                if overlap(tb, b):
                    problems.append(f"{path.name}: [{label}] label {txt[:28]!r} behind a BADGE")
            if x < -1 or y < -1 or x+w > vw+1 or y+h > vh+1:
                problems.append(f"{path.name}: [{label}] label {txt[:28]!r} outside the viewBox")
        for (x,y,w,h) in rects:
            if x < -1 or y < -1 or x+w > vw+1 or y+h > vh+1:
                problems.append(f"{path.name}: [{label}] a node box is outside the viewBox")

if problems:
    print(f"{len(problems)} problem(s):")
    for p in sorted(set(problems)): print("  " + p)
else:
    print("all diagrams in all plans: no label-over-node, no badge occlusion, nothing outside a viewBox")
