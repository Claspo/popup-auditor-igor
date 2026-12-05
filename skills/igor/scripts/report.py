"""Igor's HTML report: the 49 checks by group, each with its status, the fact and its screenshots."""
from __future__ import annotations

import html
import json

from checks import GROUPS, VERSION

CSS = """
:root{--bg:#f6f7f9;--card:#fff;--ink:#17202b;--mute:#5d6878;--line:#e1e5eb;--yes:#0f8a5f;--no:#c0392b;--nv:#7a7f8a;--acc:#e2462c}
@media (prefers-color-scheme:dark){:root{--bg:#12161c;--card:#1a2029;--ink:#e7ebf0;--mute:#97a2b1;--line:#2b3340;--yes:#5fd3a4;--no:#ff7b6b;--nv:#9aa3b0}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.5 Inter,-apple-system,Segoe UI,Roboto,sans-serif}
.wrap{max-width:1040px;margin:0 auto;padding:28px max(16px,env(safe-area-inset-left)) 64px}
h1{font-size:28px;margin:0}h2{font-size:18px;margin:28px 0 8px}.mute{color:var(--mute)}
.stats{display:flex;flex-wrap:wrap;gap:10px;margin:16px 0}.stat{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:10px 14px}
.stat b{font-size:20px;display:block;font-variant-numeric:tabular-nums}
.list{background:var(--card);border:1px solid var(--line);border-radius:10px;overflow:hidden}
.row{display:grid;grid-template-columns:52px minmax(0,1fr) 110px;gap:12px;padding:12px 14px;border-top:1px solid var(--line)}.row:first-child{border-top:0}
.id{font-weight:700;color:var(--mute);font-size:13px}.t{font-weight:600}.f{margin-top:2px}.why{color:var(--mute);font-size:13px}
.st{font-weight:700;font-size:13px;text-align:right}.yes{color:var(--yes)}.no{color:var(--no)}.not_verified{color:var(--nv)}
.thumbs{display:flex;gap:8px;flex-wrap:wrap;margin-top:8px}.thumbs img{height:140px;border:1px solid var(--line);border-radius:6px}
pre{white-space:pre-wrap;font-size:12px;color:var(--mute);margin:6px 0 0}
@media (max-width:620px){.row{grid-template-columns:minmax(0,1fr)}.st{text-align:left}}
"""
LABEL = {'yes': 'Yes', 'no': 'No', 'not_verified': 'Not verified'}


def render(domain: str, records: list[dict], meta: dict) -> str:
    by = {r['id']: r for r in records}
    counts = {s: sum(1 for r in records if r['status'] == s) for s in LABEL}
    h = [f"<!doctype html><html><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'>"
         f"<title>Igor: {html.escape(domain)}</title><style>{CSS}</style></head><body><div class='wrap'>",
         f"<h1>{html.escape(domain)}</h1><div class='mute'>Igor · PopUp Auditor 2.0 'The Only One' · checks v{VERSION} · {html.escape(meta.get('date', ''))}"
         f" · market {html.escape(meta.get('market', ''))} · pop-up apps: {html.escape(', '.join(meta.get('popup_apps') or []) or 'none seen')}</div>",
         "<div class='stats'>" + ''.join(f"<div class='stat'><b class='{s}'>{n}</b>{LABEL[s]}</div>" for s, n in counts.items())
         + f"<div class='stat'><b>{meta.get('sessions', 0)}</b>sessions</div><div class='stat'><b>${meta.get('model_usd', 0):.3f}</b>model tokens</div></div>"]
    for name, ids in GROUPS:
        h.append(f"<h2>{html.escape(name)}</h2><div class='list'>")
        for cid in ids:
            r = by.get(cid)
            if not r:
                continue
            shots = [e.get('screenshot') for e in r.get('evidence') or [] if e.get('screenshot') and not str(e['screenshot']).startswith('screenshot failed')]
            detail = r.get('detail')
            h.append(f"<div class='row'><div class='id'>{cid}</div><div><div class='t'>{html.escape(r['title'])}</div>"
                     f"<div class='f'>{html.escape(r.get('fact') or '')}</div>"
                     + (f"<div class='why'>{html.escape(r['why_not_verified'])}</div>" if r.get('why_not_verified') else '')
                     + (f"<pre>{html.escape(detail if isinstance(detail, str) else json.dumps(detail, ensure_ascii=False, indent=1))}</pre>" if detail else '')
                     + (("<div class='thumbs'>" + ''.join(f"<a href='{html.escape(s)}'><img src='{html.escape(s)}' loading='lazy' alt=''></a>" for s in shots[:3]) + '</div>') if shots else '')
                     + f"</div><div class='st {r['status']}'>{LABEL[r['status']]}</div></div>")
        h.append('</div>')
    h.append('</div></body></html>')
    return ''.join(h)
