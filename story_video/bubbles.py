"""Speech and thought bubbles drawn on a still scene picture.

Layout: one Claude vision call per picture finds each character's head and the open areas
(cached in work/<name>/layout/<picture>.json). Without a layout (no AWS, or --no-vision)
bubbles go in the top band, which the image prompts keep empty.

Drawing: Pillow with raqm shaping and the Kalam Bold font (SIL Open Font License,
assets/fonts/OFL.txt). One bubble is shown at a time, so bubbles never overlap each other.
"""
import hashlib
import json

from PIL import Image, ImageDraw, ImageFont

from story_video.aws import ROOT, claude_vision_json, png_bytes

FONT = ROOT / "assets" / "fonts" / "Kalam-Bold.ttf"
W, H = 1920, 1080
FONT_PX = 46
PAD_X, PAD_Y = 34, 22
MAX_TEXT_W = int(W * 0.40)
EDGE = 24

LAYOUT_PROMPT = """This is one still picture for a children's story video, {w}x{h} pixels.
Characters that may be in it: {chars}
Return JSON only, with pixel coordinates on THIS image (x right, y down):
{{"heads": {{"<id>": [x0,y0,x1,y1] or null}},
  "free": [[x0,y0,x1,y1], ...]}}
"heads": the head (face and hair) of each listed character, or null if the character is not visible.
For a group (for example statues) give the most central one.
"free": up to 4 rectangles with no face and no important action, where a speech bubble can go.
Prefer sky, foliage or plain ground."""


def _font(px=FONT_PX):
    return ImageFont.truetype(str(FONT), px, layout_engine=ImageFont.Layout.RAQM)


EDGE_CROP = 0.035  # SD3.5 and Ultra put fake signature text in the corners; trim 3.5% on each side


def fit_frame(img):
    """Trim the edges, then scale and center-crop a picture to the 1920x1080 frame."""
    mx, my = round(img.width * EDGE_CROP), round(img.height * EDGE_CROP)
    img = img.crop((mx, my, img.width - mx, img.height - my))
    s = max(W / img.width, H / img.height)
    img = img.resize((round(img.width * s), round(img.height * s)), Image.LANCZOS)
    x, y = (img.width - W) // 2, (img.height - H) // 2
    return img.crop((x, y, x + W, y + H)).convert("RGB")


def layout(work_dir, picture, char_ids, characters):
    """Return {"heads": {...}, "free": [...]} in 1920x1080 frame coordinates, cached by picture hash."""
    raw = picture.read_bytes()
    key = hashlib.sha1(raw).hexdigest()[:12]
    cache = work_dir / "layout" / f"{picture.stem}_{key}.json"
    if cache.exists():
        return json.loads(cache.read_text())
    small = fit_frame(Image.open(picture))
    small.thumbnail((1024, 1024))
    chars = "; ".join(f"{c} ({characters.get(c, {}).get('visual', '')[:80]})" for c in char_ids)
    res = claude_vision_json(png_bytes(small), LAYOUT_PROMPT.format(w=small.width, h=small.height, chars=chars),
                             max_tokens=1500)
    k = W / small.width
    out = {"heads": {c: ([round(v * k) for v in b] if b else None) for c, b in res.get("heads", {}).items()},
           "free": [[round(v * k) for v in b] for b in res.get("free", [])]}
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_text(json.dumps(out))
    return out


def wrap(text, font, max_w):
    words, lines, cur = text.split(), [], ""
    for wd in words:
        t = f"{cur} {wd}".strip()
        if font.getlength(t) <= max_w or not cur:
            cur = t
        else:
            lines.append(cur)
            cur = wd
    if cur:
        lines.append(cur)
    return lines


def _overlap(a, b):
    w = min(a[2], b[2]) - max(a[0], b[0])
    h = min(a[3], b[3]) - max(a[1], b[1])
    return max(0, w) * max(0, h)


