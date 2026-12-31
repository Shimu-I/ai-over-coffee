# 0029 A fast page: pictures of the cup, a menu at the top, and progress for every year

- Status: accepted (changes 0023, 0025 and 0028)
- Date: 2026-12-31
- Decided by: you found the page far too slow, want nothing on it hidden, and want your progress kept for months and years

## Why it was slow
Drawing the 3D cup live. Measured on your computer, it froze the page for 1.1 seconds while opening, and then used about half of
a processor core for as long as the header was in view.

## Decision
- The header shows pictures taken of the same 3D cup at seven levels. Beans and steam are moved by the browser with transform and
  opacity only. Three.js is no longer sent to the reader.
- The photo behind the cup is blurred when the page is published, not in the browser, and section photos no longer drift.
- All requests go out together instead of one after another.
- The menu is at the very top and has four buttons, with **Worth reading** as its own part. Buttons under the header lead to every
  section of the part that is open.
- **My progress** counts every day since the first paper, by month and year.

## Consequences
- The longest freeze while opening fell from 1136 to 71 milliseconds, and work at rest from 48.5% of a core to 0.1%.
- The cup can no longer be turned with the mouse.
- After changing the cup in `design/cup`, its pictures must be taken again with `scripts/cup_pictures.py`.
