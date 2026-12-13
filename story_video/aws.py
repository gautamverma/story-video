"""AWS clients, the Bedrock rate limit, Claude vision JSON and Polly TTS.

Copied from retro_comic/common.py (retro_comic_pipeline repo, 2026-12-09) so this repo stands alone.

Bedrock rule: at most 1 request per second across all processes that share the lock file.
The lock is work/.bedrock_rate.lock by default. Set BEDROCK_RATE_LOCK to the same path in both
repos if both pipelines run at the same time and must share one rate.
"""
import base64
import fcntl
import io
import json
import os
import re
import time
import wave
from pathlib import Path

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

ROOT = Path(__file__).resolve().parent.parent
WORK = ROOT / "work"
OUTPUT = ROOT / "output"

BEDROCK_REGION = os.environ.get("BEDROCK_REGION", "us-west-2")
POLLY_REGION = os.environ.get("POLLY_REGION", "us-east-1")
VISION_MODEL = os.environ.get("VISION_MODEL", "us.anthropic.claude-sonnet-5-5")
BEDROCK_MIN_GAP_S = float(os.environ.get("BEDROCK_MIN_GAP_S", "1"))

_LOCK = Path(os.environ.get("BEDROCK_RATE_LOCK", WORK / ".bedrock_rate.lock"))
_cfg = Config(retries={"max_attempts": 1}, read_timeout=300)
_clients = {}


def _client(service, region):
    key = (service, region)
    if key not in _clients:
        _clients[key] = boto3.client(service, region_name=region, config=_cfg)
    return _clients[key]


def _wait_turn():
    """Block until BEDROCK_MIN_GAP_S has passed since the last Bedrock call by any process."""
    _LOCK.parent.mkdir(parents=True, exist_ok=True)
    with open(_LOCK, "a+") as fh:
        fcntl.flock(fh, fcntl.LOCK_EX)
        fh.seek(0)
        raw = fh.read().strip()
        last = float(raw) if raw else 0.0
        wait = BEDROCK_MIN_GAP_S - (time.time() - last)
        if wait > 0:
            time.sleep(wait)
        fh.seek(0)
        fh.truncate()
        fh.write(str(time.time()))
        fcntl.flock(fh, fcntl.LOCK_UN)


def bedrock_call(fn, *args, **kwargs):
    """Run one Bedrock API call under the shared rate limit, retrying on throttling."""
    delay = 10
    for attempt in range(6):
        _wait_turn()
        try:
            return fn(*args, **kwargs)
        except ClientError as e:
            code = e.response.get("Error", {}).get("Code", "")
            if code in ("ThrottlingException", "TooManyRequestsException", "ServiceUnavailableException"):
                print(f"  [bedrock] {code}, waiting {delay}s (attempt {attempt + 1})")
                time.sleep(delay)
                delay *= 2
                continue
            raise
    raise RuntimeError("Bedrock call failed after retries")


def claude_vision_json(png, prompt, max_tokens=4000):
    """Send one image + prompt to Claude on Bedrock and parse the first JSON object in the reply."""
    body = {
        "anthropic_version": "bedrock-2023-05-31",
        "max_tokens": max_tokens,
        "messages": [{
            "role": "user",
            "content": [
                {"type": "image", "source": {"type": "base64", "media_type": "image/png",
                                             "data": base64.b64encode(png).decode()}},
                {"type": "text", "text": prompt},
            ],
        }],
    }
    resp = bedrock_call(_client("bedrock-runtime", BEDROCK_REGION).invoke_model, modelId=VISION_MODEL,
                        body=json.dumps(body), contentType="application/json")
    blocks = json.loads(resp["body"].read())["content"]
    text = "".join(b.get("text", "") for b in blocks if b.get("type") == "text")
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        raise ValueError(f"No JSON in model reply: {text[:300]}")
    return json.loads(m.group(0))


def polly_tts(text, voice_id, engine, out_path):
    """Hindi TTS with Amazon Polly to a 16 kHz mono WAV. Skips if the file already exists."""
    out_path = Path(out_path)
    if out_path.exists() and out_path.stat().st_size > 100:
        return out_path
    r = _client("polly", POLLY_REGION).synthesize_speech(
        Text=text, VoiceId=voice_id, Engine=engine, LanguageCode="hi-IN",
        OutputFormat="pcm", SampleRate="16000")
    pcm = r["AudioStream"].read()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(out_path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(pcm)
    return out_path


def png_bytes(pil_img):
    buf = io.BytesIO()
    pil_img.save(buf, format="PNG")
    return buf.getvalue()
