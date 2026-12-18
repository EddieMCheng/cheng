"""Regression checks for the examples shipped with the skill."""
import argparse
import json
import re
from tempfile import TemporaryDirectory
from math import cos, sin, tau
from pathlib import Path
from prompt import EXAMPLES, ROOT, messages, read
from probe import inspect, launch, sync_playwright, PLAYER

CASES = {
    "Wheel": (4000, "Rotor.l Rotor.v"),
    "Pines": (0, "Pines.l Pines.u"),
    "Mill": (6000, "Rotor.l Rotor.v"),
    "Crossing": (0, "Arm.v Light.r Light.g"),
    "Crank": (4000, "Left.v Right.v Rod.x Rod.y"),
    "Piston": (5000, "Rod.x Rod.y Slide.x"),
    "Wings": (5000, "Upper.d Lower.d"),
    "Orrery": (4000, "H.x H.y Q.x Q.y J.x J.y J.z"),
    "RailChase": (4000, "AirQ.x AirQ.y AirB.x AirB.y RailR.x RailR.y"),
}


TRACE = {
    "Piston": ["BigEnd", "SmallEnd", "Piston"],
    "Crank": ["Tire", "PinL", "PinR"],
    "Pines": ["Trunk"],
    "Crossing": ["Tip"],
}


def close(a, b):
    assert abs(a-b) < 1e-6, (a, b)


def check(name, row, j):
    centers = row["centers"]
    if name != "RailChase":  # Its scenery intentionally extends past both sides.
        x0,y0,x1,y1 = row["bounds"]
        assert min(x0,y0) > 0 and max(x1,y1) < 256, row["bounds"]
    period = CASES[name][0]
    phase = row["ms"] / (period or 1)
    a = phase * tau
    if name == "Pines":
        expected = [-5, .85]
        assert [round(c[0]) for c in centers["Trunk"]] == [-80, -40, 0, 40, 80]
        assert row["vertices"] == 2 + 5*(2+3+3)
    if name == "Wheel":
        expected = [-5, .5+phase % 1]
        assert row["vertices"] == 5*(2+12)
    if name == "Mill":
        expected = [-5, .5+phase % 1]
        assert row["vertices"] == 3+4+5*(2+3)+20
    if name == "Crossing":
        held = int(j % 3 == 1)
        expected = [.25*(1-held), 1-held, held]
        close(centers["Tip"][0][0], -65+116*(1-held))
        close(centers["Tip"][0][1], -10+116*held)
    if name == "Crank":
        for (x,y,z), pin, axis in zip(centers["Tire"], ["PinL", "PinR"], [-46,46], strict=True):
            close(x, axis)
            close(y, 0)
            close(centers[pin][0][0]-x, 16*sin(a))
            close(centers[pin][0][1]-y, 16*cos(a))
        expected = [.5+phase % 1]*2 + [16*sin(a), 16*cos(a)]
    if name == "Piston":
        x, y = -55+30*sin(a), 30*cos(a)
        end = x+(98**2-y*y)**.5
        expected = [x, y, end]
        for part, px, py in [("BigEnd", x, y), ("SmallEnd", end, 0), ("Piston", end, 0)]:
            close(centers[part][0][0], px)
            close(centers[part][0][1], py)
    if name == "Wings":
        expected = [.5-.5*cos(2*a), .5-.5*cos(a)]
    if name == "Orrery":
        x, y = -29*sin(a), 29*cos(a)
        b = 3*a+.083*tau
        expected = [x, y, x, y, x+16*sin(b), y+16*cos(.1*tau)*cos(b), -16*sin(.1*tau)*cos(b)]
    if name == "RailChase":
        x, y = -31*cos(a), 33+11*cos(2*a)
        expected = [x+8, y+16, x, y, 6*sin(a), -38+6*cos(a)]
    for (field, value), target in zip(row["values"].items(), expected, strict=True):
        assert abs(value-target) < 1e-6, (name, field, value, target)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("vd-check"))
    parser.add_argument("--player", type=Path, default=PLAYER)
    args = parser.parse_args()
    args.out.mkdir(exist_ok=True, parents=True)
    failed = []
    assert set(CASES) == set(EXAMPLES) | {"Wheel"}
    for profile in ("full", "local"):
        for example, path in EXAMPLES.items():
            system, user = messages("Test", profile, example)
            assert read(path) in system["content"] and user["content"] == "Test"
    with TemporaryDirectory() as tmp, sync_playwright() as pw:
        wheel = Path(tmp) / "D_Wheel.txt"
        snippet = re.search(r"D_Wheel;.*?F:[^;]+;", read(ROOT / "SKILL.md"), re.S)[0]
        assert snippet in read(ROOT / "references/local-model.md")
        wheel.write_text(snippet, encoding="utf-8")
        browser = launch(pw)
        for name, (period, watch) in CASES.items():
            src = wheel if name == "Wheel" else EXAMPLES[name]
            report, sheet = inspect(browser, args.player, src, period, name == "Crossing", watch.split(), TRACE.get(name, []))
            sheet.save(args.out / f"D_{name}.png")
            (args.out / f"D_{name}.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
            for j, frame in enumerate(report["frames"]):
                try:
                    check(name, frame, j)
                except AssertionError as error:
                    failed.append((name, j, str(error), frame["vertices"]))
                    break
            print(name, report["f_bytes"], "F bytes", len(report["frames"]), "frames", report["issues"][:2])
            if report["issues"]:
                failed.append(name)
        for key, original, changed, expected in [
            ("target", "Rotor.v=", "Typo.v=", "Unknown G target Typo"),
            ("redraw", "go=1,", "", "Loop may stall"),
        ]:
            broken = Path(tmp) / f"D_{key}.txt"
            broken.write_text(snippet.replace(original, changed), encoding="utf-8")
            report, _ = inspect(browser, args.player, broken, 4000)
            assert any(item.startswith(expected) for item in report["issues"]), report["issues"]
        browser.close()
    if failed:
        raise SystemExit(str(failed))


if __name__ == "__main__":
    main()
