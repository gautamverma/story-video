"""Stage 3: one picture set for every scene, with the pipeline chosen in story.json.

story.json:
  "image_pipeline": {"content": "sd35_large", "restyle": true, "per_scene": 2}
  "picks": {"5": 1}       optional: which of the per_scene pictures to use for a scene (default 0)

Output:
  work/<name>/scenes/<content>/scene_<id>_<n>_<prompt hash>.png   content pictures
  work/<name>/scenes/st_<content>/scene_<id>_<n>_<prompt hash>.png after Style Transfer
  output/<name>/scenes.html                                         all candidates, for picks
The prompt hash is in the file name, so an edited image_prompt makes a new picture and keeps the old.
"""
import hashlib
import html
import json
import shutil

from story_video import images, restyle
from story_video.bakeoff import SEED
from story_video.common import Story

DEFAULT = {"content": "sd35_large", "restyle": True, "per_scene": 2}


def plan(story, script):
    cfg = {**DEFAULT, **story.cfg.get("image_pipeline", {})}
    base = story.work / "scenes"
    rows = []
    for s in script["scenes"]:
        prompt = images.scene_prompt(s, script["characters"], cfg["content"], v=2)
        h = hashlib.sha1(f"{cfg['content']}|{prompt}".encode()).hexdigest()[:8]
        for i in range(cfg["per_scene"]):
            content = base / cfg["content"] / f"scene_{s['id']:02d}_{i}_{h}.png"
            final = base / f"st_{cfg['content']}" / content.name if cfg["restyle"] else content
            rows.append({"scene": s, "i": i, "prompt": prompt, "content": content, "final": final})
    return cfg, rows


def picture_for(story, script, scene_id):
    """The final picture chosen for a scene, or None if it is not made yet."""
    cfg, rows = plan(story, script)
    pick = int(story.cfg.get("picks", {}).get(str(scene_id), 0))
    for r in rows:
        if r["scene"]["id"] == scene_id and r["i"] == pick:
            return r["final"] if r["final"].exists() else None
    return None


def run(name, scene_ids=None):
    story = Story(name)
    script = story.script()
    cfg, rows = plan(story, script)
    style = story.dir.parent.parent / story.cfg["style_ref"] if cfg["restyle"] else None
    calls, errors = {"content": 0, "restyle": 0}, {}
    for r in rows:
        s = r["scene"]
        if scene_ids and s["id"] not in scene_ids:
            continue
        tag = f"scene {s['id']} #{r['i']}"
        try:
            if not r["content"].exists():
                png = images.generate(cfg["content"], r["prompt"], SEED + 100 * s["id"] + r["i"], 1)[0]
                r["content"].parent.mkdir(parents=True, exist_ok=True)
                r["content"].write_bytes(png)
                calls["content"] += 1
            if cfg["restyle"] and not r["final"].exists():
                png = restyle.transfer(r["content"], style, r["prompt"], SEED + 100 * s["id"] + r["i"])
                r["final"].parent.mkdir(parents=True, exist_ok=True)
                r["final"].write_bytes(png)
                calls["restyle"] += 1
            print(f"  {tag}: ok")
        except Exception as e:  # report and go on with the other scenes
            errors[tag] = str(e)[:300]
            print(f"  {tag}: FAILED {errors[tag]}")
    out = story.out / "scenes"
    out.mkdir(parents=True, exist_ok=True)
    picks = story.cfg.get("picks", {})
    e = html.escape
    trs, by_scene = [], {}
    for r in rows:
        by_scene.setdefault(r["scene"]["id"], []).append(r)
    for sid, rs in by_scene.items():
        cells = []
        for r in rs:
            mark = " (USED)" if int(picks.get(str(sid), 0)) == r["i"] else ""
            if r["final"].exists():
                dst = out / r["final"].name
                shutil.copyfile(r["final"], dst)
                cells.append(f"<td>#{r['i']}{mark}<br><img src='scenes/{dst.name}'></td>")
            else:
                err = errors.get(f"scene {sid} #{r['i']}", "not made")
                cells.append(f"<td>#{r['i']}: {e(err)}</td>")
        sc = rs[0]["scene"]
        trs.append(f"<tr><th>Scene {sid}<br><small>{e(sc['setting'])}</small></th>{''.join(cells)}"
                   f"<td><small>{e(rs[0]['prompt'])}</small></td></tr>")
    (story.out / "scenes.html").write_text(
        f"""<!doctype html><meta charset=utf-8><title>Scenes</title>
<style>body{{font:14px system-ui,sans-serif;margin:1em}}table{{border-collapse:collapse}}
td,th{{border:1px solid #999;padding:4px;vertical-align:top}}img{{width:420px;display:block}}
td small{{display:block;max-width:300px}}</style>
<h1>{e(script['title'])}: scene pictures</h1>
<p>Pipeline: {e(json.dumps(cfg))}. To use picture #1 for scene 4, add "picks": {{"4": 1}} to story.json.</p>
<table>{''.join(trs)}</table>""")
    n_content = sum(r["content"].exists() for r in rows)
    print(f"New calls: {calls}. Failed: {len(errors)}. Content pictures on disk: {n_content}/{len(rows)}. "
          f"Page: {story.out / 'scenes.html'}")
