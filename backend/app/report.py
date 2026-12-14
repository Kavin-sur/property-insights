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
        d.add(Polygon(flat, fillColor=colors.Color(soft.red, soft.green, soft.blue, alpha=0.5), strokeColor=None))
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
        d.add(
            String(
                X(last["years"]) + 6,
                Y(last["predicted_price"]) - 3,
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
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 2),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
    ]
    if header:
        style += [("BACKGROUND", (0, 0), (-1, 0), WASH), ("LINEBELOW", (0, 0), (-1, 0), 0.8, INK)]
    for c in right_cols:
        style.append(("ALIGN", (c, 0), (c, -1), "RIGHT"))
    t.setStyle(TableStyle(style))
    return t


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
    story.append(Spacer(1, 6))

    # headline figures
    five = next((h for h in base["horizons"] if h["years"] == 5 and h.get("available")), None)
    head = [
        [Paragraph("Estimated price today", S["label"]), Paragraph("Predicted in 5 years (baseline)", S["label"])],
        [
            Paragraph(money(today), S["big"]),
            Paragraph(money(five["predicted_price"]) if five else "Not available", S["big"]),
        ],
        [
            Paragraph(f"90% range {money(snap['lower_bound'])} to {money(snap['upper_bound'])}", S["small"]),
            Paragraph(
                f"{signed(five['predicted_price'] - today)} ({(five['predicted_price'] / today - 1) * 100:+.1f}%). "
                f"90% range {money(five['lower_bound'])} to {money(five['upper_bound'])}"
                if five
                else "",
                S["small"],
            ),
        ],
    ]
    ht = Table(head, colWidths=[W / 2, W / 2], hAlign="LEFT")
    ht.setStyle(
        TableStyle(
            [
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("TOPPADDING", (0, 0), (-1, -1), 1),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 1),
            ]
        )
    )
    story.append(ht)

    # chart and future price table
    story.append(Paragraph("Predicted price over the next years", S["h2"]))
    futures = [base] + ([other] if other else [])
    story.append(_chart(today, futures, W, 50 * mm))
    years = [1, 3, 5, 10]
    rows = [["Scenario"] + [f"{y} {'year' if y == 1 else 'years'}" for y in years]]
    for f in futures:
        hz = {h["years"]: h for h in f["horizons"]}
        cells = []
        for y in years:
            h = hz.get(y)
            cells.append(
                f"<b>{money_k(h['predicted_price'])}</b><br/>{money_k(h['lower_bound'])}-{money_k(h['upper_bound'])}"
                if h and h.get("available")
                else "Not included"
            )
        rows.append([f["scenario_name"]] + cells)
    story.append(_table(rows, [W * 0.28] + [W * 0.18] * 4))
    if other:
        story.append(Spacer(1, 3))
        story.append(Paragraph(f"<b>{other['scenario_name']}:</b> {other['description']}", S["small"]))

    # factors, side by side
    left = [[Paragraph("<b>What sets today’s price</b>", S["cell"]), ""]]
    left.append([Paragraph("Average flat at this market level", S["cell"]), money(snap["baseline_price"])])
    for f in snap["factors"][:6]:
        left.append([Paragraph(f["name"], S["cell"]), signed(f["effect_sgd"])])
    h5 = five or next((h for h in base["horizons"] if h.get("available")), None)
    right = [[Paragraph(f"<b>What changes it by year {h5['years'] if h5 else 5} (baseline)</b>", S["cell"]), ""]]
    for b in h5["breakdown"] if h5 else []:
        right.append([Paragraph(b["name"], S["cell"]), signed(b["effect_sgd"])])
    tl = _table(left, [W * 0.32, W * 0.15], header=False, right_cols=(1,))
    tr = _table(right, [W * 0.33, W * 0.15], header=False, right_cols=(1,))
    two = Table([[tl, tr]], colWidths=[W * 0.5, W * 0.5], hAlign="LEFT")
    two.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0)]))
    story.append(Spacer(1, 6))
    story.append(two)

    # reliability
    rel = (
        f"Today’s estimate: typical error {m['metrics']['mape'] * 100:.1f}% on {m['metrics']['test_sales']:,} recent sales "
        f"the model had not seen; the 90% range held {m['metrics']['interval_observed_coverage'] * 100:.1f}% of the time. "
        "Market outlook, tested on forecasts made every quarter since 2005: typical error "
        + ", ".join(
            f"{bt[k]['mean_abs_error_pct']}% at {k} {'year' if k == '1' else 'years'}"
            for k in ("1", "3", "5", "10")
            if k in bt
        )
        + "."
    )
    story.append(KeepTogether([Paragraph("How reliable this is", S["h2"]), Paragraph(rel, S["body"])]))
    notes = list(snap.get("limitations", [])) + list(u.get("warnings", []))
    notes.append(
        "Indicative estimate based on past sales and stated assumptions. Not a formal valuation, and not financial advice."
    )
    story.append(KeepTogether([Paragraph("Please note", S["h2"])] + [Paragraph("- " + n, S["small"]) for n in notes]))
    doc.build(story, onFirstPage=frame, onLaterPages=frame)
    return buf.getvalue()
