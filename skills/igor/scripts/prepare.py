"""S0, Igor's preparation: everything read once, before any watched session.

One plain desktop visit of the homepage (no pop-up is watched) collects: the store's real origin, the pop-up
app and its rules (Klaviyo's full-forms definition), the menu's categories, three products with a variant in
stock, language versions, ad pixels. Then, without a browser and only with your keys (keys.py): Similarweb (main market, channels, keywords),
live ads' landing links (Meta Ad Library, Google paid results) and the nearest sale from the calendar.
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from urllib.parse import urlparse

from klaviyo_parse import parse_full_forms
from geo import CONSENT_MARKETS, pretend_country

POPUP_VENDORS = {
    'privy': r'privy\.com', 'justuno': r'justuno\.com|jst\.ai', 'omnisend': r'omnisend\.com|omnisnippet',
    'optimonk': r'optimonk\.com', 'wisepops': r'wisepops\.(com|net)', 'poptin': r'poptin\.com',
    'attentive': r'attn\.tv|attentivemobile\.com', 'postscript': r'postscript\.io', 'sumo': r'sumo\.com|sumome\.com',
    'getsitecontrol': r'getsitecontrol\.com', 'sleeknote': r'sleeknote\.com', 'amped': r'//([a-z0-9-]+\.)?amped\.io',
    'wheelio': r'wheelio-app\.com', 'mailchimp_popup': r'chimpstatic\.com', 'shopify_forms': r'forms\.shopifyapps\.com|shopify-forms',
    'popupsmart': r'popupsmart\.com', 'recart': r'recart\.com', 'tada': r'trytada\.com', 'claspo': r'claspo\.io',
    'smsbump_yotpo_sms': r'smsbump\.com', 'spin_a_sale': r'spinasale', 'pop_convert': r'popconvert', 'alia': r'alia-prod\.com',
    'klaviyo': r'klaviyo\.com',
}
PIXELS = {
    'meta': r'connect\.facebook\.net/[^"\']*fbevents|fbq\(\s*["\']init|"pixel_id"',
    'tiktok': r'analytics\.tiktok\.com/i18n/pixel|ttq\.load\(|pixelCode',
    'google_ads': r'googleadservices\.com|["\']AW-\d{6,}',
    'pinterest': r's\.pinimg\.com/ct/core\.js|pintrk\(\s*["\']load',
    'snapchat': r'sc-static\.net/scevent|snaptr\(\s*["\']init',
    'microsoft_ads': r'bat\.bing\.com/bat\.js',
}
DESKTOP = dict(viewport={'width': 1440, 'height': 900}, device_scale_factor=1,
               user_agent='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/141.0.0.0 Safari/537.36')

HOME_JS = r"""() => {
  const abs = h => { try { return new URL(h, location.href); } catch (e) { return null; } };
  const cats = [], seen = new Set();
  for (const a of document.querySelectorAll('header a[href], nav a[href], [role=navigation] a[href]')) {
    const u = abs(a.getAttribute('href')); if (!u || u.host !== location.host) continue;
    const p = u.pathname.replace(/\/$/, '');
    if (!/^\/(collections|category|categories|shop|c)\/[^/]+$/i.test(p) || /\/(all|sale)$/i.test(p) || seen.has(p)) continue;
    seen.add(p); cats.push({path: p, name: (a.innerText || a.textContent || '').replace(/\s+/g, ' ').trim().slice(0, 60)});
  }
  const langs = [...document.querySelectorAll('link[rel=alternate][hreflang]')].map(l => ({lang: l.hreflang, href: l.href}));
  return {cats: cats.slice(0, 12), langs, html_lang: document.documentElement.lang || null, title: document.title};
}"""
PRODUCTS_JS = r"""async () => {
  try { const r = await fetch('/products.json?limit=40'); if (!r.ok) return null; return (await r.json()).products || []; }
  catch (e) { return null; }
}"""


class KlaviyoNet:
    """Saves Klaviyo's form definition (full-forms JSON) and notes which pop-up apps load."""
    def __init__(self, out: Path):
        self.out, self.vendors, self.forms_file, self.klaviyo_js = out, {}, None, False

    async def on_response(self, r):
        u = r.url
        for name, rx in POPUP_VENDORS.items():
            if re.search(rx, u, re.I):
                self.vendors.setdefault(name, 0)
                self.vendors[name] += 1
        if 'klaviyo' in u and ('onsite/js' in u or 'klaviyo.js' in u):
            self.klaviyo_js = True
        if 'full-forms' in u and 'klaviyo' in u:
            try:
                body = await r.json()
            except Exception:
                return
            p = self.out / 'klaviyo_full_forms.json'
            p.write_text(json.dumps(body, indent=1), encoding='utf-8')
            self.forms_file = p.name


