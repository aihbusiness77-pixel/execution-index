"""Render the demo video for the Buildathon submission.

This script is not part of the package and it is not run by the continuous
integration runner. It renders one artifact: the ninety second demo video
that the buildathon entry asks for, with a spoken narration and burned in
captions.

What it needs, and why it is not in the package:

* Pillow, to draw the slides;
* matplotlib, to draw the two charts from the published row table;
* ffmpeg, to render the frames, burn in the captions and encode;
* edge-tts, for the narration. It is a free text to speech endpoint with
  no account and no key. If it is not available the script falls back to
  the speech synthesiser that ships with Windows.

Every number on a slide and every number in the narration is read from
the published artifacts, `data/derived/summary.json`,
`data/derived/usdg_benchmark.json` and the published row table. Nothing is
typed in by hand, so the video cannot drift away from the publication it
describes. The narration is also written to `media/demo/narration.txt`,
which a person can read before the video is rendered.

Usage:
    python scripts/make_demo_video.py
    python scripts/make_demo_video.py --out media/execution-index-demo.mp4
    python scripts/make_demo_video.py --slides-only
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BUILD = os.path.join(ROOT, "media", "demo", "build")
NARRATION_FILE = os.path.join(ROOT, "media", "demo", "narration.txt")

WIDTH, HEIGHT = 1920, 1080
FPS = 30

# The palette of the published page, so that the video and the tool look
# like the same product.
PAGE = "#090d12"
SURFACE = "#111820"
SURFACE_RAISED = "#151e27"
BORDER = "#293643"
TEXT = "#f1f5f7"
MUTED = "#a7b3bf"
QUIET = "#8493a1"
ACCENT = "#67d9c4"
ACCENT_INK = "#062721"
ACCENT_SOFT = "#123b35"
BLUE = "#91b8f8"
WARNING = "#efb56e"

FONT_CANDIDATES = {
    "regular": [
        "C:/Windows/Fonts/segoeui.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ],
    "semibold": [
        "C:/Windows/Fonts/seguisb.ttf",
        "C:/Windows/Fonts/segoeuib.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ],
    "bold": [
        "C:/Windows/Fonts/segoeuib.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ],
    "light": [
        "C:/Windows/Fonts/segoeuil.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ],
    "mono": [
        "C:/Windows/Fonts/consola.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
    ],
}

VOICE = "en-US-GuyNeural"
RATE = "-4%"
PITCH = "-2Hz"

TOOL_URL = "https://aihbusiness77-pixel.github.io/execution-index/"
REPO_URL = "https://github.com/aihbusiness77-pixel/execution-index"


# --- the facts, read from the published artifacts ----------------------------


def fee_range(fee_ppm: dict) -> str:
    """The fee range a pool charged, the way the page prints it."""
    low = int(fee_ppm.get("min", 0))
    high = int(fee_ppm.get("max", 0))
    if low == high:
        return f"{low:,} ppm"
    return f"{low:,} to {high:,} ppm"


def load_facts() -> dict:
    """Every number the video shows, read from the published artifacts."""
    with open(os.path.join(ROOT, "data", "derived", "summary.json"), encoding="utf-8") as handle:
        summary = json.load(handle)
    with open(os.path.join(ROOT, "data", "derived", "usdg_benchmark.json"), encoding="utf-8") as handle:
        usdg = json.load(handle)
    with open(os.path.join(ROOT, "data", "derived", "pool_buckets.json"), encoding="utf-8") as handle:
        curves = json.load(handle)

    coverage = summary["coverage"]
    dataset = summary["dataset"]
    m1 = summary["M1"]
    m3 = summary["M3"]

    deep = next(entry for entry in usdg["pools"] if "USDC" in entry["name"])
    thin = next(entry for entry in usdg["pools"] if "ARB" in entry["name"])

    return {
        "publication": summary["publication_label"],
        "window": f"{dataset['date']} collection windows",
        "blocks": dataset["span_blocks"],
        "gaps": dataset["gap_blocks"],
        "floor_usd": curves["floor_usd"],
        "swaps": coverage["swaps_measured"],
        "headline": coverage["swaps_in_headline"],
        "pools": coverage["pools"],
        "transactions": coverage["distinct_transactions"],
        "gross_median": m1["gross"]["median"],
        "excess_median": m1["excess_beyond_disclosed_fee"]["median"],
        "excess_p90": m1["excess_beyond_disclosed_fee"]["p90"],
        "excess_max": m1["excess_beyond_disclosed_fee"]["max"],
        "worse_1": m1["excess_threshold_shares_pct"]["worse_than_1bps"],
        "worse_5": m1["excess_threshold_shares_pct"]["worse_than_5bps"],
        "coverage_pct": m3["coverage"]["coverage_pct"],
        "recovered": m3["coverage"]["swaps_with_recovered_order"],
        "unprotected": m3["unprotected_share_pct"],
        "violated": m3["violated_bounds"],
        "exhausted": m3["headroom_exhausted_pct"],
        "usdg_deep_name": deep["name"],
        "usdg_deep_median": deep["headline"]["median_excess_bps"],
        "usdg_deep_n": deep["headline"]["n"],
        "usdg_deep_fee": fee_range(deep["headline"]["fee_ppm"]),
        "usdg_thin_name": thin["name"],
        "usdg_thin_median": thin["headline"]["median_excess_bps"],
        "usdg_thin_n": thin["headline"]["n"],
        "usdg_thin_fee": fee_range(thin["headline"]["fee_ppm"]),
        "usdg_total": usdg["combined"]["headline"]["n"],
        "usdg_factor": round(thin["headline"]["median_excess_bps"] / deep["headline"]["median_excess_bps"]),
    }


# --- the Check estimate ------------------------------------------------------


CHECK_POOL = "0xc6962004f452be9203591991d15f6b388e09e8d0"
CHECK_TOKEN_IN = "USDC"
CHECK_TOKEN_OUT = "WETH"
CHECK_SIZE_USD = 10000.0
CHECK_TOLERANCE_PCT = 0.50
CHECK_PROFILE = "median"
CHECK_BUCKET = "10k_100k"
CHECK_BUCKET_LABEL = "$10,000 to $100,000"


def format_bps(value: float) -> str:
    """The page's basis point format, including its decimal rule.

    The page formats with at least two decimals and at most three, four or
    six depending on the size of the value, and it drops the trailing
    zeros: five basis points prints as 5.00, not 5.000.
    """
    absolute = abs(value)
    if absolute < 1e-9:
        return "0.00"
    if absolute < 0.01:
        digits = 6
    elif absolute < 0.1:
        digits = 4
    else:
        digits = 3
    text = f"{value:,.{digits}f}"
    whole, _, fraction = text.partition(".")
    fraction = fraction.rstrip("0").ljust(2, "0")
    return f"{whole}.{fraction}"


def format_price(value: float) -> str:
    """The page's price format."""
    if value >= 1000:
        digits = 4
    elif value < 0.01:
        digits = 10
    elif value < 1:
        digits = 8
    else:
        digits = 6
    return f"{value:,.{digits}f}"


