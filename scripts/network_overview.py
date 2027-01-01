"""
Write the overview image of the READMEs: local networks and crowd networks.

    python3 scripts/network_overview.py

Writes docs/screenshots/<language>/networks.svg for each language. The cities come from
CITIES in scripts/social_preview.py, grouped by country instead of placed on a map, so
a city anywhere fits. tests/test_social_preview.py fails when the images are outdated.
"""

from __future__ import annotations

import base64
import math
from html import escape

from social_preview import CITIES, FONT, LOGO, ROOT

LANGUAGES: dict[str, dict[str, str]] = {
    "en": {
        "local": "Local networks",
        "local_hint": "Dense city climate networks",
        "crowd": "Crowd networks",
        "crowd_hint": "Private stations, worldwide",
        "DE": "Germany",
        "CH": "Switzerland",
        "AT": "Austria",
        "FI": "Finland",
        "ES": "Spain",
    },
    "de": {
        "local": "Lokale Messnetze",
        "local_hint": "Dichte Messnetze der Städte",
        "crowd": "Crowd-Messnetze",
        "crowd_hint": "Private Stationen, weltweit",
        "DE": "Deutschland",
        "CH": "Schweiz",
        "AT": "Österreich",
        "FI": "Finnland",
        "ES": "Spanien",
    },
}
CROWD_NETWORKS = ("openSenseMap", "Netatmo Weathermap")

WIDTH = 1280
MARGIN = 56
TITLE_Y = 72
HINT_Y = 102
ROWS_Y = 136
PILL_X = 190
PILL_RIGHT = 700
PILL_HEIGHT = 36
PILL_GAP = 10
ROW_GAP = 14
CHARACTER = 9.4
PILL_PADDING = 28
HUB_X = 800
LOGO_SIZE = 88
GLOBE_X = 1050
GLOBE_RADIUS = 112
GLOBE_DOTS = 70
GOLDEN_ANGLE = math.pi * (3 - math.sqrt(5))


def text(x: float, y: float, value: str, attributes: str) -> str:
    """Return a text element."""
    return f'<text x="{x:.1f}" y="{y:.1f}" {attributes}>{escape(value)}</text>'


def pill(x: float, y: float, label: str) -> tuple[str, float]:
    """Return a rounded label and its width."""
    width = round(len(label) * CHARACTER + PILL_PADDING)
    shape = (
        f'<rect x="{x:.1f}" y="{y:.1f}" width="{width}" height="{PILL_HEIGHT}" '
        f'rx="{PILL_HEIGHT / 2:.0f}" fill="#FFFFFF" fill-opacity="0.12" '
        'stroke="#8CC8FA" stroke-opacity="0.45"/>'
    )
    label_text = text(
        x + width / 2,
        y + 24,
        label,
        'font-size="17" font-weight="500" fill="#E6F2FD" text-anchor="middle"',
    )
    return shape + label_text, width


def countries() -> dict[str, list[str]]:
    """Return the city names per country, the country with most networks first."""
    grouped: dict[str, list[str]] = {}
    for city in CITIES.values():
        grouped.setdefault(city.country, []).append(city.name)
    return dict(sorted(grouped.items(), key=lambda item: -len(item[1])))


def local_block(
    labels: dict[str, str],
) -> tuple[list[str], list[tuple[float, float]], float]:
    """Return the rows of cities, where each country ends and the bottom edge."""
    out: list[str] = []
    ends: list[tuple[float, float]] = []
    y: float = ROWS_Y
    for country, names in countries().items():
        out.append(
            text(MARGIN, y + 24, labels[country], 'font-size="17" fill="#8CC8FA"')
        )
        top = y
        right: float = 0
        x: float = PILL_X
        for name in sorted(names):
            shape, width = pill(x, y, name)
            if x + width > PILL_RIGHT:
                x, y = PILL_X, y + PILL_HEIGHT + PILL_GAP
                shape, width = pill(x, y, name)
            out.append(shape)
            right = max(right, x + width)
            x += width + PILL_GAP
        ends.append((right + PILL_GAP, (top + y + PILL_HEIGHT) / 2))
        y += PILL_HEIGHT + ROW_GAP
    return out, ends, y - ROW_GAP