def pick_products(products, n=3):
    """Up to n products with an available variant, of different types where the catalogue allows."""
    skip = re.compile(r'gift[- ]?card|e-?gift|voucher|sample|insurance|shipping[- ]protection|route-|donation', re.I)
    ok = []
    for p in products or []:
        if skip.search(p.get('handle', '') + ' ' + p.get('title', '')):
            continue
        v = next((v for v in p.get('variants', []) if v.get('available')), None)
        if not v:
            continue
        img = (p.get('images') or [{}])[0].get('src')
        ok.append(dict(handle=p['handle'], title=p['title'], type=p.get('product_type'), variant_id=v['id'],
                       price=v.get('price'), image=img))
    diverse = [q for i, q in enumerate(ok) if q['type'] not in [x['type'] for x in ok[:i]]] + ok
    return list({q['handle']: q for q in diverse}.values())[:n]


async def visit_home(browser, domain: str, out: Path, country: str, proxy: dict | None = None) -> dict:
    # proxy: the store's market, so a geo redirect (hunterfan.com -> hunterfan.de from Europe) does not pick the origin
    net = KlaviyoNet(out)
    ctx = await browser.new_context(**DESKTOP, locale='en-US', **({'proxy': proxy} if proxy else {}))
    await pretend_country(ctx, country, domain)
    page = await ctx.new_page()
    page.on('response', lambda r: __import__('asyncio').ensure_future(net.on_response(r)))
    urls: list[str] = []
    page.on('request', lambda r: urls.append(r.url))
    res: dict = dict(domain=domain)
    try:
        resp = await page.goto(f'https://{domain}/', wait_until='domcontentloaded', timeout=90000)  # a residential proxy takes up to 60 s on heavy homepages (ardene.com)
        await page.wait_for_timeout(8000)  # let the pop-up apps load their definitions
        res['origin'] = '{0.scheme}://{0.netloc}'.format(urlparse(page.url))
        res['status'] = resp.status if resp else None
        html = await page.content()
        res['home_html'] = html[:400000]
        res['blocked'] = bool(re.search(r'just a moment|attention required|access denied|captcha', await page.title(), re.I))
        res.update(await page.evaluate(HOME_JS))
        blob = html + '\n' + '\n'.join(urls)
        res['pixels'] = sorted(k for k, rx in PIXELS.items() if re.search(rx, blob, re.I))
        res['products'] = pick_products(await page.evaluate(PRODUCTS_JS))
        if len(res['products']) < 3:  # /products.json closed: product links on the homepage, then /products/<handle>.js
            handles = await page.evaluate(r"""() => [...new Set([...document.querySelectorAll('a[href*="/products/"]')]
                .map(a => (new URL(a.href, location.href).pathname.match(/\/products\/([^/?#]+)/) || [])[1]).filter(Boolean))].slice(0, 10)""")
            for h in handles:
                p = await page.evaluate("h => fetch('/products/' + h + '.js').then(r => r.json()).catch(() => null)", h)
                if p and p.get('variants'):
                    p['images'] = [{'src': p.get('featured_image')}]
                    p['product_type'] = p.get('type')
                    for v in p['variants']:
                        v['price'] = v.get('price') and v['price'] / 100
                    res['products'] = list({q['handle']: q for q in res['products'] + pick_products([p], 1)}.values())[:3]
                if len(res['products']) >= 3:
                    break
        await page.wait_for_timeout(2000)
    except Exception as e:
        res['error'] = f'{e.__class__.__name__}: {str(e)[:150]}'
    finally:
        await ctx.close()
    res['popup_apps'] = sorted(net.vendors)
    res['klaviyo_onsite'] = net.klaviyo_js
    res['klaviyo_rules'] = None
    if net.forms_file:
        res['klaviyo_rules'] = parse_full_forms(json.loads((out / net.forms_file).read_text(encoding='utf-8')))
    return res


def similarweb(domain: str) -> dict:
    """Main market, channel shares and top keywords from Similarweb through RapidAPI (your RAPIDAPI_KEY)."""
    import keys
    import requests
    key = keys.get('RAPIDAPI_KEY')
    if not key:
        return dict(error='no RAPIDAPI_KEY: Similarweb skipped')
    host = 'similarweb-api-pro.p.rapidapi.com'
    try:
        r = requests.get(f'https://{host}/website-overview', params={'url': f'https://{domain}'}, timeout=(10, 40),
                         headers={'x-rapidapi-key': key, 'x-rapidapi-host': host})
        data = r.json() if r.status_code == 200 else dict(error=f'HTTP {r.status_code}')
    except Exception as e:  # noqa: BLE001 - a failing service must not stop the audit
        return dict(error=f'{e.__class__.__name__}: {str(e)[:150]}')
    if not data or data.get('error') or data.get('success') is False:
        return dict(error=str((data or {}).get('error') or 'no answer'))
    data = data.get('data', data)
    countries = (data.get('audience') or {}).get('topCountries') or []
    shares = {str(s.get('source', '')).lower(): s.get('share') for s in (data.get('traffic') or {}).get('sources') or []}
    kws = [k.get('name') for k in (data.get('traffic') or {}).get('topKeywords') or [] if k.get('name')]
    return dict(top_country=(countries[0].get('countryCode') if countries else None),
                countries=[(c.get('countryCode'), c.get('share') or c.get('visitsShare')) for c in countries[:5]],
                channels=shares, keywords=kws[:10], visits=(data.get('engagementMetrics') or {}).get('visits'))


