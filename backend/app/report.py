"""One-page PDF summary report of a stored prediction (WF10, Premium).

The report is drawn from the stored response snapshot only, so it always matches what the user saw and
saved: same estimate, range, factors, future prices, scenario and model versions.
"""

from __future__ import annotations

import io
from datetime import datetime

from reportlab.graphics.shapes import Circle, Drawing, Line, Polygon, PolyLine, String
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (
    KeepTogether,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

INK = colors.HexColor("#201f20")
INK2 = colors.HexColor("#494949")
LINE = colors.HexColor("#e0e0df")
WASH = colors.HexColor("#f7f6f6")
BLUE = colors.HexColor("#2e5bff")
IRIS_SOFT = colors.HexColor("#c9ceff")
ALT = colors.HexColor("#f2552e")
ALT_SOFT = colors.HexColor("#ffc9b8")
SUN = colors.HexColor("#ffee52")
# good and bad signs: green adds to the price (or did better), red takes it down (or did worse)
GOOD = colors.HexColor("#1b8049")
GOOD_SOFT = colors.HexColor("#e1f4e8")
BAD = colors.HexColor("#c8372a")
BAD_SOFT = colors.HexColor("#fde4df")

S = {
    "h1": ParagraphStyle("h1", fontName="Helvetica-Bold", fontSize=17, leading=21, textColor=INK),
    "h2": ParagraphStyle(
        "h2", fontName="Helvetica-Bold", fontSize=10.5, leading=14, textColor=INK, spaceBefore=8, spaceAfter=3
    ),
    "body": ParagraphStyle("body", fontName="Helvetica", fontSize=8.6, leading=11.4, textColor=INK2, alignment=TA_LEFT),
    "small": ParagraphStyle("small", fontName="Helvetica", fontSize=7.4, leading=9.6, textColor=INK2),
    "big": ParagraphStyle("big", fontName="Helvetica-Bold", fontSize=24, leading=27, textColor=INK),
    "label": ParagraphStyle("label", fontName="Helvetica", fontSize=8, leading=10, textColor=INK2),
    "cell": ParagraphStyle("cell", fontName="Helvetica", fontSize=8.2, leading=10.2, textColor=INK),
    "help": ParagraphStyle("help", fontName="Helvetica", fontSize=6.8, leading=8.4, textColor=INK2),
    "lead": ParagraphStyle("lead", fontName="Helvetica", fontSize=9.6, leading=13.2, textColor=INK),
    "num": ParagraphStyle("num", fontName="Helvetica-Bold", fontSize=8.4, leading=10.2, textColor=INK, alignment=2),
}

# One-line meaning of each factor, printed under its name (the website shows a longer version on hover).
FACTOR_HELP = {
    "Remaining lease": "Years left on the 99-year lease. Less lease, lower price.",
    "Floor area": "Size of the flat. Bigger flats cost more.",
    "Flat type": "Number of rooms, compared with flats of the same size.",
    "Flat model": "The HDB design. Some are more sought after.",
    "Storey level": "Higher floors usually sell for more.",
    "Town": "Towns nearer the city or amenities cost more.",
    "Exact location within the town": "Some parts of a town are more popular.",
    "Distance to nearest MRT station": "Flats nearer an MRT usually sell for more.",
    "Distance to the city centre": "Closer to Raffles Place usually costs more.",
    "Distance to nearest shopping mall": "Being near a mall adds convenience.",
    "Primary schools nearby": "Families pay more to live near schools.",
    "All other features": "Everything else, combined.",
    "market": "Where HDB prices as a whole are heading.",
    "ageing": "One year less of lease each year lowers the value.",
    "new_mrt": "A new station nearby adds about 2.1% once it opens.",
    "details": "Renovations and fittings lose value as they age.",
    "gdp": "Faster economic growth raises incomes and prices.",
    "cpi": "General price rises lift property prices too.",
    "pop": "More people means more demand for homes.",
    "rate": "Higher mortgage rates hold prices back.",
    "supply": "More new HDB flats hold resale prices back.",
    "cool": "Stamp duties and loan limits slow price rises.",
    "trend": "Prices move back in line with incomes over time.",
}


def money(n: float) -> str:
    return "S$" + f"{round(n):,}"


def money_k(n: float) -> str:
    return "S$" + f"{round(n / 1000):,}k"


def signed(n: float) -> str:
    return ("+" if n >= 0 else "-") + money(abs(n))


def title_case(s: str) -> str:
    return " ".join(w.capitalize() for w in s.split())


def flat_label(t: str) -> str:
    return title_case(t).replace(" Room", "-room")


def storey_label(r: str) -> str:
    a, b = r.split(" TO ")
    return f"{int(a)} to {int(b)}"


def _chart(today: float, futures: list[dict], width: float, height: float) -> Drawing:
    """Today's estimate and each scenario's predicted prices with their 90% range."""
    d = Drawing(width, height)
    left, right, top, bottom = 46, 70, 8, 20
    series = []
    for i, f in enumerate(futures[:2]):
        pts = [h for h in f["horizons"] if h.get("available")]
        series.append((f["scenario_name"], pts, BLUE if i == 0 else ALT, IRIS_SOFT if i == 0 else ALT_SOFT))
    vals = [today] + [v for _, pts, _, _ in series for h in pts for v in (h["lower_bound"], h["upper_bound"])]
    lo, hi = min(vals), max(vals)
    step = next((s for s in (25_000, 50_000, 100_000, 200_000, 250_000, 500_000) if (hi - lo) / s <= 5), 1_000_000)
    lo, hi = (lo // step) * step, -(-hi // step) * step
    X = lambda y: left + y / 10 * (width - left - right)  # noqa: E731
    Y = lambda v: bottom + (v - lo) / (hi - lo) * (height - top - bottom)  # noqa: E731
    v = lo
    while v <= hi + 1:
        d.add(Line(left, Y(v), width - right, Y(v), strokeColor=LINE, strokeWidth=0.6))
        d.add(
            String(left - 5, Y(v) - 3, money_k(v), fontName="Helvetica", fontSize=7, fillColor=INK2, textAnchor="end")
        )
        v += step
    for x, lab in ((0, "Today"), (1, "1 yr"), (3, "3 yrs"), (5, "5 yrs"), (10, "10 yrs")):
        d.add(String(X(x), 5, lab, fontName="Helvetica", fontSize=7, fillColor=INK2, textAnchor="middle"))
    for _, pts, _, soft in series:
        if not pts:
            continue
        upper = [(X(0), Y(today))] + [(X(h["years"]), Y(h["upper_bound"])) for h in pts]
        lower = [(X(h["years"]), Y(h["lower_bound"])) for h in reversed(pts)]
        flat = [c for p in upper + lower for c in p]
        d.add(Polygon(flat, fillColor=colors.Color(soft.red, soft.green, soft.blue, alpha=0.4), strokeColor=None))
    label_y: list[float] = []
    for name, pts, col, _ in series:
        if not pts:
            continue
        line = [(X(0), Y(today))] + [(X(h["years"]), Y(h["predicted_price"])) for h in pts]
        d.add(PolyLine([c for p in line for c in p], strokeColor=col, strokeWidth=1.8, strokeDashArray=[4, 3]))
        for h in pts:
            d.add(
                Circle(
                    X(h["years"]),
                    Y(h["predicted_price"]),
                    2.6,
                    fillColor=col,
                    strokeColor=colors.white,
                    strokeWidth=0.8,
                )
            )
        last = pts[-1]
        y = Y(last["predicted_price"]) - 3
        for other_y in label_y:  # move a label that would overlap the one before it
            if abs(y - other_y) < 10:
                y = other_y - 10 if y <= other_y else other_y + 10
        label_y.append(y)
        d.add(
            String(
                X(last["years"]) + 6,
                y,
                name,
                fontName="Helvetica-Bold",
                fontSize=7.5,
                fillColor=col,
            )
        )
    d.add(Circle(X(0), Y(today), 3.2, fillColor=INK, strokeColor=colors.white, strokeWidth=0.8))
    d.add(Line(left, bottom, width - right, bottom, strokeColor=INK, strokeWidth=0.8))
    return d


def _table(rows: list[list], widths: list[float], header: bool = True, right_cols: tuple[int, ...] = ()) -> Table:
    data = [[Paragraph(str(c), S["cell"]) if isinstance(c, str) else c for c in r] for r in rows]
    t = Table(data, colWidths=widths, hAlign="LEFT")
    style = [
        ("FONT", (0, 0), (-1, -1), "Helvetica", 8.2),
        ("LINEBELOW", (0, 0), (-1, -1), 0.4, LINE),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 2.5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
    ]
    if header:
        style += [("BACKGROUND", (0, 0), (-1, 0), WASH), ("LINEBELOW", (0, 0), (-1, 0), 0.8, INK)]
    for c in right_cols:
        style.append(("ALIGN", (c, 0), (c, -1), "RIGHT"))
    t.setStyle(TableStyle(style))
    return t


def _hex(c) -> str:
    return "#" + c.hexval()[2:]


def coloured(n: float, text: str) -> str:
    """Text in green for a rise, red for a fall."""
    return f'<font color="{_hex(GOOD if n >= 0 else BAD)}">{text}</font>'


def pct_change(new: float, old: float) -> float:
    return (new / old - 1) * 100


def _bar(value: float, biggest: float, width: float) -> Drawing:
    """A bar from the centre line: green to the right for a rise, red to the left for a fall."""
    d = Drawing(width, 9)
    mid = width / 2
    d.add(Line(0, 4.5, width, 4.5, strokeColor=LINE, strokeWidth=3))
    length = (abs(value) / biggest) * (mid - 1) if biggest else 0
    if length >= 0.5:
        x = mid if value >= 0 else mid - length
        d.add(
            Polygon([x, 2, x + length, 2, x + length, 7, x, 7], fillColor=GOOD if value >= 0 else BAD, strokeColor=None)
        )
    d.add(Line(mid, 0, mid, 9, strokeColor=INK, strokeWidth=0.8))
    return d


def _steps(title: str, start: tuple[str, float], items: list[dict], end: tuple[str, float], width: float) -> Table:
    """A running total: start value, each change with its bar and colour, then the result."""
    items = [f for f in items if abs(f["effect_sgd"]) >= 500]  # leave out changes that round to nothing
    biggest = max([abs(f["effect_sgd"]) for f in items] + [1])
    wn, wb, wv = width * 0.52, width * 0.24, width * 0.24
    rows = [[Paragraph(f"<b>{title}</b>", S["cell"]), "", ""]]
    rows.append([Paragraph(start[0], S["cell"]), "", Paragraph(money(start[1]), S["num"])])
    for f in items:
        helptext = FACTOR_HELP.get(f.get("key", "")) or FACTOR_HELP.get(f["name"], "")
        name = Paragraph(
            f["name"] + (f'<br/><font size="6.8" color="{_hex(INK2)}">{helptext}</font>' if helptext else ""), S["cell"]
        )
        amount = Paragraph(coloured(f["effect_sgd"], signed(round(f["effect_sgd"], -3))), S["num"])
        rows.append([name, _bar(f["effect_sgd"], biggest, wb - 8), amount])
    rows.append([Paragraph(f"<b>{end[0]}</b>", S["cell"]), "", Paragraph(money(end[1]), S["num"])])
    t = Table(rows, colWidths=[wn, wb, wv], hAlign="LEFT")
    t.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LINEBELOW", (0, 1), (-1, -2), 0.4, LINE),
                ("LINEABOVE", (0, -1), (-1, -1), 0.9, INK),
                ("BACKGROUND", (0, -1), (-1, -1), WASH),
                ("TOPPADDING", (0, 0), (-1, -1), 2.2),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 2.2),
                ("LEFTPADDING", (0, 0), (-1, -1), 3),
                ("RIGHTPADDING", (0, 0), (-1, -1), 3),
                ("SPAN", (0, 0), (-1, 0)),
            ]
        )
    )
    return t


