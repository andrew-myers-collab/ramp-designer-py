import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest

from ramp_designer import ramp as R
from ramp_designer import cli

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GOLDEN = os.path.join(ROOT, "golden")
SAMPLES = os.path.join(ROOT, "samples")


def L(**kw):
    d = {"riseIn": 30}
    d.update(kw)
    return R.layout(d)


def rule(lr, rid, profile=None, a=None):
    return next(r for r in R.check_rules(lr, profile, a)["rules"] if r["id"] == rid)


def read_json(*parts):
    with open(os.path.join(*parts), encoding="utf-8") as f:
        return json.load(f)


def run_cli(args):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = cli.main(args)
    return code, out.getvalue(), err.getvalue()


def same_json(a, b):
    """Compare JSON text, so key order and number format count."""
    return json.dumps(a) == json.dumps(b)


class GoldenTests(unittest.TestCase):
    names = sorted(f[:-len(".input.json")] for f in os.listdir(GOLDEN) if f.endswith(".input.json"))

    def test_golden_count(self):
        self.assertGreaterEqual(len(self.names), 3)

    def test_golden_cases(self):
        for name in self.names:
            with self.subTest(case=name):
                path = os.path.join(GOLDEN, name + ".input.json")
                exp = read_json(GOLDEN, name + ".expected.json")
                data = read_json(GOLDEN, name + ".input.json")
                assumptions = data.pop("assumptions", {})
                inp = {"riseIn": 30, "widthIn": 36, "slopeRun": 12, "shape": "straight", "profile": "ADA2010"}
                inp.update(data)
                rep = R.report(inp, assumptions)
                self.assertTrue(same_json(rep["layout"], exp["layout"]), "layout")
                self.assertTrue(same_json(rep["rules"], exp["rules"]), "rules")
                self.assertTrue(same_json(rep["takeoff"], exp["takeoff"]), "takeoff")
                self.assertTrue(same_json(rep["cutList"], exp["cutList"]), "cutList")
                code, out, _ = run_cli(["--file", path])
                self.assertEqual(code, exp["exitCode"])
                self.assertEqual(out.split("\n")[:-1], exp["demo"][:-1])

    def test_sample_output_file_is_current(self):
        out = read_json(SAMPLES, "ramp-30.output.json")
        lr = R.layout(read_json(SAMPLES, "ramp-30.json"))
        self.assertTrue(same_json(out, {"layout": lr, "rules": R.check_rules(lr)}))


class SlopeTests(unittest.TestCase):
    def test_slopes(self):
        self.assertEqual(L(slopeRun=12)["runs"][0]["lengthIn"], 360)
        self.assertEqual(L(slopeRun=16)["runs"][0]["lengthIn"], 480)

    def test_slope_too_steep(self):
        for s in (11, 1):
            with self.assertRaises(R.RampError) as c:
                L(slopeRun=s)
            self.assertEqual(c.exception.code, "RAMP001")

    def test_rounding_half_up(self):
        self.assertEqual(L(riseIn=29.9375)["riseIn"], 30)
        self.assertEqual(L(riseIn=30.0625)["riseIn"], 30.125)
        self.assertEqual(L(riseIn=12.06)["riseIn"], 12)
        self.assertEqual(L(riseIn=12.3)["runs"][0]["lengthIn"], 147)

    def test_rise_limits(self):
        for bad in (0, -5, 120.5, "abc", None, True):
            with self.assertRaises(R.RampError) as c:
                L(riseIn=bad)
            self.assertEqual(c.exception.code, "INPUT")
        self.assertEqual(len(L(riseIn=120)["runs"]), 4)

    def test_never_steeper(self):
        s = 12
        while s <= 20:
            rise = 0.125
            while rise <= 120:
                lr = L(riseIn=rise, slopeRun=s)
                for r in lr["runs"]:
                    self.assertGreaterEqual(r["lengthIn"], r["riseIn"] * 12)
                    self.assertGreaterEqual(r["lengthIn"], r["riseIn"] * s - 1e-9)
                self.assertEqual(rule(lr, "RAMP001")["status"], "PASS")
                rise += 3.875
            s += 2
        with self.assertRaises(R.RampError):
            L(slopeRun=21)


