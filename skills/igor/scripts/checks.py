"""Igor's 49 checks (version 1): one record per check from the walk and the model's answers.

Status answers the check as it is phrased: `yes`, `no`, or `not_verified` (with the reason). Facts only: no advice.
`code_pass()` decides what code can and lists what the model must answer; `final()` merges the model's answers.
"""
from __future__ import annotations

import re

VERSION = 1
GROUPS = [
    ('Presence', ['E1', 'E2', 'E3', 'E4']),
    ('Targeting: lifecycle', ['LC1', 'LC2', 'LC3']),
    ('Targeting: traffic source', ['TS1', 'TS2', 'TS3', 'TS4']),
    ('Targeting: on-site behaviour', ['BH1', 'BH2', 'BH3', 'BH4', 'BH5']),
    ('Triggers', ['TR1', 'TR2', 'TR3', 'TR4', 'TR5', 'TR6']),
    ('Offer', ['OF1', 'OF2', 'OF3', 'OF4', 'OF5', 'OF6', 'OF7', 'OF8', 'OF9']),
    ('Mechanics', ['MX1', 'MX2', 'MX3', 'MX4', 'MX5', 'MX6', 'MX7', 'MX8', 'MX9', 'MX10']),
    ('Design', ['DS1', 'DS2', 'DS3', 'DS4', 'DS5']),
    ('Sales', ['SL1', 'SL2', 'SL3']),
]
TITLES = {
    'E1': 'An email pop-up shows anywhere on the site', 'E2': 'Pop-ups without a contact field',
    'E3': 'A signup form in the footer (not a pop-up)', 'E4': 'Signup forms embedded in pages (not pop-ups)',
    'LC1': 'A new visitor on the homepage sees a welcome pop-up', 'LC2': 'A returning visitor sees a different pop-up from a new one',
    'LC3': 'A subscriber does not see the welcome pop-up again',
    'TS1': 'A visitor landing on a product page from an ad sees a welcome pop-up', 'TS2': 'The pop-up depends on the traffic source',
    'TS3': 'The pop-up depends on country or language', 'TS4': 'Where traffic comes from: channels, keywords, ad pixels',
    'BH1': 'The pop-up depends on the page: home, category, product', 'BH2': 'A browsing visitor who leaves sees a browse-abandonment pop-up',
    'BH3': "A cart-abandonment pop-up uses the cart's contents", 'BH4': 'No welcome pop-up with a discount in the cart',
    'BH5': 'No welcome pop-up with a discount at checkout',
    'TR1': 'Timing: delay, scroll, number of pages', 'TR2': 'Exit intent on desktop is set and fires', 'TR3': 'Exit intent on mobile is set and fires',
    'TR4': 'The pop-up waits for an answer to the cookie banner', 'TR5': 'A teaser stays after close and reopens the pop-up',
    'TR6': 'The email pop-up does not overlap other pop-ups',
    'OF1': 'Incentive type', 'OF2': 'Discount size', 'OF3': "The welcome offer is repeated in the site's hero",
    'OF4': 'Welcome vs exit: same offer?', 'OF5': 'New vs returning visitor: same offer?', 'OF6': 'New vs subscribed visitor: same offer?',
    'OF7': 'Product page direct vs from an ad: same offer?', 'OF8': 'Pop-up text and image fit the page: category or product',
    'OF9': 'Pop-up text fits the ad the visitor came from',
    'MX1': 'Multi-step pop-up', 'MX2': 'A question as the first step (micro-commitment)', 'MX3': 'Quiz or choice (branching)',
    'MX4': 'Luck & Chance game: which one and how it works', 'MX5': "The game's promise vs the real prize", 'MX6': 'Countdown timer in the pop-up',
    'MX7': 'Collects a phone number', 'MX8': 'After signup: a code now, "check your email", or nothing',
    'MX9': 'The welcome email arrives, and after how many minutes', 'MX10': 'The code works in the cart',
    'DS1': "Pop-up in the brand's colours, the button is readable", 'DS2': 'The pop-up shows correctly on phones, tablet, desktop',
    'DS3': 'The keyboard does not hide the field', 'DS4': "The pop-up is translated into the site's language",
    'DS5': 'Consent text under the email or phone field',
    'SL1': 'The site runs a sale for the nearest big holiday or sale', 'SL2': 'The sale does not conflict with the email pop-up',
    'SL3': "The email pop-up already carries the nearest sale's theme",
}
TEXT_IDS = ['BH3', 'OF1', 'OF2', 'OF4', 'OF5', 'OF6', 'OF7', 'OF8', 'OF9', 'MX5', 'MX8', 'SL3']
VISION_IDS = ['E2', 'E3', 'OF3', 'MX4', 'SL1', 'SL2']
GAME = re.compile(r'\b(spin|wheel|scratch|mystery box|try your luck|slot machine|pick a (box|gift)|reveal your (prize|discount))\b', re.I)
TIMER = re.compile(r'\b\d{1,2}\s?:\s?\d{2}\b|ends in|expires in|countdown|hours? left|minutes? left', re.I)
CONSENT = re.compile(r'consent|agree|terms|privacy|unsubscribe|msg (&|and) data|message frequency|reply stop', re.I)


