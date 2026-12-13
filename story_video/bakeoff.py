"""Stage 2: image model bake-off (method M1, prompt only).

The same scenes go to every image model that the account can see, 2 pictures each. Output:
  work/<name>/bakeoff/<model>/scene_<id>_<n>.png   (cache: an existing file is not regenerated)
  output/<name>/bakeoff.html                         side-by-side gallery with cost per picture
  output/<name>/bakeoff_cost.json                    pictures made and USD (prices UNVERIFIED)
"""
import html
import io
import json
import shutil

from story_video import images
from story_video.common import Story

PER_SCENE = 2
SEED = 1992


def pick_scenes(script, ids=None):
    """Default: script "bakeoff_scenes" if set; else the first scene, the scene with the most
    characters, and the first close-up."""
    ids = ids or script.get("bakeoff_scenes")
    scenes = {s["id"]: s for s in script["scenes"]}
    if ids:
        return [scenes[i] for i in ids]
    first = script["scenes"][0]
    crowd = max(script["scenes"], key=lambda s: len(s.get("characters", [])))
    close = next((s for s in script["scenes"] if s.get("framing") == "close-up"), script["scenes"][-1])
    picked = []
    for s in (first, crowd, close):
        if s not in picked:
            picked.append(s)
    return picked


def _placeholder(text):
    from PIL import Image, ImageDraw
    im = Image.new("RGB", (images.W, images.H), (230, 220, 190))
    ImageDraw.Draw(im).text((40, 40), text, fill=(0, 0, 0))
    buf = io.BytesIO()
    im.save(buf, "PNG")
    return buf.getvalue()


def run(name, scene_ids=None, models=None, dry_run=False):
    story = Story(name)
    script = story.script()
    scenes = pick_scenes(script, scene_ids)
    keys = models or list(images.MODELS)
    ref = story.cfg.get("style_ref")
    if ref:
        images.set_style_ref(story.dir.parent.parent / ref)
    if not dry_run:
        # Report the account's listing, but still try every model: the call error is the real answer.
        seen = images.check_models()
        for k in keys:
            mid, region = images.MODELS[k][0], images.MODELS[k][1]
            status = seen.get(region, {}).get(images.base_id(mid), "NOT LISTED")
            print(f"  {k}: {mid} in {region}: {status}")
    base = story.work / "bakeoff"
    cost = {"note": "prices are UNVERIFIED placeholders in story_video/images.py", "models": {}}
    grid = {}
    errors = {}
    for k in keys:
        made = 0
        for s in scenes:
            prompt = images.scene_prompt(s, script["characters"], k)
            paths = [base / k / f"scene_{s['id']:02d}_{i}.png" for i in range(PER_SCENE)]
            grid[(k, s["id"])] = (paths, prompt)
            if all(p.exists() for p in paths):
                continue
            paths[0].parent.mkdir(parents=True, exist_ok=True)
            try:
                pngs = ([_placeholder(f"{k} scene {s['id']} #{i}") for i in range(PER_SCENE)] if dry_run
                        else images.generate(k, prompt, SEED + s["id"], PER_SCENE))
            except Exception as e:  # one failing model must not stop the others
                print(f"  {k} scene {s['id']}: FAILED {e}")
                errors[(k, s["id"])] = str(e)[:300]
                continue
            for p, b in zip(paths, pngs):
                p.write_bytes(b)
            made += len(pngs)
            print(f"  {k} scene {s['id']}: {len(pngs)} pictures")
        n = sum(p.exists() for (kk, _), (ps, _) in grid.items() if kk == k for p in ps)
        price = images.PRICE_USD[k]
        cost["models"][k] = {"error": next((v for (kk, _), v in errors.items() if kk == k), None), "pictures": n, "new_this_run": made, "usd_per_picture": price,
                             "usd": None if price is None else round(n * price, 3)}
    known = [m["usd"] for m in cost["models"].values() if m["usd"] is not None]
    cost["total_usd"] = round(sum(known), 3)
    cost["unknown_price_pictures"] = sum(m["pictures"] for m in cost["models"].values() if m["usd"] is None)
    out = story.out / "bakeoff"
    out.mkdir(parents=True, exist_ok=True)
    (story.out / "bakeoff_cost.json").write_text(json.dumps(cost, indent=1))
    (story.out / "bakeoff.html").write_text(_gallery(script, scenes, keys, grid, cost, out, errors))
    print(f"Gallery: {story.out / 'bakeoff.html'}  (total {cost['total_usd']} USD at UNVERIFIED prices, "
          f"plus {cost['unknown_price_pictures']} pictures at unknown price)")


def _gallery(script, scenes, keys, grid, cost, out, errors):
    e = html.escape
    def price(k):
        p = images.PRICE_USD[k]
        return "price unknown" if p is None else f"${p}/picture (unverified)"
    head = "".join(f"<th>{e(k)}<br><small>{images.MODELS[k][0]}<br>{price(k)}</small></th>" for k in keys)
    rows = []
    for s in scenes:
        cells = []
        for k in keys:
            paths, prompt = grid.get((k, s["id"]), ([], ""))
            imgs = []
            for p in paths:
                if p.exists():
                    dst = out / f"{k}_{p.name}"
                    shutil.copyfile(p, dst)
                    imgs.append(f"<a href='bakeoff/{dst.name}'><img src='bakeoff/{dst.name}'></a>")
            cells.append(f"<td>{''.join(imgs) or 'FAILED: ' + e(errors.get((k, s['id']), 'no picture'))}<details><summary>prompt</summary>{e(prompt)}"
                         f"</details></td>")
        rows.append(f"<tr><th>Scene {s['id']}<br><small>{e(s['setting'])}</small></th>{''.join(cells)}</tr>")
    return f"""<!doctype html><meta charset=utf-8><title>Image bake-off</title>
<style>body{{font:14px system-ui,sans-serif;margin:1em}}table{{border-collapse:collapse}}
td,th{{border:1px solid #999;padding:4px;vertical-align:top}}img{{width:320px;display:block;margin-bottom:4px}}
details{{max-width:320px;font-size:12px}}</style>
<h1>{e(script['title'])}: image bake-off (prompt only)</h1>
<p>Pick by eye. Total {cost['total_usd']} USD at UNVERIFIED prices.</p>
<table><tr><th></th>{head}</tr>{''.join(rows)}</table>"""
