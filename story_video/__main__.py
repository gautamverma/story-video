"""Story video pipeline (docs/story_video_plan.md). Run from the repo root with .venv311/bin/python.

  python -m story_video script <name> [--force]          story.txt -> script.json + review page
  python -m story_video bakeoff <name> [--scenes 1 4 7] [--models sd35_large sd_ultra] [--dry-run]
  python -m story_video restyle <name> [--sources sd35_large sd_ultra] [--scenes 5 6 8]
  python -m story_video scenes <name> [--scenes 1 2]      pictures for every scene
  python -m story_video render <name> [--silent] [--no-vision]
"""
import argparse

from story_video import bakeoff, images, render, restyle, scenes, script


def main():
    ap = argparse.ArgumentParser(prog="python -m story_video")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("script")
    s.add_argument("name")
    s.add_argument("--force", action="store_true", help="overwrite a reviewed script.json")
    b = sub.add_parser("bakeoff")
    b.add_argument("name")
    b.add_argument("--scenes", type=int, nargs="*")
    b.add_argument("--models", nargs="*", choices=list(images.MODELS))
    b.add_argument("--dry-run", action="store_true", help="placeholder pictures, no Bedrock call")
    r = sub.add_parser("restyle", help="Style Transfer on existing bake-off pictures")
    r.add_argument("name")
    r.add_argument("--sources", nargs="*", default=["sd35_large", "sd_ultra"])
    r.add_argument("--scenes", type=int, nargs="*")
    r.add_argument("--style", help="style picture path from the repo root (default: story.json style_ref)")
    r.add_argument("--tag", default="st", help="output folder prefix; use a new tag for each test")
    r.add_argument("--set", nargs="*", default=[], metavar="KEY=VALUE",
                   help="Style Transfer settings, e.g. style_strength=0.6 change_strength=0.5")
    c = sub.add_parser("scenes", help="pictures for every scene (story.json image_pipeline)")
    c.add_argument("name")
    c.add_argument("--scenes", type=int, nargs="*")
    v = sub.add_parser("render", help="render the video")
    v.add_argument("name")
    v.add_argument("--silent", action="store_true", help="no Polly/Bedrock call; estimated timing")
    v.add_argument("--no-vision", action="store_true", help="no Claude bubble layout; bubbles in the top band")
    a = ap.parse_args()
    if a.cmd == "scenes":
        scenes.run(a.name, a.scenes)
    elif a.cmd == "render":
        render.run(a.name, a.silent, not a.no_vision)
    elif a.cmd == "script":
        script.run(a.name, a.force)
    elif a.cmd == "restyle":
        restyle.run(a.name, a.sources, a.scenes, a.style, a.tag,
                    {k: float(v) for k, v in (x.split("=", 1) for x in a.set)})
    else:
        bakeoff.run(a.name, a.scenes, a.models, a.dry_run)


if __name__ == "__main__":
    main()