def globe(centre_y: float) -> list[str]:
    """Return a globe with evenly spread stations."""
    radius = GLOBE_RADIUS
    out = [
        '<g fill="none" stroke="#8CC8FA" stroke-opacity="0.35" stroke-width="1.2">',
        (
            f'<circle cx="{GLOBE_X}" cy="{centre_y:.1f}" r="{radius}" fill="#0B7DDA" '
            'fill-opacity="0.18" stroke-opacity="0.7"/>'
        ),
    ]
    out += [
        f'<ellipse cx="{GLOBE_X}" cy="{centre_y:.1f}" rx="{radius * share:.1f}" '
        f'ry="{radius}"/>'
        for share in (0.38, 0.75)
    ]
    for share in (-0.5, 0, 0.5):
        half = radius * math.sqrt(1 - share**2)
        y = centre_y + radius * share
        out.append(f'<path d="M{GLOBE_X - half:.1f} {y:.1f}h{2 * half:.1f}"/>')
    out += ["</g>", '<g fill="#8CC8FA">']
    for index in range(GLOBE_DOTS):
        distance = radius * 0.93 * math.sqrt((index + 0.5) / GLOBE_DOTS)
        angle = index * GOLDEN_ANGLE
        out.append(
            f'<circle cx="{GLOBE_X + distance * math.cos(angle):.1f}" '
            f'cy="{centre_y + distance * math.sin(angle):.1f}" '
            f'r="{2 + index % 3 * 0.8:.1f}"/>'
        )
    return [*out, "</g>"]


def connection(x: float, y: float, hub_y: float) -> str:
    """Return a dotted curve from a point to the logo."""
    middle = (x + HUB_X) / 2
    return (
        f'<path d="M{x:.1f} {y:.1f}C{middle:.1f} {y:.1f} {middle:.1f} {hub_y:.1f} '
        f'{HUB_X} {hub_y:.1f}"/>'
    )


def build_svg(language: str) -> str:
    """Return the image in one language as SVG."""
    labels = LANGUAGES[language]
    rows, ends, bottom = local_block(labels)
    height = round(bottom + 48)
    hub_y = (ROWS_Y + bottom) / 2
    lines = [connection(x, y, hub_y) for x, y in ends]
    crowd = []
    pill_y = hub_y + GLOBE_RADIUS + 16
    widths = [pill(0, 0, name)[1] for name in CROWD_NETWORKS]
    x = GLOBE_X - (sum(widths) + PILL_GAP) / 2
    for name, width in zip(CROWD_NETWORKS, widths, strict=True):
        crowd.append(pill(x, pill_y, name)[0])
        x += width + PILL_GAP
    title = 'font-size="30" font-weight="700" fill="#FFFFFF"'
    hint = 'font-size="18" fill="#FFFFFF" fill-opacity="0.8"'
    centred = ' text-anchor="middle"'
    logo = base64.b64encode(LOGO.read_bytes()).decode("ascii")
    return "\n".join(
        [
            (
                f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" '
                f'height="{height}" viewBox="0 0 {WIDTH} {height}">'
            ),
            '<defs><linearGradient id="bg" x1="0" y1="0" x2="1" y2="1">',
            '<stop offset="0" stop-color="#071C33"/>',
            '<stop offset="1" stop-color="#0A3561"/></linearGradient></defs>',
            f'<rect width="{WIDTH}" height="{height}" rx="20" fill="url(#bg)"/>',
            (
                '<g fill="none" stroke="#8CC8FA" stroke-opacity="0.55" '
                'stroke-width="1.6" stroke-dasharray="2 5" stroke-linecap="round">'
            ),
            *lines,
            connection(GLOBE_X - GLOBE_RADIUS, hub_y, hub_y),
            "</g>",
            f'<g font-family="{FONT}">',
            text(MARGIN, TITLE_Y, labels["local"], title),
            text(MARGIN, HINT_Y, labels["local_hint"], hint),
            text(GLOBE_X, TITLE_Y, labels["crowd"], title + centred),
            text(GLOBE_X, HINT_Y, labels["crowd_hint"], hint + centred),
            *rows,
            *globe(hub_y),
            *crowd,
            "</g>",
            (
                f'<image x="{HUB_X - LOGO_SIZE / 2:.1f}" '
                f'y="{hub_y - LOGO_SIZE / 2:.1f}" '
                f'width="{LOGO_SIZE}" height="{LOGO_SIZE}" '
                f'href="data:image/png;base64,{logo}"/>'
            ),
            "</svg>",
            "",
        ]
    )


def main() -> None:
    """Write the image of every language."""
    for language in LANGUAGES:
        path = ROOT / "docs" / "screenshots" / language / "networks.svg"
        path.write_text(build_svg(language), "utf-8")
        print(f"Wrote {path.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
