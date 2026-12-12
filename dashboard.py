"""Render a self-contained demo report with the latest local audience sample."""
import sqlite3
from html import escape
from pathlib import Path
from model import fit, demo

db = sqlite3.connect("file:stream.sqlite?mode=ro", uri=True)
stamp = db.execute("SELECT MAX(observed) FROM audience").fetchone()[0]
stations = db.execute("SELECT station,listeners FROM audience WHERE observed=? ORDER BY listeners DESC", (stamp,)).fetchall()
if not stations:
    raise SystemExit("Run audience.py first")
metrics, rows = fit(list(demo()))
total = sum(v for _, v in stations)
bars = "".join(f"<tr><td>{escape(k)}</td><td><meter max='{max(1,stations[0][1])}' value='{v}'></meter></td><td>{v:,}</td></tr>" for k,v in stations[:8])
lines = ""
for index, color in [(4,"#057762"),(8,"#c04a24")]:
    points = " ".join(f"{20+i*44},{200-(r[index]-300)*.65}" for i,r in enumerate(rows))
    lines += f'<polyline fill="none" stroke="{color}" stroke-width="3" points="{points}"/>'
details = "".join(f"<tr><td>{r[0]}</td><td>{r[4]}</td><td>{r[8]:.1f}</td><td>{r[9]:+.1f}</td><td>{r[6]/r[5]:.2%}</td></tr>" for r in rows)
Path("reports/index.html").write_text(f"""<!doctype html><meta charset=utf-8>
<meta name=viewport content="width=device-width, initial-scale=1"><title>StreamMix</title>
<style>body{{background:#f5f4ed;color:#143638;font:16px system-ui;max-width:780px;margin:auto;padding:5%}}
h1{{font-size:48px;letter-spacing:-2px}}section{{background:white;padding:5%;border-radius:18px;margin:24px 0}}
table,meter{{width:100%}}td,th{{padding:6px 0;text-align:right;border-bottom:1px solid #eee}}
td:first-child,th:first-child{{text-align:left}}small{{letter-spacing:1px}}b{{color:#057762}}strong{{color:#c04a24}}</style>
<h1>StreamMix</h1><section><small>SOMAFM · {stamp}</small>
<h2>{total:,} concurrent listeners</h2>Top eight of {len(stations)} channels
<table>{bars}</table></section><section><small>SIMULATED SUBSCRIPTIONS · 13 WEEKS</small>
<h2>Weekly paid starts</h2><b>Actual</b> &nbsp; <strong>Model</strong> · Mean absolute error {metrics['mae']:.1f}
<svg viewBox="0 0 570 220">{lines}</svg><table><tr><th>Week</th><th>Actual</th><th>Model</th><th>Error</th><th>Churn</th></tr>{details}</table></section>""")