class RunLandingTests(unittest.TestCase):
    def test_run_split(self):
        self.assertEqual(len(L(riseIn=30)["runs"]), 1)
        self.assertEqual([r["riseIn"] for r in L(riseIn=30.5)["runs"]], [15.25, 15.25])
        lr = L(riseIn=44)
        self.assertEqual([(r["riseIn"], r["lengthIn"]) for r in lr["runs"]], [(22, 264), (22, 264)])

    def test_rises_sum(self):
        for rise in (30.125, 61, 77.375, 89.875, 119.625):
            lr = L(riseIn=rise)
            self.assertEqual(sum(r["riseIn"] * 8 for r in lr["runs"]), rise * 8)
            self.assertTrue(all(r["riseIn"] <= 30 for r in lr["runs"]))

    def test_landing_lengths(self):
        self.assertTrue(all(l["lengthIn"] == 60 for l in L(profile="ADA2010")["landings"]))
        self.assertTrue(all(l["lengthIn"] == 36 for l in L(profile="IRC")["landings"]))

    def test_switchback_kinds(self):
        lr = L(riseIn=100, shape="switchback", widthIn=40)
        self.assertEqual([l["kind"] for l in lr["landings"]], ["bottom", "turn", "intermediate", "turn", "top"])
        self.assertTrue(all(l["widthIn"] == 84 for l in lr["landings"] if l["kind"] == "turn"))
        odd = L(riseIn=75, shape="switchback")
        self.assertEqual([l["kind"] for l in odd["landings"]], ["bottom", "turn", "intermediate", "top"])

    def test_footprint(self):
        self.assertEqual(L(riseIn=30)["footprint"], {"lengthIn": 480, "widthIn": 43})
        self.assertEqual(L(riseIn=44, profile="IRC")["footprint"], {"lengthIn": 264 * 2 + 3 * 36, "widthIn": 43})
        self.assertEqual(L(riseIn=100, shape="switchback")["footprint"], {"lengthIn": 840, "widthIn": 83})
        self.assertEqual(L(riseIn=44, shape="switchback")["footprint"], {"lengthIn": 384, "widthIn": 83})

    def test_bad_layout_input(self):
        for kw in ({"shape": "spiral"}, {"profile": "XYZ"}, {"widthIn": 5}, {"railOffsetIn": -1},
                   {"landingLenIn": 0}):
            with self.subTest(kw=kw), self.assertRaises(R.RampError) as c:
                L(**kw)
            self.assertEqual(c.exception.code, "INPUT")


class RuleTests(unittest.TestCase):
    def test_ramp002(self):
        self.assertEqual(rule(L(), "RAMP002")["status"], "PASS")
        lr = L()
        lr["runs"][0]["riseIn"] = 31
        self.assertEqual(rule(lr, "RAMP002")["status"], "FAIL")

    def test_ramp003(self):
        self.assertEqual(rule(L(), "RAMP003")["status"], "PASS")
        self.assertEqual(rule(L(landingLenIn=48), "RAMP003")["status"], "FAIL")
        self.assertEqual(rule(L(profile="IRC"), "RAMP003", "ADA2010")["status"], "FAIL")
        self.assertIn("Too small: bottom 48x36", rule(L(landingLenIn=48), "RAMP003")["detail"])

    def test_ramp004(self):
        self.assertEqual(rule(L(widthIn=36), "RAMP004")["status"], "PASS")
        self.assertEqual(rule(L(widthIn=32), "RAMP004")["status"], "FAIL")
        self.assertEqual(rule(L(profile="IRC"), "RAMP004")["status"], "NOTE")

    def test_ramp005(self):
        self.assertEqual(rule(L(), "RAMP005", "ADA2010", {"railHeightIn": 36})["status"], "PASS")
        self.assertEqual(rule(L(), "RAMP005", "ADA2010", {"railHeightIn": 40})["status"], "FAIL")
        self.assertEqual(rule(L(), "RAMP005", "ADA2010", {"railHeightIn": 33.5})["status"], "FAIL")
        self.assertEqual(rule(L(profile="IRC"), "RAMP005", None, {"railHeightIn": 40})["status"], "NOTE")

    def test_ramp005_absent_at_6_in(self):
        ids = [r["id"] for r in R.check_rules(L(riseIn=6))["rules"]]
        self.assertEqual(ids, ["RAMP001", "RAMP002", "RAMP003", "RAMP004", "RAMP006", "RAMP007"])
        self.assertIn("RAMP005", [r["id"] for r in R.check_rules(L(riseIn=6.125))["rules"]])

    def test_ramp006(self):
        self.assertEqual(rule(L(), "RAMP006")["status"], "PASS")
        self.assertEqual(rule(L(), "RAMP006", "ADA2010", {"edgeCurbHeightIn": 1.5})["status"], "FAIL")

    def test_ramp007_note(self):
        for p in ("ADA2010", "IRC"):
            self.assertEqual(rule(L(), "RAMP007", p)["status"], "NOTE")

    def test_all_pass_flag(self):
        self.assertTrue(R.check_rules(L())["allPass"])
        self.assertFalse(R.check_rules(L(widthIn=32))["allPass"])

    def test_no_compliance_claim(self):
        text = json.dumps(R.check_rules(L())) + json.dumps(R.check_rules(L(profile="IRC")))
        for w in ("meets code", "is safe", "compliant"):
            self.assertNotIn(w, text.lower())