def market(sw: dict) -> dict:
    cc = (sw.get('top_country') or 'US').upper()
    cc = 'GB' if cc == 'UK' else cc
    return dict(country=cc, source='Similarweb top country' if sw.get('top_country') else 'default US: no Similarweb country',
                cookie_mode='decline' if cc in CONSENT_MARKETS else 'accept')


FB_PAGE = re.compile(r"facebook\.com/(?!sharer|share\.php|dialog|tr\?|plugins|profile\.php|help|policies|privacy|login|pages|groups|events|watch)([A-Za-z0-9_.\-]{2,60})", re.I)


def meta_ad_links(domain: str, origin_host: str, max_usd: float, home_html: str = '') -> dict:
    """Live Meta ads whose landing link points to the store, from the Meta Ad Library through Apify (your APIFY_TOKEN).
    The store's Facebook page is read from its own homepage links."""
    import keys
    import requests
    token = keys.get('APIFY_TOKEN')
    if not token:
        return dict(status='skipped: no APIFY_TOKEN', links=[])
    m = FB_PAGE.search(home_html or '')
    if not m:
        return dict(status='no_facebook_page_on_site', links=[])
    page = m.group(1).rstrip('/.')
    try:
        r = requests.post('https://api.apify.com/v2/acts/apify~facebook-ads-scraper/run-sync-get-dataset-items',
                          params={'token': token, 'maxTotalChargeUsd': max_usd, 'timeout': 300}, timeout=360,
                          json={'startUrls': [{'url': f'https://www.facebook.com/{page}'}], 'resultsLimit': 30, 'activeStatus': 'active'})
        items = r.json() if r.status_code in (200, 201) else []
    except Exception as e:  # noqa: BLE001
        return dict(status=f'error: {e.__class__.__name__}: {str(e)[:120]}', links=[], page=page)
    host = origin_host.removeprefix('www.')
    links = []
    for it in items if isinstance(items, list) else []:
        snap = it.get('snapshot') or {}
        card = (snap.get('cards') or [{}])[0]
        url = it.get('linkUrl') or snap.get('linkUrl') or card.get('linkUrl') or snap.get('link_url') or card.get('link_url')
        if url and host in (urlparse(url).netloc or ''):
            links.append(url)
    return dict(status='ok' if links else 'no_live_ads_to_the_store', page=page, ads_seen=len(items) if isinstance(items, list) else 0,
                links=list(dict.fromkeys(links))[:5])


def google_ad_links(domain: str, brand: str, keywords: list[str], country: str) -> dict:
    """Google search ads that point to the store: paid results for the brand and the store's top keywords,
    from DataForSEO (your DATAFORSEO_LOGIN and DATAFORSEO_PASSWORD)."""
    import keys
    import requests
    login, pw = keys.get('DATAFORSEO_LOGIN'), keys.get('DATAFORSEO_PASSWORD')
    if not (login and pw):
        return dict(status='skipped: no DATAFORSEO_LOGIN / DATAFORSEO_PASSWORD', links=[])
    locations = {'US': 2840, 'GB': 2826, 'CA': 2124, 'AU': 2036, 'DE': 2276, 'FR': 2250, 'NL': 2528, 'IE': 2372}
    host = domain.removeprefix('www.')
    links, asked = [], []
    for q in [brand] + [k for k in keywords if brand.lower() not in k.lower()][:2]:
        if not q:
            continue
        asked.append(q)
        try:
            r = requests.post('https://api.dataforseo.com/v3/serp/google/organic/live/advanced', auth=(login, pw), timeout=90,
                              json=[{'keyword': q, 'location_code': locations.get(country, 2840), 'language_code': 'en', 'depth': 10}])
            resp = r.json()
        except Exception as e:  # noqa: BLE001
            return dict(status=f'error: {e.__class__.__name__}: {str(e)[:120]}', links=links, asked=asked)
        for task in resp.get('tasks') or []:
            for res in task.get('result') or []:
                for it in res.get('items') or []:
                    if it.get('type') == 'paid' and host in (urlparse(it.get('url') or '').netloc or ''):
                        links.append(it['url'])
    return dict(status='ok' if links else 'no_paid_results_to_the_store', asked=asked, links=list(dict.fromkeys(links))[:5])


def brand_of(domain: str, title: str | None) -> str:
    stem = domain.removeprefix('www.').split('.')[0]
    t = (title or '').split('|')[0].split('–')[0].split('-')[0].strip()
    return t if 2 < len(t) < 40 else stem


def nearest_sale(country: str):
    from sales_calendar import nearest
    return nearest(country)


def hash_name(s: str) -> str:
    return hashlib.md5(s.encode()).hexdigest()[:8]