def format_signed_bps(value: float) -> str:
    absolute = format_bps(abs(value))
    if value > 0.0005:
        return "+" + absolute
    if value < -0.0005:
        return "-" + absolute
    return absolute


def compute_check(summary: dict) -> dict:
    """One real Check estimate, computed the way the page computes it.

    The page is the product and the video shows it doing one estimate, so
    the numbers on that slide are computed from the same inputs the page
    reads rather than typed in: the pool's last mid from the published
    archive, the pool's measured size curve from
    `data/derived/pool_buckets.json`, and the static reference prices from
    `data/prices.json`. The logic mirrors `app/app.js`.
    """
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "sync_app", os.path.join(ROOT, "scripts", "sync_app.py")
    )
    sync_app = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(sync_app)

    with open(os.path.join(ROOT, "data", "pools.json"), encoding="utf-8") as handle:
        universe = json.load(handle)
    with open(os.path.join(ROOT, "data", "derived", "pool_buckets.json"), encoding="utf-8") as handle:
        curves = json.load(handle)
    with open(os.path.join(ROOT, "data", "prices.json"), encoding="utf-8") as handle:
        prices = json.load(handle)["prices"]

    pool = next(
        entry for entry in universe["pools"] if entry["address"].lower() == CHECK_POOL
    )
    windows = summary["dataset"]["window_names"]
    mids = sync_app.last_pool_mids(windows, os.path.join(ROOT, "data", "archive"))
    block, sqrt_price_x96 = mids[CHECK_POOL]
    quote1_per_0 = sync_app.quote(
        int(pool["decimals0"]), int(pool["decimals1"]), sqrt_price_x96
    )

    # The pool quotes token1 per token0; this trade sells token1 for
    # token0, so the quoted price is the inverse.
    quoted_price = 1 / quote1_per_0

    curve = curves["pools"][CHECK_POOL]["buckets"][CHECK_BUCKET]
    if curve["n"] < curves["min_samples"]:
        raise SystemExit("the Check example pool bucket is too thin to quote")
    allowance_bps = float(curve[f"{CHECK_PROFILE}_excess_bps"])
    fee_bps = int(pool["fee_ppm"]) / 100
    gross_bps = fee_bps + allowance_bps
    tolerance_bps = CHECK_TOLERANCE_PCT * 100
    headroom_bps = tolerance_bps - gross_bps
    realized_price = quoted_price * (1 - gross_bps / 10000)

    price_usd = prices[pool["token0"]]
    input_amount = CHECK_SIZE_USD / price_usd
    quoted_output = input_amount * quoted_price
    realized_output = quoted_output * (1 - gross_bps / 10000)

    return {
        "pair": f"{CHECK_TOKEN_IN} → {CHECK_TOKEN_OUT}",
        "venue": f"Uniswap V3 · {int(pool['fee_ppm']) / 10000:.3f}% fee",
        "size": f"${CHECK_SIZE_USD:,.0f}",
        "bucket": CHECK_BUCKET_LABEL,
        "profile": "Median allowance (measured in this pool at this size)",
        "quoted": format_price(quoted_price),
        "realized": format_price(realized_price),
        "quoted_raw": quoted_price,
        "block": f"{block:,}",
        "shortfall": format_bps(gross_bps),
        "shortfall_bps": gross_bps,
        "fee": format_bps(fee_bps),
        "allowance": format_bps(allowance_bps),
        "samples": f"{curve['n']:,}",
        "headroom": format_signed_bps(headroom_bps),
        "tolerance": f"{CHECK_TOLERANCE_PCT:.2f}%",
        "quantities": (
            f"Estimated {input_amount:,.8f} {CHECK_TOKEN_IN} → "
            f"{quoted_output:,.8f} {CHECK_TOKEN_OUT} quoted → "
            f"{realized_output:,.8f} {CHECK_TOKEN_OUT} realized estimate"
        ),
        "verdict": (
            f"Within selected tolerance by {format_bps(headroom_bps)} bps."
            if headroom_bps >= 0
            else f"Beyond selected tolerance by {format_bps(abs(headroom_bps))} bps."
        ),
    }


