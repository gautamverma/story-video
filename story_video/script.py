"""Stage 1: story text to scene script.

One Claude call reads story.txt (and the series registry, if the story has a series) and writes
stories/<name>/script.json plus output/<name>/script_review.html.

A script.json with "reviewed": true is never overwritten. Edit it, set the flag, and go on.
"""
import html
import json

from story_video.common import Story, claude_text_json

MAX_WORDS = 25  # per line; matches rule 1 of the prompt

PROMPT = """You turn a Hindi children's story into the script for a video of still comic pictures.
Each scene is ONE picture. Spoken lines show as speech bubbles; narration shows as caption boxes.

Story title: {title}
Scenes wanted: {lo} to {hi}.

Characters that already exist (reuse their ids and looks exactly; do not invent a new id for them):
{known}

Rules:
1. Keep the story's own Hindi words. Split long narration into lines of at most 25 words. You may drop
   a sentence only when the picture already shows it. Never add events that are not in the story.
2. Every quoted speech becomes a "speech" line for that speaker. A remembered teaching or inner thought
   becomes a "thought" line. Everything else is "narration" (speaker "narrator").
3. Characters: list every character that appears in a picture, including animals and groups
   (for example the stone statues). Give each a stable lowercase id. "visual" is a fixed English
   description used in EVERY image prompt: age, build, skin, face, hair, clothes with colors,
   ornaments, weapons. Make it specific enough that an artist draws the same person each time.
4. Each scene's "image_prompt" is English, at most 60 words: setting, time of day, camera framing
   (wide, medium, close-up), and what each character in the picture does. Name characters by id in
   square brackets, for example [aarav]. Do not describe their clothes again; the visual text is added.
   Leave clear empty sky or ground in the top third for bubbles. Never ask for text or letters.
5. Vary the framing across scenes. The first scene sets the kingdom; it is a wide shot.
6. "title_narration" is one short Hindi line spoken over the title card.

Return JSON only:
{{
 "title": "<Hindi title>",
 "title_narration": "<Hindi>",
 "characters": {{
   "<id>": {{"display_name": "<Hindi name>", "gender": "male" | "female" | "none",
            "age": "child" | "young" | "adult" | "old", "speaks": true | false,
            "voice_style": "<English, for example 'deep, booming'>", "visual": "<English>"}}
 }},
 "scenes": [
   {{"id": 1, "setting": "<English, short>", "characters": ["<id>", ...],
     "framing": "wide" | "medium" | "close-up",
     "image_prompt": "<English>",
     "lines": [{{"kind": "narration" | "speech" | "thought", "speaker": "narrator" | "<id>", "text": "<Hindi>"}}]}}
 ]
}}

Story:
{story}
"""


def build_prompt(story):
    known = story.registry_characters()
    known_txt = "\n".join(f"- {k}: {v.get('description', '')}" for k, v in known.items()) or "(none)"
    lo, hi = story.cfg.get("target_scenes", [8, 10])
    return PROMPT.format(title=story.cfg.get("title", story.name), lo=lo, hi=hi, known=known_txt,
                         story=story.text)


def check(script):
    """Return a list of problems in a script.json; empty means it is usable."""
    errs = []
    chars = script.get("characters", {})
    for cid, c in chars.items():
        for f in ("display_name", "gender", "age", "visual"):
            if not c.get(f):
                errs.append(f"character {cid}: missing {f}")
    for s in script.get("scenes", []):
        for cid in s.get("characters", []):
            if cid not in chars:
                errs.append(f"scene {s.get('id')}: unknown character {cid}")
        for ln in s.get("lines", []):
            if ln.get("speaker") != "narrator" and ln.get("speaker") not in chars:
                errs.append(f"scene {s.get('id')}: unknown speaker {ln.get('speaker')}")
            if ln.get("kind") not in ("narration", "speech", "thought"):
                errs.append(f"scene {s.get('id')}: bad line kind {ln.get('kind')}")
            words = len(ln.get("text", "").split())
            if words > MAX_WORDS:
                errs.append(f"scene {s.get('id')}: line has {words} words (max {MAX_WORDS}): "
                            f"{ln.get('text', '')[:40]}...")
        if not s.get("image_prompt"):
            errs.append(f"scene {s.get('id')}: no image_prompt")
    if not script.get("scenes"):
        errs.append("no scenes")
    return errs


def review_html(script):
    e = html.escape
    rows = []
    for cid, c in script["characters"].items():
        rows.append(f"<tr><td>{e(cid)}</td><td>{e(c['display_name'])}</td><td>{e(c['gender'])}, {e(c['age'])}"
                    f"</td><td>{e(c.get('voice_style', ''))}</td><td>{e(c['visual'])}</td></tr>")
    scenes = []
    for s in script["scenes"]:
        lines = "".join(f"<li><b>{e(l['speaker'])}</b> ({e(l['kind'])}): {e(l['text'])}</li>" for l in s["lines"])
        scenes.append(f"<section><h3>Scene {s['id']}: {e(s['setting'])} ({e(s.get('framing', ''))})</h3>"
                      f"<p class=p>{e(s['image_prompt'])}</p><ol>{lines}</ol></section>")
    return f"""<!doctype html><meta charset=utf-8><title>{e(script['title'])} script</title>
<style>body{{font:15px/1.5 system-ui,sans-serif;max-width:1000px;margin:2em auto;padding:0 1em}}
table{{border-collapse:collapse}}td{{border:1px solid #999;padding:4px 8px;vertical-align:top}}
.p{{color:#555;font-style:italic}}section{{border-top:1px solid #ccc;margin-top:1em}}</style>
<h1>{e(script['title'])}</h1><p>Title narration: {e(script['title_narration'])}</p>
<h2>Characters</h2><table>{''.join(rows)}</table><h2>Scenes ({len(script['scenes'])})</h2>{''.join(scenes)}"""


def run(name, force=False):
    story = Story(name)
    if story.script_path.exists():
        old = json.loads(story.script_path.read_text())
        if old.get("reviewed") and not force:
            print(f"{story.script_path} is reviewed; not overwritten.")
            return old
    story.work.mkdir(parents=True, exist_ok=True)
    prompt = build_prompt(story)
    (story.work / "script_prompt.txt").write_text(prompt)
    script, usage = claude_text_json(prompt)
    errs = check(script)
    (story.work / "script_usage.json").write_text(json.dumps(usage, indent=1))
    script["reviewed"] = False
    # Gautam 2026-12-02: narration is voice only; only speech and thought get bubbles.
    script["narration_display"] = story.cfg.get("narration_display", "voice_only")
    story.script_path.write_text(json.dumps(script, ensure_ascii=False, indent=2) + "\n")
    story.out.mkdir(parents=True, exist_ok=True)
    (story.out / "script_review.html").write_text(review_html(script))
    print(f"Wrote {story.script_path}: {len(script['scenes'])} scenes, {len(script['characters'])} characters. "
          f"Tokens: {usage}")
    print(f"Review page: {story.out / 'script_review.html'}")
    for err in errs:
        print("  PROBLEM:", err)
    return script
