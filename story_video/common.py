"""Story project paths, the character registry and a text-only Claude call."""
import json
import re

from story_video.aws import BEDROCK_REGION, OUTPUT, ROOT, VISION_MODEL, WORK, _client, bedrock_call

STORIES = ROOT / "stories"
CHARACTERS = ROOT / "characters"


class Series:
    """A set of recurring characters: characters/<name>/registry.json and refs/<id>/*.png."""

    def __init__(self, name):
        self.name = name
        self.dir = CHARACTERS / name
        self.registry_path = self.dir / "registry.json"
        if not self.registry_path.exists():
            raise SystemExit(f"No character registry at {self.registry_path}")
        self.registry = json.loads(self.registry_path.read_text())
        self.refs = self.dir / "refs"


class Story:
    """stories/<name>/ (story.txt, story.json, reviewed script.json), work/<name>/ (cache)
    and output/<name>/ (review pages, video)."""

    def __init__(self, name):
        self.name = name
        self.dir = STORIES / name
        self.text_path = self.dir / "story.txt"
        if not self.text_path.exists():
            raise SystemExit(f"No story text at {self.text_path}")
        cfg = self.dir / "story.json"
        self.cfg = json.loads(cfg.read_text()) if cfg.exists() else {}
        self.text = self.text_path.read_text().strip()
        self.script_path = self.dir / "script.json"
        self.work = WORK / name
        self.out = OUTPUT / name
        self.series = Series(self.cfg["series"]) if self.cfg.get("series") else None

    def registry_characters(self):
        """Old characters the story may use: confirmed registry entries, narrator excluded."""
        if not self.series:
            return {}
        return {k: v for k, v in self.series.registry["characters"].items()
                if k != "narrator" and v.get("status", "recurring") != "candidate"}

    def script(self):
        if not self.script_path.exists():
            raise SystemExit(f"No script yet. Run: python -m story_video script {self.name}")
        return json.loads(self.script_path.read_text())


def claude_text_json(prompt, max_tokens=16000):
    """Send a text prompt to Claude on Bedrock and parse the first JSON object in the reply."""
    body = {"anthropic_version": "bedrock-2023-05-31", "max_tokens": max_tokens,
            "messages": [{"role": "user", "content": [{"type": "text", "text": prompt}]}]}
    resp = bedrock_call(_client("bedrock-runtime", BEDROCK_REGION).invoke_model, modelId=VISION_MODEL,
                        body=json.dumps(body), contentType="application/json")
    data = json.loads(resp["body"].read())
    text = "".join(b.get("text", "") for b in data["content"] if b.get("type") == "text")
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        raise ValueError(f"No JSON in model reply: {text[:300]}")
    return json.loads(m.group(0)), data.get("usage", {})
