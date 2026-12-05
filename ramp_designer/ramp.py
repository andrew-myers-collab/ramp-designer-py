"""Ramp layout, rule check, takeoff, and cut list. Planning aid only.

All lengths are kept as whole eighths of an inch (integers) to avoid float noise.
Values in reports are int when whole, float otherwise, so JSON text matches the original.
"""
import copy
import math
import re

E = 8
MAX_RISE_IN = 120
MAX_RUN_RISE_IN = 30

SRC_ADA = "2010 ADA Standards"
SRC_IRC = "IRC 2024"
CONFIRM = "confirm with the code office"

PROFILES = {
    "ADA2010": {
        "id": "ADA2010",
        "name": "2010 ADA Standards for Accessible Design (DOJ, effective March 15, 2012), section 405",
        "source": SRC_ADA,
        "landingLenIn": 60,
        "landingMinWidthIn": None,  # as wide as the widest run (405.7.2)
        "turnMinIn": 60,
        "note": "ADA does not cover a private home. The ADA values are used here as a common reference.",
    },
    "IRC": {
        "id": "IRC",
        "name": "International Residential Code, 2024 edition, R311.8 Ramps (confirm the edition your town uses)",
        "source": SRC_IRC,
        "landingLenIn": 36,
        "landingMinWidthIn": 36,
        "turnMinIn": 36,
        "note": "The IRC edition in force differs by town. Confirm the edition and values with the code office.",
    },
}

DEFAULT_ASSUMPTIONS = {
    "joistSpacingIn": 16,
    "postSpacingIn": 48,
    "joistNominal": "2x8",
    "postNominal": "4x4",
    "deckBoard": "5/4x6",
    "deckBoardActualWidthIn": 5.5,
    "deckGapIn": 0.25,
    "railHeightIn": 36,
    "railNominal": "2x4",
    "curbNominal": "2x4",
    "edgeCurbHeightIn": 3.5,
    "stockLengthsIn": [96, 120, 144, 192],
    "waste": 0.1,
}


class RampError(Exception):
    """Input or rule error with a code such as INPUT or RAMP001."""

    def __init__(self, code, message):
        super().__init__(code + ": " + message)
        self.code = code


def _norm(x):
    """Return an int for a whole float so that 30.0 prints as 30."""
    return int(x) if isinstance(x, float) and x.is_integer() else x


def to_e(x):
    """Round half up to 0.125 in, returned in eighths."""
    return math.floor(x * E + 0.5)


def inch(e):
    return _norm(e / E)


def js_number(v):
    """Convert text to a number the way the original does; NaN when it is not a number."""
    s = v.strip()
    if s == "" or "_" in s:
        return math.nan
    try:
        return float(s)
    except ValueError:
        return math.nan


def num(v, name, code="INPUT"):
    n = js_number(v) if isinstance(v, str) else v
    if isinstance(n, bool) or not isinstance(n, (int, float)) or not math.isfinite(n):
        raise RampError(code, name + " must be a number")
    return _norm(n)


def ft_in(inches):
    """Format inches as '30 ft 0 in' or '1 ft 3 1/4 in'."""
    e = to_e(inches)
    ft, rest = divmod(e, 12 * E)
    whole, frac = divmod(rest, E)
    den = E
    while frac and frac % 2 == 0:
        frac //= 2
        den //= 2
    return "%d ft %d%s in" % (ft, whole, " %d/%d" % (frac, den) if frac else "")


def profiles():
    return copy.deepcopy(PROFILES)


def disclaimer():
    return (
        "This is a planning aid. A qualified builder and the local code office decide the design. "
        "It is not a structural design. A qualified builder or designer and the local building code office "
        "decide dimensions, materials, footings, and permits. Codes differ by place and change over time."
    )


def default_assumptions():
    return copy.deepcopy(DEFAULT_ASSUMPTIONS)


