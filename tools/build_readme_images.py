#!/usr/bin/env python3
"""Generate the pictures in README.md that depend on the skills.

  pip install fonttools brotli uharfbuzz
  python tools/build_readme_images.py    # write site/readme/*.svg

The Website workflow runs this on every merge and serves the pictures next to
the website, so they are not committed. Text is drawn as outlines because an
image cannot load the website's fonts.
"""
from __future__ import annotations

import argparse
import importlib.util
import io
import json
import re
from pathlib import Path

import uharfbuzz as hb
from fontTools.ttLib import TTFont

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "site"
OUT = SITE / "readme"
INK = {"ink": "#0c1528", "body": "#3d4a61", "line": "#dbe2ee", "paper": "#ffffff", "grey": "#8c9ab1"}
NIGHT = {"ink": "#f2f6ff", "body": "#b3c0db", "line": "#2c3a5c", "paper": "#101a33", "grey": "#7686a6"}


def load(name: str, path: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def mix(a: str, b: str, share: float) -> str:
    """Blend two hex colours; share is the part of a."""
    pairs = [(int(a[i:i + 2], 16), int(b[i:i + 2], 16)) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(x * share + y * (1 - share)):02x}" for x, y in pairs)


class Type:
    """Set text in the website font and return it as an SVG path."""

    def __init__(self):
        font = TTFont(SITE / "fonts" / "inter.woff2")
        font.flavor = None
        data = io.BytesIO()
        font.save(data)
        self.face = hb.Face(data.getvalue())

    def shape(self, text: str, size: float, weight: int, tracking: float):
        font = hb.Font(self.face)
        font.set_variations({"wght": weight, "opsz": min(32, max(14, size))})
        buf = hb.Buffer()
        buf.add_str(text)
        buf.guess_segment_properties()
        hb.shape(font, buf, {})
        scale, x, glyphs = size / self.face.upem, 0.0, []
        for info, pos in zip(buf.glyph_infos, buf.glyph_positions):
            glyphs.append((info.codepoint, x + pos.x_offset * scale))
            x += pos.x_advance * scale + tracking * size
        return font, scale, glyphs, x

    def width(self, text, size, weight=450, tracking=-0.015):
        return self.shape(text, size, weight, tracking)[3]

    def path(self, text, x, y, size, weight=450, tracking=-0.015) -> str:
        font, scale, glyphs, _ = self.shape(text, size, weight, tracking)
        out = []
        for glyph, dx in glyphs:
            def point(px, py, dx=dx):
                return f"{x + dx + px * scale:.1f} {y - py * scale:.1f}"
            pen = hb.DrawFuncs()
            pen.set_move_to_func(lambda px, py, _: out.append("M" + point(px, py)))
            pen.set_line_to_func(lambda px, py, _: out.append("L" + point(px, py)))
            pen.set_quadratic_to_func(lambda a, b, px, py, _: out.append(f"Q{point(a, b)} {point(px, py)}"))
            pen.set_cubic_to_func(lambda a, b, c, d, px, py, _: out.append(f"C{point(a, b)} {point(c, d)} {point(px, py)}"))
            pen.set_close_path_func(lambda _: out.append("Z"))
            font.draw_glyph(glyph, pen, None)
        return "".join(out)

    def lines(self, text, width, size, weight=450, tracking=-0.015) -> list[str]:
        rows, row = [], ""
        for word in text.split():
            trial = f"{row} {word}".strip()
            if row and self.width(trial, size, weight, tracking) > width:
                rows.append(row)
                row = word
            else:
                row = trial
        return rows + [row]


def style(colour: str) -> str:
    """Colours for a light and a dark page."""
    def block(base, tint):
        values = {**base, "c": tint, "pale": mix(tint, base["paper"], 0.14), "soft": mix(tint, base["paper"], 0.26),
                  "mid": mix(tint, base["paper"], 0.46), "wash": mix(tint, base["paper"], 0.055), "grid": mix(tint, base["paper"], 0.11)}
        return "svg{" + ";".join(f"--{k}:{v}" for k, v in values.items()) + ";color:var(--c)}"
    return f"<style>{block(INK, colour)}@media(prefers-color-scheme:dark){{{block(NIGHT, mix(colour, '#ffffff', 0.58))}}}</style>"


def svg(width, height, title, colour, body) -> str:
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" role="img">'
            f"<title>{title}</title>{style(colour)}{body}</svg>\n")


def frame(width, height, radius) -> str:
    return f'<rect x=".75" y=".75" width="{width - 1.5}" height="{height - 1.5}" rx="{radius}" fill="var(--paper)" stroke="var(--line)" stroke-width="1.5"/>'


def card(type_: Type, title: str, label: str, colour: str, art: str) -> str:
    grid = "".join(f"M{x} 9V157" for x in range(29, 231, 20)) + "".join(f"M9 {y}H231" for y in range(29, 157, 20))
    picture = art.replace('"#fff"', '"var(--paper)"')
    rows = type_.lines(title, 206, 19, 640, -0.028)
    top = 186 if len(rows) > 1 else 196
    text = "".join(type_.path(r, 18, top + 23 * i, 19, 640, -0.028) for i, r in enumerate(rows))
    tag = type_.path(label, 18, 233, 14.5, 540)
    return svg(240, 252, title, colour, frame(240, 252, 16) +
               f'<rect x="9" y="9" width="222" height="148" rx="10" fill="var(--wash)"/><path d="{grid}" stroke="var(--grid)" fill="none"/>'
               f'<svg x="33" y="22" width="174" height="122" viewBox="0 0 120 84" fill="none" stroke="currentColor" stroke-width="1.3" stroke-linecap="round" stroke-linejoin="round">{picture}</svg>'
               f'<path d="{text}" fill="var(--ink)"/><path d="{tag}" fill="var(--c)"/>')


