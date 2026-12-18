# The shoulder floor, re-measured on the 14 references the way the gate measures

The grade gate's floor (median per-frame p99 of relative luminance >= 0.895) came from the deep dive's table,
which read **8 frames per reel**. The gate reads **every frame at 4 fps**. Those are not the same sample, so on
2026-12-18 the 14 matching reels were re-downloaded (yt-dlp, public posts) and measured with the gate's own
metric: `rel_y()` per frame, p99 per frame, median over frames, central field = the frame's middle 70% by side.

| reel | size | frames @4fps | p99 median | p99 min | p99 max | central >= 0.895 |
|---|---|---|---|---|---|---|
| Dgt5LuNtg7Q | 1280x720 | 79 | 0.664 | 0.522 | 0.901 | 0.00% |
| Dgt6ZK1gU2D | 1280x720 | 40 | 0.857 | 0.845 | 0.948 | 0.00% |
| DgooGlXz1XM | 1280x720 | 70 | 0.880 | 0.752 | 0.920 | 0.44% |
| Dguf5l2BldC | 1280x720 | 72 | 0.896 | 0.528 | 0.960 | 1.55% |
| DgpgU7Kyajn | 1280x720 | 62 | 0.897 | 0.534 | 0.948 | 1.22% |
| DgwVMuiSYMa | 1280x720 | 76 | 0.897 | 0.307 | 0.971 | 0.71% |
| DghPs1vuSZl | 1252x720 | 76 | 0.899 | 0.780 | 0.954 | 1.77% |
| DgmDNkuPcLN | 1280x720 | 58 | 0.913 | 0.856 | 0.968 | 5.66% |
| Dgy_j0qJ4vo | 1280x720 | 73 | 0.913 | 0.800 | 0.950 | 3.36% |
| Dgm7p75ppue | 1280x720 | 70 | 0.915 | 0.856 | 0.952 | 6.36% |
| DgonspWg0Wa | 1280x720 | 55 | 0.921 | 0.892 | 0.951 | 4.75% |
| DgpgBrVBKI9 | 1280x720 | 63 | 0.923 | 0.627 | 0.959 | 4.48% |
| DgjY2NNBLHS | 1280x720 | 76 | 0.931 | 0.565 | 0.964 | 6.64% |
| Dgr2jUjhzmR | 1280x720 | 63 | 0.942 | 0.506 | 0.966 | 8.24% |

Our reel (`out/reel-05.mp4`, documented path, stand-in fixture, same sampling): p99 median **0.808**, central
near-white **0.03%**.

## What this says

- The floor is **reachable in this style**: 11 of the 14 references clear 0.895 measured this way, and the
  median of their medians is 0.906. It is not a number nothing in the style can reach.
- It is **not** a floor every reference meets. Three do not: 0.664 (a night reel, 17% shadow), 0.857 and 0.880.
  The deep dive's 8-frame sample hid them, which is the same sampling error this week was about: a statistic
  read off a handful of frames is not the distribution.
- So the honest statement of the bar is "about the reference median", not "the reference minimum". **A reel at
  0.895 is a typical reference reel.** Three of these fourteen do not reach it, and one of them (0.664, a night
  reel) is a reference in good standing - so a reel under the floor is not automatically wrong, and 0.895 is
  not a pass mark that the references themselves meet.
- **The sampling catch, stated plainly:** the deep dive read 8 frames per reel and reported 0.905-0.979; every
  frame at 4 fps gives 0.664-0.942. Eight frames hid three failures. A number read off a handful of frames is
  not the distribution, and this is the same error the gate work has been about all week - it just happened one
  level up, in the study the gate was calibrated against.
- Our gap is large and it is in the right place: 0.03% of the central field carries near-white against a
  reference median of 3.4% (range 0-8.2%). That, not a curve, is what the panel work has to close. **The target
  for the panels is the central near-white share: 3-4% of the central field.**

Do not lower the floor to make the current reel pass, and do not treat this table as licence to relabel the
gate: the floor is a policy number and the policy belongs to the user. What the table changes is the target the
panels are drawn to - a few percent of the central field in near-white, which is what a lit cloud, white
collars and eye whites give a reference reel.
