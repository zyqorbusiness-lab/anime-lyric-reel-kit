#!/usr/bin/env python3
"""Declare a different panel for each shot, one at a time, and report any substitution the gate lets through.

usage: python3 scripts/wrong_panel_sweep.py [--limit N]

The absolute bar cannot separate a true panel from a wrong one on this material (BACKLOG has the distributions),
so the margin rule is what carries the decision. This proves it at every shot of every example that has a
rendered reel, instead of only at the two shots that happened to fail. Slow on purpose: one gate run per
substitution.
"""
import json, os, subprocess, sys, tempfile

CASES = [
    ("example-02", "build/example-02-plan.json", "out/example-02.mp4"),
    ("example-05", "build/staged-example-05-plan.uv.json", "out/reel-05.mp4"),
]

def main():
    limit = int(sys.argv[sys.argv.index("--limit") + 1]) if "--limit" in sys.argv else 10 ** 6
    passed = []
    for name, plan_path, video in CASES:
        if not (os.path.exists(plan_path) and os.path.exists(video)):
            print(f"{name}: skipped, no plan or reel at {plan_path} / {video}")
            continue
        plan = json.load(open(plan_path))
        shots = plan["shots"]
        panels = list(dict.fromkeys(s["image"] for s in shots))
        for i, s in enumerate(shots[:limit]):
            others = [p for p in panels if p != s["image"]]
            if not others:
                continue
            bad = dict(plan)
            bad["shots"] = [dict(x) for x in shots]
            bad["shots"][i]["image"] = others[0]
            with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
                json.dump(bad, f)
                path = f.name
            r = subprocess.run([sys.executable, "tools/picture_gate.py", video, "--plan", path,
                                "--ass", plan.get("ass", "")], capture_output=True, text=True)
            os.unlink(path)
            ok = r.returncode != 0
            print(f"{name} shot {i:2d} declared {os.path.basename(others[0]):24s} -> "
                  f"{'FAIL (correct)' if ok else 'PASS  <-- FINDING'}")
            if not ok:
                passed.append((name, i, others[0]))
    print()
    if passed:
        print("substitutions that PASSED (the gate did not catch them):")
        for name, i, p in passed:
            print(f"  {name} shot {i}: {p}")
        sys.exit(1)
    print("no substitution passed")

if __name__ == "__main__":
    main()
