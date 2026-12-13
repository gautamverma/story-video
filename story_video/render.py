"""Stage 4: render the story video from still pictures.

  - title card: the first scene picture, darkened, with the story title; the narrator reads title_narration
  - each scene picture stays still while its lines are spoken (no camera move)
  - narration is voice only; each speech or thought line shows its bubble while it is spoken
  - 1 s fade through black between scenes; background music ducked under speech
  - one Polly hi-IN voice per speaker, pitch-shifted per role (story.json "voices" overrides)
Output: output/<name>/<name>.mp4 (1920x1080, 24 fps) and <name>_report.json

--silent renders with no Polly or Bedrock call: line length is estimated from the word count and the
audio is music only. Use it to check timing and bubbles.
"""
import hashlib
import json
import time

import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter

from story_video.audio import FPS, PITCH_STEPS, SR, VOICE_TABLE, music, pitch, read_wav
from story_video.aws import polly_tts
from story_video import bubbles, scenes
from story_video.common import Story

W, H = bubbles.W, bubbles.H
FADE = 0.5         # fade out, then fade in: 1 s through black between scenes
LEAD, GAP, TAIL = 0.7, 0.35, 0.9   # silence before the first line, between lines, after the last
BUBBLE_HOLD = 0.35  # a bubble stays this long after its line ends
NARRATOR = {"gender": "male", "age": "adult", "voice": ["Arjun", "generative", 0.93]}


def voices(script, cfg):
    """{speaker: [voice, engine, pitch]}; each speaker in a gender and age bucket gets a new pitch step."""
    out, used = {"narrator": NARRATOR["voice"]}, {("Arjun", "generative"): {0.93}}
    over = cfg.get("voices", {})
    for cid, c in script["characters"].items():
        if cid in over:
            out[cid] = over[cid]
        elif c.get("speaks") and (c.get("gender"), c.get("age")) in VOICE_TABLE:
            v, eng, base = VOICE_TABLE[(c["gender"], c["age"])]
            taken = used.setdefault((v, eng), set())
            p = next((round(base * s, 2) for s in PITCH_STEPS if round(base * s, 2) not in taken), base)
            taken.add(p)
            out[cid] = [v, eng, p]
    return out


def speech(story, voice, text, silent):
    if silent:
        return np.zeros(int((0.42 * len(text.split()) + 0.3) * SR), np.float32)
    v, eng, f = voice
    key = hashlib.sha1(f"{v}|{eng}|{text}".encode()).hexdigest()[:12]
    raw = polly_tts(text, v, eng, story.work / "audio" / f"{v}_{eng}_{key}.wav")
    return pitch(read_wav(raw), f)


def title_frame(first, title):
    img = ImageEnhance.Brightness(first.filter(ImageFilter.GaussianBlur(6))).enhance(0.45)
    d = ImageDraw.Draw(img)
    font = bubbles._font(120)
    tw = font.getlength(title)
    x, y = (W - tw) / 2, H / 2 - 90
    d.text((x, y), title, font=font, fill=(255, 236, 160), stroke_width=6, stroke_fill=(30, 20, 10))
    return img


def build(story, script, silent, vision):
    vmap = voices(script, story.cfg)
    segs, missing = [], []
    pics = {}
    for s in script["scenes"]:
        p = scenes.picture_for(story, script, s["id"])
        if p is None:
            missing.append(s["id"])
        pics[s["id"]] = p
    if missing:
        raise SystemExit(f"No picture yet for scenes {missing}. Run: python -m story_video scenes {story.name}")
    first = bubbles.fit_frame(Image.open(pics[script["scenes"][0]["id"]]))
    x = speech(story, vmap["narrator"], script["title_narration"], silent)
    segs.append({"id": "title", "frames": [title_frame(first, script["title"])], "shows": [],
                 "clips": [(LEAD, x)], "dur": LEAD + len(x) / SR + TAIL})
    for s in script["scenes"]:
        base = bubbles.fit_frame(Image.open(pics[s["id"]]))
        lay = None
        if vision and any(ln["kind"] != "narration" for ln in s["lines"]):
            lay = bubbles.layout(story.work, pics[s["id"]], s.get("characters", []), script["characters"])
        frames, shows, clips, t = [base], [], [], LEAD
        for ln in s["lines"]:
            v = vmap.get(ln["speaker"]) or vmap["narrator"]
            x = speech(story, v, ln["text"], silent)
            d = len(x) / SR
            clips.append((t, x))
            if ln["kind"] in ("speech", "thought"):
                frames.append(bubbles.draw(base, bubbles.place(ln["text"], ln["speaker"], lay), ln["kind"]))
                shows.append((max(0.0, t - 0.15), t + d + BUBBLE_HOLD, len(frames) - 1))
            t += d + GAP
        segs.append({"id": s["id"], "frames": frames, "shows": shows, "clips": clips, "dur": t - GAP + TAIL})
    t = 0.0
    for sg in segs:
        sg["start"] = t
        t += sg["dur"]
    return segs, t, vmap


def run(name, silent=False, vision=True, out_name=None):
    from moviepy.editor import AudioClip, VideoClip
    t0 = time.time()
    story = Story(name)
    script = story.script()
    segs, total, vmap = build(story, script, silent, vision and not silent)
    arrays = {}

    def frame_array(si, fi):
        k = (si, fi)
        if k not in arrays:
            if len(arrays) > 12:
                arrays.clear()
            arrays[k] = np.asarray(segs[si]["frames"][fi], np.float32)
        return arrays[k]

    starts = [sg["start"] for sg in segs]

    def make_frame(gt):
        si = max(0, int(np.searchsorted(starts, gt, side="right")) - 1)
        sg = segs[si]
        lt = gt - sg["start"]
        fi = next((f for a, b, f in sg["shows"] if a <= lt < b), 0)
        g = min(1.0, lt / FADE, max(0.0, sg["dur"] - lt) / FADE)
        return (frame_array(si, fi) * g).clip(0, 255).astype(np.uint8)

    n = int((total + 1) * SR)
    voice = np.zeros(n, np.float32)
    mask = np.zeros(n, np.float32)
    for sg in segs:
        for at, x in sg["clips"]:
            i = int((sg["start"] + at) * SR)
            voice[i:i + len(x)] += x[: n - i]
            mask[i:i + len(x)] = 1
    mix = np.clip(0.9 * voice + music(total + 1, mask), -1, 1)

    def make_audio(tt):
        idx = (np.asarray(tt) * SR).astype(int).clip(0, n - 1)
        v = mix[idx]
        return np.stack([v, v], axis=-1) if np.ndim(tt) else np.array([v, v])

    t_build = time.time() - t0
    story.out.mkdir(parents=True, exist_ok=True)
    out = story.out / f"{out_name or name}.mp4"
    clip = VideoClip(make_frame, duration=total).set_audio(AudioClip(make_audio, duration=total, fps=SR))
    clip.write_videofile(str(out), fps=FPS, codec="libx264", audio_codec="aac", audio_fps=44100,
                         bitrate="6M", threads=16, logger=None, preset="medium")
    report = {"video": str(out), "silent": silent, "duration_s": round(total, 1),
              "scenes": len(segs) - 1, "bubbles": sum(len(sg["shows"]) for sg in segs),
              "voices": vmap, "build_seconds": round(t_build), "render_seconds": round(time.time() - t0 - t_build)}
    (story.out / f"{out_name or name}_report.json").write_text(json.dumps(report, indent=1, ensure_ascii=False))
    print(json.dumps(report, indent=1, ensure_ascii=False))