def _ceil_div(a, b):
    return -(-a // b)


def _norm_assumptions(a):
    if a is not None and not isinstance(a, dict):
        raise RampError("INPUT", "assumptions must be an object")
    m = default_assumptions()
    m.update(a or {})
    for k in ("joistSpacingIn", "postSpacingIn", "deckBoardActualWidthIn", "railHeightIn", "edgeCurbHeightIn"):
        m[k] = num(m[k], k)
        if m[k] <= 0:
            raise RampError("INPUT", k + " must be above 0")
    m["deckGapIn"] = num(m["deckGapIn"], "deckGapIn")
    if m["deckGapIn"] < 0:
        raise RampError("INPUT", "deckGapIn must be 0 or more")
    m["waste"] = num(m["waste"], "waste")
    if m["waste"] < 0 or m["waste"] > 1:
        raise RampError("INPUT", "waste must be 0 to 1")
    s = m["stockLengthsIn"]
    if isinstance(s, str):
        s = [t for t in re.split(r"[ ,;]+", s) if t]
    if not isinstance(s, list) or not s:
        raise RampError("INPUT", "stockLengthsIn must be a list")
    s = [num(v, "stockLengthsIn") for v in s]
    if any(v <= 0 for v in s):
        raise RampError("INPUT", "stock lengths must be above 0")
    m["stockLengthsIn"] = sorted({inch(to_e(v)) for v in s})
    # Spacing and pitch below one eighth would divide by zero.
    for k in ("joistSpacingIn", "postSpacingIn"):
        if to_e(m[k]) == 0:
            raise RampError("INPUT", k + " is too small")
    if to_e(m["deckBoardActualWidthIn"]) + to_e(m["deckGapIn"]) == 0:
        raise RampError("INPUT", "deck board width is too small")
    return m


# ---- layout ---------------------------------------------------------------

def layout(inp):
    if not isinstance(inp, dict):
        raise RampError("INPUT", "input must be an object")
    rise_raw = num(inp.get("riseIn"), "riseIn")
    if rise_raw <= 0:
        raise RampError("INPUT", "riseIn must be above 0")
    if rise_raw > MAX_RISE_IN:
        raise RampError("INPUT", "riseIn above 120 in is out of scope")
    slope_run = 12 if "slopeRun" not in inp else num(inp["slopeRun"], "slopeRun", "RAMP001")
    if slope_run < 12:
        raise RampError("RAMP001", "slope steeper than 1:12 is not offered")
    if slope_run > 20:
        raise RampError("INPUT", "slopeRun above 20 is not offered")
    width_raw = 36 if "widthIn" not in inp else num(inp["widthIn"], "widthIn")
    if width_raw < 12 or width_raw > 120:
        raise RampError("INPUT", "widthIn must be 12 to 120")
    shape = inp.get("shape", "straight")
    if shape not in ("straight", "switchback"):
        raise RampError("INPUT", "shape must be straight or switchback")
    profile_id = inp.get("profile", "ADA2010")
    prof = PROFILES.get(profile_id) if isinstance(profile_id, str) else None
    if prof is None:
        raise RampError("INPUT", "profile must be ADA2010 or IRC")
    rail_off_raw = 3.5 if "railOffsetIn" not in inp else num(inp["railOffsetIn"], "railOffsetIn")
    if rail_off_raw < 0:
        raise RampError("INPUT", "railOffsetIn must be 0 or more")
    land_raw = prof["landingLenIn"] if "landingLenIn" not in inp else num(inp["landingLenIn"], "landingLenIn")
    if land_raw <= 0:
        raise RampError("INPUT", "landingLenIn must be above 0")

    rise_e, width_e, land_e, rail_off_e = to_e(rise_raw), to_e(width_raw), to_e(land_raw), to_e(rail_off_raw)
    n = _ceil_div(rise_e, MAX_RUN_RISE_IN * E)

    # Split the rise into n parts in whole eighths; the parts sum to the rise exactly.
    base, extra = divmod(rise_e, n)
    runs = []
    for i in range(n):
        r_e = base + (1 if i < extra else 0)
        # Round the length up so the slope is never steeper than 1:slopeRun.
        l_e = math.ceil(r_e * slope_run - 1e-9)
        runs.append({"index": i + 1, "riseIn": inch(r_e), "lengthIn": inch(l_e), "widthIn": inch(width_e)})

    sw = shape == "switchback" and n > 1
    turn_width_e = 2 * width_e + 4 * E
    landings = [{"kind": "bottom", "lengthIn": inch(land_e), "widthIn": inch(width_e)}]
    path = [{"type": "landing", "ref": 0, "startHeightIn": 0, "endHeightIn": 0, "lengthIn": inch(land_e)}]
    h = 0
    for i, r in enumerate(runs):
        r_e = to_e(r["riseIn"])
        path.append({"type": "run", "ref": i, "startHeightIn": inch(h), "endHeightIn": inch(h + r_e),
                     "lengthIn": r["lengthIn"]})
        h += r_e
        kind, w = "intermediate", width_e
        if i == n - 1:
            kind = "top"
        elif sw and i % 2 == 0:
            kind, w = "turn", turn_width_e
        landings.append({"kind": kind, "lengthIn": inch(land_e), "widthIn": inch(w)})
        path.append({"type": "landing", "ref": len(landings) - 1, "startHeightIn": inch(h),
                     "endHeightIn": inch(h), "lengthIn": inch(land_e)})

    first_run_e = to_e(runs[0]["lengthIn"])  # the first run is the longest
    outside_e = width_e + 2 * rail_off_e
    if not sw:
        fp_len_e = sum(to_e(r["lengthIn"]) for r in runs) + (n + 1) * land_e
        fp_wid_e = outside_e
    else:
        rows = {2: first_run_e + 2 * land_e, 3: 2 * first_run_e + 3 * land_e}
        fp_len_e = rows.get(n, 2 * first_run_e + 4 * land_e)
        fp_wid_e = turn_width_e + 2 * rail_off_e

    notes = [
        "Check door landing and threshold with the builder (ADA 404 is not coded here).",
        "Keep the deck level across the ramp: cross slope not steeper than 1:48 (ADA 405.3). The tool cannot check it.",
        prof["note"],
    ]
    if shape == "switchback" and n == 1:
        notes.append("One run only: the switchback layout is the same as straight.")

    return {
        "input": {
            "riseIn": rise_raw, "widthIn": width_raw, "slopeRun": slope_run, "shape": shape,
            "profile": profile_id, "railOffsetIn": rail_off_raw, "landingLenIn": land_raw,
        },
        "profile": profile_id,
        "profileName": prof["name"],
        "shape": shape,
        "slopeRun": slope_run,
        "riseIn": inch(rise_e),
        "widthIn": inch(width_e),
        "outsideWidthIn": inch(outside_e),
        "railOffsetIn": inch(rail_off_e),
        "runs": runs,
        "landings": landings,
        "footprint": {"lengthIn": inch(fp_len_e), "widthIn": inch(fp_wid_e)},
        "path": path,
        "notes": notes,
    }


# ---- rules ----------------------------------------------------------------

def _rule(rule_id, title, source, section, status, detail):
    return {"id": rule_id, "title": title, "source": source, "section": section,
            "status": status, "detail": detail}


def check_rules(lr, profile=None, assumptions=None):
    pid = profile or lr.get("profile") or "ADA2010"
    prof = PROFILES.get(pid) if isinstance(pid, str) else None
    if prof is None:
        raise RampError("INPUT", "profile must be ADA2010 or IRC")
    a = _norm_assumptions(assumptions)
    ada = pid == "ADA2010"
    out = []

    # RAMP001 slope: run length >= rise * 12 for every run.
    steep = [r for r in lr["runs"] if to_e(r["lengthIn"]) < to_e(r["riseIn"]) * 12]
    out.append(_rule(
        "RAMP001", "Slope not steeper than 1:12", prof["source"], "405.2" if ada else "R311.8.1",
        "FAIL" if steep else "PASS",
        "Run " + ", ".join(str(r["index"]) for r in steep) + " is steeper than 1:12" if steep
        else "All runs 1:" + str(lr["slopeRun"])))

    # RAMP002 rise per run (ADA value also used under IRC as a planning limit).
    high = [r for r in lr["runs"] if to_e(r["riseIn"]) > MAX_RUN_RISE_IN * E]
    out.append(_rule(
        "RAMP002", "Rise per run 30 in max", SRC_ADA, "405.6", "FAIL" if high else "PASS",
        "Rise split into %d run(s) of %s in" % (len(lr["runs"]), ", ".join(str(r["riseIn"]) for r in lr["runs"]))
        + ("" if ada else "; ADA value used as a planning limit, " + CONFIRM)))

    # RAMP003 landings.
    widest = max(to_e(r["widthIn"]) for r in lr["runs"])
    bad = []
    for l in lr["landings"]:
        length, width = to_e(l["lengthIn"]), to_e(l["widthIn"])
        label = "%s %sx%s" % (l["kind"], l["lengthIn"], l["widthIn"])
        if ada:
            turn = l["kind"] == "turn"
            min_len = (prof["turnMinIn"] if turn else prof["landingLenIn"]) * E
            min_wid = prof["turnMinIn"] * E if turn else widest
            if length < min_len or width < min_wid:
                bad.append(label)
        elif length < prof["landingLenIn"] * E or width < prof["landingMinWidthIn"] * E:
            bad.append(label)
    land_need = "60 in long, as wide as the widest run; 60x60 in at a turn" if ada else "36x36 in minimum"
    out.append(_rule(
        "RAMP003", "Landings top, bottom, and between runs", prof["source"], "405.7" if ada else "R311.8.2",
        "FAIL" if bad else "PASS",
        ("Too small: " + "; ".join(bad) + ". " if bad else "") + "Needs " + land_need))

    # RAMP004 clear width.
    if ada:
        out.append(_rule("RAMP004", "Clear width 36 in min between handrails", SRC_ADA, "405.5",
                         "FAIL" if to_e(lr["widthIn"]) < 36 * E else "PASS", "Clear width %s in" % lr["widthIn"]))
    else:
        out.append(_rule(
            "RAMP004", "Clear width", SRC_IRC, CONFIRM, "NOTE",
            "No IRC ramp width value is coded here; " + CONFIRM + ". ADA 405.5 reference is 36 in; entered %s in"
            % lr["widthIn"]))

    # RAMP005 handrails: only when a run rises more than 6 in.
    if any(to_e(r["riseIn"]) > 6 * E for r in lr["runs"]):
        ok_h = 34 <= a["railHeightIn"] <= 38
        if ada:
            out.append(_rule("RAMP005", "Handrails both sides, top 34 to 38 in", SRC_ADA, "405.8, 505.4",
                             "PASS" if ok_h else "FAIL", "Rail height %s in" % a["railHeightIn"]))
        else:
            out.append(_rule(
                "RAMP005", "Handrails", SRC_IRC, "R311.8.3", "NOTE",
                "Ask the code office. Rail height %s in%s" % (
                    a["railHeightIn"], "" if ok_h else " is outside the ADA 34 to 38 in reference")))

    # RAMP006 edge protection.
    if ada:
        out.append(_rule("RAMP006", "Edge protection 2 in curb min at open edges", SRC_ADA, "405.9",
                         "PASS" if a["edgeCurbHeightIn"] >= 2 else "FAIL",
                         "Edge curb %s in high on both sides" % a["edgeCurbHeightIn"]))
    else:
        out.append(_rule("RAMP006", "Edge protection", SRC_IRC, CONFIRM, "NOTE",
                         "No IRC value is coded here; " + CONFIRM + ". Takeoff adds a %s in edge curb"
                         % a["edgeCurbHeightIn"]))

    # RAMP007 cross slope: the tool cannot check it.
    out.append(_rule("RAMP007", "Cross slope 1:48 max", SRC_ADA, "405.3", "NOTE",
                     "Builder keeps the deck level across. The tool cannot check it."))

    return {"profile": pid, "profileName": prof["name"], "rules": out,
            "allPass": all(r["status"] != "FAIL" for r in out)}


# ---- takeoff --------------------------------------------------------------

def _segments(lr):
    rise = lr.get("riseIn") if isinstance(lr, dict) else None
    runs = lr.get("runs") if isinstance(lr, dict) else None
    if not isinstance(runs, list) or not runs or not isinstance(rise, (int, float)) or not rise > 0:
        raise RampError("INPUT", "layout has no rise; make a layout first")
    segs = []
    for p in lr["path"]:
        if p["type"] == "run":
            r = lr["runs"][p["ref"]]
            name, kind, length, width = "Run %d" % r["index"], "run", r["lengthIn"], r["widthIn"]
        else:
            l = lr["landings"][p["ref"]]
            name, kind, length, width = l["kind"].capitalize() + " landing", l["kind"], l["lengthIn"], l["widthIn"]
        segs.append({"name": name, "kind": kind, "lengthIn": length, "widthIn": width,
                     "startHeightIn": p["startHeightIn"], "endHeightIn": p["endHeightIn"]})
    # Number repeated landing names.
    seen = {}
    for s in segs:
        if s["kind"] in ("intermediate", "turn"):
            seen[s["kind"]] = seen.get(s["kind"], 0) + 1
            s["name"] += " %d" % seen[s["kind"]]
    return segs


def _with_waste(e, waste):
    permil = math.floor(waste * 1000 + 0.5)
    return _ceil_div(e * (1000 + permil), 1000)


def takeoff(lr, assumptions=None):
    a = _norm_assumptions(assumptions)
    segs = _segments(lr)
    pitch_e = to_e(a["deckBoardActualWidthIn"]) + to_e(a["deckGapIn"])
    joist_sp_e, post_sp_e, rail_e = to_e(a["joistSpacingIn"]), to_e(a["postSpacingIn"]), to_e(a["railHeightIn"])
    rows = []
    for s in segs:
        len_e, wid_e = to_e(s["lengthIn"]), to_e(s["widthIn"])
        posts_per_side = len_e // post_sp_e + 1
        h0 = to_e(s["startHeightIn"])
        dh = to_e(s["endHeightIn"]) - h0
        post_lengths = [inch(h0 + _ceil_div(dh * k * post_sp_e, len_e) + rail_e) for k in range(posts_per_side)]
        is_run = s["kind"] == "run"
        rows.append({
            "name": s["name"], "kind": s["kind"], "lengthIn": s["lengthIn"], "widthIn": s["widthIn"],
            "joists": wid_e // joist_sp_e + 1,
            "joistLengthIn": s["lengthIn"],
            "postsPerSide": posts_per_side,
            "postLengthsIn": post_lengths,  # deck height at the post plus rail height
            "deckBoards": _ceil_div(len_e, pitch_e),
            "deckBoardLengthIn": s["widthIn"],
            "railsPerSide": 1 if is_run else 0,
            "railLengthIn": s["lengthIn"] if is_run else 0,
            "curbsPerSide": 1,
            "curbLengthIn": s["lengthIn"],
        })

    def total(f):
        return sum(f(r) for r in rows)

    deck_e = total(lambda r: r["deckBoards"] * to_e(r["deckBoardLengthIn"]))
    rail_lin_e = total(lambda r: 2 * r["railsPerSide"] * to_e(r["railLengthIn"]))
    curb_e = total(lambda r: 2 * to_e(r["curbLengthIn"]))
    joist_e = total(lambda r: r["joists"] * to_e(r["joistLengthIn"]))
    post_e = total(lambda r: 2 * sum(to_e(v) for v in r["postLengthsIn"]))
    totals = {
        "joists": total(lambda r: r["joists"]),
        "posts": total(lambda r: 2 * r["postsPerSide"]),
        "deckBoards": total(lambda r: r["deckBoards"]),
        "rails": total(lambda r: 2 * r["railsPerSide"]),
        "curbs": total(lambda r: 2 * r["curbsPerSide"]),
        "deckBoardIn": inch(deck_e),
        "deckBoardInWithWaste": inch(_with_waste(deck_e, a["waste"])),
        "railIn": inch(rail_lin_e),
        "railInWithWaste": inch(_with_waste(rail_lin_e, a["waste"])),
        "curbIn": inch(curb_e),
    }
    materials = [
        {"member": "joist", "nominal": a["joistNominal"], "count": totals["joists"],
         "linearIn": inch(joist_e), "linearInWithWaste": inch(joist_e)},
        {"member": "post", "nominal": a["postNominal"], "count": totals["posts"],
         "linearIn": inch(post_e), "linearInWithWaste": inch(post_e)},
        {"member": "deck board", "nominal": a["deckBoard"], "count": totals["deckBoards"],
         "linearIn": totals["deckBoardIn"], "linearInWithWaste": totals["deckBoardInWithWaste"]},
        {"member": "handrail", "nominal": a["railNominal"], "count": totals["rails"],
         "linearIn": totals["railIn"], "linearInWithWaste": totals["railInWithWaste"]},
        {"member": "edge curb", "nominal": a["curbNominal"], "count": totals["curbs"],
         "linearIn": totals["curbIn"], "linearInWithWaste": totals["curbIn"]},
    ]
    return {"segments": rows, "totals": totals, "materials": materials, "assumptions": a,
            "note": "Sizes are placeholders, not a design."}


# ---- cut list -------------------------------------------------------------

PREFIX = {"joist": "J", "post": "P", "deck board": "D", "handrail": "H", "edge curb": "C"}


def cut_list(lr, assumptions=None):
    t = takeoff(lr, assumptions)
    a = t["assumptions"]
    stock_e = [to_e(v) for v in a["stockLengthsIn"]]
    max_e = stock_e[-1]
    pieces = []
    counter = {}

    def add(member, nominal, source, length_in):
        counter[member] = counter.get(member, 0) + 1
        len_e = to_e(length_in)
        cuts = [len_e]
        splice = len_e > max_e
        if splice:
            k = _ceil_div(len_e, max_e)
            cuts = [_ceil_div(len_e, k)] * k
        pieces.append({
            "id": PREFIX[member] + str(counter[member]), "member": member, "nominal": nominal,
            "from": source, "lengthIn": inch(len_e), "cutsIn": [inch(c) for c in cuts], "splice": splice,
            "note": "SPLICE: joint design by builder" if splice else "",
        })

    for s in t["segments"]:
        for _ in range(s["joists"]):
            add("joist", a["joistNominal"], s["name"], s["joistLengthIn"])
        for side in (" L", " R"):
            for p in s["postLengthsIn"]:
                add("post", a["postNominal"], s["name"] + side, p)
        for _ in range(s["deckBoards"]):
            add("deck board", a["deckBoard"], s["name"], s["deckBoardLengthIn"])
        for _ in range(2 * s["railsPerSide"]):
            add("handrail", a["railNominal"], s["name"], s["railLengthIn"])
        for _ in range(2 * s["curbsPerSide"]):
            add("edge curb", a["curbNominal"], s["name"], s["curbLengthIn"])

    # First-fit-decreasing per member and nominal size. Saw kerf is not counted.
    groups = {}
    for order, p in enumerate(pieces):
        groups.setdefault((p["member"], p["nominal"]), []).extend(
            (to_e(c), p["id"], order) for c in p["cutsIn"])
    stock = []
    for (member, nominal), cuts in groups.items():
        cuts.sort(key=lambda c: (-c[0], c[2]))
        bars = []
        for c in cuts:
            bar = next((b for b in bars if max_e - b["used"] >= c[0]), None)
            if bar is None:
                bar = {"used": 0, "cuts": []}
                bars.append(bar)
            bar["used"] += c[0]
            bar["cuts"].append(c)
        for b in bars:
            length = next(s for s in stock_e if s >= b["used"])
            stock.append({
                "member": member, "nominal": nominal, "stockLengthIn": inch(length),
                "cutsIn": [inch(c[0]) for c in b["cuts"]], "pieceIds": [c[1] for c in b["cuts"]],
                "usedIn": inch(b["used"]), "offcutIn": inch(length - b["used"]),
            })
    summary = {}
    for s in stock:
        key = (s["member"], s["nominal"], s["stockLengthIn"])
        summary.setdefault(key, {"member": s["member"], "nominal": s["nominal"],
                                 "stockLengthIn": s["stockLengthIn"], "count": 0})["count"] += 1
    return {
        "pieces": pieces,
        "stock": stock,
        "stockSummary": list(summary.values()),
        "totalPieces": len(pieces),
        "totalCuts": sum(len(p["cutsIn"]) for p in pieces),
        "totalStock": len(stock),
        "note": "Sizes are placeholders, not a design. Saw kerf is not counted.",
    }


# ---- report ---------------------------------------------------------------

def report(inp, assumptions=None):
    """Run the full chain and return the report; same key order as the original objects."""
    lr = layout(inp)
    rules = check_rules(lr, lr["profile"], assumptions)
    return {"layout": lr, "rules": rules, "takeoff": takeoff(lr, assumptions),
            "cutList": cut_list(lr, assumptions)}