class TakeoffTests(unittest.TestCase):
    def t30(self):
        return R.takeoff(L(riseIn=30), {})

    def test_joists_posts(self):
        t = self.t30()
        self.assertTrue(all(s["joists"] == 3 for s in t["segments"]))
        self.assertEqual(t["totals"]["joists"], 9)
        run = next(s for s in t["segments"] if s["kind"] == "run")
        self.assertEqual(run["postsPerSide"], 8)
        self.assertEqual(run["postLengthsIn"][0], 36)
        self.assertEqual(run["postLengthsIn"][7], 64)
        self.assertEqual(t["totals"]["posts"], 24)

    def test_deck_and_waste(self):
        t = self.t30()
        self.assertEqual(next(s for s in t["segments"] if s["kind"] == "run")["deckBoards"], 63)
        self.assertEqual(t["totals"]["deckBoardIn"], 85 * 36)
        self.assertEqual(t["totals"]["deckBoardInWithWaste"], 3366)
        self.assertEqual(t["totals"]["railInWithWaste"], 792)
        self.assertEqual(R.takeoff(L(), {"waste": 0})["totals"]["railInWithWaste"], 720)

    def test_curbs(self):
        t = self.t30()
        self.assertEqual(t["totals"]["curbIn"], 2 * (360 + 60 + 60))

    def test_bad_takeoff_input(self):
        lr = L()
        for bad_lr, a in ((dict(lr, riseIn=0), {}), (dict(lr, runs=[]), {}), (lr, {"joistSpacingIn": 0}),
                          (lr, {"waste": -0.1}), (lr, {"stockLengthsIn": []}), (lr, {"deckGapIn": "x"})):
            with self.subTest(a=a), self.assertRaises(R.RampError) as c:
                R.takeoff(bad_lr, a)
            self.assertEqual(c.exception.code, "INPUT")