def check(type_: Type, checker, dt: float, dx: float = 0.01, v: float = 2.0) -> str:
    """One case: the question, the answer of cfl_checker.py and the computed flow."""
    result = checker.compute_cfl(dx, dt, v, None, None, 1, "explicit", None, None, None, 1.0)
    cfl, stable = result["metrics"]["cfl"], result["stable"]
    n, steps = round(1 / dx), round(0.45 / (v * dt))
    u = [1.0 if 0.1 < (i + 0.5) * dx < 0.3 else 0.0 for i in range(n)]
    history = [u]
    for _ in range(steps):
        u = [u[i] - cfl * (u[i] - u[i - 1]) for i in range(n)]
        history.append(u)
    left, right, top, bottom, low, high = 24, 496, 212, 372, -1.0, 2.0

    def px(x):
        return left + x * (right - left)

    def py(y):
        return top + (high - min(6, max(-6, y))) / (high - low) * (bottom - top)

    def curve(values):
        return "M" + "L".join(f"{px((i + 0.5) * dx):.1f} {py(y):.1f}" for i, y in enumerate(values))

    frames = sorted({round(k * steps / 26) for k in range(27)})
    pulse = f"M{px(0)} {py(0):.1f}H{px(0.1):.1f}V{py(1):.1f}H{px(0.3):.1f}V{py(0):.1f}H{px(1)}"
    moved = steps * v * dt * (right - left)
    ask = f"My grid spacing is {dx * 1000:g} mm, the flow moves at {v:g} m/s and my time step is {dt * 1000:g} ms. Is that stable?"
    answer = "Yes, it is stable." if stable else "No, it will blow up."
    detail = f"Courant number {cfl:g}, " + ("within the limit of 1." if stable else f"above the limit of 1. Use {result['recommended_dt'] * 1000:g} ms or less.")
    rows = type_.lines(ask, 470, 19)
    text = "".join(type_.path(r, 24, 44 + 27 * i, 19) for i, r in enumerate(rows))
    axis = "".join(f"M{left} {py(y):.1f}H{right}" for y in (-1, 0, 1, 2))
    spread = 'dur="2.6s" begin=".5s" fill="freeze"'
    body = (frame(520, 396, 18) + f'<path d="{text}" fill="var(--body)"/>'
            f'<path d="{type_.path(answer, 24, 134, 32, 660, -0.038)}" fill="var(--c)"/>'
            f'<path d="{type_.path(detail, 24, 166, 17)}" fill="var(--body)"/>'
            f'<clipPath id="plot"><rect x="{left}" y="{top - 8}" width="{right - left}" height="{bottom - top + 8}"/></clipPath>'
            f'<path d="{axis}" stroke="var(--line)" fill="none"/><g clip-path="url(#plot)" fill="none">'
            f'<g transform="translate({moved:.1f} 0)"><animateTransform attributeName="transform" type="translate" from="0 0" to="{moved:.1f} 0" {spread}/>'
            f'<path d="{pulse}" stroke="var(--grey)" stroke-width="1.8" stroke-dasharray="5 5"/></g>'
            f'<path d="{curve(history[-1])}" stroke="var(--c)" stroke-width="2.6" stroke-linejoin="round">'
            f'<animate attributeName="d" values="{";".join(curve(history[f]) for f in frames)}" {spread}/></path></g>')
    return svg(520, 396, f"{ask} {answer} {detail}", "#164fea" if stable else "#c9251c", body)


def main() -> int:
    argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter).parse_args()
    site = load("build_site", "tools/build_site.py")
    checker = load("cfl_checker", "skills/core-numerical/numerical-stability/scripts/cfl_checker.py")
    index = json.loads((ROOT / "skills_index.json").read_text(encoding="utf-8"))
    config = json.loads((SITE / "config.json").read_text(encoding="utf-8"))
    art = json.loads(re.split(r"window\.ART = ", (SITE / "art.js").read_text(encoding="utf-8"))[1].rstrip().rstrip(";"))
    categories, type_ = {c["id"]: c for c in config["categories"]}, Type()
    lattice = "".join(f'<circle cx="{28 + 16 * c}" cy="{18 + 16 * r}" r="{5 if (c + 2 * r) % 3 == 0 else 3.2}" fill="{"currentColor" if (c + 2 * r) % 3 == 0 else "var(--pale)"}"/>' for r in range(4) for c in range(5))
    OUT.mkdir(exist_ok=True)
    for skill in index["skills"]:
        known = categories.get(skill["category"], {})
        picture = card(type_, site.title(skill["name"]), known.get("label", site.title(skill["category"])), known.get("color", "#164fea"), art.get(skill["name"], lattice))
        (OUT / f"{skill['name']}.svg").write_text(picture, encoding="utf-8", newline="\n")
    for name, dt in (("stable", 0.004), ("unstable", 0.006)):
        (OUT / f"{name}.svg").write_text(check(type_, checker, dt), encoding="utf-8", newline="\n")
    print(f"Wrote {len(index['skills'])} skill cards and 2 examples to site/readme/")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
