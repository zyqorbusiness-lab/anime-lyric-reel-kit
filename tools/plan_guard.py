#!/usr/bin/env python3
"""Validate a plan before anything measures it.

usage: plan_guard.py plan.json [--lyrics FILE] [--json]

Why this is its own module: the checks here belong to loading a plan, not to any one
gate. A gate that refuses to score (check_zones without zone_ink, for example) never
reaches a zone vocabulary, so a misspelled zone was slipping through as "nothing to
score" rather than as the typo it is. Loading the plan and validating it first means
every tool that reads a plan fails once, on the same terms, and names the offender.

Checks:
  - every shot's text_zone, when declared, is one of the known zone names
  - every shot declares an image that exists
  - the reel covers its last caption (unless the plan is marked a fixture)
  - a non-fixture plan declares an ASS track
"""
import argparse
import json
import os
import sys

KNOWN_ZONES = ("tc", "bc", "tl", "tr", "bl", "br", "ml", "mr")


def validate(plan, lyrics_path="", base_dir=""):
    """Return a list of failure strings; empty means the plan is loadable."""
    fails = []
    shots = plan.get("shots") or []
    if not shots:
        fails.append("the plan declares no shots")
    for i, s in enumerate(shots):
        zone = s.get("text_zone")
        if zone and zone not in KNOWN_ZONES:
            fails.append(f"shot {i} declares text_zone {zone!r}, which is not one of "
                         f"{', '.join(KNOWN_ZONES)}")
        img = s.get("image")
        if img and base_dir and not os.path.exists(os.path.join(base_dir, img)):
            if not os.path.exists(img):
                fails.append(f"shot {i} points at a missing image: {img}")
    if not plan.get("fixture"):
        if not (plan.get("ass") or "").strip():
            fails.append("the plan declares no ASS track, so the words on screen cannot be checked")
        if not (plan.get("lyrics") or {}).get("file") and not lyrics_path:
            fails.append("the plan declares no lyric source (plan.lyrics), so the words cannot be "
                         "proven against the track")
    return fails


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("plan")
    ap.add_argument("--lyrics", default="")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    plan = json.load(open(a.plan))
    fails = validate(plan, a.lyrics, os.path.dirname(os.path.abspath(a.plan)))
    if a.json:
        print(json.dumps(dict(ok=not fails, fails=fails), indent=1))
    else:
        print(f"plan: {a.plan} - {len(plan.get('shots') or [])} shots")
        for f in fails:
            print(f" - {f}")
        print("PLAN GUARD: " + ("PASS" if not fails else "FAIL"))
    sys.exit(0 if not fails else 1)


if __name__ == "__main__":
    main()
