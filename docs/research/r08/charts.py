"""Build publication figures from R08 CSVs. PNG rendering uses librsvg and Inter."""

import csv
import subprocess
from html import escape
from pathlib import Path
from xml.etree import ElementTree

HERE = Path(__file__).resolve().parent
INK, MUTED, GREEN, BLUE = "#132b38", "#475d69", "#006e58", "#2555b2"


def read(name):
    with (HERE / f"{name}.csv").open(encoding="utf-8", newline="") as src:
        return list(csv.DictReader(src))


def number(x, places):
    return f"{x:.{places}f}".replace(".", ",").replace("-", "−")


def text(x, y, value, size=21, color=INK, bold=400, anchor="start"):
    return (
        f'<text x="{x}" y="{y}" fill="{color}" font-size="{size}" '
        f'font-weight="{bold}" text-anchor="{anchor}">{escape(str(value))}</text>'
    )


def rect(x, y, w, h, color):
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{color}"/>'


def figure(name, title, sub, content, footer):
    svg = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="760" '
        'viewBox="0 0 1200 760" font-family="Inter,DejaVu Sans,sans-serif">',
        f"<title>{escape(title)}</title><desc>{escape(sub)}</desc>",
        rect(0, 0, 1200, 760, "#fff"),
        text(50, 50, "GITHUB RADAR    /    R08", 19, GREEN, 700),
        text(1150, 50, "12–13 декабря 2026  ·  UTC", 19, MUTED, 500, "end"),
        text(50, 109, title, 36, INK, 700),
        text(50, 151, sub, 22, MUTED),
        *content,
        rect(50, 678, 1100, 1, "#c2cdd5"),
        text(50, 721, footer, 19, MUTED),
        "</svg>",
    ]
    doc = "\n".join(svg) + "\n"
    ElementTree.fromstring(doc)
    (HERE / f"{name}.svg").write_text(doc, encoding="utf-8")
    subprocess.run(
        ["rsvg-convert", "-w", "2400", "-o", f"{name}.png", f"{name}.svg"],
        check=True,
        cwd=HERE,
    )


def connectivity():
    rows = {r["sample"]: r for r in read("sensitivity")}
    labels = {
        "all": "Весь каталог",
        "under_10000": "До 10 000 звёзд",
        "expansion_only": "Только расширение",
        "first_250": "Первые 250",
        "no_common_tags": "Без 14 частых тегов",
    }
    out = [
        rect(50, 191, 18, 18, BLUE),
        text(79, 208, "Число тегов", 21, BLUE, 600),
        rect(310, 191, 18, 18, GREEN),
        text(339, 208, "Число соседних проектов", 21, GREEN, 600),
    ]
    zero, scale = 555, 2150
    for v in [-0.05, 0, 0.05, 0.1, 0.15, 0.2, 0.25]:
        x = zero + v * scale
        out += [
            rect(x, 265, 1.5, 385, "#637882" if v == 0 else "#d7e0e5"),
            text(x, 252, number(v, 2), 18, MUTED, 400, "middle"),
        ]
    for i, (key, label) in enumerate(labels.items()):
        r = rows[key]
        y = 301 + 77 * i
        out += [text(50, y, label, 22, INK, 600), text(50, y + 25, f"N = {r['N']}", 17, MUTED)]
        for field, color, dy in [("degree", BLUE, -13), ("reach", GREEN, 14)]:
            v = float(r["rho_stars_" + field])
            end = zero + v * scale
            assert -0.06 <= v <= 0.23
            out += [
                rect(min(zero, end), y + dy - 8, abs(v * scale), 16, color),
                text(
                    end + (10 if v >= 0 else -10),
                    y + dy + 7,
                    number(v, 3),
                    19,
                    color,
                    600,
                    "start" if v >= 0 else "end",
                ),
            ]
    figure(
        "connectivity",
        "Как популярность связана с местом в графе",
        "Ранговая корреляция Спирмена между числом звёзд и двумя мерами связности.",
        out,
        "Сосед — другой проект с общим тегом. В последней строке удалены теги с частотой от 10 %.",
    )


def pairs():
    rows = {(r["a"], r["b"]): r for r in read("pairs_all")}
    chosen = [
        ("ai-agents", "claude-code"),
        ("ai-agents", "mcp"),
        ("claude-code", "codex"),
        ("local-first", "self-hosted"),
        ("deep-learning", "pytorch"),
        ("compiler", "rust"),
        ("knowledge-graph", "pkm"),
    ]
    out = [
        text(50, 215, "Пара тегов", 20, MUTED, 600),
        text(453, 215, "Общих проектов", 20, BLUE, 600),
        text(862, 215, "Lift", 20, GREEN, 600),
    ]
    for i, key in enumerate(chosen):
        r = rows[key]
        y = 261 + 59 * i
        n, lift = int(r["shared"]), float(r["lift"])
        assert 5 <= n <= 60 and 0 < lift < 20
        out += [
            text(50, y, "  ×  ".join(key), 22, INK, 500),
            rect(453, y - 17, n * 5.5, 18, BLUE),
            text(464 + n * 5.5, y, n, 21, BLUE, 600),
            rect(862, y - 17, lift * 11, 18, GREEN),
            text(882 + lift * 11, y, number(lift, 2), 21, GREEN, 600),
        ]
    figure(
        "pairs",
        "Частые пары и сильные ассоциации",
        "Выборка из 500 проектов. Lift сравнивает совпадения с ожиданием при независимости.",
        out,
        "Порог — 5 общих проектов. Высокий lift при малом числе совпадений чувствителен к отбору.",
    )


if __name__ == "__main__":
    connectivity()
    pairs()