# ---------- helpers over the walk ----------

def is_email_popup(e):
    """Set by the walk (walk.email_popup): a contact field, or a yes/no offer step that leads to one."""
    if e.get('event') != 'appeared':
        return False
    if 'email_popup' in e:
        return e['email_popup']
    return e['kind'] == 'capture_form' or (e['kind'] == 'vendor_overlay' and e.get('has_email'))


def pops(walk, key, step=None, after=None):
    """Email pop-ups of one session (key like 'S1_desktop'), optionally of one step / after a time."""
    evs = (walk.get(key) or {}).get('events', [])
    return [e for e in evs if is_email_popup(e) and (step is None or e['step'] == step)
            and (after is None or e['t_from_load_s'] >= after)]


def sig(e):
    """A pop-up's identity across sessions: Klaviyo form id, or its first words."""
    return e.get('klaviyo_form_id') or re.sub(r'\W+', ' ', (e.get('text') or '').lower()).strip()[:60]


def ev_ref(e, key):
    return dict(session=key, step=e.get('step'), t_from_load_s=e.get('t_from_load_s'), screenshot=e.get('screenshot'))


def ran(walk, key):
    r = walk.get(key)
    return bool(r) and any('error' not in s and not s.get('blocked') and not s.get('skipped') and s.get('requested')
                           for s in r.get('steps', []))


def exits(walk, key):
    return [e for e in (walk.get(key) or {}).get('events', []) if e.get('event') == 'exit_intent']


def luminance(rgb):
    def ch(c):
        c = c / 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = rgb
    return 0.2126 * ch(r) + 0.7152 * ch(g) + 0.0722 * ch(b)


def parse_rgb(s):
    m = re.findall(r'[\d.]+', s or '')
    if len(m) < 3 or (len(m) >= 4 and float(m[3]) < 0.1):
        return None
    return tuple(int(float(x)) for x in m[:3])


def contrast(a, b):
    a, b = parse_rgb(a), parse_rgb(b)
    if not a or not b:
        return None
    la, lb = sorted([luminance(a), luminance(b)], reverse=True)
    return round((la + 0.05) / (lb + 0.05), 1)


def rules_versions(prep):
    r = prep.get('klaviyo_rules') or {}
    return [v for v in r.get('live_versions') or [] if v.get('form_type') in ('POPUP', 'FULLSCREEN', 'FLYOUT') and (v.get('ab_allocation') or 0) > 0]


def trig(v, name):
    for g in v.get('trigger_groups') or []:
        if name in g:
            return g[name]
    return None


def first_popup(walk, keys):
    for k in keys:
        p = pops(walk, k)
        if p:
            return p[0], k
    return None, None


# ---------- the code pass ----------

