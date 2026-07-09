#!/usr/bin/env python3
"""
build_dashboard.py - Render a self-contained HTML community-health dashboard
from the metrics.json produced by parse_whatsapp.py.

Single offline file: inline CSS/JS, no external libraries, light+dark aware,
Hebrew/RTL-friendly. Optionally embeds the tie map PNG from network_map.py.

Usage:
    python3 build_dashboard.py metrics.json --out dashboard.html
                               [--title "My Community"] [--map community-map.png]
                               [--grade "B"] [--lang auto|he|en]
"""

import argparse
import base64
import json
import re
from datetime import datetime
from pathlib import Path

HEB = re.compile(r"[֐-׿]")

# Validated reference palette (dataviz skill) - light / dark
C = {
    "series": ("#2a78d6", "#3987e5"),
    "seq_low": ("#9ec5f4", "#1c5cab"),
    "good": ("#008300", "#00a000"),
    "serious": ("#e34948", "#e66767"),
}

T = {
    "he": {
        "title": "דוח דופק קהילה", "period": "תקופה", "days": "ימים",
        "messages": "הודעות", "active": "כותבים פעילים", "weekly": "פעילים השבוע",
        "momentum": "מומנטום (14 יום)", "response": "מענה לשאלות",
        "concentration": "ריכוזיות (10% העליונים)", "participation": "שיעור השתתפות",
        "daily": "נפח הודעות - 30 הימים האחרונים", "hours": "לפי שעה ביום",
        "dow": "לפי יום בשבוע", "people": "האנשים המרכזיים",
        "member": "שם", "msgs": "הודעות", "share": "נתח", "started": "פתח/ה שיחות",
        "recent": "14 יום אחרונים", "lastseen": "נראה לאחרונה",
        "questions": "שאלות אחרונות", "unanswered": "ללא מענה",
        "map": "מפת הקשרים - קשרים חזקים וחלשים",
        "map_note": "קו מלא = קשר חזק (עמוד השדרה) · קו מקווקו = קשר חלש (משם נכנס מידע חדש) · גודל = נפח · צבע = קבוצת שיחה",
        "grade": "ציון בריאות",
    },
    "en": {
        "title": "Community Pulse Report", "period": "Period", "days": "days",
        "messages": "Messages", "active": "Active members", "weekly": "Active this week",
        "momentum": "Momentum (14d)", "response": "Question response",
        "concentration": "Concentration (top 10%)", "participation": "Participation rate",
        "daily": "Message volume - last 30 days", "hours": "By hour of day",
        "dow": "By day of week", "people": "Key people",
        "member": "Member", "msgs": "Messages", "share": "Share", "started": "Started convos",
        "recent": "Last 14 days", "lastseen": "Last seen",
        "questions": "Recent questions", "unanswered": "unanswered",
        "map": "Tie map - strong and weak ties",
        "map_note": "solid = strong tie (backbone) · dashed = weak tie (where new info enters) · size = volume · color = cluster",
        "grade": "Health grade",
    },
}


def esc(s):
    return (str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            .replace('"', "&quot;"))