class CutListTests(unittest.TestCase):
    def test_ffd(self):
        cl = R.cut_list(L(riseIn=6), {"stockLengthsIn": [96, 120, 144, 192]})
        curbs = [(s["stockLengthIn"], s["cutsIn"]) for s in cl["stock"] if s["member"] == "edge curb"]
        self.assertEqual(curbs, [(144, [72, 72]), (192, [60, 60, 60]), (96, [60])])
        for s in cl["stock"]:
            self.assertLessEqual(s["usedIn"], s["stockLengthIn"])
            self.assertEqual(s["offcutIn"], s["stockLengthIn"] - s["usedIn"])

    def test_splice(self):
        cl = R.cut_list(L(riseIn=30), {})
        j = next(p for p in cl["pieces"] if p["member"] == "joist" and p["lengthIn"] == 360)
        self.assertEqual(j["cutsIn"], [180, 180])
        self.assertTrue(j["splice"])
        self.assertEqual(j["note"], "SPLICE: joint design by builder")
        self.assertFalse(next(p for p in cl["pieces"] if p["lengthIn"] == 60)["splice"])
        odd = R.cut_list(L(riseIn=30), {"stockLengthsIn": [96]})
        self.assertEqual(next(p for p in odd["pieces"] if p["member"] == "handrail")["cutsIn"], [90] * 4)

    def test_counts_match_takeoff(self):
        for rise, shape in ((6, "straight"), (30, "straight"), (44, "straight"), (100, "switchback")):
            lr = L(riseIn=rise, shape=shape)
            t = R.takeoff(lr, {})["totals"]
            cl = R.cut_list(lr, {})
            by = lambda m: sum(1 for p in cl["pieces"] if p["member"] == m)
            self.assertEqual(by("joist"), t["joists"])
            self.assertEqual(by("post"), t["posts"])
            self.assertEqual(by("deck board"), t["deckBoards"])
            self.assertEqual(by("handrail"), t["rails"])
            self.assertEqual(by("edge curb"), t["curbs"])
            self.assertEqual(sum(len(s["cutsIn"]) for s in cl["stock"]), cl["totalCuts"])

    def test_deterministic(self):
        a = R.cut_list(L(riseIn=100, shape="switchback"), {})
        b = R.cut_list(L(riseIn=100, shape="switchback"), {})
        self.assertEqual(a, b)
        self.assertEqual([p["id"] for p in a["pieces"][:3]], ["J1", "J2", "J3"])
        self.assertEqual(a["pieces"][0]["from"], "Bottom landing")


class MiscTests(unittest.TestCase):
    def test_ft_in(self):
        self.assertEqual(R.ft_in(360), "30 ft 0 in")
        self.assertEqual(R.ft_in(15.25), "1 ft 3 1/4 in")
        self.assertEqual(R.ft_in(183.125), "15 ft 3 1/8 in")

    def test_disclaimer(self):
        d = R.disclaimer()
        for w in ("planning aid", "not a structural design", "qualified builder", "code office",
                  "footings", "permits", "change over time"):
            self.assertIn(w, d)

    def test_profiles_copy(self):
        p = R.profiles()
        p["IRC"]["landingLenIn"] = 1
        self.assertEqual(R.PROFILES["IRC"]["landingLenIn"], 36)


class CliTests(unittest.TestCase):
    def test_demo_exit_0(self):
        code, out, _ = run_cli(["demo"])
        self.assertEqual(code, 0)
        self.assertIn("Ramp for 30 in rise, 36 in clear width, straight, profile ADA2010", out)
        self.assertIn("Run 1: rise 30.0 in, length 360 in (30 ft 0 in), slope 1:12", out)
        self.assertIn("Cut list: 126 pieces   Stock: 42 boards", out)
        self.assertIn("This is a planning aid. A qualified builder", out)

    def test_demo_subprocess(self):
        r = subprocess.run([sys.executable, "-m", "ramp_designer", "demo"], cwd=ROOT,
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0)
        self.assertIn("RAMP007 NOTE", r.stdout)

    def test_exit_1_on_fail(self):
        for f in ("fail-width-32.json", "fail-rail-40.json"):
            self.assertEqual(run_cli(["--file", os.path.join(SAMPLES, f)])[0], 1)

    def test_exit_2_bad_input(self):
        for args in (["--rise", "130"], ["--rise", "abc"], ["--rise", ""], ["--shape", "spiral"],
                     ["--bogus", "1"], ["--rise"], ["demo", "x"]):
            with self.subTest(args=args):
                code, _, err = run_cli(args)
                self.assertEqual(code, 2)
                self.assertIn("planning aid", err)

    def test_missing_and_empty_file(self):
        self.assertEqual(run_cli(["--file", os.path.join(SAMPLES, "nope.json")])[0], 2)
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "empty.json")
            open(p, "w").close()
            self.assertEqual(run_cli(["--file", p])[0], 2)
            with open(p, "w") as f:
                f.write("[1, 2]")
            self.assertEqual(run_cli(["--file", p])[0], 2)

    def test_rise_option_and_no_float_noise(self):
        code, out, _ = run_cli(["--rise", "100", "--shape", "switchback"])
        self.assertEqual(code, 0)
        self.assertIn("Run 4:", out)
        self.assertNotRegex(out, r"\d\.\d{4,}")


if __name__ == "__main__":
    unittest.main()