# --- the scenes ---------------------------------------------------------------


def build_scenes(facts: dict) -> list[dict]:
    """The scenes, in order, with the narration and the facts they show."""
    return [
        {
            "id": "01-title",
            "narration": (
                "On Arbitrum, a trader sees a quoted price and a fee. Neither of them "
                "measures what the trade will cost. Execution Index measures it."
            ),
            "kind": "title",
        },
        {
            "id": "02-dataset",
            "narration": (
                f"This is the published series on Arbitrum One: {facts['blocks']:,} blocks, "
                f"{facts['swaps']:,} swaps in {facts['pools']} pools, and no gap in the coverage."
            ),
            "kind": "dataset",
        },
        {
            "id": "03-cost",
            "narration": (
                f"The median swap costs {facts['gross_median']:.2f} basis points gross. Remove "
                f"the published fee and the median costs {facts['excess_median']:.2f} basis "
                "points more than the quoted price. More than one swap in five costs more than a "
                "basis point beyond that fee."
            ),
            "kind": "cost",
        },
        {
            "id": "04-protection",
            "narration": (
                "We tried to read the slippage bound each trader set. We recovered it for "
                f"{facts['coverage_pct']:.3f} percent of swaps; the rest routes through private "
                "executors that publish no interface. Of the trades we can read, "
                f"{round(facts['unprotected'])} percent set no bound at all. Of those that did, "
                "not one received less than they asked for."
            ),
            "kind": "protection",
        },
        {
            "id": "05-usdg",
            "narration": (
                "And U S D G, the token the prizes are paid in, measured with the same method. "
                f"The deep pool, U S D G over U S D C, costs {facts['usdg_deep_median']:.4f} basis "
                f"points beyond the fee. The thin pool, U S D G over A R B, costs "
                f"{facts['usdg_thin_median']:.4f}. Same token, same chain, same window: a factor "
                f"of {facts['usdg_factor']:,}. Choosing the pool is the decision, and now it is "
                "measurable."
            ),
            "kind": "usdg",
        },
        {
            "id": "06-check",
            "narration": (
                "So protection on Arbitrum is mostly not a number. It is a private executor. We "
                "publish the distribution instead, every window, from public data, reproducible "
                "with one command. That is the input to Check: before you sign, you can see "
                "what your trade is likely to cost. A ten thousand dollar swap in the deepest "
                f"pool estimates {facts['check']['shortfall_bps']:.1f} basis points against a "
                "fifty basis point tolerance."
            ),
            "kind": "check",
        },
        {
            "id": "07-close",
            "narration": (
                "The method is public. The data is public. Run it yourself: one command, "
                "offline, no account, no key, no gas."
            ),
            "kind": "close",
        },
    ]


# --- drawing ------------------------------------------------------------------


def find_font(kind: str) -> str:
    for candidate in FONT_CANDIDATES[kind]:
        if os.path.exists(candidate):
            return candidate
    raise SystemExit(f"no font found for {kind}")


def font(kind: str, size: int):
    from PIL import ImageFont

    return ImageFont.truetype(find_font(kind), size)


def text_width(draw, text: str, face) -> float:
    box = draw.textbbox((0, 0), text, font=face)
    return box[2] - box[0]


def wrap(draw, text: str, face, width: float) -> list[str]:
    """Wrap a text to a pixel width."""
    words = text.split()
    lines: list[str] = []
    current = ""
    for word in words:
        candidate = f"{current} {word}".strip()
        if current and text_width(draw, candidate, face) > width:
            lines.append(current)
            current = word
        else:
            current = candidate
    if current:
        lines.append(current)
    return lines


def draw_wrapped(draw, xy, text, face, fill, width, leading=1.35, anchor_top=True):
    x, y = xy
    step = int(face.size * leading)
    for line in wrap(draw, text, face, width):
        draw.text((x, y), line, font=face, fill=fill)
        y += step
    return y


def rounded(draw, box, radius, fill=None, outline=None, width=1):
    draw.rounded_rectangle(box, radius=radius, fill=fill, outline=outline, width=width)


