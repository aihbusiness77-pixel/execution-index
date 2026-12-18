"""Generate the paper's figures as SVG, from the published row table.

The figures are produced from `data/derived/swaps.csv.xz`, which is itself
produced by the pipeline from the archived raw windows. The script writes
plain SVG with no dependencies and no timestamps, so the output is byte
identical for identical input and the test suite can check that.

Before it draws anything, the script checks the row table against
`data/derived/summary.json`: the counts must agree, and the median, the
p90 and the p99 of the row table must be the published values. A figure
that disagrees with the published summary is a defect, so the script
stops rather than drawing it.

Usage:
    python scripts/figures.py
    python scripts/figures.py --out paper/figures
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import os
import sys
from xml.sax import saxutils

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from execution_index import dataset  # noqa: E402

# A restrained palette: one accent, one secondary, greys for everything
# that is scaffolding.
INK = "#1a1a1a"
MUTED = "#6b6b6b"
GRID = "#d9d9d9"
ACCENT = "#1f4e79"
SECONDARY = "#a33b20"

WIDTH = 960
HEIGHT = 540
LEFT = 96
RIGHT = 36
TOP = 82
BOTTOM = 78

PLOT_WIDTH = WIDTH - LEFT - RIGHT
PLOT_HEIGHT = HEIGHT - TOP - BOTTOM

# The notional floor is pre-registered in METHODOLOGY.md.
NOTIONAL_FLOOR_USD = 100.0


def escape(text: str) -> str:
    """Escape text for an XML text node, using the standard library.

    The default mapping covers ampersand, less than and greater than,
    which is everything a text node needs. The figures never put a quote
    character in a text node.
    """
    return saxutils.escape(text)


class Canvas:
    """A very small SVG writer. No dependencies, no timestamps."""

    def __init__(self, title: str, subtitle: str) -> None:
        self.parts: list[str] = []
        self.title = title
        self.subtitle = subtitle

    def add(self, element: str) -> None:
        self.parts.append(element)

    def text(
        self,
        x: float,
        y: float,
        content: str,
        size: int = 13,
        colour: str = INK,
        anchor: str = "start",
        weight: str = "normal",
    ) -> None:
        self.add(
            f'<text x="{x:.2f}" y="{y:.2f}" font-family="Helvetica, Arial, sans-serif" '
            f'font-size="{size}" fill="{colour}" text-anchor="{anchor}" '
            f'font-weight="{weight}">{escape(content)}</text>'
        )

    def line(
        self,
        x1: float,
        y1: float,
        x2: float,
        y2: float,
        colour: str = INK,
        width: float = 1.0,
        dash: str | None = None,
    ) -> None:
        dash_attribute = f' stroke-dasharray="{dash}"' if dash else ""
        self.add(
            f'<line x1="{x1:.2f}" y1="{y1:.2f}" x2="{x2:.2f}" y2="{y2:.2f}" '
            f'stroke="{colour}" stroke-width="{width:.2f}"{dash_attribute}/>'
        )

    def rect(
        self,
        x: float,
        y: float,
        width: float,
        height: float,
        fill: str,
        stroke: str | None = None,
        stroke_width: float = 1.0,
    ) -> None:
        stroke_attribute = (
            f' stroke="{stroke}" stroke-width="{stroke_width:.2f}"' if stroke else ""
        )
        self.add(
            f'<rect x="{x:.2f}" y="{y:.2f}" width="{width:.2f}" height="{height:.2f}" '
            f'fill="{fill}"{stroke_attribute}/>'
        )

    def circle(self, x: float, y: float, radius: float, fill: str) -> None:
        self.add(f'<circle cx="{x:.2f}" cy="{y:.2f}" r="{radius:.2f}" fill="{fill}"/>')

    def vertical_text(
        self,
        x: float,
        y: float,
        content: str,
        size: int = 12,
        colour: str = MUTED,
    ) -> None:
        """Text rotated a quarter turn, for an axis label."""
        self.add(
            f'<text x="{x:.2f}" y="{y:.2f}" font-family="Helvetica, Arial, sans-serif" '
            f'font-size="{size}" fill="{colour}" text-anchor="middle" '
            f'transform="rotate(-90 {x:.2f} {y:.2f})">{escape(content)}</text>'
        )

    def polyline(self, points: list[tuple[float, float]], colour: str, width: float) -> None:
        if not points:
            return
        coordinates = " ".join(f"{x:.2f},{y:.2f}" for x, y in points)
        self.add(
            f'<polyline points="{coordinates}" fill="none" stroke="{colour}" '
            f'stroke-width="{width:.2f}" stroke-linejoin="round"/>'
        )

    def render(self) -> str:
        head = [
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" '
            f'height="{HEIGHT}" viewBox="0 0 {WIDTH} {HEIGHT}">',
            f'<rect width="{WIDTH}" height="{HEIGHT}" fill="#ffffff"/>',
        ]
        self.text(LEFT, 34, self.title, size=19, weight="bold")
        self.text(LEFT, 54, self.subtitle, size=12, colour=MUTED)
        return "\n".join(head + self.parts + ["</svg>", ""])


def load_rows(path: str) -> list[dict]:
    rows: list[dict] = []
    with dataset.open_text(path) as handle:
        for row in csv.DictReader(handle):
            rows.append(row)
    return rows


def headline(rows: list[dict]) -> list[dict]:
    """The rows in the headline metrics: notional at or above the floor."""
    kept = []
    for row in rows:
        notional = row.get("notional_usd")
        if notional in (None, ""):
            continue
        if float(notional) >= NOTIONAL_FLOOR_USD:
            kept.append(row)
    return kept


def window_date(summary: dict) -> str:
    """The measurement window the summary describes.

    The label is the span of the collection windows the measurement is
    over, not the moment the file was written. The two differ: a figure
    regenerated a day later measures the same blocks, and a chart whose
    subtitle says when it was drawn is not a chart of a measurement. It
    is also what makes the figure reproducible: with the generation
    timestamp in the subtitle, the bytes of the file change every time
    the script runs, and the reproducibility contract says they do not.
    """
    dataset = summary.get("dataset", {})
    names = dataset.get("window_names") or []
    dates = []
    for name in names:
        stamp = name.split("_")[-1]
        if len(stamp) >= 8 and stamp[:8].isdigit():
            dates.append(f"{stamp[0:4]}-{stamp[4:6]}-{stamp[6:8]}")
    if not dates:
        # A summary without window names falls back to the date it
        # carries, which is the publication date.
        return str(dataset.get("date") or summary["generated_at"][:10])
    first, last = min(dates), max(dates)
    if first == last:
        return first
    return f"{first} to {last}"


def percentile(values: list[float], fraction: float) -> float:
    """Nearest-rank percentile, the same rule the metrics module uses."""
    if not values:
        raise ValueError("no values")
    ordered = sorted(values)
    index = max(0, math.ceil(fraction * len(ordered)) - 1)
    return ordered[index]


def check_against_the_summary(rows: list[dict], summary: dict) -> None:
    """Refuse to draw a figure that disagrees with the published summary.

    The figures are drawn from the row table, and the summary is computed
    from the same rows. If the two ever drift apart, the figure would be
    showing something the published numbers do not say, so the script
    stops instead.
    """
    coverage = summary["coverage"]
    if len(rows) != coverage["swaps_in_headline"]:
        raise SystemExit(
            f"the row table has {len(rows)} rows above the floor, "
            f"the summary says {coverage['swaps_in_headline']}"
        )
    if len(rows) + coverage["swaps_below_floor"] != coverage["swaps_measured"]:
        raise SystemExit("the headline and below floor counts do not add up")

    values = sorted(float(row["excess_bps"]) for row in rows)
    published = summary["M1"]["excess_beyond_disclosed_fee"]
    for name, fraction in (("median", 0.5), ("p90", 0.9), ("p99", 0.99)):
        computed = percentile(values, fraction)
        if abs(computed - published[name]) > 0.00005:
            raise SystemExit(
                f"the {name} of the row table is {computed}, "
                f"the summary says {published[name]}"
            )


# --- the shared tail plot ----------------------------------------------------


class TailPlot:
    """A tail plot: the share of swaps worse than x, on a log share axis.

    The x axis is linear in basis points and the y axis is the share of
    swaps whose value is worse than x, on a logarithmic scale. The
    logarithmic share axis is what makes the tail readable: the
    pre-registered thresholds are two orders of magnitude apart, so a
    linear share axis would show one of them and hide the rest.
    """

    def __init__(
        self,
        canvas: Canvas,
        x_max: float,
        floor_exponent: int = -4,
    ) -> None:
        self.canvas = canvas
        self.x_max = x_max
        self.floor_exponent = floor_exponent

    def x_position(self, value: float) -> float:
        return LEFT + PLOT_WIDTH * (value / self.x_max)

    def y_position(self, share: float) -> float:
        # share is a fraction between 0 and 1. The top of the plot is
        # 100 percent, the bottom is the floor of the axis.
        exponent = math.log10(max(share, 10.0**self.floor_exponent))
        span = -self.floor_exponent
        return TOP + PLOT_HEIGHT * (-exponent / span)

    def draw_frame(self, y_ticks: list[float], x_ticks: list[float], x_label: str) -> None:
        self.canvas.line(LEFT, TOP + PLOT_HEIGHT, LEFT + PLOT_WIDTH, TOP + PLOT_HEIGHT, INK, 1.4)
        self.canvas.line(LEFT, TOP, LEFT, TOP + PLOT_HEIGHT, INK, 1.4)

        for share in y_ticks:
            y = self.y_position(share)
            self.canvas.line(LEFT, y, LEFT + PLOT_WIDTH, y, GRID, 1.0)
            label = f"{share * 100:g}%"
            self.canvas.text(LEFT - 10, y + 4, label, size=12, colour=MUTED, anchor="end")

        for value in x_ticks:
            x = self.x_position(value)
            self.canvas.line(x, TOP + PLOT_HEIGHT, x, TOP + PLOT_HEIGHT + 5, INK, 1.2)
            self.canvas.text(x, TOP + PLOT_HEIGHT + 21, f"{value:g}", size=12, colour=MUTED, anchor="middle")

        self.canvas.text(
            LEFT + PLOT_WIDTH / 2,
            HEIGHT - 26,
            x_label,
            size=12,
            colour=MUTED,
            anchor="middle",
        )
        self.canvas.vertical_text(28, TOP + PLOT_HEIGHT / 2, "Share of swaps")

    def draw_curve(self, values: list[float]) -> None:
        """The curve of the share worse than x, for x from zero upwards."""
        count = len(values)
        points: list[tuple[float, float]] = []
        steps = 1200
        for index in range(steps + 1):
            x = self.x_max * index / steps
            worse = sum(1 for value in values if value > x)
            if worse == 0:
                break
            points.append((self.x_position(x), self.y_position(worse / count)))
        self.canvas.polyline(points, ACCENT, 2.2)

    def mark(self, x: float, label: str, share: float, above: bool = True) -> None:
        """Mark a point on the curve and label it."""
        px = self.x_position(x)
        py = self.y_position(share)
        self.canvas.circle(px, py, 4.0, SECONDARY)
        offset = -10 if above else 18
        # A label near the edge of the plot is anchored inward, so that it
        # never runs off the canvas.
        if px < LEFT + PLOT_WIDTH * 0.15:
            anchor = "start"
            dx = 7
        elif px > LEFT + PLOT_WIDTH * 0.85:
            anchor = "end"
            dx = -7
        else:
            anchor = "middle"
            dx = 0
        self.canvas.text(px + dx, py + offset, label, size=12, colour=SECONDARY, anchor=anchor)


# --- figure one: the excess shortfall tail ----------------------------------


def figure_distribution(rows: list[dict], summary: dict) -> str:
    values = sorted(float(row["excess_bps"]) for row in rows)
    count = len(values)
    maximum = max(values)
    negative = sum(1 for value in values if value < 0)
    median = summary["M1"]["excess_beyond_disclosed_fee"]["median"]
    shares = summary["M1"]["excess_threshold_shares_pct"]

    canvas = Canvas(
        "What a swap costs beyond the published fee",
        "Excess shortfall, basis points. "
        f"{count:,} swaps at or above 100 USD notional, window {window_date(summary)}.",
    )

    plot = TailPlot(canvas, x_max=30.0)
    plot.draw_frame(
        y_ticks=[1.0, 0.1, 0.01, 0.001],
        x_ticks=[0, 5, 10, 15, 20, 25, 30],
        x_label="Excess shortfall beyond the disclosed fee, basis points",
    )
    plot.draw_curve(values)

    # The pre-registered thresholds, marked on the curve.
    for threshold in (1.0, 5.0, 10.0):
        share = shares[f"worse_than_{int(threshold)}bps"] / 100.0
        if share > 0:
            plot.mark(threshold, f"{threshold:g} bps: {share * 100:.3f}%", share)

    canvas.text(
        LEFT + PLOT_WIDTH * 0.58,
        TOP + 20,
        f"Median excess shortfall: {median:g} bps",
        size=12,
        colour=INK,
    )
    canvas.text(
        LEFT + PLOT_WIDTH * 0.58,
        TOP + 38,
        f"{negative / count * 100:.1f}% of swaps got a better outcome than the quoted price",
        size=12,
        colour=MUTED,
    )
    canvas.text(
        LEFT + PLOT_WIDTH * 0.58,
        TOP + 56,
        f"The worst swap in this window cost {maximum:g} bps beyond the fee",
        size=12,
        colour=MUTED,
    )
    canvas.text(
        LEFT + PLOT_WIDTH * 0.58,
        TOP + 74,
        # The tail statement is computed from the published shares, not
        # written by hand. It was written by hand once, and it went stale:
        # it said that no swap reached the fifty or the hundred basis
        # point threshold while thirteen swaps were worse than fifty and
        # three were worse than a hundred.
        f"{shares['worse_than_50bps']}% of swaps were worse than 50 bps, "
        f"{shares['worse_than_100bps']}% worse than 100 bps",
        size=12,
        colour=MUTED,
    )
    canvas.text(
        LEFT,
        HEIGHT - 44,
        "The share axis is logarithmic. The thresholds are pre-registered.",
        size=12,
        colour=MUTED,
    )
    return canvas.render()


# --- figure two: the size curve ---------------------------------------------


def figure_size_curve(summary: dict) -> str:
    buckets = summary["M2"]["buckets"]
    order = ["100_1k", "1k_10k", "10k_100k"]
    labels = ["100 to 1,000 USD", "1,000 to 10,000 USD", "10,000 to 100,000 USD"]

    canvas = Canvas(
        "The cost does not grow with the size of the trade",
        "Excess shortfall beyond the disclosed fee, basis points, by notional size bucket, "
        f"window {window_date(summary)}.",
    )

    series = [
        ("median_excess_bps", "median", ACCENT, "circle"),
        ("p90_excess_bps", "p90", SECONDARY, "square"),
        ("p99_excess_bps", "p99", MUTED, "triangle"),
    ]
    top = 6.0
    canvas.line(LEFT, TOP + PLOT_HEIGHT, LEFT + PLOT_WIDTH, TOP + PLOT_HEIGHT, INK, 1.4)
    canvas.line(LEFT, TOP, LEFT, TOP + PLOT_HEIGHT, INK, 1.4)

    for step in range(5):
        value = top * step / 4
        y = TOP + PLOT_HEIGHT - PLOT_HEIGHT * (value / top)
        canvas.line(LEFT, y, LEFT + PLOT_WIDTH, y, GRID, 1.0)
        canvas.text(LEFT - 10, y + 4, f"{value:.1f}", size=12, colour=MUTED, anchor="end")

    span = PLOT_WIDTH * 0.78
    step_width = span / len(order)
    centres = []
    for index, name in enumerate(order):
        centre = LEFT + PLOT_WIDTH * 0.10 + step_width * (index + 0.5)
        centres.append(centre)
        canvas.text(centre, TOP + PLOT_HEIGHT + 22, labels[index], size=12, colour=MUTED, anchor="middle")
        canvas.text(
            centre,
            TOP + PLOT_HEIGHT + 40,
            f"{buckets[name]['n']:,} swaps",
            size=11,
            colour=MUTED,
            anchor="middle",
        )

    for key, label, colour, marker in series:
        points = []
        for index, name in enumerate(order):
            value = float(buckets[name][key])
            x = centres[index]
            y = TOP + PLOT_HEIGHT - PLOT_HEIGHT * (value / top)
            points.append((x, y, value))
        for index in range(len(points) - 1):
            canvas.line(
                points[index][0],
                points[index][1],
                points[index + 1][0],
                points[index + 1][1],
                colour,
                2.0,
            )
        for x, y, value in points:
            if marker == "circle":
                canvas.circle(x, y, 4.5, colour)
            elif marker == "square":
                canvas.rect(x - 4.5, y - 4.5, 9, 9, colour)
            else:
                canvas.add(
                    f'<polygon points="{x:.2f},{y - 5.5:.2f} {x - 5.0:.2f},{y + 4.5:.2f} '
                    f'{x + 5.0:.2f},{y + 4.5:.2f}" fill="{colour}"/>'
                )
            canvas.text(x + 10, y - 8, f"{value:g}", size=12, colour=colour)

    legend_x = LEFT + PLOT_WIDTH * 0.10
    for index, (_, label, colour, marker) in enumerate(series):
        x = legend_x + index * 110
        y = TOP - 12
        if marker == "circle":
            canvas.circle(x + 6, y - 4, 4.5, colour)
        elif marker == "square":
            canvas.rect(x + 1.5, y - 8.5, 9, 9, colour)
        else:
            canvas.add(
                f'<polygon points="{x + 6:.2f},{y - 9.5:.2f} {x + 1:.2f},{y - 0.5:.2f} '
                f'{x + 11:.2f},{y - 0.5:.2f}" fill="{colour}"/>'
            )
        canvas.text(x + 18, y, label, size=12, colour=colour)

    canvas.text(
        LEFT + PLOT_WIDTH / 2,
        HEIGHT - 20,
        "Notional size bucket, US dollars",
        size=12,
        colour=MUTED,
        anchor="middle",
    )
    canvas.vertical_text(28, TOP + PLOT_HEIGHT / 2, "Excess bps")
    return canvas.render()


# --- figure three: the ordering effect --------------------------------------


def figure_ordering(rows: list[dict], summary: dict) -> str:
    values = sorted(float(row["ordering_bps"]) for row in rows)
    count = len(values)
    maximum = max(values)
    share = summary["M4"]["adverse_share_above_5bps_pct"]
    positive = sum(1 for value in values if value > 0)
    median_ordering = float(summary["M4"]["overall"]["median"])
    median_text = (
        f"{median_ordering:.1f}" if median_ordering.is_integer() else f"{median_ordering:g}"
    )

    canvas = Canvas(
        "Intra-block ordering is a small part of the cost",
        "Ordering effect, basis points: the price movement caused by earlier swaps in the "
        f"same block, window {window_date(summary)}.",
    )

    plot = TailPlot(canvas, x_max=12.0)
    plot.draw_frame(
        y_ticks=[1.0, 0.1, 0.01, 0.001],
        x_ticks=[0, 2, 4, 6, 8, 10, 12],
        x_label="Adverse ordering effect, basis points",
    )
    plot.draw_curve(values)

    if share > 0:
        plot.mark(5.0, f"5 bps: {share:.3f}%", share / 100.0)

    canvas.text(
        LEFT + PLOT_WIDTH * 0.52,
        TOP + 20,
        f"{positive / count * 100:.1f}% of swaps faced an adverse ordering effect",
        size=12,
        colour=MUTED,
    )
    canvas.text(
        LEFT + PLOT_WIDTH * 0.52,
        TOP + 38,
        f"The worst ordering effect in this window was {maximum:g} bps",
        size=12,
        colour=MUTED,
    )
    canvas.text(
        LEFT + PLOT_WIDTH * 0.52,
        TOP + 56,
        # Computed, for the same reason as the tail statement in figure
        # one: a hand written number on a chart is a number that goes
        # stale without anybody noticing. The published median is used,
        # and a whole number keeps its decimal so that the chart and the
        # summary read the same way.
        f"The median ordering effect is {median_text} bps",
        size=12,
        colour=MUTED,
    )
    canvas.text(
        LEFT,
        HEIGHT - 44,
        "The share axis is logarithmic. The ordering effect is a proxy, not an attribution.",
        size=12,
        colour=MUTED,
    )
    return canvas.render()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--rows", default=os.path.join(ROOT, "data", "derived", "swaps.csv.xz")
    )
    parser.add_argument("--summary", default=os.path.join(ROOT, "data", "derived", "summary.json"))
    parser.add_argument("--out", default=os.path.join(ROOT, "paper", "figures"))
    args = parser.parse_args()

    rows = load_rows(args.rows)
    with open(args.summary, "r", encoding="utf-8") as handle:
        summary = json.load(handle)

    kept = headline(rows)
    if not kept:
        print("no rows above the notional floor", file=sys.stderr)
        return 1
    check_against_the_summary(kept, summary)

    os.makedirs(args.out, exist_ok=True)
    figures = {
        "figure_1_excess_shortfall_distribution.svg": figure_distribution(kept, summary),
        "figure_2_excess_shortfall_by_size.svg": figure_size_curve(summary),
        "figure_3_ordering_effect.svg": figure_ordering(kept, summary),
    }
    for name, content in figures.items():
        path = os.path.join(args.out, name)
        with open(path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(content)
        print(f"wrote {os.path.relpath(path, ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
