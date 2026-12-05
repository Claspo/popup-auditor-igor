#!/usr/bin/env python3
"""Igor (PopUp Auditor 2.0 'The Only One', by Claspo): audit one online store's email pop-ups.

S0 prepares (pop-up app and its rules, products, categories, language versions, ad pixels, the nearest sale,
and with your own keys: Similarweb and live ad links), the walk runs the watched sessions S1-S12 (S13-S14, the
test signup, only with --signup-email), code decides what it can of the 49 checks and the rest goes to a model:
in the script with your OPENROUTER_API_KEY, or to Claude in your session. Results stay on this machine, in
./igor-audits/<domain>/<date>/: prepare.json, walk.json, audit.json (one record per check), report.html, shots/.

Usage:
    python igor.py store.com                                # walk + checks; without a model key it stops at judge_request.json
    python igor.py store.com --finish                       # build the report from judge_answers.json
    python igor.py store.com --signup-email you@yourstore.com   # test signup: only on your own store or with its owner's permission
    python igor.py store.com --proxy                        # browse from the store's main market (needs APIFY_TOKEN)
    python igor.py --keys                                   # which of your optional keys this machine has
"""
from __future__ import annotations

import argparse
import asyncio
import datetime as dt
import json
import secrets
import sys
import time
import webbrowser
from pathlib import Path
from urllib.parse import urlparse

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import checks as C  # noqa: E402
import judge  # noqa: E402
import keys  # noqa: E402
import prepare as P  # noqa: E402
import report  # noqa: E402
from walk import Walk  # noqa: E402

_proxy_pw = None


def proxy_factory(on):
    """Apify Proxy (residential) per browser context, from the store's main market; needs APIFY_TOKEN."""
    if not on:
        return None
    token = keys.get('APIFY_TOKEN')
    if not token:
        sys.exit('--proxy needs APIFY_TOKEN (see keys.py or the README)')

    def make(country):
        global _proxy_pw
        if _proxy_pw is None:
            import requests
            me = requests.get('https://api.apify.com/v2/users/me', params={'token': token}, timeout=30).json()
            _proxy_pw = ((me.get('data') or me).get('proxy') or {}).get('password')
        parts = ['groups-RESIDENTIAL', f'session-{secrets.token_hex(6)}', f"country-{(country or 'US').upper()}"]
        return dict(server='http://proxy.apify.com:8000', username=','.join(parts), password=_proxy_pw)
    return make


def other_language(prep):
    base = (prep.get('html_lang') or 'en').split('-')[0].lower()
    host = urlparse(prep.get('origin') or '').netloc
    for l in prep.get('langs') or []:
        code = (l.get('lang') or '').split('-')[0].lower()
        if code and code != base and l['lang'] != 'x-default' and l.get('href'):
            same_site = urlparse(l['href']).netloc.removeprefix('www.').split('.')[-2:] == host.removeprefix('www.').split('.')[-2:]
            if same_site or code in l['href']:
                return dict(lang=l['lang'], href=l['href'])
    return {}


async def run_prepare(browser, domain, out, args) -> dict:
    t0 = time.monotonic()
    sw = P.similarweb(domain)
    market = P.market(sw)
    if args.market:
        cc = args.market.upper()
        market = dict(country=cc, source='--market', cookie_mode='decline' if cc in P.CONSENT_MARKETS else 'accept')
    home = await P.visit_home(browser, domain, out, market['country'])
    html = home.pop('home_html', '')
    prep = dict(home, similarweb=sw, market=market, categories=home.get('cats') or [])
    prep['language'] = other_language(prep)
    prep['sale'] = P.nearest_sale(market['country'])
    raw = out / 'klaviyo_full_forms.json'
    prep['klaviyo_raw_text'] = raw.read_text(encoding='utf-8') if raw.exists() else ''
    ads = {}
    if not args.no_ads and home.get('origin'):
        host = urlparse(home['origin']).netloc
        channels = sw.get('channels') or {}
        if 'meta' in prep.get('pixels', []) or (channels.get('social') or 0) > 0:
            ads['meta'] = P.meta_ad_links(domain, host, args.ads_usd, html)
        if 'google_ads' in prep.get('pixels', []) or (channels.get('paid referrals') or 0) > 0 or (channels.get('search') or 0) > 0:
            ads['google'] = P.google_ad_links(host, P.brand_of(domain, home.get('title')), sw.get('keywords') or [], market['country'])
    prep['ads'] = ads
    prep['prepare_seconds'] = round(time.monotonic() - t0)
    return prep


def finish(out: Path, prep: dict, walk: dict, text: dict, vision: dict, args, started: float) -> int:
    R, _ = C.code_pass(prep, walk, 'S13_desktop' in walk)
    records = C.final(R, text, vision)
    usd = sum((x.get('usage') or {}).get('cost_usd') or 0 for x in (text, vision))
    meta = dict(domain=prep['domain'], date=out.name, checks_version=C.VERSION, market=prep['market']['country'],
                popup_apps=prep.get('popup_apps'), origin=prep.get('origin'), sessions=len(walk),
                walk_seconds=sum(r.get('seconds') or 0 for r in walk.values()), judged_by=text.get('judged_by') or 'script',
                model_usd=round(usd, 4), signup='S13_desktop' in walk, sale=prep.get('sale'))
    (out / 'audit.json').write_text(json.dumps(dict(meta=meta, checks=records), indent=1, ensure_ascii=False), encoding='utf-8')
    (out / 'report.html').write_text(report.render(prep['domain'], records, meta), encoding='utf-8')
    counts = {s: sum(1 for r in records if r['status'] == s) for s in ('yes', 'no', 'not_verified')}
    print(f"[done] {prep['domain']}: {len(records)} checks {counts}; {meta['sessions']} sessions; {round(time.monotonic() - started)} s\n"
          f"       {(out / 'report.html').resolve()}", flush=True)
    if not args.no_open_browser:
        webbrowser.open((out / 'report.html').resolve().as_uri())
    return 0


