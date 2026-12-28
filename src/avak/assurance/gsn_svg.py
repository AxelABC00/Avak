"""GSN ağacını tek dosyalık SVG olarak çizer (graphviz gerekmez).

Şekiller GSN'deki gibidir: Goal dikdörtgen, Strategy paralelkenar, Solution daire,
Context yuvarlatılmış kutu. Durum hem renkle hem simgeyle hem yazıyla verilir. Zemin
opaktır; bu yüzden açık ve koyu sayfada aynı görünür.

Yerleşim: hedefler yan yana sütunlar, bir hedefin Solution'ları altında üst üste.
"""

from __future__ import annotations

import textwrap
from html import escape

from avak.assurance.assurance_case import CaseResult, NodeResult, Status

COL, GAP, MARGIN = 182, 12, 16
FONT, LINE = 12, 15
CHAR = 6.3                      # 12 px sans-serif için ortalamanın üstünde genişlik
CIRCLE = 13                     # Solution dairesinin yarıçapı
INK, RULE = "#1f2328", "#6e7781"

# renk, açık dolgu, 12x12 kutuda çizilen simge
STYLE: dict[Status, tuple[str, str, str]] = {
    "SUPPORTED": ("#1a7f37", "#eaf6ec", "M1,6 L5,10 L11,2"),
    "UNSUPPORTED": ("#b42318", "#fdecea", "M2,2 L10,10 M10,2 L2,10"),
    "STALE": ("#8a5a00", "#fdf3dc", "M6,1 V6 L10,9"),
    "UNDEVELOPED": ("#57606a", "#f3f4f6", "M6,0 L12,6 L6,12 L0,6 Z"),
}
MEANING: dict[Status, str] = {
    "SUPPORTED": "criteria met",
    "UNSUPPORTED": "a criterion failed",
    "STALE": "inputs changed since",
    "UNDEVELOPED": "no evidence yet",
}


def _wrap(text: str, width: float) -> list[str]:
    return textwrap.wrap(text, max(8, int(width / CHAR))) or [""]


def _text(x: float, y: float, lines: list[str], *, bold: bool = False, fill: str = INK) -> str:
    weight = ' font-weight="600"' if bold else ""
    return "".join(
        f'<text x="{x:g}" y="{y + i * LINE:g}" fill="{fill}"{weight}>{escape(line)}</text>'
        for i, line in enumerate(lines)
    )


def _glyph(x: float, y: float, status: Status) -> str:
    color, _, path = STYLE[status]
    return (f'<path d="{path}" transform="translate({x:g},{y:g})" fill="none" '
            f'stroke="{color}" stroke-width="2" stroke-linejoin="round"/>')


def _line(points: list[tuple[float, float]], marker: str) -> str:
    path = " ".join(f"{x:g},{y:g}" for x, y in points)
    return f'<polyline points="{path}" fill="none" stroke="{RULE}" marker-end="url(#{marker})"/>'


class _Drawing:
    def __init__(self, case: CaseResult) -> None:
        self.case = case
        self.parts: list[str] = []
        self.bottom = 0.0

    def children(self, node: NodeResult, *types: str) -> list[NodeResult]:
        return [n for n in self.case.nodes if n.parent == node.id and n.type in types]

    def columns(self, node: NodeResult) -> int:
        """Alt ağacın kaç sütun kapladığı."""
        own = 1 if self.children(node, "Solution") else 0
        return max(1, own + sum(map(self.columns, self.children(node, "Goal", "Strategy"))))

    def box(self, node: NodeResult, x: float, y: float, width: float) -> float:
        """Goal ya da Strategy kutusu; alt kenarın y'sini döndürür."""
        assert node.status is not None
        color, fill, _ = STYLE[node.status]
        slant = 14 if node.type == "Strategy" else 0
        lines = _wrap(node.text, width - 20 - 2 * slant)
        height = 44 + len(lines) * LINE
        corners = [(x + slant, y), (x + width, y), (x + width - slant, y + height), (x, y + height)]
        points = " ".join(f"{px:g},{py:g}" for px, py in corners)
        self.parts += [
            f'<polygon points="{points}" fill="{fill}" stroke="{color}" stroke-width="1.5"/>',
            _text(x + 10 + slant, y + 18, [node.id], bold=True),
            _text(x + 10 + slant, y + 18 + LINE, lines),
            _glyph(x + 10 + slant, y + height - 20, node.status),
            _text(x + 27 + slant, y + height - 10, [node.status], bold=True, fill=color),
        ]
        return y + height

    def solutions(self, nodes: list[NodeResult], x: float, y: float) -> None:
        """Bir hedefin kanıtları: solda dikey hat, her kanıta bir ok."""
        rail, top = x + 8, y
        y += 14
        for node in nodes:
            assert node.status is not None
            color, fill, _ = STYLE[node.status]
            cx = x + 20 + CIRCLE
            tx = cx + CIRCLE + 7
            width = x + COL - tx
            title, reasons = _wrap(node.text, width), []
            for reason in node.reasons:
                reasons += _wrap(reason.replace("_", " "), width)
            self.parts += [
                _line([(rail, top), (rail, y + CIRCLE), (cx - CIRCLE - 1, y + CIRCLE)], "arrow"),
                (f'<circle cx="{cx:g}" cy="{y + CIRCLE:g}" r="{CIRCLE}" fill="{fill}" '
                 f'stroke="{color}" stroke-width="1.5"/>'),
                _glyph(cx - 6, y + CIRCLE - 6, node.status),
                _text(tx, y + 11, [node.id], bold=True),
                _text(tx, y + 11 + LINE, [node.status], bold=True, fill=color),
                _text(tx, y + 11 + 2 * LINE, title),
                _text(tx, y + 11 + (2 + len(title)) * LINE, reasons, fill="#57606a"),
            ]
            y += (2 + len(title) + len(reasons)) * LINE + 16
        self.bottom = max(self.bottom, y)

    def tree(self, node: NodeResult, x: float, y: float, box_width: float) -> float:
        """Düğümü ve altını çizer; üst bağlantının geleceği x'i döndürür."""
        span = self.columns(node) * (COL + GAP) - GAP
        width = min(span, box_width)
        center = x + span / 2
        end = self.box(node, center - width / 2, y, width)
        self.bottom = max(self.bottom, end)
        solutions = self.children(node, "Solution")
        branches = self.children(node, "Goal", "Strategy")
        if solutions and not branches:
            self.solutions(solutions, center - width / 2, end)
            return center
        child_y, child_x = end + 36, x
        for child in branches:
            child_center = self.tree(child, child_x, child_y, box_width)
            self.parts.append(_line(
                [(center, end), (center, end + 16), (child_center, end + 16),
                 (child_center, child_y - 1)], "arrow"))
            child_x += self.columns(child) * (COL + GAP)
        if solutions:                       # hedefin hem alt hedefi hem kanıtı var
            self.parts.append(
                f'<polyline points="{center:g},{end + 16:g} {child_x + 8:g},{end + 16:g}" '
                f'fill="none" stroke="{RULE}"/>')
            self.solutions(solutions, child_x, end + 16)
        return center


