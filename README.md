# ramp-designer-py

[![ci](https://github.com/andrew-myers-collab/ramp-designer-py/actions/workflows/ci.yml/badge.svg)](https://github.com/andrew-myers-collab/ramp-designer-py/actions/workflows/ci.yml)

> **WARNING: This is a planning aid, not a design.** A qualified builder and the local code office decide the design. It is not a structural design. A qualified builder or designer and the local building code office decide dimensions, materials, footings, and permits. Codes differ by place and change over time. The tool checks entered numbers against public values. It does not make a ramp compliant.

## Problem

Volunteers, families, and occupational therapists who plan a wheelchair ramp need a first layout fast: how long the ramp is, where the landings go, and what material to price. This tool takes the rise from the ground to the door and gives a ramp layout (runs, landings, footprint), a rule check list with the public source of each rule, a materials list, and a cut list. It is a Python (standard library) port of `ramp-designer`, which is written in JavaScript. It gives the same rules and the same numbers on the same data. It makes no network call.

## Quick start

```
python -m ramp_designer demo                                  # straight ramp, 30 in rise, exit 0
python -m ramp_designer --rise 100 --shape switchback         # four runs, two turn landings
python -m ramp_designer --file samples/fail-width-32.json     # planted fail, exit 1
python -m unittest discover -s tests -t .                     # 40 tests
```

Exit codes: `0` no rule failed, `1` a rule failed, `2` bad input. Python 3. No packages to install.

## Sample output

`python -m ramp_designer demo`:

```
Ramp for 30 in rise, 36 in clear width, straight, profile ADA2010
Run 1: rise 30.0 in, length 360 in (30 ft 0 in), slope 1:12
Landings: bottom 60x36 in, top 60x36 in      Footprint: 480 x 43 in
RAMP001 PASS  Slope not steeper than 1:12 (2010 ADA Standards 405.2). All runs 1:12
RAMP002 PASS  Rise per run 30 in max (2010 ADA Standards 405.6). Rise split into 1 run(s) of 30 in
RAMP003 PASS  Landings top, bottom, and between runs (2010 ADA Standards 405.7). Needs 60 in long, as wide as the widest run; 60x60 in at a turn
RAMP004 PASS  Clear width 36 in min between handrails (2010 ADA Standards 405.5). Clear width 36 in
RAMP005 PASS  Handrails both sides, top 34 to 38 in (2010 ADA Standards 405.8, 505.4). Rail height 36 in
RAMP006 PASS  Edge protection 2 in curb min at open edges (2010 ADA Standards 405.9). Edge curb 3.5 in high on both sides
RAMP007 NOTE  Cross slope 1:48 max (2010 ADA Standards 405.3). Builder keeps the deck level across. The tool cannot check it.
Note: Check door landing and threshold with the builder (ADA 404 is not coded here).
Cut list: 126 pieces   Stock: 42 boards
This is a planning aid. A qualified builder and the local code office decide the design. It is not a structural design. A qualified builder or designer and the local building code office decide dimensions, materials, footings, and permits. Codes differ by place and change over time.
```

The full layout, rules, takeoff, and cut list for each golden case are in `golden/`. As a library:

```python
from ramp_designer import layout, check_rules, takeoff, cut_list, report
rep = report({"riseIn": 30})   # dict with layout, rules, takeoff, cutList
```

## Rules

Profile `ADA2010` (default) uses the 2010 ADA Standards for Accessible Design (Department of Justice, 28 CFR Part 36 Subpart D; effective March 15, 2012), section 405. ADA does not cover a private home; the ADA values are used as a common reference. Profile `IRC` uses the International Residential Code, 2024 edition, R311.8 Ramps. Confirm the edition your town uses with the code office. ICC A117.1 is the model accessibility standard; this tool does not code it.

| Rule | Check |
|---|---|
| RAMP001 | Slope not steeper than 1:12 |
| RAMP002 | Rise per run 30 in max; the rise is split into `ceil(rise / 30)` equal runs |
| RAMP003 | Landings at top, bottom, and between runs (ADA 60 in long, as wide as the widest run, 60x60 in at a turn; IRC 36x36 in min) |
| RAMP004 | Clear width 36 in min between handrails (ADA); IRC is a NOTE |
| RAMP005 | Handrails when a run rises more than 6 in; rail top 34 to 38 in. Absent when no run rises more than 6 in |
| RAMP006 | Edge protection 2 in curb min (ADA); IRC is a NOTE |
| RAMP007 | Cross slope 1:48 max. The tool cannot check it; it is always a NOTE |

The tool does not compute door clearances (ADA 404). It shows the note "check door landing and threshold with the builder".

## Design notes

- Units are inches. Inputs are rounded half up to 0.125 in, and all math runs on whole eighths of an inch (Python integers), so the output never prints values like 359.99999. Whole values stay `int`, so JSON text matches the original (`360`, not `360.0`).
- The rise is split into whole eighths that sum to the input exactly. Run length is rounded up, so a run is never steeper than the chosen slope. `slopeRun` from 12 to 20 is accepted.
- Switchback layout: runs 1 and 2 are joined by a turn landing `2 x width + 4` in wide; runs 3 and 4 likewise; an intermediate landing joins run 2 to run 3. The footprint is the bounding box.
- Takeoff sizes are placeholders, not a design. The tool does not size any joist, beam, post, footing, or fastener. Assumptions (joist and post spacing, rail height, stock lengths, waste) are keys under `assumptions` in the input file.
- Cut list: first-fit-decreasing per member and size, then each bar is cut to the shortest stock length that holds its cuts. A piece longer than the longest stock is split into equal parts and marked `SPLICE: joint design by builder`. Saw kerf is not counted.
- Code layout: `ramp_designer/ramp.py` (layout, rules, takeoff, cut list), `ramp_designer/cli.py` (command line). Tests compare the port with `golden/` files made from the original.

## Differences from the original

- Left out: the HTML page (`index.html`) and the side-view SVG (`sideViewSvg`).
- Added: the `demo` command (same output as the original `demo.js` with no options).
- Function names use Python style (`check_rules`, `cut_list`, `ft_in`); the report keys keep the original camelCase names and order.
- Added input guards: joist spacing, post spacing, or deck board pitch that rounds to 0 in raise `INPUT` (the original divides by zero). An input file that is not a JSON object, or an `assumptions` value that is not an object, exits 2.
- Number text such as `0x10` is not read as a number (the original reads it); it exits 2.
- Every rule, rule ID, message text, rounding, and exit code is ported.

## Limits

- No structural design: no joist, beam, post, footing, or fastener sizing. No soil, frost, or wind loads.
- No door landing or threshold check (ADA 404), no permits, no cost prices.
- No concrete or aluminum modular ramps, stairs, or curb ramps. No slope steeper than 1:12. No rise above 120 in.
- Cross slope (RAMP007) cannot be checked from the inputs.
- IRC values for clear width and edge protection are not coded; the tool says "confirm with the code office". The IRC section numbers are from the 2024 edition as known to the original author and were not checked online; confirm them with the code office.

All data is synthetic.

## License

MIT. See [LICENSE](LICENSE).