def _today_factors(snap: dict) -> list[dict]:
    """The five biggest factors, plus everything else in one line, then the user's extra details, so the list adds up
    to the estimate shown."""
    top = snap["factors"][:5]
    rest = sum(f["effect_sgd"] for f in snap["factors"][5:])
    out = top + ([{"name": "All other features", "effect_sgd": rest}] if abs(rest) >= 500 else [])
    d = snap.get("details")
    if d:
        for it in d["items"]:
            what = f"{it['quantity']} {it['unit_label']}" if it.get("unit_label") else it["option"]
            out.append({"name": f"Your detail: {it['category']} ({what})", "effect_sgd": it["effect_sgd"]})
        if d.get("capped"):
            out.append(
                {
                    "name": f"Limit on extra details (at most {d['cap_pct']:g}%)",
                    "effect_sgd": d["total_sgd"] - sum(it["effect_sgd"] for it in d["items"]),
                }
            )
    return out


def _future_steps(h: dict) -> list[dict]:
    out = []
    for b in h["breakdown"]:
        if b["key"] == "market":
            b = {**b, "name": f"Market growth ({h['market_change_pct']:+.1f}% for HDB flats)"}
        elif b["key"] == "ageing":
            b = {**b, "name": f"Shorter lease ({int(h['remaining_lease_years'])} years left by then)"}
        out.append(b)
    return out


