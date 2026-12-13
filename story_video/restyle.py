"""Bake-off step 2: Style Transfer on bake-off pictures that already exist.

Content comes from a bake-off picture (for example SD3.5 Large); the art style comes from the
story's style_ref (a crop of an old Nanhe Samrat panel). Output:
  work/<name>/bakeoff/st_<source>/scene_<id>_<n>.png    (cache: existing files are kept)
  output/<name>/restyle.html                             source and result side by side

Request fields (init_image, style_image, style_strength, composition_fidelity, change_strength) are
from Stability's own API and are UNVERIFIED on Bedrock. A wrong field shows as an error in the report.
"""
import base64
import html
import json
import shutil

from botocore.exceptions import ClientError

from story_video.aws import _client, bedrock_call
from story_video import images
from story_video.bakeoff import PER_SCENE, SEED, pick_scenes
from story_video.common import Story

MODEL = "stability.stable-style-transfer-v1:0"
REGION = "us-west-2"
SETTINGS = {"style_strength": 1.0, "composition_fidelity": 0.9, "change_strength": 0.9}
_model_id = {"id": MODEL}


def _b64(path):
    return base64.b64encode(path.read_bytes()).decode()


def transfer(content_png, style_png, prompt, seed):
    body = {"init_image": _b64(content_png), "style_image": _b64(style_png), "prompt": prompt[:10000],
            "negative_prompt": images.NEGATIVE, "seed": seed, "output_format": "png", **SETTINGS}
    client = _client("bedrock-runtime", REGION)
    try:
        resp = bedrock_call(client.invoke_model, modelId=_model_id["id"], contentType="application/json",
                            accept="application/json", body=json.dumps(body))
    except ClientError as e:
        # Some Stability models on Bedrock run only through the US geo inference profile.
        if "inference profile" in str(e) and not _model_id["id"].startswith("us."):
            _model_id["id"] = "us." + MODEL
            print(f"  retrying with {_model_id['id']}")
            resp = bedrock_call(client.invoke_model, modelId=_model_id["id"], contentType="application/json",
                                accept="application/json", body=json.dumps(body))
        else:
            raise
    data = json.loads(resp["body"].read())
    reasons = [r for r in data.get("finish_reasons", []) if r]
    if reasons:
        raise RuntimeError(f"filtered ({reasons})")
    return base64.b64decode(data["images"][0])


def run(name, sources=("sd35_large", "sd_ultra"), scene_ids=None, style=None, tag="st", settings=None):
    """tag names the output folders (<tag>_<source>) and the page (restyle_<tag>.html), so several
    style pictures and settings can be compared without overwriting each other."""
    story = Story(name)
    script = story.script()
    style = story.dir.parent.parent / (style or story.cfg["style_ref"])
    if settings:
        SETTINGS.update(settings)
    scenes = pick_scenes(script, scene_ids)
    base = story.work / "bakeoff"
    rows, errors, made = [], {}, 0
    for src in sources:
        for s in scenes:
            prompt = images.scene_prompt(s, script["characters"], src)
            for i in range(PER_SCENE):
                inp = base / src / f"scene_{s['id']:02d}_{i}.png"
                outp = base / f"{tag}_{src}" / f"scene_{s['id']:02d}_{i}.png"
                rows.append((src, s, i, inp, outp))
                if outp.exists():
                    continue
                if not inp.exists():
                    errors[outp] = f"no source picture {inp.name}"
                    continue
                try:
                    png = transfer(inp, style, prompt, SEED + s["id"] + i)
                except Exception as e:  # report and go on with the others
                    errors[outp] = str(e)[:300]
                    print(f"  {tag}_{src} scene {s['id']} #{i}: FAILED {errors[outp]}")
                    continue
                outp.parent.mkdir(parents=True, exist_ok=True)
                outp.write_bytes(png)
                made += 1
                print(f"  {tag}_{src} scene {s['id']} #{i}: done")
    out = story.out / f"restyle_{tag}"
    out.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(style, out / "style_ref.png")
    e = html.escape
    trs = []
    for src, s, i, inp, outp in rows:
        cells = []
        for p, label in ((inp, src), (outp, f"{tag}_{src}")):
            if p.exists():
                dst = out / f"{label}_{p.name}"
                shutil.copyfile(p, dst)
                cells.append(f"<td><a href='{out.name}/{dst.name}'><img src='{out.name}/{dst.name}'></a></td>")
            else:
                cells.append(f"<td>FAILED: {e(errors.get(p, 'no picture'))}</td>")
        trs.append(f"<tr><th>{e(src)}<br>scene {s['id']} #{i}<br><small>{e(s['setting'])}</small></th>"
                   f"{''.join(cells)}</tr>")
    (story.out / f"restyle_{tag}.html").write_text(
        f"""<!doctype html><meta charset=utf-8><title>Style Transfer test</title>
<style>body{{font:14px system-ui,sans-serif;margin:1em}}table{{border-collapse:collapse}}
td,th{{border:1px solid #999;padding:4px;vertical-align:top}}img{{width:480px;display:block}}</style>
<h1>{e(script['title'])}: Style Transfer test</h1>
<p>Model {e(_model_id['id'])}, settings {e(json.dumps(SETTINGS))}. Style picture:</p>
<img src='{out.name}/style_ref.png' style='width:320px'>
<table><tr><th></th><th>Content (source)</th><th>After Style Transfer</th></tr>{''.join(trs)}</table>""")
    (story.out / f"restyle_{tag}_report.json").write_text(json.dumps(
        {"model": _model_id["id"], "settings": SETTINGS, "style": str(style), "new_pictures": made,
         "errors": {str(k): v for k, v in errors.items()}}, indent=1))
    print(f"Made {made} pictures, {len(errors)} failed. Page: {story.out / f'restyle_{tag}.html'}")
