#!/usr/bin/env python3
"""Every shot against every other panel in its panel directory, and report any substitution the gate lets through.

usage: python3 scripts/wrong_panel_sweep.py [--verify N] [--seed S] [--case NAME]

Two passes, and the difference between them matters:

  cross product  picture_gate.py --sweep judges each shot's frame against every panel in the pool and prints
                 the count it ran. One decode, one run, the same scoring and the same verdict the reel is
                 judged by - the cross product is 383 substitutions on this tree and takes about 25 s.

  verify         N substitutions, drawn from the same cross product, run through the real CLI end to end
                 (one gate process each, about 13 s). This is what proves the in-process cross product and
                 the command line agree; without it the cross product is the gate grading its own homework.

An earlier version of this script substituted only the FIRST other panel per shot and reported 33 cases as
"every shot of every example". It was not: 33 of 383, and the same wrong panel each time. It missed three
substitutions that passed on the documented reel. The count is printed now because a sweep that covers a
subset and says "all failed" is a coverage claim that was never run.
"""
import json, os, random, subprocess, sys, tempfile

CASES = [
    ("example-05", "build/staged-example-05-plan.uv.json", "out/reel-05.mp4"),
    ("example-02", "build/example-02-plan.json", "out/example-02.mp4"),
]


def arg(name, default=None, cast=str):
    if name in sys.argv:
        return cast(sys.argv[sys.argv.index(name) + 1])
    return default


def main():
    verify = arg("--verify", 0, int)
    seed = arg("--seed", 7, int)
    only = arg("--case", "")
    total = 0
    passed_all = []
    rows = []
    for name, plan_path, video in CASES:
        if only and only != name:
            continue
        if not (os.path.exists(plan_path) and os.path.exists(video)):
            print(f"{name}: skipped, no plan or reel at {plan_path} / {video}")
            continue
        plan = json.load(open(plan_path))
        pool = sorted({os.path.join(os.path.dirname(s["image"]), f)
                       for s in plan["shots"] if s.get("image")
                       for f in os.listdir(os.path.dirname(s["image"]))
                       if f.lower().endswith((".jpg", ".jpeg", ".png"))})
        r = subprocess.run([sys.executable, "tools/picture_gate.py", video, "--plan", plan_path,
                            "--ass", plan.get("ass", ""), "--sweep"], capture_output=True, text=True)
        print(f"== {name}: {os.path.basename(video)}, {len(plan['shots'])} shots, {len(pool)} panels in the pool")
        for ln in r.stdout.splitlines():
            print("   " + ln)
        total += len(plan["shots"]) * (len(pool) - 1)
        if "PASSED (the gate did not catch them): 0" not in r.stdout:
            passed_all.append(name)
        # every (shot, other panel) pair, for the verification sample
        for i, s in enumerate(plan["shots"]):
            for p in pool:
                if p != s["image"]:
                    rows.append((name, plan_path, video, plan, i, p))
    print(f"\ncross product run: {total} substitutions over {len(CASES) if not only else 1} reel(s)")

    if verify:
        random.Random(seed).shuffle(rows)
        sample = rows[:verify]
        print(f"\nverify: {len(sample)} of the {total} substitutions through the real CLI, one gate run each "
              f"(seed {seed})")
        missed = []
        for name, plan_path, video, plan, i, p in sample:
            bad = json.loads(json.dumps(plan))
            bad["shots"][i]["image"] = p
            with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
                json.dump(bad, f)
                path = f.name
            r = subprocess.run([sys.executable, "tools/picture_gate.py", video, "--plan", path,
                                "--ass", plan.get("ass", "")], capture_output=True, text=True)
            os.unlink(path)
            state = "caught" if r.returncode != 0 else "PASSED <-- FINDING"
            print(f"   {name} shot {i:2d} declared {os.path.basename(p):24s} rc={r.returncode} {state}")
            if r.returncode == 0:
                missed.append((name, i, p))
        print(f"verify: {len(sample) - len(missed)} of {len(sample)} caught by the real gate")
        passed_all += [f"{n} shot {i} {os.path.basename(p)}" for n, i, p in missed]

    if passed_all:
        print("\nSUBSTITUTIONS THAT PASSED:")
        for x in passed_all:
            print("  " + str(x))
        sys.exit(1)
    print("\nno substitution passed")


if __name__ == "__main__":
    main()
