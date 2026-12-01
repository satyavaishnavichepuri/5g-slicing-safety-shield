"""Minimal dependency-free SVG charts for the report (matplotlib is unavailable
on the build machine).  Line charts with CI bands, grouped bars with error bars,
and scatter plots with labels."""
from __future__ import annotations

import html
import math

PALETTE = ["#2563eb", "#dc2626", "#16a34a", "#9333ea", "#ea580c", "#0891b2", "#4b5563", "#ca8a04", "#db2777"]
W, H = 720, 420
ML, MR, MT, MB = 70, 190, 40, 60


def _nice(lo, hi, n=5):
    if not math.isfinite(lo) or not math.isfinite(hi):
        return [0, 1]
    if hi - lo < 1e-12:
        hi = lo + 1
    raw = (hi - lo) / n
    mag = 10 ** math.floor(math.log10(raw))
    step = min((s * mag for s in (1, 2, 2.5, 5, 10) if s * mag >= raw), default=raw)
    start = math.floor(lo / step) * step
    ticks = []
    v = start
    while v <= hi + step * 0.5:
        ticks.append(round(v, 10))
        v += step
    return ticks


def _fmt(v):
    if abs(v) >= 100:
        return f"{v:.0f}"
    if abs(v) >= 1:
        return f"{v:.1f}".rstrip("0").rstrip(".")
    return f"{v:.3f}".rstrip("0").rstrip(".") or "0"


def _frame(title, xlabel, ylabel, xt, yt, sx, sy, xticklabels=None):
    e = html.escape
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" font-family="Inter,Segoe UI,Arial" font-size="12">',
           f'<rect width="{W}" height="{H}" fill="white"/>',
           f'<text x="{ML}" y="24" font-size="15" font-weight="600" fill="#111827">{e(title)}</text>']
    for v in yt:
        y = sy(v)
        out.append(f'<line x1="{ML}" x2="{W - MR}" y1="{y:.1f}" y2="{y:.1f}" stroke="#e5e7eb"/>')
        out.append(f'<text x="{ML - 8}" y="{y + 4:.1f}" text-anchor="end" fill="#4b5563">{_fmt(v)}</text>')
    labels = xticklabels or [(v, _fmt(v)) for v in xt]
    for v, lab in labels:
        x = sx(v)
        out.append(f'<line x1="{x:.1f}" x2="{x:.1f}" y1="{H - MB}" y2="{H - MB + 5}" stroke="#6b7280"/>')
        out.append(f'<text x="{x:.1f}" y="{H - MB + 19}" text-anchor="middle" fill="#4b5563">{e(str(lab))}</text>')
    out.append(f'<line x1="{ML}" x2="{W - MR}" y1="{H - MB}" y2="{H - MB}" stroke="#6b7280"/>')
    out.append(f'<line x1="{ML}" x2="{ML}" y1="{MT}" y2="{H - MB}" stroke="#6b7280"/>')
    out.append(f'<text x="{(ML + W - MR) / 2}" y="{H - 14}" text-anchor="middle" fill="#111827">{e(xlabel)}</text>')
    out.append(f'<text transform="translate(18,{(MT + H - MB) / 2}) rotate(-90)" text-anchor="middle" fill="#111827">{e(ylabel)}</text>')
    return out


def _legend(out, names):
    for i, nm in enumerate(names):
        y = MT + 10 + i * 20
        out.append(f'<rect x="{W - MR + 14}" y="{y - 9}" width="12" height="12" fill="{PALETTE[i % len(PALETTE)]}"/>')
        out.append(f'<text x="{W - MR + 32}" y="{y + 1}" fill="#111827">{html.escape(nm)}</text>')


def line_chart(series: dict, title: str, xlabel: str, ylabel: str, ylim=None, hline=None) -> str:
    """series: name -> list of (x, y, lo, hi)."""
    xs = [p[0] for s in series.values() for p in s]
    ys = [v for s in series.values() for p in s for v in p[1:] if v is not None and math.isfinite(v)]
    if not xs:
        return ""
    x0, x1 = min(xs), max(xs)
    y0, y1 = ylim or (min(ys + [0]), max(ys + [1e-9]))
    xt, yt = sorted(set(xs)), _nice(y0, y1)
    y0, y1 = min(yt[0], y0), max(yt[-1], y1)
    sx = lambda v: ML + (v - x0) / max(x1 - x0, 1e-9) * (W - ML - MR)
    sy = lambda v: H - MB - (v - y0) / max(y1 - y0, 1e-9) * (H - MT - MB)
    out = _frame(title, xlabel, ylabel, xt, yt, sx, sy)
    if hline is not None:
        for v, lab in hline:
            out.append(f'<line x1="{ML}" x2="{W - MR}" y1="{sy(v):.1f}" y2="{sy(v):.1f}" stroke="#9ca3af" stroke-dasharray="5,4"/>')
            out.append(f'<text x="{W - MR - 4}" y="{sy(v) - 4:.1f}" text-anchor="end" fill="#6b7280">{html.escape(lab)}</text>')
    for i, (nm, pts) in enumerate(series.items()):
        c = PALETTE[i % len(PALETTE)]
        pts = sorted(p for p in pts if p[1] is not None and math.isfinite(p[1]))
        band = [p for p in pts if p[2] is not None and math.isfinite(p[2]) and math.isfinite(p[3])]
        if len(band) > 1:
            poly = [f"{sx(p[0]):.1f},{sy(max(min(p[3], y1), y0)):.1f}" for p in band] + \
                   [f"{sx(p[0]):.1f},{sy(max(min(p[2], y1), y0)):.1f}" for p in reversed(band)]
            out.append(f'<polygon points="{" ".join(poly)}" fill="{c}" fill-opacity="0.12"/>')
        if pts:
            d = " ".join(f"{'M' if j == 0 else 'L'}{sx(p[0]):.1f},{sy(max(min(p[1], y1), y0)):.1f}" for j, p in enumerate(pts))
            out.append(f'<path d="{d}" fill="none" stroke="{c}" stroke-width="2"/>')
            for p in pts:
                out.append(f'<circle cx="{sx(p[0]):.1f}" cy="{sy(max(min(p[1], y1), y0)):.1f}" r="3" fill="{c}"/>')
    _legend(out, list(series))
    out.append("</svg>")
    return "\n".join(out)