def build_report(snap: dict, owner_name: str | None) -> bytes:
    u = snap["inputs_used"]
    today = snap["estimated_price"]
    base = snap["future"][0]
    other = snap["future"][1] if len(snap["future"]) > 1 else None
    m = snap["model"]
    bt = m["outlook"]["backtest"]
    buf = io.BytesIO()
    W = A4[0] - 32 * mm
    created = datetime.fromisoformat(snap["created_at"])

    def frame(canvas, doc):
        canvas.saveState()
        canvas.setFillColor(SUN)
        canvas.rect(0, A4[1] - 14 * mm, A4[0], 14 * mm, stroke=0, fill=1)
        canvas.setFillColor(INK)
        canvas.setFont("Helvetica-Bold", 11)
        canvas.drawString(16 * mm, A4[1] - 9 * mm, "property insights")
        canvas.setFont("Helvetica", 8)
        canvas.drawRightString(A4[0] - 16 * mm, A4[1] - 9 * mm, "Summary report")
        canvas.setFillColor(INK2)
        canvas.setFont("Helvetica", 6.8)
        canvas.drawString(
            16 * mm,
            9 * mm,
            f"Prediction {snap.get('prediction_id', '')}  |  valuation model {m['model_id']}  |  "
            f"market outlook {m['outlook']['model_id']}  |  scenarios {m['outlook']['scenario_version']}",
        )
        canvas.drawRightString(A4[0] - 16 * mm, 9 * mm, f"Page {doc.page}")
        canvas.restoreState()

    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=16 * mm,
        rightMargin=16 * mm,
        topMargin=20 * mm,
        bottomMargin=15 * mm,
        title=f"Property Insights report: {title_case(u['address'])}",
        author="Property Insights",
    )
    story = []
    addr = title_case(u["address"]) + (f", Singapore {u['postal_code']}" if u.get("postal_code") else "")
    story.append(Paragraph(addr, S["h1"]))
    spec = (
        f"{flat_label(u['flat_type'])}, {u['floor_area_sqm']:g} sqm, storey {storey_label(u['storey_range'])}, "
        f"{u['flat_model']}, {title_case(u.get('town') or '')}. Lease from {u['lease_commence_year']}, "
        f"about {int(u['remaining_lease_years'])} years left."
    )
    loc = snap["location"]
    if loc.get("nearest_mrt"):
        spec += f" Nearest MRT: {loc['nearest_mrt']}, {loc['dist_mrt_km']:.2f} km."
    story.append(Paragraph(spec, S["body"]))
    prepared = f"Prepared {created:%-d %b %Y}" + (f" for {owner_name}" if owner_name else "")
    story.append(Paragraph(prepared + f". Prices are at the {snap['market_level']['label']} market level.", S["small"]))
    story.append(Spacer(1, 7))

    # headline: today, the 5-year prediction and the change, with the change in green or red
    five = next((h for h in base["horizons"] if h["years"] == 5 and h.get("available")), None)
    h5 = five or next((h for h in base["horizons"] if h.get("available")), None)
    chg = h5["predicted_price"] - today if h5 else 0
    cells = [
        [
            Paragraph("Worth today", S["label"]),
            Paragraph(f"Predicted in {h5['years']} years" if h5 else "Predicted", S["label"]),
            Paragraph("Change from today", S["label"]),
        ],
        [
            Paragraph(money(today), S["big"]),
            Paragraph(money(h5["predicted_price"]) if h5 else "Not available", S["big"]),
            Paragraph(coloured(chg, f"{pct_change(h5['predicted_price'], today):+.1f}%") if h5 else "", S["big"]),
        ],
        [
            Paragraph(f"Most likely {money_k(snap['lower_bound'])} to {money_k(snap['upper_bound'])}", S["small"]),
            Paragraph(
                f"Most likely {money_k(h5['lower_bound'])} to {money_k(h5['upper_bound'])}" if h5 else "", S["small"]
            ),
            Paragraph(coloured(chg, f"{'Up' if chg >= 0 else 'Down'} {money(abs(chg))}") if h5 else "", S["small"]),
        ],
    ]
    ht = Table(cells, colWidths=[W * 0.34, W * 0.34, W * 0.32], hAlign="LEFT")
    ht.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (1, -1), WASH),
                ("BACKGROUND", (2, 0), (2, -1), GOOD_SOFT if chg >= 0 else BAD_SOFT),
                ("LINEAFTER", (0, 0), (1, -1), 2, colors.white),
                ("LEFTPADDING", (0, 0), (-1, -1), 8),
                ("TOPPADDING", (0, 0), (-1, 0), 6),
                ("TOPPADDING", (0, 1), (-1, -1), 1),
                ("BOTTOMPADDING", (0, -1), (-1, -1), 7),
                ("BOTTOMPADDING", (0, 0), (-1, -2), 1),
            ]
        )
    )
    story.append(ht)
    story.append(Spacer(1, 5))
    if h5:
        story.append(
            Paragraph(
                f"<b>In short:</b> this flat is worth about {money(today)} today. If the economy follows its usual path, "
                f"it is predicted to be worth {money(h5['predicted_price'])} in {h5['years']} years, "
                f"{coloured(chg, ('up ' if chg >= 0 else 'down ') + money(abs(chg)))}. "
                f"There is a 9 in 10 chance the price ends up between {money(h5['lower_bound'])} and {money(h5['upper_bound'])}.",
                S["lead"],
            )
        )

    # what sets today's price, and how it gets to the prediction: running totals side by side
    half = W / 2 - 4 * mm
    tl = _steps(
        "Why it is worth this today",
        ("A typical HDB flat", round(snap["baseline_price"], -3)),
        _today_factors(snap),
        ("This flat today", today),
        half,
    )
    right = (
        _steps(
            f"How it gets there in {h5['years']} years",
            ("Worth today", today),
            _future_steps(h5),
            (f"Predicted in {h5['years']} years", h5["predicted_price"]),
            half,
        )
        if h5
        else Paragraph("", S["cell"])
    )
    two = Table([[tl, "", right]], colWidths=[half, 8 * mm, half], hAlign="LEFT")
    two.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("RIGHTPADDING", (0, 0), (-1, -1), 0),
            ]
        )
    )
    story.append(Spacer(1, 7))
    story.append(two)

    # chart and future price table
    block = [Spacer(1, 4)]
    block.append(Paragraph("Predicted price over the next years", S["h2"]))
    futures = [base] + ([other] if other else [])
    block.append(_chart(today, futures, W, 46 * mm))
    years = [1, 3, 5, 10]
    rows = [["Scenario"] + [f"In {y} {'year' if y == 1 else 'years'}" for y in years]]
    for f in futures:
        hz = {h["years"]: h for h in f["horizons"]}
        cells = []
        for y in years:
            h = hz.get(y)
            if h and h.get("available"):
                p = pct_change(h["predicted_price"], today)
                cells.append(
                    f"<b>{money_k(h['predicted_price'])}</b> {coloured(p, f'{p:+.1f}%')}"
                    f'<br/><font size="7" color="{_hex(INK2)}">likely {money_k(h["lower_bound"])}-{money_k(h["upper_bound"])}</font>'
                )
            else:
                cells.append("Not included")
        rows.append([f["scenario_name"]] + cells)
    block.append(_table(rows, [W * 0.24] + [W * 0.19] * 4))
    if other:
        block.append(Spacer(1, 3))
        block.append(Paragraph(f"<b>{other['scenario_name']}:</b> {other['description']}", S["small"]))
    story.append(KeepTogether(block))

    # reliability, compared with two simple guesses: green where our model did better
    mt = m["metrics"]
    rel_rows = [["How close it usually is", "Our model", "Guess: average growth", "Guess: no change"]]
    rel_rows.append(
        [
            "Today's estimate",
            Paragraph(f'<font color="{_hex(GOOD)}"><b>within {mt["mape"] * 100:.1f}%</b></font>', S["cell"]),
            "-",
            "-",
        ]
    )
    for k in ("1", "3", "5", "10"):
        if k not in bt:
            continue
        b = bt[k]
        ours = b["mean_abs_error_pct"]
        rel_rows.append(
            [
                f"Prediction for {k} {'year' if k == '1' else 'years'}",
                Paragraph(f'<font color="{_hex(GOOD)}"><b>within {ours}%</b></font>', S["cell"]),
                Paragraph(f'<font color="{_hex(BAD)}">{b["average_growth_mean_abs_error_pct"]}% off</font>', S["cell"]),
                Paragraph(f'<font color="{_hex(BAD)}">{b["no_change_mean_abs_error_pct"]}% off</font>', S["cell"]),
            ]
        )
    rel = _table(rel_rows, [W * 0.31, W * 0.23, W * 0.23, W * 0.23])
    rel_note = Paragraph(
        f"Today's estimate was tested on {mt['test_sales']:,} recent sales the model had not seen; the likely range held "
        f"{mt['interval_observed_coverage'] * 100:.1f}% of the time. Predictions were tested on forecasts made every quarter "
        "since 2005 without knowing the future economy.",
        S["small"],
    )
    story.append(KeepTogether([Paragraph("How far to trust it", S["h2"]), rel, Spacer(1, 3), rel_note]))
    notes = list(snap.get("limitations", [])) + list(u.get("warnings", []))
    notes.append(
        "Indicative estimate based on past sales and stated assumptions. Not a formal valuation, and not financial advice."
    )
    story.append(KeepTogether([Paragraph("Please note", S["h2"])] + [Paragraph("- " + n, S["small"]) for n in notes]))
    doc.build(story, onFirstPage=frame, onLaterPages=frame)
    return buf.getvalue()