async def main_async(args):
    domain = args.domain.lower().removeprefix('https://').removeprefix('http://').strip('/').split('/')[0]
    out = Path(args.out or 'igor-audits') / domain / (args.date or dt.date.today().isoformat())
    out.mkdir(parents=True, exist_ok=True)
    started = time.monotonic()
    if args.finish or args.reuse:
        prep = json.loads((out / 'prepare.json').read_text(encoding='utf-8'))
        raw = out / 'klaviyo_full_forms.json'
        prep['klaviyo_raw_text'] = raw.read_text(encoding='utf-8') if raw.exists() else ''
        walk = json.loads((out / 'walk.json').read_text(encoding='utf-8'))
    else:
        from playwright.async_api import async_playwright
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=not args.headed, args=['--disable-blink-features=AutomationControlled'])
            print(f'[S0] preparing {domain}', flush=True)
            prep = await run_prepare(browser, domain, out, args)
            (out / 'prepare.json').write_text(json.dumps({k: v for k, v in prep.items() if k != 'klaviyo_raw_text'}, indent=1, ensure_ascii=False), encoding='utf-8')
            print(f"[S0] origin {prep.get('origin')}, market {prep['market']['country']} ({prep['market']['source']}), apps {prep.get('popup_apps')}, "
                  f"{len(prep.get('products') or [])} products, {len(prep.get('categories') or [])} categories, "
                  f"language {prep['language'].get('lang') or '-'}, ads {[k for k, v in prep['ads'].items() if v.get('links')]}, "
                  f"sale {(prep.get('sale') or {}).get('name')}", flush=True)
            if not prep.get('origin') or prep.get('blocked'):
                print(f"[stop] the homepage did not open: {prep.get('error') or 'a bot check or password page'}. Try --headed.", flush=True)
                await browser.close()
                return 1
            w = Walk(browser, prep, out, parallel=args.sessions, proxy=proxy_factory(args.proxy))
            walk = await w.all(signup_email=args.signup_email, max_ads=3)
            (out / 'walk.json').write_text(json.dumps(walk, indent=1, ensure_ascii=False), encoding='utf-8')
            await browser.close()
    _, payload = C.code_pass(prep, walk, 'S13_desktop' in walk)
    if args.finish:
        ans = out / 'judge_answers.json'
        if not ans.exists():
            print(f'[stop] {ans.resolve()} is missing: answer judge_request.json first.', flush=True)
            return 1
        a = json.loads(ans.read_text(encoding='utf-8'))
        return finish(out, prep, walk, dict(answers=a.get('answers', a), judged_by='Claude in your session'), dict(answers={}), args, started)
    if keys.get('OPENROUTER_API_KEY'):
        model = keys.get('IGOR_MODEL') or judge.DEFAULT_MODEL
        print(f"[model] {model}: text {payload['need_text']}; vision {payload['need_vision']}", flush=True)
        text = judge.text_call(payload['text'], payload['need_text'], model)
        vision = judge.vision_call(payload['vision'], payload['need_vision'], out, model)
        (out / 'judge.json').write_text(json.dumps(dict(text=text, vision=vision), indent=1, ensure_ascii=False, default=str), encoding='utf-8')
        return finish(out, prep, walk, dict(text, judged_by=f'script ({model})'), vision, args, started)
    req = judge.request(payload['text'], payload['need_text'], payload['vision'], payload['need_vision'], out)
    print(f"[judge] no OPENROUTER_API_KEY: {len(payload['need_text']) + len(payload['need_vision'])} checks wait for Claude in this session.\n"
          f"        request: {req.resolve()}\n        then: python igor.py {domain} --finish", flush=True)
    return 3


def main():
    ap = argparse.ArgumentParser(description="Igor by Claspo: audit an online store's email pop-ups")
    ap.add_argument('domain', nargs='?')
    ap.add_argument('--signup-email', help="your own inbox for the test signup (S13-S14); only on your store or with its owner's permission")
    ap.add_argument('--proxy', action='store_true', help="browse from the store's main market through Apify Proxy (needs APIFY_TOKEN)")
    ap.add_argument('--market', help='two-letter country to imitate when Similarweb is not set up, e.g. US, GB, DE')
    ap.add_argument('--sessions', type=int, default=2, help='browser sessions at a time (more distorts the timings)')
    ap.add_argument('--no-ads', action='store_true', help='skip the ad libraries and the ad entries')
    ap.add_argument('--ads-usd', type=float, default=0.30, help='cap on the Apify spend for the Meta Ad Library')
    ap.add_argument('--finish', action='store_true', help='build the report from judge_answers.json')
    ap.add_argument('--reuse', action='store_true', help='decide again from the saved prepare.json and walk.json')
    ap.add_argument('--out', help='results folder (default ./igor-audits)')
    ap.add_argument('--date', help='results sub-folder date (default today)')
    ap.add_argument('--headed', action='store_true', help='show the browser (often passes a bot check)')
    ap.add_argument('--no-open-browser', action='store_true')
    ap.add_argument('--keys', action='store_true', help='show which optional keys this machine has')
    args = ap.parse_args()
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
    if args.keys:
        for k, v in keys.which().items():
            print(f"{'yes' if v else 'no ':3}  {k}")
        return
    if not args.domain:
        ap.error('give a store domain or URL')
    sys.exit(asyncio.run(main_async(args)))


if __name__ == '__main__':
    main()