def render_svg(case: CaseResult) -> str:
    d = _Drawing(case)
    top = case.top
    contexts = d.children(top, "Context")
    span = d.columns(top) * (COL + GAP) - GAP
    side = 250 if contexts else 0                       # kök hedefin iki yanı
    width = float(max(span, 320 + 2 * side) + 2 * MARGIN)
    middle, y0 = width / 2, 64.0

    # Bağlam kutuları kökün soluna ve sağına sırayla
    offsets, lowest = [y0, y0], y0
    for i, node in enumerate(contexts):
        left = i % 2 == 0
        x = MARGIN if left else width - MARGIN - (side - 24)
        lines = _wrap(f"{node.id}  {node.text}", side - 44)
        height, y = len(lines) * LINE + 14, offsets[i % 2]
        edge, target = (middle - 160, x + side - 23) if left else (middle + 160, x - 1)
        d.parts += [
            (f'<rect x="{x:g}" y="{y:g}" width="{side - 24}" height="{height}" rx="12" '
             f'fill="#ffffff" stroke="{RULE}"/>'),
            _text(x + 10, y + 18, lines),
            _line([(edge, y0 + 20), ((edge + target) / 2, y0 + 20),
                   ((edge + target) / 2, y + height / 2), (target, y + height / 2)], "context"),
        ]
        offsets[i % 2] = y + height + 8
        lowest = max(lowest, y + height)

    end = d.box(top, middle - 160, y0, 320)
    start = max(end, lowest) + 24
    d.bottom = max(end, lowest)
    left_edge = middle - span / 2
    branches, solutions = d.children(top, "Goal", "Strategy"), d.children(top, "Solution")
    for child in branches:
        cx = d.tree(child, left_edge, start, 360 if child.type == "Strategy" else COL)
        d.parts.append(_line([(middle, end), (middle, start - 12), (cx, start - 12),
                              (cx, start - 1)], "arrow"))
        left_edge += d.columns(child) * (COL + GAP)
    if solutions:
        d.parts.append(f'<polyline points="{middle:g},{end:g} {middle:g},{start - 12:g} '
                       f'{left_edge + 8:g},{start - 12:g}" fill="none" stroke="{RULE}"/>')
        d.solutions(solutions, left_edge, start - 12)

    # Gösterge
    legend = []
    slot = (width - 2 * MARGIN) / len(STYLE)
    for i, status in enumerate(STYLE):
        lx = MARGIN + i * slot
        legend += [_glyph(lx, 18, status),
                   _text(lx + 18, 28, [status], bold=True, fill=STYLE[status][0]),
                   _text(lx + 18, 28 + LINE, [MEANING[status]], fill="#57606a")]

    total = d.bottom + MARGIN
    summary = "; ".join(f"{n.id} {n.status}" for n in case.nodes if n.status)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width:g} {total:g}" '
        f'width="{width:g}" height="{total:g}" role="img" '
        f'font-family="-apple-system, Segoe UI, Helvetica, Arial, sans-serif" '
        f'font-size="{FONT}">\n'
        f"<title>Assurance case: {escape(top.id)} is {top.status}</title>\n"
        f"<desc>{escape(summary)}</desc>\n"
        '<defs>'
        f'<marker id="arrow" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="8" '
        f'markerHeight="8" orient="auto"><path d="M0,0 L8,4 L0,8 Z" fill="{RULE}"/></marker>'
        f'<marker id="context" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="8" '
        f'markerHeight="8" orient="auto"><path d="M0,0 L7,4 L0,8 Z" fill="#ffffff" '
        f'stroke="{RULE}"/></marker></defs>\n'
        f'<rect width="{width:g}" height="{total:g}" rx="8" fill="#ffffff" stroke="#d0d7de"/>\n'
        + "\n".join(legend + d.parts) + "\n</svg>\n"
    )