def place(text, speaker, lay):
    """Choose a bubble box for one line. Returns dict with box, tail target and wrapped lines."""
    font = _font()
    lines = wrap(text, font, MAX_TEXT_W)
    lh = round(FONT_PX * 1.45)
    tw = max(font.getlength(ln) for ln in lines)
    bw, bh = round(tw + 2 * PAD_X), round(lh * len(lines) + 2 * PAD_Y)
    heads = {k: v for k, v in (lay or {}).get("heads", {}).items() if v}
    head = heads.get(speaker)
    # candidate positions: a grid over the top half plus the centers of the free areas
    cands = [(x, y) for y in (EDGE, EDGE + 90, EDGE + 200) for x in range(EDGE, W - bw - EDGE + 1, 80)]
    for f in (lay or {}).get("free", []):
        cands.append((round((f[0] + f[2] - bw) / 2), round((f[1] + f[3] - bh) / 2)))
    best, best_score = None, None
    for x, y in cands:
        x = min(max(EDGE, x), W - bw - EDGE)
        y = min(max(EDGE, y), H - bh - EDGE)
        box = (x, y, x + bw, y + bh)
        cover = sum(_overlap(box, h) for h in heads.values())  # never hide a face
        if head:
            cx, cy = (head[0] + head[2]) / 2, head[1]
            dist = abs((x + bw / 2) - cx) + abs(max(0, (y + bh) - cy)) * 3 + max(0, cy - (y + bh) - 260)
        else:
            dist = y * 2  # off-picture or unknown speaker: as high as possible
        score = cover * 50 + dist
        if best_score is None or score < best_score:
            best, best_score = box, score
    if head:
        target = ((head[0] + head[2]) / 2, head[1] + (head[3] - head[1]) * 0.15)
    else:
        target = None
    return {"box": best, "lines": lines, "line_h": lh, "target": target}


def draw(img, bub, kind="speech"):
    """Draw one bubble on a copy of the frame and return it."""
    img = img.copy()
    d = ImageDraw.Draw(img)
    x0, y0, x1, y1 = bub["box"]
    ink, paper, lw = (20, 18, 16), (255, 253, 240), 5
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    hw, hh = (x1 - x0) / 2 - 30, (y1 - y0) / 2 - 8  # keep the tail off the rounded corners
    tgt = bub["target"] or (cx + 0.35 * hw, y1 + 140)  # off-picture speaker: short tail down
    dx, dy = tgt[0] - cx, tgt[1] - cy
    n = max(1.0, (dx * dx + dy * dy) ** 0.5)
    ux, uy = dx / n, dy / n
    # exit point: where the line from the center toward the speaker leaves the box
    t = min(hw / abs(ux) if ux else 1e9, hh / abs(uy) if uy else 1e9)
    ex, ey = cx + ux * t, cy + uy * t
    gap = max(0.0, n - t)  # distance from the bubble edge to the speaker's head
    length = min(170.0, max(45.0, 0.75 * gap)) if bub["target"] else 60.0
    tip = (ex + ux * length, ey + uy * length)
    radius = min(48, (y1 - y0) // 2)
    d.rounded_rectangle(bub["box"], radius=radius, fill=paper, outline=ink, width=lw)
    if kind == "thought":
        for k, r in ((0.3, 15), (0.62, 10), (0.9, 6)):
            px, py = ex + ux * length * k, ey + uy * length * k
            d.ellipse((px - r, py - r, px + r, py + r), fill=paper, outline=ink, width=4)
    else:
        # tail base sits just inside the bubble, so its fill covers the bubble outline there
        bx, by = ex - ux * 2 * lw, ey - uy * 2 * lw
        b1 = (bx - uy * 26, by + ux * 26)
        b2 = (bx + uy * 26, by - ux * 26)
        d.polygon([b1, b2, tip], fill=paper)
        d.line([b1, tip, b2], fill=ink, width=lw, joint="curve")
    font = _font()
    y = y0 + PAD_Y
    for ln in bub["lines"]:
        tw = font.getlength(ln)
        d.text(((x0 + x1 - tw) / 2, y), ln, font=font, fill=ink)
        y += bub["line_h"]
    return img
