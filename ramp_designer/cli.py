"""Command line. Exit 0 when no rule fails, 1 when a rule fails, 2 on bad input.

Usage: python -m ramp_designer [--rise IN] [--shape straight|switchback] [--file PATH]
       python -m ramp_designer demo
"""
import json
import sys

from .ramp import RampError, ft_in, disclaimer, layout, check_rules, cut_list, js_number

USAGE = "usage: python -m ramp_designer [--rise IN] [--shape straight|switchback] [--file PATH] | demo"


def parse_args(argv):
    opt = {}
    if len(argv) % 2:
        raise RampError("INPUT", USAGE)
    for k, v in zip(argv[::2], argv[1::2]):
        if k not in ("--rise", "--shape", "--file"):
            raise RampError("INPUT", USAGE)
        opt[k[2:]] = v
    return opt


def fmt(x):
    """Whole numbers print with one decimal, like the original rise column."""
    return "%.1f" % x if isinstance(x, int) else str(x)


def run(argv):
    """Return (exit code, output text)."""
    inp = {"riseIn": 30, "widthIn": 36, "slopeRun": 12, "shape": "straight", "profile": "ADA2010"}
    assumptions = {}
    opt = parse_args(argv)
    if "file" in opt:
        try:
            with open(opt["file"], encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError):
            raise RampError("INPUT", "cannot read " + opt["file"])
        if not isinstance(data, dict):
            raise RampError("INPUT", "input must be an object")
        assumptions = data.pop("assumptions", None) or {}
        inp.update(data)
    if "rise" in opt:
        inp["riseIn"] = js_number(opt["rise"])
    if "shape" in opt:
        inp["shape"] = opt["shape"]

    lr = layout(inp)
    rules = check_rules(lr, lr["profile"], assumptions)
    cl = cut_list(lr, assumptions)

    out = ["Ramp for %s in rise, %s in clear width, %s, profile %s"
           % (lr["riseIn"], lr["widthIn"], lr["shape"], lr["profile"])]
    for r in lr["runs"]:
        out.append("Run %d: rise %s in, length %s in (%s), slope 1:%s"
                   % (r["index"], fmt(r["riseIn"]), r["lengthIn"], ft_in(r["lengthIn"]), lr["slopeRun"]))
    ends = {l["kind"]: l for l in lr["landings"] if l["kind"] in ("bottom", "top")}
    between = [l for l in lr["landings"] if l["kind"] not in ("bottom", "top")]
    names = [ends["bottom"]] + between + [ends["top"]]
    lands = ", ".join("%s %sx%s in" % (l["kind"], l["lengthIn"], l["widthIn"]) for l in names)
    fp = lr["footprint"]
    out.append("Landings: %s      Footprint: %s x %s in" % (lands, fp["lengthIn"], fp["widthIn"]))
    for r in rules["rules"]:
        out.append("%s %-4s  %s (%s %s). %s" % (r["id"], r["status"], r["title"], r["source"], r["section"], r["detail"]))
    out.append("Note: " + lr["notes"][0])
    out.append("Cut list: %d pieces   Stock: %d boards" % (cl["totalPieces"], cl["totalStock"]))
    out.append(disclaimer())
    return (0 if rules["allPass"] else 1), "\n".join(out)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    try:
        if argv and argv[0] == "demo":
            if len(argv) > 1:
                raise RampError("INPUT", USAGE)
            argv = []
        code, text = run(argv)
        print(text)
        return code
    except RampError as e:
        print("Error: " + str(e), file=sys.stderr)
        print(disclaimer(), file=sys.stderr)
        return 2