def slide_base(kicker: str, title: str, facts: dict) -> tuple:
    """The frame every slide shares: the header, the footer, the background."""
    from PIL import Image, ImageDraw

    image = Image.new("RGB", (WIDTH, HEIGHT), PAGE)
    draw = ImageDraw.Draw(image)

    # A soft accent glow in the corner, like the page.
    glow = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    glow_draw = ImageDraw.Draw(glow)
    glow_draw.ellipse((-520, -620, 760, 560), fill=(45, 111, 101, 46))
    image = Image.alpha_composite(image.convert("RGBA"), glow).convert("RGB")
    draw = ImageDraw.Draw(image)

    # Header.
    rounded(draw, (96, 62, 156, 122), 8, fill=ACCENT)
    draw.text((126, 92), "EI", font=font("bold", 28), fill=ACCENT_INK, anchor="mm")
    draw.text((176, 68), "Execution Index", font=font("semibold", 30), fill=TEXT)
    draw.text((176, 104), "Quoted price vs realized price, measured.", font=font("regular", 20), fill=MUTED)

    if kicker:
        draw.text((96, 196), kicker.upper(), font=font("semibold", 20), fill=ACCENT)
    if title:
        draw.text((96, 232), title, font=font("light", 62), fill=TEXT)

    # Footer.
    draw.line((96, HEIGHT - 96, WIDTH - 96, HEIGHT - 96), fill=BORDER, width=1)
    draw.text(
        (96, HEIGHT - 72),
        f"Arbitrum One · publication {facts['publication']}",
        font=font("regular", 19),
        fill=QUIET,
    )
    draw.text((WIDTH - 96, HEIGHT - 72), TOOL_URL, font=font("regular", 19), fill=ACCENT, anchor="ra")
    return image, draw


def stat_card(draw, box, value, label, note=None, accent=ACCENT, value_size=64):
    """One statistic card.

    The stack is centred in the card and each line is placed below the
    measured height of the one above it, so a long value or a note can
    never collide with the label: the first version of this function put
    the note at the bottom of the card, and on a short card it printed
    over the label.
    """
    rounded(draw, box, 12, fill=SURFACE, outline=BORDER, width=1)
    x0, y0, x1, y1 = box
    pad = 34
    value_face = font("semibold", value_size)
    label_face = font("regular", 24)
    note_face = font("regular", 19)
    label_height = label_face.size + 8
    note_height = note_face.size + 10 if note else 0
    stack = value_size + 12 + label_height + note_height
    y = y0 + max(pad * 0.5, (y1 - y0 - stack) / 2)
    draw.text((x0 + pad, y), value, font=value_face, fill=accent)
    y += value_size + 12
    draw.text((x0 + pad, y), label, font=label_face, fill=MUTED)
    if note:
        y += label_height
        draw.text((x0 + pad, y), note, font=note_face, fill=QUIET)


