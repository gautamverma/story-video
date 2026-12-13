# Story video pipeline

Turns a Hindi story text into one video of still retro-comic pictures, with speech bubbles,
Hindi voices (Amazon Polly) and background music. Proof of concept.

Plan, decisions and status: [docs/story_video_plan.md](docs/story_video_plan.md).

This project was split out of the retro comic pipeline on 2026-12-09. The helpers it used from
`retro_comic` are copied into `story_video/aws.py` and `story_video/audio.py`, so it stands alone.

## Setup

```bash
python3.11 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

AWS: one AWS account of your own (Bedrock in us-west-2, Polly in us-east-1). Bedrock calls are
limited to 1 per second through the lock file `work/.bedrock_rate.lock`. If this pipeline and the
comic pipeline run at the same time, set `BEDROCK_RATE_LOCK` to one shared path in both.

## Commands (from the repo root)

```bash
.venv/bin/python -m story_video script <story>     # stories/<story>/story.txt -> script.json
.venv/bin/python -m story_video bakeoff <story>    # compare image models on a few scenes
.venv/bin/python -m story_video restyle <story>    # Style Transfer test on bake-off pictures
.venv/bin/python -m story_video scenes <story>     # pictures for every scene
.venv/bin/python -m story_video render <story>     # video; --silent makes a test with no AWS call
```

## Layout

```
story_video/        pipeline code
stories/<story>/    story.txt, story.json, script.json (the reviewed script)
characters/<name>/  optional recurring-character registry (story.json "series")
assets/fonts/       Kalam Hindi font (SIL Open Font License) for bubbles
assets/style/       style reference crops (not in git)
work/<story>/       caches: pictures, layouts, Polly audio (not in git)
output/<story>/     review pages and video (not in git)
docs/               plan
```