def code_pass(prep: dict, walk: dict, signup_permitted: bool) -> tuple[dict, dict]:
    """Returns (records decided by code or awaiting the model, payload for the model calls)."""
    R: dict[str, dict] = {}

    def put(cid, status, fact, evidence=None, by='code', **extra):
        R[cid] = dict(id=cid, title=TITLES[cid], status=status, fact=fact, evidence=evidence or [], decided_by=by, **extra)

    keys = list(walk)
    all_pops = [(e, k) for k in keys for e in pops(walk, k)]
    vers = rules_versions(prep)
    klaviyo = bool(prep.get('klaviyo_rules'))
    S1 = {d: pops(walk, f'S1_{d}', 'home') for d in ('desktop', 'mobile')}
    welcome = S1['desktop'][0] if S1['desktop'] else (S1['mobile'][0] if S1['mobile'] else None)
    welcome_key = 'S1_desktop' if S1['desktop'] else 'S1_mobile'

    # Presence
    if all_pops:
        where = sorted({f"{k.split('_')[0]} {k.split('_')[1]} ({e['step']})" for e, k in all_pops})
        put('E1', 'yes', f'Email pop-ups showed in {len(where)} places: ' + '; '.join(where[:8]), [ev_ref(*all_pops[0])])
    else:
        put('E1', 'no', 'No email pop-up showed in any session: home, category, product, cart, checkout, exit.')
    other = [(e, k) for k in keys for e in (walk[k].get('events') or []) if e.get('event') == 'appeared'
             and e['kind'] in ('other_overlay', 'vendor_overlay') and not is_email_popup(e)]
    R['E2'] = dict(id='E2', title=TITLES['E2'], status='yes' if other else 'no', decided_by='vision' if other else 'code',
                   fact='Pop-ups without a contact field: ' + ('; '.join(sorted({(e.get('text') or '')[:60] for e, _ in other})[:5]) if other else 'none seen.'),
                   evidence=[ev_ref(e, k) for e, k in other[:2]])
    f1 = ((walk.get('S1_desktop') or {}).get('facts') or {}).get('home') or {}
    R['E3'] = dict(id='E3', title=TITLES['E3'], status='yes' if f1.get('footer_signup_form') else 'no', decided_by='vision',
                   fact=('An email field in the footer.' if f1.get('footer_signup_form') else 'No email field found in the footer.'),
                   evidence=[dict(session='S1_desktop', screenshot=(walk.get('S1_desktop') or {}).get('extra', {}).get('footer'))])
    emb = [(k, st, f) for k in keys for st, f in ((walk[k].get('facts') or {}).items()) if (f.get('embedded_signup_forms') or 0) + (f.get('embedded_klaviyo') or 0) > 0]
    put('E4', 'yes' if emb else 'no', ('Signup forms in the page body on: ' + ', '.join(sorted({st for _, st, _ in emb}))) if emb else 'No signup form in the page body.')

    # Lifecycle
    if welcome:
        put('LC1', 'yes', f"An email pop-up opened for a new visitor on the homepage at {welcome['t_from_load_s']} s, scroll {welcome['scroll_pct']}%: "
            f"\"{(welcome.get('text') or '')[:120]}\". Whether it offers an incentive: OF1.", [ev_ref(welcome, welcome_key)])
    elif ran(walk, 'S1_desktop') or ran(walk, 'S1_mobile'):
        put('LC1', 'no', 'No email pop-up on the homepage for a new visitor within 60 s, on desktop or mobile.')
    else:
        put('LC1', 'not_verified', 'The homepage did not open.', why_not_verified='homepage blocked or failed')
    lc = []
    for d in ('desktop', 'mobile'):
        a = {sig(e) for e in S1[d]}
        for k, days in ((f'S2_{d}', 1), (f'S3_{d}', 16)):
            if ran(walk, k):
                b = {sig(e) for e in pops(walk, k)}
                lc.append((d, days, a, b))
    if lc:
        diff = [(d, n, a, b) for d, n, a, b in lc if a != b]
        put('LC2', 'yes' if diff else 'no', '; '.join(f"{d} +{n} d: {'no pop-up' if not b else 'other pop-up' if b - a else 'same pop-up' if b == a else 'fewer pop-ups'}"
                                                   for d, n, a, b in lc))
    else:
        put('LC2', 'not_verified', 'Return visits did not run.', why_not_verified='S2/S3 failed')
    sign = ((walk.get('S13_desktop') or {}).get('extra') or {}).get('signup') or {}
    if not signup_permitted:
        for cid in ('LC3', 'OF6', 'MX5', 'MX8', 'MX9', 'MX10'):
            put(cid, 'not_verified', 'No permission for a test signup.', why_not_verified='no permission for a test signup')
    elif not sign.get('submitted'):
        for cid in ('LC3', 'OF6', 'MX5', 'MX8', 'MX9', 'MX10'):
            put(cid, 'not_verified', f"The test signup did not go through: {sign.get('error') or 'the form could not be submitted'}.",
                why_not_verified='test signup failed')
    else:
        again = pops(walk, 'S14_desktop')
        put('LC3', 'no' if again else 'yes', ('After the signup the email pop-up showed again: "' + (again[0].get('text') or '')[:100] + '"') if again
            else 'After the signup, the next visit (+1 day) got no email pop-up.', [ev_ref(again[0], 'S14_desktop')] if again else [])
        put('MX9', 'not_verified', f"Signed up as {sign.get('email_used')} at {sign.get('signed_up_at')}; check that inbox by hand.",
            why_not_verified='the inbox is read by hand')
        cc = sign.get('code_check')
        if cc and cc.get('applied') is not None:
            put('MX10', 'yes' if cc['applied'] else 'no', f"Code {sign.get('code_shown')} in a cart of {cc.get('cart_total')}: discount {cc.get('discount')}.",
                [dict(session='S13_desktop', screenshot=cc.get('screenshot'))])
        else:
            put('MX10', 'not_verified', 'No code was shown after the signup, so none could be tried in the cart.' if not sign.get('code_shown') else (cc or {}).get('fact', 'code check failed'),
                why_not_verified='no code to try')

    # Traffic source
    ts1 = [(e, f'S4_{d}') for d in ('desktop', 'mobile') for e in pops(walk, f'S4_{d}', 'product_a')]
    if ts1:
        put('TS1', 'yes', '; '.join(f"{k.split('_')[1]}: at {e['t_from_load_s']} s" for e, k in ts1), [ev_ref(*ts1[0])])
    elif ran(walk, 'S4_desktop') or ran(walk, 'S4_mobile'):
        put('TS1', 'no', 'A visitor landing straight on a product page got no email pop-up within 60 s, on desktop or mobile.')
    else:
        put('TS1', 'not_verified', 'No product page could be opened.', why_not_verified='no product found or page failed')
    src_rules = [v['form_id'] for v in vers if trig(v, 'JS_CUSTOM_TRIGGER') or trig(v, 'CHANNEL_TARGETING')
                 or any(re.search(r'utm|[?&]\w+=', p) for p in ((trig(v, 'URL_PATH_PATTERNS') or {}).get('whitelist') or []))]
    ad_diff = []
    for k in keys:
        if k.startswith('S11') and not k.split('_')[0].endswith('b'):
            kb = k.split('_')[0] + 'b_' + k.split('_')[1]
            if ran(walk, k) and ran(walk, kb):
                a, b = {sig(e) for e in pops(walk, k)}, {sig(e) for e in pops(walk, kb)}
                ad_diff.append((walk[k]['extra'].get('channel'), a != b))
    if src_rules or any(d for _, d in ad_diff):
        put('TS2', 'yes', ('Klaviyo rules by source on forms ' + ', '.join(src_rules) + '. ' if src_rules else '')
            + ' '.join(f"{c}: {'a different pop-up' if d else 'the same pop-up'} with the ad's parameters." for c, d in ad_diff))
    elif ad_diff or klaviyo:
        put('TS2', 'no', ('No source rules in the Klaviyo forms. ' if klaviyo else '') + ' '.join(f"{c}: the same pop-up with and without the ad's parameters." for c, _ in ad_diff))
    else:
        put('TS2', 'not_verified', 'No live ad found to enter through, and the pop-up app\'s rules are not readable.', why_not_verified='no ads and no readable rules')
    geo_rules = [v['form_id'] for v in vers if ((trig(v, 'GEO_IP') or {}) if isinstance(trig(v, 'GEO_IP'), dict) else {}).get('whitelist')
                 or any(re.match(r'\*?https?://[a-z]{2}\.', p) for p in ((trig(v, 'URL_PATH_PATTERNS') or {}).get('whitelist') or []))]
    lang_pops = pops(walk, 'S12_desktop')
    if geo_rules or (ran(walk, 'S12_desktop') and {sig(e) for e in lang_pops} != {sig(e) for e in S1['desktop']}):
        put('TS3', 'yes', ('Klaviyo geo or language rules on forms ' + ', '.join(geo_rules) + '. ' if geo_rules else '')
            + ('The language version showed a different pop-up.' if ran(walk, 'S12_desktop') else ''))
    elif klaviyo or ran(walk, 'S12_desktop'):
        put('TS3', 'no', 'No geo or language rules' + (' and the language version showed the same pop-up.' if ran(walk, 'S12_desktop') else '.'))
    else:
        put('TS3', 'not_verified', 'No language version and no readable rules.', why_not_verified='no language version, no readable rules')
    sw, px, ads = prep.get('similarweb') or {}, prep.get('pixels') or [], prep.get('ads') or {}
    parts = []
    if sw.get('channels'):
        parts.append('Similarweb channels: ' + ', '.join(f'{k} {v:.0%}' for k, v in sw['channels'].items() if isinstance(v, (int, float)) and v))
    if sw.get('keywords'):
        parts.append('top keywords: ' + ', '.join(sw['keywords'][:5]))
    if px:
        parts.append('ad pixels: ' + ', '.join(px))
    for ch, a in ads.items():
        parts.append(f"{ch} ads: {a.get('status')}" + (f" ({len(a.get('links') or [])} links)" if a.get('links') else ''))
    put('TS4', 'yes' if parts else 'not_verified', '; '.join(parts) or 'No Similarweb data and no pixels found.',
        **({} if parts else dict(why_not_verified='no traffic data')))

    # On-site behaviour
    page_sets = {}
    for k, st in (('S1_desktop', 'home'), ('S4_desktop', 'product_a'), ('S5_desktop', 'product_b'), ('S6_desktop', 'category_1'), ('S7_desktop', 'category_2')):
        if ran(walk, k):
            page_sets[st] = {sig(e) for e in pops(walk, k, st)}
    url_rules = [v['form_id'] for v in vers if (trig(v, 'URL_PATH_PATTERNS') or {}).get('whitelist') or (trig(v, 'URL_PATH_PATTERNS') or {}).get('blacklist')]
    distinct = len({frozenset(v) for v in page_sets.values()}) > 1
    put('BH1', 'yes' if distinct or url_rules else 'no',
        '; '.join(f"{p}: {len(v)} email pop-up(s)" for p, v in page_sets.items()) + ('. Klaviyo page rules on forms ' + ', '.join(url_rules) if url_rules else '')
        if page_sets else 'Pages did not open.')
    bh2 = []
    for d in ('desktop', 'mobile'):
        k = f'S4_{d}'
        ex = [e for e in exits(walk, k) if e['step'] == 'browse_3']
        if ex:
            seen = {sig(e) for e in pops(walk, k) if e['step'] != 'browse_3'}
            new = [e for e in pops(walk, k, 'browse_3', after=ex[0]['t_from_load_s']) if sig(e) not in seen]
            bh2.append((d, new))
    if bh2:
        hit = [(d, n) for d, n in bh2 if n]
        put('BH2', 'yes' if hit else 'no', '; '.join(f"{d}: {'a pop-up after the exit on the third product' if n else 'nothing after the exit on the third product'}" for d, n in bh2),
            [ev_ref(hit[0][1][0], f'S4_{hit[0][0]}')] if hit else [])
    else:
        put('BH2', 'not_verified', 'Fewer than three products could be browsed.', why_not_verified='not enough products')
    bh3 = []
    for d in ('desktop', 'mobile'):
        k = f'S9_{d}'
        ex = exits(walk, k)
        if ex:
            bh3.extend((e, k) for e in pops(walk, k, after=ex[0]['t_from_load_s']))
    cart = ((walk.get('S9_desktop') or walk.get('S9_mobile') or {}).get('extra') or {}).get('cart') or {}
    if bh3:
        R['BH3'] = dict(id='BH3', title=TITLES['BH3'], status='pending', decided_by='text', fact='', evidence=[ev_ref(*bh3[0])])
    elif cart.get('cart_items'):
        put('BH3', 'no', 'With a product in the cart, exit intent on the homepage brought no email pop-up.')
    else:
        put('BH3', 'not_verified', 'No product could be put in the cart.', why_not_verified='cart failed')
    for cid, step in (('BH4', 'cart'), ('BH5', 'checkout')):
        ks = [f'S10_{d}' for d in ('desktop', 'mobile')] + ([f'S10b_{d}' for d in ('desktop', 'mobile')] if step == 'checkout' else [])
        hit = [(e, k) for k in ks for e in pops(walk, k, step)]
        if hit:
            put(cid, 'no', f"An email pop-up showed on the {step} page: \"{(hit[0][0].get('text') or '')[:100]}\"", [ev_ref(*hit[0])])
        elif any(ran(walk, k) for k in ks):
            put(cid, 'yes', f'No email pop-up on the {step} page.')
        else:
            put(cid, 'not_verified', f'The {step} page could not be opened.', why_not_verified='cart failed')

    # Triggers
    tparts = []
    for v in vers:
        t = {n: trig(v, n) for n in ('DELAY', 'SCROLL_PERCENTAGE', 'PAGE_VISITS', 'EXIT_INTENT')}
        tparts.append(f"form {v['form_id']}: " + ', '.join(f'{n.lower()} {x}' for n, x in t.items() if x not in (None, False)))
    if welcome:
        tparts.append(f"seen: {welcome['t_from_load_s']} s after load at {welcome['scroll_pct']}% scroll")
    put('TR1', 'yes' if tparts else 'not_verified', '; '.join(tparts) or 'No pop-up and no readable rules.',
        **({} if tparts else dict(why_not_verified='no pop-up')))
    for cid, d in (('TR2', 'desktop'), ('TR3', 'mobile')):
        k = f'S8_{d}'
        ex = exits(walk, k)
        rule = any(trig(v, 'EXIT_INTENT') and (trig(v, 'DESKTOP_MOBILE_TARGET') or 'BOTH') in ('BOTH', d.upper()) for v in vers)
        if not ex:
            put(cid, 'not_verified', 'The exit test did not run.', why_not_verified='S8 failed')
            continue
        fired = [e for e in pops(walk, k) if e['t_from_load_s'] >= ex[0]['t_from_load_s'] - 0.5]
        if fired:
            put(cid, 'yes', f"An email pop-up opened right after exit intent at {fired[0]['t_from_load_s']} s: \"{(fired[0].get('text') or '')[:100]}\"", [ev_ref(fired[0], k)])
        else:
            early = [e for e in pops(walk, k) if e['t_from_load_s'] < ex[0]['t_from_load_s']]
            put(cid, 'no', (f"The welcome pop-up opened on its own at {early[0]['t_from_load_s']} s, before the first exit attempt, and was closed; "
                            if early else '') + f"exit intent at {', '.join(str(e['t_from_load_s']) for e in ex)} s on the homepage then brought no email pop-up"
                + (' although a Klaviyo form has exit intent set.' if rule else '.'), [ev_ref(early[0], k)] if early else [])
    m1 = walk.get('S1_mobile') or {}
    if prep['market']['cookie_mode'] != 'decline':
        put('TR4', 'not_verified', f"Visitors of the store's main market ({prep['market']['country']}) get no cookie banner.", why_not_verified='no cookie banner in this market')
    elif not m1:
        put('TR4', 'not_verified', 'Mobile homepage did not run.', why_not_verified='S1 mobile failed')
    else:
        banner = any(e['kind'] == 'cookie_banner' for e in m1.get('events', []) if e.get('event') == 'appeared') or any(e.get('event') == 'cookie_banner_covered' for e in m1.get('events', []))
        mp = pops(walk, 'S1_mobile', 'home')
        if not banner:
            put('TR4', 'not_verified', 'No cookie banner showed on the mobile homepage.', why_not_verified='no cookie banner seen')
        elif not mp:
            put('TR4', 'not_verified', 'No email pop-up on the mobile homepage.', why_not_verified='no pop-up')
        else:
            before = [e for e in mp if not e.get('cookie_answered')]
            put('TR4', 'no' if before else 'yes', f"The email pop-up opened at {mp[0]['t_from_load_s']} s, " + ('before the cookie banner was answered.' if before else 'only after the cookie banner was answered (left unanswered 40 s).'),
                [ev_ref(mp[0], 'S1_mobile')])
    tz = []
    for d in ('desktop', 'mobile'):
        evs = (walk.get(f'S1_{d}') or {}).get('events', [])
        closed = next((i for i, e in enumerate(evs) if e.get('event') == 'closed' and e['kind'] == 'capture_form'), None)
        if closed is not None:
            t = [e for e in evs[closed:] if e.get('event') == 'appeared' and e['kind'] == 'teaser']
            tz.append((d, t))
    teaser_rule = any(t.get('display_order') in ('DISPLAY_AFTER', 'DISPLAY_BEFORE_AND_AFTER') for v in vers for t in v.get('teasers') or [])
    if tz:
        hit = [(d, t) for d, t in tz if t]
        put('TR5', 'yes' if hit or teaser_rule else 'no', '; '.join(f"{d}: {'a teaser stayed after close' if t else 'nothing stayed after close'}" for d, t in tz)
            + ('. A Klaviyo teaser is set to show after close.' if teaser_rule else ''), [ev_ref(hit[0][1][0], f'S1_{hit[0][0]}')] if hit else [])
    else:
        put('TR5', 'not_verified', 'No email pop-up was closed on the homepage.', why_not_verified='no pop-up to close')
    ov = [(e, k) for k in keys for e in walk[k].get('events', []) if e.get('event') == 'overlap' and any(l['kind'] == 'capture_form' for l in e['layers'])]
    if ov:
        e, k = ov[0]
        put('TR6', 'no', f"On {k.split('_')[1]} ({e['step']}), {e['t_from_load_s']} s after load: " + ' + '.join(f"{l['kind']}{' (on top)' if l.get('on_top') else ''}" for l in e['layers']),
            [dict(session=k, step=e['step'], screenshot=e.get('screenshot'))])
    else:
        put('TR6', 'yes' if all_pops else 'not_verified', 'The email pop-up never shared the screen with another blocking layer.' if all_pops else 'No email pop-up.',
            **({} if all_pops else dict(why_not_verified='no pop-up')))

    # Mechanics from rules and the pop-ups seen
    seen_text = ' '.join((e.get('text') or '') for e, _ in all_pops)
    raw = prep.get('klaviyo_raw_text') or ''
    multi = [v['form_id'] for v in vers if (v.get('steps_with_inputs') or 0) >= 2]
    put('MX1', 'yes' if multi or len([st for st in sign.get('steps', []) if st.get('has_email') or st.get('has_tel') or st.get('choices')]) >= 2 else 'no',
        ('Klaviyo forms with 2+ input steps: ' + ', '.join(multi)) if multi else 'No form with two or more input steps found.')
    q_first = [v['form_id'] for v in vers if v.get('views') and not v['views'][0].get('fields') and len(v['views'][0].get('buttons') or []) >= 2]
    obs_q = [(e, k) for e, k in all_pops if e.get('first_step_question')]
    put('MX2', 'yes' if q_first or obs_q else 'no', ('First step asks a question: ' + (', '.join(q_first) or (obs_q[0][0].get('text') or '')[:100])) if q_first or obs_q else 'Every email pop-up asks for the contact on its first step.',
        [ev_ref(*obs_q[0])] if obs_q else [])
    choice = [v['form_id'] for v in vers if any(f.get('type') in ('RADIO_BUTTONS', 'CHECKBOXES', 'DROPDOWN') for f in v.get('fields') or [])]
    put('MX3', 'yes' if choice or any(st.get('choices') for st in sign.get('steps', [])) else 'no',
        ('Choice fields in forms ' + ', '.join(choice)) if choice else 'No choice or quiz step found.')
    game = [(e, k) for e, k in all_pops if GAME.search(' '.join([e.get('text') or ''] + (e.get('buttons') or [])))]
    if game:
        R['MX4'] = dict(id='MX4', title=TITLES['MX4'], status='pending', decided_by='vision', fact='', evidence=[ev_ref(*game[0])])
    else:
        put('MX4', 'no', 'No game in any email pop-up (text and buttons).')
    if signup_permitted and sign.get('submitted'):
        if sign.get('game_played_with'):
            R['MX5'] = dict(id='MX5', title=TITLES['MX5'], status='pending', decided_by='text', fact='', evidence=[dict(session='S13_desktop', screenshot=sign.get('after_screenshot'))])
        else:
            put('MX5', 'not_verified' if game else 'no', 'No game was played during the signup.' if game else 'No game in the pop-up.',
                **(dict(why_not_verified='the game could not be played') if game else {}))
        R['MX8'] = dict(id='MX8', title=TITLES['MX8'], status='pending', decided_by='text', fact='', evidence=[dict(session='S13_desktop', screenshot=sign.get('after_screenshot'))])
    put('MX6', 'yes' if 'COUNTDOWN_TIMER' in raw or TIMER.search(seen_text) else 'no',
        'A countdown timer in a pop-up.' if 'COUNTDOWN_TIMER' in raw or TIMER.search(seen_text) else 'No countdown timer in any email pop-up.')
    tel = [(e, k) for e, k in all_pops if e.get('has_tel')]
    tel_rule = [v['form_id'] for v in vers if any(f.get('type') in ('PHONE_NUMBER', 'SMS_DISCLOSURE') for f in v.get('fields') or [])]
    put('MX7', 'yes' if tel or tel_rule or any(st.get('has_tel') for st in sign.get('steps', [])) else 'no',
        ('A phone field: ' + (f"seen in {tel[0][1]}" if tel else f"Klaviyo forms {', '.join(tel_rule)}")) if tel or tel_rule else 'No phone field in any email pop-up.',
        [ev_ref(*tel[0])] if tel else [])

    # Design
    if welcome and welcome.get('style'):
        st = welcome['style']
        c = contrast(st.get('button_bg'), st.get('button_fg'))
        site = f1.get('brand_colors') or {}
        put('DS1', 'yes' if c and c >= 3 else ('no' if c else 'not_verified'),
            f"Pop-up button {st.get('button_bg')} with text {st.get('button_fg')}: contrast {c}:1 (3:1 is the readable minimum for large text). "
            f"Site's button: {site.get('button_bg')}.", [ev_ref(welcome, welcome_key)], **({} if c else dict(why_not_verified='button colours not readable')))
    else:
        put('DS1', 'not_verified', 'No email pop-up on the homepage to measure.', why_not_verified='no pop-up')
    mp = pops(walk, 'S1_mobile')
    if mp and mp[0].get('mobile_fit'):
        fits = [('phone 390', mp[0]['mobile_fit'])] + [(f"{x['size']} {x['width']}", x['fit']) for x in (mp[0].get('device_sweep') or []) if x.get('fit')]
        dp = pops(walk, 'S1_desktop')
        fits += [(f"{x['size']} {x['width']}", x['fit']) for x in ((dp[0].get('device_sweep') or []) if dp else []) if x.get('fit')]
        bad = [(n, f) for n, f in fits if not f.get('content_fits_screen') or not (f.get('main_button') or {}).get('visible_without_scroll', True)
               or not (f.get('close_button') or {}).get('on_screen', True)]
        put('DS2', 'no' if bad else 'yes', ('Does not fit: ' + '; '.join(f"{n}: " + ', '.join(x for x, ok in (('content wider or taller than the screen', f.get('content_fits_screen')),
                ('main button below the fold', (f.get('main_button') or {}).get('visible_without_scroll', True)), ('close button off screen', (f.get('close_button') or {}).get('on_screen', True))) if not ok) for n, f in bad))
            if bad else 'Fits on ' + ', '.join(n for n, _ in fits) + ': content on screen, main button and close visible.', [ev_ref(mp[0], 'S1_mobile')])
        share = mp[0]['mobile_fit'].get('contact_field_bottom_share')
        if share is None:
            put('DS3', 'not_verified', 'The first step has no contact field.', why_not_verified='no contact field on the first step')
        else:
            put('DS3', 'yes' if share <= 0.55 else 'no', f"The contact field ends at {int(share * 100)}% of the screen height; the phone keyboard covers about the bottom 45%.", [ev_ref(mp[0], 'S1_mobile')])
    else:
        put('DS2', 'not_verified', 'No email pop-up on the mobile homepage.', why_not_verified='no pop-up on mobile')
        put('DS3', 'not_verified', 'No email pop-up on the mobile homepage.', why_not_verified='no pop-up on mobile')
    lang = prep.get('language') or {}
    if not lang.get('href'):
        put('DS4', 'not_verified', 'The site has no other language version.', why_not_verified='one language only')
    elif not ran(walk, 'S12_desktop'):
        put('DS4', 'not_verified', 'The language version did not open.', why_not_verified='S12 failed')
    elif not lang_pops:
        put('DS4', 'no', f"The {lang.get('lang')} version shows no email pop-up.")
    else:
        same = any((e.get('text') or '')[:80] == (w.get('text') or '')[:80] for e in lang_pops for w in S1['desktop'])
        put('DS4', 'no' if same else 'yes', f"The {lang.get('lang')} version's pop-up: \"{(lang_pops[0].get('text') or '')[:100]}\"" + (' (same text as the main version)' if same else ''),
            [ev_ref(lang_pops[0], 'S12_desktop')])
    cons = [(e, k) for e, k in all_pops if (e.get('style') or {}).get('consent_text') or CONSENT.search(e.get('text') or '')]
    put('DS5', 'yes' if cons or any(CONSENT.search(st.get('text') or '') for st in sign.get('steps', [])) else ('no' if all_pops else 'not_verified'),
        ('Consent text: "' + (((cons[0][0].get('style') or {}).get('consent_text') or [''])[0] or (cons[0][0].get('text') or ''))[:160] + '"') if cons
        else 'No consent text in the email pop-ups.' if all_pops else 'No email pop-up.', [ev_ref(*cons[0])] if cons else [],
        **({} if all_pops else dict(why_not_verified='no pop-up')))

    # Model-decided checks wait as pending
    for cid in ('OF1', 'OF2', 'OF4', 'OF5', 'OF7', 'OF8', 'OF9', 'SL3'):
        R.setdefault(cid, dict(id=cid, title=TITLES[cid], status='pending', decided_by='text', fact='', evidence=[]))
    if signup_permitted and sign.get('submitted'):
        R['OF6'] = dict(id='OF6', title=TITLES['OF6'], status='pending', decided_by='text', fact='', evidence=[])
    for cid in ('OF3', 'SL1', 'SL2'):
        R[cid] = dict(id=cid, title=TITLES[cid], status='pending', decided_by='vision', fact='',
                      evidence=[dict(session='S1_desktop', screenshot=(walk.get('S1_desktop') or {}).get('extra', {}).get('first_screen'))])

    # ---------- payload for the model ----------
    def texts(k, step=None, after=None):
        return list(dict.fromkeys((e.get('text') or '')[:400] for e in pops(walk, k, step, after)))
    ex8 = {d: (exits(walk, f'S8_{d}') or [{}])[0].get('t_from_load_s') for d in ('desktop', 'mobile')}
    of8 = {st: texts(k, st) for k, st in (('S1_desktop', 'home'), ('S4_desktop', 'product_a'), ('S5_desktop', 'product_b'),
                                          ('S6_desktop', 'category_1'), ('S7_desktop', 'category_2'))}
    names = dict(home='homepage', product_a=(prep.get('products') or [{}])[0].get('title'),
                 product_b=((prep.get('products') or [{}, {}])[1:2] or [{}])[0].get('title'),
                 category_1=((prep.get('categories') or [{}])[0:1] or [{}])[0].get('name'),
                 category_2=((prep.get('categories') or [{}, {}])[1:2] or [{}])[0].get('name'))
    of8_match = []
    for st, ts in of8.items():
        n = (names.get(st) or '').lower()
        if n and st != 'home' and any(n[:25] in t.lower() for t in ts):
            of8_match.append(st)
    ads_pay = []
    for k in keys:
        if k.startswith('S11') and not k.split('_')[0].endswith('b'):
            kb = k.split('_')[0] + 'b_' + k.split('_')[1]
            ads_pay.append(dict(channel=walk[k]['extra'].get('channel'), link=walk[k]['extra'].get('link'),
                                landing_title=((walk[k].get('facts') or {}).get('ad_landing') or {}).get('title'),
                                popups_with_params=texts(k), popups_without_params=texts(kb) if kb in walk else None))
    sale = prep.get('sale') or {}
    text_payload = dict(
        popups=sorted({(e.get('text') or '')[:400] for e, _ in all_pops}),
        welcome=texts('S1_desktop', 'home') or texts('S1_mobile', 'home'),
        exit=texts('S8_desktop', after=ex8['desktop']) + texts('S8_mobile', after=ex8['mobile']),
        returning=texts('S2_desktop') + texts('S3_desktop') + texts('S2_mobile') + texts('S3_mobile'),
        subscriber=texts('S14_desktop') if 'S14_desktop' in walk else None,
        cart_exit=[(e.get('text') or '')[:400] for e, _ in bh3], cart=cart.get('items'), cart_total=cart.get('cart_total'),
        pages=dict((st, dict(page=names.get(st), popups=ts)) for st, ts in of8.items()), page_name_found_in=of8_match,
        ads=ads_pay, signup=dict(steps=[st.get('text') for st in sign.get('steps', [])], after=sign.get('after_text'),
                                 game_played_with=sign.get('game_played_with'), prize_text=sign.get('prize_text'),
                                 code_shown=sign.get('code_shown'), check_email=sign.get('check_email')) if sign.get('submitted') else None,
        sale=sale)
    shots = dict(
        E2=[e.get('screenshot') for e, _ in other[:2]],
        E3=[(walk.get('S1_desktop') or {}).get('extra', {}).get('footer')],
        OF3=[(walk.get('S1_desktop') or {}).get('extra', {}).get('first_screen')] + ([welcome.get('screenshot')] if welcome else []),
        MX4=[e.get('screenshot') for e, _ in game[:2]],
        SL1=[(walk.get('S1_desktop') or {}).get('extra', {}).get('first_screen'), (walk.get('S1_mobile') or {}).get('extra', {}).get('first_screen')],
        SL2=[(walk.get('S1_desktop') or {}).get('extra', {}).get('first_screen')] + ([welcome.get('screenshot')] if welcome else []),
    )
    vision_payload = dict(shots={k: [x for x in v if x and not x.startswith('screenshot failed')] for k, v in shots.items()},
                          first_screen_text=f1.get('first_screen_text'), announcement_bars=f1.get('announcement_bars'),
                          welcome_text=(welcome or {}).get('text'), sale=sale,
                          other_popups=[(e.get('text') or '')[:200] for e, _ in other[:4]])
    need_text = [c for c in TEXT_IDS if R.get(c, {}).get('status') == 'pending']
    need_vision = [c for c in VISION_IDS if R.get(c, {}).get('status') == 'pending' or (c in ('E2', 'E3') and R[c]['decided_by'] == 'vision')]
    return R, dict(text=text_payload, vision=vision_payload, need_text=need_text, need_vision=need_vision)


def final(R: dict, text: dict, vision: dict) -> list[dict]:
    """Merge the model's answers into the records, in the method's order."""
    answers = {**(text or {}).get('answers', {}), **(vision or {}).get('answers', {})}
    for cid, rec in R.items():
        a = answers.get(cid)
        if rec['status'] == 'pending' or (cid in ('E2', 'E3') and a):
            if a and a.get('answer') in ('yes', 'no'):
                rec.update(status=a['answer'], fact=a.get('fact') or rec['fact'])
                if a.get('detail'):
                    rec['detail'] = a['detail']
            elif rec['status'] == 'pending':
                rec.update(status='not_verified', fact=(a or {}).get('fact') or 'The model gave no answer.',
                           why_not_verified='model call failed or had no evidence' if not a else 'unclear from the evidence')
    order = [c for _, ids in GROUPS for c in ids]
    return [R[c] for c in order if c in R]