def bar_chart(groups: list[str], series: dict, title: str, ylabel: str, xlabel: str = "") -> str:
    """series: name -> list of (y, lo, hi) aligned with groups."""
    ys = [v for s in series.values() for t in s for v in t if v is not None and math.isfinite(v)]
    y0, y1 = 0.0, max(ys + [1e-9])
    yt = _nice(y0, y1)
    y1 = max(yt[-1], y1)
    n_g, n_s = len(groups), len(series)
    gw = (W - ML - MR) / max(n_g, 1)
    bw = gw * 0.8 / max(n_s, 1)
    sx = lambda gi: ML + gi * gw + gw / 2
    sy = lambda v: H - MB - (v - y0) / max(y1 - y0, 1e-9) * (H - MT - MB)
    out = _frame(title, xlabel, ylabel, [], yt, sx, sy, xticklabels=[(i, g) for i, g in enumerate(groups)])
    for si, (nm, vals) in enumerate(series.items()):
        c = PALETTE[si % len(PALETTE)]
        for gi, t in enumerate(vals):
            y, lo, hi = t
            if y is None or not math.isfinite(y):
                continue
            x = ML + gi * gw + gw * 0.1 + si * bw
            out.append(f'<rect x="{x:.1f}" y="{sy(y):.1f}" width="{bw * 0.92:.1f}" height="{max(sy(0) - sy(y), 0):.1f}" fill="{c}"/>')
            if lo is not None and math.isfinite(lo) and math.isfinite(hi):
                cx = x + bw * 0.46
                out.append(f'<line x1="{cx:.1f}" x2="{cx:.1f}" y1="{sy(lo):.1f}" y2="{sy(hi):.1f}" stroke="#111827"/>')
    _legend(out, list(series))
    out.append("</svg>")
    return "\n".join(out)


def scatter(points: dict, title: str, xlabel: str, ylabel: str, connect=True) -> str:
    """points: name -> list of (x, y, label)."""
    xs = [p[0] for s in points.values() for p in s if math.isfinite(p[0])]
    ys = [p[1] for s in points.values() for p in s if math.isfinite(p[1])]
    if not xs:
        return ""
    xt, yt = _nice(min(xs), max(xs)), _nice(0, max(ys + [1e-9]))
    x0, x1, y0, y1 = xt[0], xt[-1], yt[0], yt[-1]
    sx = lambda v: ML + (v - x0) / max(x1 - x0, 1e-9) * (W - ML - MR)
    sy = lambda v: H - MB - (v - y0) / max(y1 - y0, 1e-9) * (H - MT - MB)
    out = _frame(title, xlabel, ylabel, xt, yt, sx, sy)
    for i, (nm, pts) in enumerate(points.items()):
        c = PALETTE[i % len(PALETTE)]
        pts = sorted(p for p in pts if math.isfinite(p[0]) and math.isfinite(p[1]))
        if connect and len(pts) > 1:
            d = " ".join(f"{'M' if j == 0 else 'L'}{sx(p[0]):.1f},{sy(p[1]):.1f}" for j, p in enumerate(pts))
            out.append(f'<path d="{d}" fill="none" stroke="{c}" stroke-width="1.5" stroke-dasharray="4,3"/>')
        for p in pts:
            out.append(f'<circle cx="{sx(p[0]):.1f}" cy="{sy(p[1]):.1f}" r="4.5" fill="{c}"/>')
            if p[2]:
                out.append(f'<text x="{sx(p[0]) + 6:.1f}" y="{sy(p[1]) - 6:.1f}" font-size="10" fill="#374151">{html.escape(str(p[2]))}</text>')
    _legend(out, list(points))
    out.append("</svg>")
    return "\n".join(out)