def bar_chart(pairs, chart_id, height=180, bar_max_w=26):
    """Baseline-anchored SVG bar chart: thin marks, rounded data-ends, hover targets."""
    if not pairs:
        return ""
    vmax = max(v for _, v in pairs) or 1
    n = len(pairs)
    w = max(320, min(920, n * (bar_max_w + 6)))
    bw = min(bar_max_w, (w - 8) / n - 4)
    plot_h = height - 34
    bars, hits = [], []
    for i, (label, v) in enumerate(pairs):
        x = 6 + i * ((w - 12) / n)
        bh = max(2, plot_h * v / vmax)
        y = 8 + plot_h - bh
        bars.append(
            f'<rect class="bar" x="{x:.1f}" y="{y:.1f}" width="{bw:.1f}" height="{bh:.1f}" rx="3"/>')
        hits.append(
            f'<rect class="hit" x="{x - 2:.1f}" y="8" width="{bw + 4:.1f}" height="{plot_h}" '
            f'data-l="{esc(label)}" data-v="{v}"/>')
        # sparse x labels: first, last, and every ~5th
        if i == 0 or i == n - 1 or (n > 10 and i % max(1, n // 6) == 0) or n <= 10:
            bars.append(f'<text class="xlab" x="{x + bw / 2:.1f}" y="{height - 6}" '
                        f'text-anchor="middle">{esc(str(label)[-5:])}</text>')
    return (f'<svg id="{chart_id}" viewBox="0 0 {w} {height}" role="img">'
            f'<line class="axis" x1="4" y1="{8 + plot_h}" x2="{w - 4}" y2="{8 + plot_h}"/>'
            + "".join(bars) + "".join(hits) + "</svg>")


def build(metrics, title, grade, lang, map_b64):
    t = T[lang]
    rtl = lang == "he"
    m, h = metrics["meta"], metrics["health"]
    mom = h.get("momentum_pct_14d_vs_prior")
    mom_cls = "bad" if (mom or 0) < 0 else "good"
    mom_txt = "—" if mom is None else f"{'▼' if mom < 0 else '▲'} {abs(mom):.0f}%"
    resp = h.get("question_response_rate_pct")
    part = m.get("participation_rate_pct")

    cards = [
        (t["messages"], f"{m['total_messages']:,}", ""),
        (t["active"], f"{m['active_senders']:,}", ""),
        (t["weekly"], h["weekly_active_senders"], ""),
        (t["momentum"], mom_txt, mom_cls),
        (t["response"], "—" if resp is None else f"{resp:.0f}%", ""),
        (t["concentration"], f"{h['concentration_top10pct_senders_pct']:.0f}%", ""),
    ]
    if part is not None:
        cards.append((t["participation"], f"{part:.0f}%", ""))
    cards_html = "".join(
        f'<div class="card {cls}"><div class="v">{esc(v)}</div><div class="k">{esc(k)}</div></div>'
        for k, v, cls in cards)

    daily = list(metrics["time_patterns"]["daily_last_30"].items())
    hours = [(f"{int(k):02d}", v) for k, v in metrics["time_patterns"]["by_hour"].items()]
    dow_order = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"]
    dow = [(d[:3], metrics["time_patterns"]["by_day_of_week"].get(d, 0)) for d in dow_order]

    rows = []
    for name, s in list(metrics["members"].items())[:15]:
        rows.append(
            f"<tr><td class='nm'>{esc(name)}</td><td>{s['messages']}</td>"
            f"<td>{s['share_pct']}%</td><td>{s['conversations_started']}</td>"
            f"<td>{s['recent_messages_14d']}</td><td>{esc(s['last_seen'])}</td></tr>")

    qs = []
    for q in metrics["questions"][-14:][::-1]:
        badge = f'<span class="badge">✕ {t["unanswered"]}</span>' if not q["answered"] else ""
        qs.append(f'<li><span class="qd">{esc(q["date"])}</span> <b>{esc(q["sender"])}:</b> '
                  f'{esc(q["text"][:140])} {badge}</li>')

    map_html = ""
    if map_b64:
        map_html = (f'<section><h2>{t["map"]}</h2>'
                    f'<img class="map" src="data:image/png;base64,{map_b64}" alt="tie map"/>'
                    f'<p class="note">{t["map_note"]}</p></section>')

    grade_html = (f'<div class="grade"><span>{t["grade"]}</span><b>{esc(grade)}</b></div>'
                  if grade else "")

    return f"""<!DOCTYPE html>
<html lang="{lang}" dir="{'rtl' if rtl else 'ltr'}"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title>
<style>
:root {{ --surface:#fcfcfb; --panel:#ffffff; --ink:#0b0b0b; --ink2:#52514e; --line:#e8e7e2;
  --series:{C["series"][0]}; --good:{C["good"][0]}; --bad:{C["serious"][0]}; }}
@media (prefers-color-scheme: dark) {{
  :root {{ --surface:#1a1a19; --panel:#232322; --ink:#ffffff; --ink2:#c3c2b7; --line:#3a3936;
    --series:{C["series"][1]}; --good:{C["good"][1]}; --bad:{C["serious"][1]}; }} }}
* {{ box-sizing:border-box; }}
body {{ margin:0; background:var(--surface); color:var(--ink);
  font:15px/1.5 -apple-system, "Segoe UI", Arial, "Arial Hebrew", sans-serif; padding:28px; }}
h1 {{ margin:0 0 2px; font-size:24px; }} h2 {{ font-size:16px; margin:0 0 10px; }}
.sub {{ color:var(--ink2); margin-bottom:20px; }}
.grade {{ display:inline-flex; gap:8px; align-items:baseline; background:var(--panel);
  border:1px solid var(--line); border-radius:10px; padding:6px 14px; margin-{'right' if rtl else 'left'}:12px; }}
.grade b {{ font-size:22px; }}
.cards {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(150px,1fr)); gap:10px; margin:18px 0 26px; }}
.card {{ background:var(--panel); border:1px solid var(--line); border-radius:12px; padding:14px 16px; }}
.card .v {{ font-size:24px; font-weight:700; }} .card .k {{ color:var(--ink2); font-size:12.5px; margin-top:2px; }}
.card.bad .v {{ color:var(--bad); }} .card.good .v {{ color:var(--good); }}
section {{ background:var(--panel); border:1px solid var(--line); border-radius:12px;
  padding:18px 20px; margin-bottom:18px; }}
.row2 {{ display:grid; grid-template-columns:1fr 1fr; gap:18px; }}
@media (max-width:760px) {{ .row2 {{ grid-template-columns:1fr; }} }}
svg {{ width:100%; height:auto; display:block; }}
.bar {{ fill:var(--series); }} .hit {{ fill:transparent; }}
.hit:hover + .bar, .hit:hover {{ opacity:.85; }}
.axis {{ stroke:var(--line); stroke-width:1; }}
.xlab {{ fill:var(--ink2); font-size:10px; }}
table {{ width:100%; border-collapse:collapse; font-size:14px; }}
th {{ text-align:{'right' if rtl else 'left'}; color:var(--ink2); font-weight:600;
  border-bottom:1px solid var(--line); padding:6px 8px; }}
td {{ border-bottom:1px solid var(--line); padding:6px 8px; }} .nm {{ font-weight:600; }}
ul.qs {{ list-style:none; margin:0; padding:0; }} ul.qs li {{ padding:7px 0; border-bottom:1px solid var(--line); }}
.qd {{ color:var(--ink2); font-size:12.5px; }}
.badge {{ color:var(--bad); border:1px solid var(--bad); border-radius:6px;
  font-size:11.5px; padding:1px 7px; white-space:nowrap; }}
img.map {{ width:100%; border-radius:8px; }}
.note {{ color:var(--ink2); font-size:12.5px; }}
#tip {{ position:fixed; pointer-events:none; background:var(--ink); color:var(--surface);
  padding:4px 9px; border-radius:6px; font-size:12.5px; display:none; z-index:9; }}
</style></head><body>
<h1>🫀 {esc(title)}{grade_html}</h1>
<div class="sub">{t["period"]}: {esc(m["date_range"][0])} → {esc(m["date_range"][1])} · {m["span_days"]} {t["days"]}</div>
<div class="cards">{cards_html}</div>
<section><h2>{t["daily"]}</h2>{bar_chart(daily, "c-daily")}</section>
<div class="row2">
<section><h2>{t["hours"]}</h2>{bar_chart(hours, "c-hours", height=150, bar_max_w=20)}</section>
<section><h2>{t["dow"]}</h2>{bar_chart(dow, "c-dow", height=150, bar_max_w=40)}</section>
</div>
<section><h2>{t["people"]}</h2><table><thead><tr>
<th>{t["member"]}</th><th>{t["msgs"]}</th><th>{t["share"]}</th><th>{t["started"]}</th><th>{t["recent"]}</th><th>{t["lastseen"]}</th>
</tr></thead><tbody>{"".join(rows)}</tbody></table></section>
{map_html}
<section><h2>{t["questions"]}</h2><ul class="qs">{"".join(qs)}</ul></section>
<div id="tip"></div>
<script>
const tip = document.getElementById('tip');
document.querySelectorAll('.hit').forEach(r => {{
  r.addEventListener('mousemove', e => {{
    tip.textContent = r.dataset.l + ': ' + r.dataset.v;
    tip.style.display = 'block';
    tip.style.left = (e.clientX + 12) + 'px'; tip.style.top = (e.clientY - 10) + 'px';
  }});
  r.addEventListener('mouseleave', () => tip.style.display = 'none');
}});
</script>
</body></html>"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("metrics")
    ap.add_argument("--out", default="dashboard.html")
    ap.add_argument("--title", default=None)
    ap.add_argument("--grade", default="")
    ap.add_argument("--map", default=None, help="tie map PNG to embed")
    ap.add_argument("--lang", default="auto", choices=["auto", "he", "en"])
    args = ap.parse_args()

    metrics = json.loads(Path(args.metrics).read_text(encoding="utf-8"))
    lang = args.lang
    if lang == "auto":
        names = " ".join(list(metrics["members"].keys())[:30])
        qtext = " ".join(q["text"] for q in metrics["questions"][-20:])
        lang = "he" if len(HEB.findall(names + qtext)) > 10 else "en"

    map_b64 = None
    if args.map and Path(args.map).exists():
        map_b64 = base64.b64encode(Path(args.map).read_bytes()).decode()

    title = args.title or T[lang]["title"]
    html = build(metrics, title, args.grade, lang, map_b64)
    Path(args.out).write_text(html, encoding="utf-8")
    print(f"Wrote {args.out} ({len(html) // 1024} KB, lang={lang}"
          f"{', map embedded' if map_b64 else ''})")


if __name__ == "__main__":
    main()