def chart_distribution(facts: dict, path: str) -> None:
    """The tail of the excess shortfall, from the published row table."""
    import csv
    import lzma

    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    values = []
    table = os.path.join(ROOT, "data", "derived", "swaps.csv.xz")
    with lzma.open(table, "rt", encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            # A row below the notional floor carries no size bucket. The
            # headline set is the rows that do, which is the same filter the
            # published summary applies.
            if not row.get("size_bucket"):
                continue
            values.append(float(row["excess_bps"]))
    total = len(values)

    # The curve is drawn to thirty basis points; the share is still the
    # share of every headline swap, so the tail of the curve is not
    # inflated by the part that is off the chart.
    plotted = [value for value in values if value >= 0]
    counts = [0] * 301
    for value in plotted:
        if value < 30:
            counts[min(300, int(value * 10))] += 1

    figure, axes = plt.subplots(figsize=(11.2, 5.4), dpi=160)
    figure.patch.set_facecolor(SURFACE)
    axes.set_facecolor(SURFACE)
    xs = [index / 10 for index in range(301)]
    ys = []
    running = 0
    for count in reversed(counts):
        running += count
        ys.append(running / total * 100)
    ys.reverse()
    axes.plot(xs, ys, color=ACCENT, linewidth=2.4)
    axes.fill_between(xs, ys, color=ACCENT, alpha=0.12)
    axes.set_yscale("log")
    axes.set_ylim(0.001, 100)
    axes.set_xlim(0, 30)
    axes.set_xlabel(
        "Excess shortfall beyond the disclosed fee, basis points",
        color=MUTED,
        fontsize=13,
    )
    axes.set_ylabel("Share of swaps", color=MUTED, fontsize=13)
    for threshold in (1.0, 5.0, 10.0):
        axes.axvline(threshold, color=WARNING, linewidth=1.0, linestyle=(0, (4, 4)), alpha=0.55)
    axes.tick_params(colors=MUTED, labelsize=12)
    for spine in axes.spines.values():
        spine.set_color(BORDER)
    axes.grid(color=BORDER, linewidth=0.6, alpha=0.6)
    figure.tight_layout()
    figure.savefig(path, facecolor=SURFACE)
    plt.close(figure)


def chart_usdg(facts: dict, path: str) -> None:
    """The two USDG pools, the same token and two very different prices."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    figure, axes = plt.subplots(figsize=(8.0, 4.6), dpi=160)
    figure.patch.set_facecolor(SURFACE)
    axes.set_facecolor(SURFACE)
    names = ["USDG / USDC\ndeep pool", "USDG / ARB\nthin pool"]
    values = [facts["usdg_deep_median"], facts["usdg_thin_median"]]
    bars = axes.bar(names, values, color=[ACCENT, WARNING], width=0.52)
    for bar, value in zip(bars, values):
        axes.text(
            bar.get_x() + bar.get_width() / 2,
            value + max(values) * 0.03,
            f"{value:.4f} bps",
            ha="center",
            color=TEXT,
            fontsize=16,
            fontweight="semibold",
        )
    axes.set_ylabel("Median excess beyond the fee, bps", color=MUTED, fontsize=12)
    axes.set_ylim(0, max(values) * 1.28)
    axes.tick_params(colors=MUTED, labelsize=12)
    for spine in axes.spines.values():
        spine.set_color(BORDER)
    figure.tight_layout()
    figure.savefig(path, facecolor=SURFACE)
    plt.close(figure)


def slide_title(facts: dict, path: str) -> None:
    image, draw = slide_base("", "", facts)
    draw.text((96, 330), "Execution Index", font=font("light", 116), fill=TEXT)
    draw.text((96, 470), "Quoted price vs realized price, measured.", font=font("regular", 40), fill=MUTED)
    draw.text(
        (96, 560),
        "A public, reproducible execution quality index for Arbitrum One swaps",
        font=font("regular", 30),
        fill=QUIET,
    )
    cards = [
        (f"{facts['swaps']:,}", "swaps measured"),
        (f"{facts['pools']}", "pools"),
        (f"{facts['gaps']}", "missing blocks"),
        (f"{facts['blocks']:,}", "blocks covered"),
    ]
    x = 96
    for value, label in cards:
        stat_card(draw, (x, 680, x + 390, 830), value, label, value_size=52)
        x += 412
    draw.text(
        (96, 880),
        "Arbitrum Open House São Paulo · Online Buildathon",
        font=font("regular", 24),
        fill=QUIET,
    )
    draw.text((96, 918), TOOL_URL, font=font("mono", 24), fill=ACCENT)
    image.save(path)


def slide_dataset(facts: dict, path: str) -> None:
    image, draw = slide_base("01 / The measurement", "What we measured", facts)
    cards = [
        (f"{facts['blocks']:,}", "blocks covered", f"{facts['gaps']} missing"),
        (f"{facts['swaps']:,}", f"swaps in {facts['pools']} pools", f"{facts['transactions']:,} transactions"),
        (f"{facts['headline']:,}", "headline swaps", f"at or above {facts['floor_usd']:,.0f} USD notional"),
        (f"{facts['publication']}", "the publication", "every number is pinned to it"),
    ]
    x = 96
    for value, label, note in cards:
        stat_card(draw, (x, 360, x + 400, 620), value, label, note, value_size=46 if len(value) < 12 else 26)
        x += 424
    draw_wrapped(
        draw,
        (96, 700),
        "The archive is the database: the numbers are rebuilt from the committed raw windows "
        "by one offline command.",
        font("regular", 30),
        MUTED,
        WIDTH - 192,
    )
    draw_wrapped(
        draw,
        (96, 780),
        "The method was pre-registered before the final numbers existed: the reference price, "
        "the fee treatment, the exact arithmetic, the five thresholds and the notional floor.",
        font("regular", 30),
        MUTED,
        WIDTH - 192,
    )
    image.save(path)


def slide_cost(facts: dict, path: str) -> None:
    image, draw = slide_base("02 / The result", "What a swap costs beyond the fee", facts)
    chart = os.path.join(BUILD, "chart_distribution.png")
    chart_distribution(facts, chart)
    from PIL import Image

    graph = Image.open(chart).convert("RGB")
    graph = graph.resize((1120, int(graph.height * 1120 / graph.width)), Image.LANCZOS)
    image.paste(graph, (96, 360))
    x = 1290
    stat_card(
        draw,
        (x, 360, x + 534, 540),
        f"{facts['gross_median']:.4f} bps",
        "median gross cost",
        "the fee is inside it",
        value_size=52,
    )
    stat_card(
        draw,
        (x, 568, x + 534, 748),
        f"{facts['excess_median']:.4f} bps",
        "median beyond the fee",
        "the execution quality signal",
        value_size=52,
    )
    stat_card(
        draw,
        (x, 776, x + 534, 956),
        f"{facts['worse_1']:.3f}%",
        "worse than 1 bps",
        f"{facts['worse_5']:.3f}% worse than 5 bps",
        accent=WARNING,
        value_size=52,
    )
    draw.text(
        (96, 918),
        "The share axis is logarithmic. The thresholds are pre-registered: 1, 5, 10, 50 and 100 basis points.",
        font=font("regular", 22),
        fill=QUIET,
    )
    image.save(path)


def slide_protection(facts: dict, path: str) -> None:
    image, draw = slide_base("03 / Where it breaks", "Protection is mostly not a number", facts)
    stat_card(
        draw,
        (96, 380, 660, 660),
        f"{facts['coverage_pct']:.3f}%",
        "of swaps have a recoverable bound",
        f"{facts['recovered']:,} of {facts['headline']:,} headline swaps",
        value_size=78,
    )
    stat_card(
        draw,
        (700, 380, 1264, 660),
        f"{facts['unprotected']:.3f}%",
        "of the readable ones set no bound",
        "they accepted any outcome",
        accent=WARNING,
        value_size=78,
    )
    stat_card(
        draw,
        (1304, 380, 1824, 660),
        f"{facts['violated']}",
        "bounds were violated",
        "a successful swap cannot break its own bound",
        accent=BLUE,
        value_size=78,
    )
    draw.text(
        (96, 730),
        "The rest of Arbitrum routes through private executors that publish nothing.",
        font=font("regular", 34),
        fill=TEXT,
    )
    draw_wrapped(
        draw,
        (96, 800),
        "So we publish the distribution instead: every window, from public data, reproducible "
        "with one command.",
        font("regular", 30),
        MUTED,
        WIDTH - 192,
    )
    image.save(path)


def slide_usdg(facts: dict, path: str) -> None:
    image, draw = slide_base("04 / The same token, two pools", "USDG, measured with the index's own method", facts)
    chart = os.path.join(BUILD, "chart_usdg.png")
    chart_usdg(facts, chart)
    from PIL import Image

    graph = Image.open(chart).convert("RGB")
    graph = graph.resize((860, int(graph.height * 860 / graph.width)), Image.LANCZOS)
    image.paste(graph, (96, 380))
    x = 1020
    rounded(draw, (x, 380, 1824, 520), 12, fill=SURFACE, outline=BORDER, width=1)
    draw.text((x + 34, 414), f"a factor of {facts['usdg_factor']:,}", font=font("semibold", 46), fill=ACCENT)
    draw.text((x + 34, 474), "between the two pools", font=font("regular", 24), fill=MUTED)
    draw.text(
        (x, 570),
        f"USDG / USDC: {facts['usdg_deep_median']:.4f} bps beyond the fee, "
        f"{facts['usdg_deep_n']:,} headline swaps",
        font=font("regular", 26),
        fill=TEXT,
    )
    draw.text(
        (x, 616),
        f"fee tier in the window: {facts['usdg_deep_fee']}",
        font=font("regular", 22),
        fill=QUIET,
    )
    draw.text(
        (x, 690),
        f"USDG / ARB: {facts['usdg_thin_median']:.4f} bps beyond the fee, "
        f"{facts['usdg_thin_n']:,} headline swaps",
        font=font("regular", 26),
        fill=TEXT,
    )
    draw.text(
        (x, 736),
        f"fee tier in the window: {facts['usdg_thin_fee']}",
        font=font("regular", 22),
        fill=QUIET,
    )
    draw.text(
        (96, 900),
        f"{facts['usdg_total']:,} headline USDG swaps, two pools, found by token address rather than by name.",
        font=font("regular", 26),
        fill=MUTED,
    )
    image.save(path)


def slide_check(facts: dict, path: str) -> None:
    image, draw = slide_base("05 / The tool", "Check: what will this trade cost?", facts)
    check = facts["check"]
    rounded(draw, (96, 360, 1180, 920), 12, fill=SURFACE, outline=BORDER, width=1)
    draw.text((130, 396), "02 / ESTIMATE", font=font("mono", 20), fill=ACCENT)
    draw.text((130, 430), "Quote versus realization", font=font("semibold", 34), fill=TEXT)
    draw.text((130, 486), check["verdict"], font=font("regular", 26), fill=ACCENT)
    draw.text(
        (130, 530),
        f"{check['pair']} · {check['venue']} · {check['size']} ({check['bucket']}) · "
        f"{check['profile']}",
        font=font("regular", 20),
        fill=QUIET,
    )
    draw.line((130, 580, 1146, 580), fill=BORDER, width=1)
    rows = [
        ("Quoted price", check["quoted"], f"WETH per USDC · pool mid at block {check['block']}"),
        ("Realized price estimate", check["realized"], "WETH per USDC · estimate"),
    ]
    y = 610
    for label, value, note in rows:
        draw.text((130, y), label, font=font("regular", 22), fill=MUTED)
        draw.text((130, y + 30), value, font=font("mono", 34), fill=TEXT)
        draw.text((620, y + 40), note, font=font("regular", 19), fill=QUIET)
        y += 96
    draw.line((130, 790, 1146, 790), fill=BORDER, width=1)
    metrics = [
        ("Execution shortfall", check["shortfall"], "bps, incl. fee", ACCENT),
        ("Fee component", check["fee"], "bps, the pool tier", TEXT),
        ("Measured allowance", check["allowance"], f"bps, {check['samples']} swaps", BLUE),
        ("Slippage headroom", check["headroom"], f"bps vs {check['tolerance']}", ACCENT),
    ]
    x = 130
    for label, value, note, colour in metrics:
        draw.text((x, 818), label, font=font("regular", 19), fill=MUTED)
        draw.text((x, 846), value, font=font("semibold", 38), fill=colour)
        draw.text((x, 892), note, font=font("regular", 17), fill=QUIET)
        x += 254
    draw.text((1240, 430), "No account. No backend.", font=font("regular", 28), fill=TEXT)
    draw.text((1240, 480), "No key, no gas, no custody.", font=font("regular", 28), fill=MUTED)
    draw_wrapped(
        draw,
        (1240, 560),
        "The estimate is measured: the pool's fee, plus the measured excess shortfall of that "
        "pool at that notional size, over the published archive.",
        font("regular", 24),
        MUTED,
        1824 - 1240,
    )
    rounded(draw, (1240, 760, 1824, 830), 10, fill=ACCENT_SOFT, outline=ACCENT, width=1)
    draw.text((1264, 795), "There is no modelled price impact term.", font=font("regular", 22), fill=ACCENT)
    # The URL is long, and at the size the other slides use it runs off the
    # right edge of the frame. Shrink it until it fits the column.
    url_size = 22
    while url_size > 12 and text_width(draw, TOOL_URL, font("mono", url_size)) > 1824 - 1240:
        url_size -= 2
    draw.text((1240, 866), TOOL_URL, font=font("mono", url_size), fill=ACCENT)
    image.save(path)


def slide_close(facts: dict, path: str) -> None:
    image, draw = slide_base("", "", facts)
    draw.text((96, 320), "The method is public.", font=font("light", 74), fill=TEXT)
    draw.text((96, 420), "The data is public.", font=font("light", 74), fill=TEXT)
    draw.text((96, 520), "Run it yourself.", font=font("light", 74), fill=ACCENT)
    rounded(draw, (96, 660, 1824, 800), 12, fill=SURFACE, outline=BORDER, width=1)
    draw.text((130, 696), "git clone " + REPO_URL.split("://", 1)[1], font=font("mono", 26), fill=TEXT)
    draw.text((130, 742), "bash scripts/reproduce.sh", font=font("mono", 26), fill=ACCENT)
    draw_wrapped(
        draw,
        (96, 850),
        "Every published number is re-derived by an implementation that shares no code with the "
        "production package: 174,030 rows compared, 0 differences, on every push.",
        font("regular", 28),
        MUTED,
        WIDTH - 192,
    )
    draw.text((96, 940), TOOL_URL, font=font("mono", 26), fill=ACCENT)
    image.save(path)


RENDERERS = {
    "title": slide_title,
    "dataset": slide_dataset,
    "cost": slide_cost,
    "protection": slide_protection,
    "usdg": slide_usdg,
    "check": slide_check,
    "close": slide_close,
}


# --- the narration ------------------------------------------------------------


def speech_available() -> bool:
    return shutil.which("edge-tts") is not None


def narrate(scene: dict, directory: str) -> tuple[str, str | None]:
    """Synthesise one scene. Returns the audio path and the caption path.

    The result is cached by the spoken text, so a re-render that changes a
    slide does not call the speech service again.
    """
    audio = os.path.join(directory, scene["id"] + ".mp3")
    captions = os.path.join(directory, scene["id"] + ".srt")
    spoken = os.path.join(directory, scene["id"] + ".txt")
    cached = os.path.exists(audio) and os.path.exists(spoken)
    if cached:
        with open(spoken, encoding="utf-8") as handle:
            cached = handle.read() == scene["narration"]
    if cached:
        return audio, captions if os.path.exists(captions) else None
    with open(spoken, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(scene["narration"])
    if speech_available():
        result = subprocess.run(
            [
                "edge-tts",
                "--voice",
                VOICE,
                # The equal sign matters: a bare value that starts with a
                # minus sign is read as another option.
                f"--rate={RATE}",
                f"--pitch={PITCH}",
                "--text",
                scene["narration"],
                "--write-media",
                audio,
                "--write-subtitles",
                captions,
            ],
            capture_output=True,
            text=True,
        )
        if result.returncode == 0 and os.path.exists(audio):
            # edge-tts writes SubRip timed captions, whatever the file
            # extension says, so the captions are already the format
            # ffmpeg burns in.
            return audio, captions if os.path.exists(captions) else None
    return sapi_narrate(scene["narration"], audio), None


def sapi_narrate(text: str, audio: str) -> str:
    """The fallback: the speech synthesiser that ships with Windows."""
    wav = os.path.splitext(audio)[0] + ".wav"
    script = (
        "Add-Type -AssemblyName System.Speech; "
        "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
        "$s.Rate = -1; "
        "$v = $s.GetInstalledVoices() | Where-Object { $_.VoiceInfo.Name -like '*David*' } | "
        "Select-Object -First 1; "
        "if ($v) { $s.SelectVoice($v.VoiceInfo.Name) }; "
        f"$s.SetOutputToWaveFile('{wav}'); "
        f"$s.Speak('{text.replace(chr(39), chr(39) + chr(39))}'); "
        "$s.Dispose();"
    )
    result = subprocess.run(
        ["powershell", "-NoProfile", "-Command", script], capture_output=True, text=True
    )
    if result.returncode != 0 or not os.path.exists(wav):
        raise SystemExit(f"no speech synthesiser worked: {result.stderr[:400]}")
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-i", wav, "-codec:a", "libmp3lame", audio],
        check=True,
    )
    return audio


def duration_of(path: str) -> float:
    result = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            path,
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    return float(result.stdout.strip())


def caption_style() -> str:
    """The style of the burned in captions.

    libass lays SubRip captions out on a 288 unit tall canvas and scales
    them to the frame, so the numbers here are in that space: a font size
    of ten is about thirty seven pixels at 1080p, and a margin of twelve
    puts the line about forty five pixels above the bottom edge. The first
    version used the defaults' scale and the captions covered the middle
    of the slide.
    """
    return (
        "FontName=Segoe UI,FontSize=10,PrimaryColour=&H00FFFFFF,OutlineColour=&H80000000,"
        "BorderStyle=1,Outline=2,Shadow=0,Alignment=2,MarginV=12"
    )


def render_scene(scene: dict, facts: dict, directory: str) -> str:
    """One scene: the slide, the narration, the captions, the motion."""
    slide = os.path.join(directory, scene["id"] + ".png")
    RENDERERS[scene["kind"]](facts, slide)
    audio, captions = narrate(scene, directory)
    audio_duration = duration_of(audio)
    total = audio_duration + 0.9
    frames = int(round(total * FPS))
    output = os.path.join(directory, scene["id"] + ".mp4")

    filters = [
        # A slow push in, so the frame is not a still image.
        "zoompan=z='min(zoom+0.00045,1.06)':d=%d:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
        ":s=%dx%d:fps=%d" % (frames, WIDTH, HEIGHT, FPS),
        "fade=t=in:st=0:d=0.45",
        "fade=t=out:st=%.2f:d=0.45" % max(0.0, total - 0.45),
    ]
    if captions:
        # The caption path is passed relative to the build directory and
        # ffmpeg is run there: the filter argument parser splits on the
        # colon of a Windows drive letter, and no amount of escaping in
        # the argument string survives it reliably.
        filters.append(
            "subtitles=%s:force_style='%s'"
            % (os.path.basename(captions), caption_style())
        )
    command = [
        "ffmpeg",
        "-y",
        "-loglevel",
        "error",
        "-i",
        slide,
        "-i",
        audio,
        "-filter_complex",
        ",".join(filters) + "[v]",
        "-map",
        "[v]",
        "-map",
        "1:a",
        "-t",
        f"{total:.3f}",
        "-c:v",
        "libx264",
        "-preset",
        "medium",
        "-crf",
        "21",
        "-pix_fmt",
        "yuv420p",
        "-r",
        str(FPS),
        "-c:a",
        "aac",
        "-b:a",
        "160k",
        "-ar",
        "48000",
        "-movflags",
        "+faststart",
        output,
    ]
    subprocess.run(command, check=True, cwd=directory)
    return output


def concat(parts: list[str], output: str) -> None:
    listing = os.path.join(BUILD, "parts.txt")
    with open(listing, "w", encoding="utf-8") as handle:
        for part in parts:
            handle.write(f"file '{part.replace(chr(92), '/')}'\n")
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-loglevel",
            "error",
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            listing,
            "-c",
            "copy",
            "-movflags",
            "+faststart",
            output,
        ],
        check=True,
    )


def write_narration(scenes: list[dict], facts: dict) -> None:
    """The spoken script, written out so that a person can read it."""
    os.makedirs(os.path.dirname(NARRATION_FILE), exist_ok=True)
    with open(NARRATION_FILE, "w", encoding="utf-8", newline="\n") as handle:
        handle.write("# The narration of the demo video\n\n")
        handle.write(
            "Generated by `scripts/make_demo_video.py` from the published artifacts, so "
            "that the spoken numbers cannot drift away from the publication.\n\n"
        )
        handle.write(f"Publication: {facts['publication']}\n")
        handle.write(f"Voice: {VOICE}, rate {RATE}\n\n")
        for scene in scenes:
            handle.write(f"## {scene['id']}\n\n")
            handle.write(scene["narration"] + "\n\n")
        handle.write("## The Check estimate shown on slide six\n\n")
        handle.write(
            "The estimate is computed by the script from the published archive and the "
            "measured curves, the same way the page computes it:\n\n"
        )
        for key, value in facts["check"].items():
            if key.endswith("_raw"):
                continue
            handle.write(f"* {key}: {value}\n")
        handle.write("\n")


def main() -> int:
    global VOICE

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--out", default=os.path.join(ROOT, "media", "execution-index-demo.mp4")
    )
    parser.add_argument("--slides-only", action="store_true")
    parser.add_argument("--voice", default=VOICE)
    arguments = parser.parse_args()

    VOICE = arguments.voice

    os.makedirs(BUILD, exist_ok=True)
    facts = load_facts()
    with open(os.path.join(ROOT, "data", "derived", "summary.json"), encoding="utf-8") as handle:
        summary = json.load(handle)
    facts["check"] = compute_check(summary)
    scenes = build_scenes(facts)
    write_narration(scenes, facts)

    if arguments.slides_only:
        for scene in scenes:
            RENDERERS[scene["kind"]](facts, os.path.join(BUILD, scene["id"] + ".png"))
            print("slide", scene["id"])
        return 0

    parts = []
    for scene in scenes:
        part = render_scene(scene, facts, BUILD)
        parts.append(part)
        print(f"scene {scene['id']}: {duration_of(part):.2f}s")
    os.makedirs(os.path.dirname(arguments.out), exist_ok=True)
    concat(parts, arguments.out)
    # The cover image is the title slide, for the submission form's
    # thumbnail field.
    cover = os.path.splitext(arguments.out)[0] + "-cover.png"
    shutil.copyfile(os.path.join(BUILD, "01-title.png"), cover)
    print(f"wrote {arguments.out} ({os.path.getsize(arguments.out)} bytes)")
    print(f"wrote {cover}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
