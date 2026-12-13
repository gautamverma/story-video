"""Bedrock image models behind one function: generate(model_key, prompt, seed) -> list of PNG bytes.

Checked 2026-12-02 (AWS docs + a list-foundation-models run in the test account):
- Nova Canvas (amazon.nova-canvas-v1:0) reached EOL on 2026-09-30. Titan Image v2 is not listed.
- The account lists only Stability image-editing models as ACTIVE, including Style Guide.
- AWS docs list Stable Image Core, SD3.5 Large and Ultra as Active (us-west-2), but the account
  does not list them. The bake-off still tries them, so the real error shows in the report.
Prices are UNVERIFIED. Update PRICE_USD from the Bedrock console pricing page before you quote a cost.
"""
import base64
import json

from story_video.aws import _client, bedrock_call

STYLE = ("Vintage 1990s Indian children's comic book illustration, like Nanhe Samrat and Indrajal Comics: "
         "hand-inked bold black outlines, flat bright colors, simple cel shading, slight halftone print "
         "texture, expressive faces, clean composition.")
NEGATIVE = ("text, letters, words, captions, speech bubbles, watermark, signature, logo, photo, "
            "photorealistic, 3d render, blurry, extra fingers, deformed hands")

W, H = 1280, 720  # 16:9 video frame

STYLE_GUIDE = "us.stability.stable-image-style-guide-v1:0"  # US geo inference id (AWS model card)

MODELS = {
    # key: (model id, region, request family, price per image in USD - UNVERIFIED, None = unknown)
    "style_guide_f05": (STYLE_GUIDE, "us-west-2", "style_guide", None),
    "style_guide_f08": (STYLE_GUIDE, "us-west-2", "style_guide", None),
    "sd_core": ("stability.stable-image-core-v1:1", "us-west-2", "stability", 0.04),
    "sd35_large": ("stability.sd3-5-large-v1:0", "us-west-2", "stability", 0.08),
    "sd_ultra": ("stability.stable-image-ultra-v1:1", "us-west-2", "stability", 0.14),
}
PRICE_USD = {k: v[3] for k, v in MODELS.items()}
FIDELITY = {"style_guide_f05": 0.5, "style_guide_f08": 0.8}  # how closely to copy the reference style

# Max prompt characters per model (only the Amazon models had a short limit).
MAX_PROMPT = {}


def check_models():
    """Return {region: {model id: lifecycle status}} for every image-output model the account lists."""
    found = {}
    for region in sorted({m[1] for m in MODELS.values()}):
        r = _client("bedrock", region).list_foundation_models(byOutputModality="IMAGE")
        found[region] = {m["modelId"]: m.get("modelLifecycle", {}).get("status", "?")
                         for m in r["modelSummaries"]}
    return found


def base_id(model_id):
    """us.stability.x -> stability.x (a geo inference id is listed under its base model id)."""
    return model_id.split(".", 1)[1] if model_id.split(".")[0] in ("us", "eu", "apac", "global") else model_id


_style_ref = {}


def set_style_ref(png_path):
    """Style Guide needs one reference picture: a bubble-free crop of an old comic panel."""
    _style_ref["b64"] = base64.b64encode(open(png_path, "rb").read()).decode()


def body_for(model_key, prompt, seed):
    """Request body for one picture. Style Guide fields (image, fidelity) are from the Stability API
    and are UNVERIFIED on Bedrock; a wrong field shows as a ValidationException in the report."""
    model_id, _, family, _ = MODELS[model_key]
    body = {"prompt": prompt[:10000], "negative_prompt": NEGATIVE, "aspect_ratio": "16:9",
            "output_format": "png", "seed": seed}
    if "sd3" in model_id:
        body["mode"] = "text-to-image"
    if family == "style_guide":
        if "b64" not in _style_ref:
            raise RuntimeError("no style reference set (story.json style_ref)")
        body["image"] = _style_ref["b64"]
        body["fidelity"] = FIDELITY[model_key]
    return body


def generate(model_key, prompt, seed, n=1):
    """Return n PNG images. Stability models make one image per call, so they are called n times."""
    model_id, region, family, _ = MODELS[model_key]
    client = _client("bedrock-runtime", region)
    out = []
    for s in range(seed, seed + n):
        resp = bedrock_call(client.invoke_model, modelId=model_id, contentType="application/json",
                            accept="application/json", body=json.dumps(body_for(model_key, prompt, s)))
        data = json.loads(resp["body"].read())
        if data.get("error"):
            raise RuntimeError(f"{model_key}: {data['error']}")
        reasons = [r for r in data.get("finish_reasons", []) if r]
        if reasons:
            raise RuntimeError(f"{model_key}: filtered ({reasons})")
        out += [base64.b64decode(b) for b in data["images"]]
    return out


AGE_WORDS = {  # the bake-off drew the 18-year-old prince as a child, so age goes first and explicit
    ("male", "child"): "a boy",
    ("female", "child"): "a girl",
    ("male", "young"): "a young man of about 18 to 20, tall, adult body proportions, not a child",
    ("female", "young"): "a young woman of about 18 to 20, adult body proportions, not a child",
    ("male", "adult"): "a grown man",
    ("female", "adult"): "a grown woman",
    ("male", "old"): "an old man",
    ("female", "old"): "an old woman",
}


def scene_prompt(scene, characters, model_key=None, v=1):
    """Expand [id] references with each character's fixed visual description, then add the style.
    v=1 is the bake-off prompt. v=2 (scenes stage) puts each character's age, gender and look first."""
    text = scene["image_prompt"]
    looks = []
    for cid in scene.get("characters", []):
        c = characters.get(cid, {})
        label = cid.replace("_", " ")
        text = text.replace(f"[{cid}]", label)
        who = AGE_WORDS.get((c.get("gender"), c.get("age")))
        if v >= 2 and who:
            looks.append(f"{label} is {who}: {c.get('visual', '')}.")
        elif c.get("visual"):
            looks.append(f"{label}: {c['visual']}" + ("." if v >= 2 else ""))
    if v >= 2:
        return " ".join([STYLE, " ".join(looks), "Scene:", text])
    return " ".join([STYLE, text, " ".join(looks)])
