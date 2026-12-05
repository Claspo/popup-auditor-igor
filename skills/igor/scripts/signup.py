"""S13, Igor's test signup: only on your own store or with its owner's permission.

Runs only when the store's owner agreed and with the tester's own inbox. On the welcome pop-up of a new visitor:
every step is recorded with a screenshot; a choice step is answered with its first option; an email field gets the
tester's address (a phone field is never filled, only recorded); a game is played with its own button; then the
thank-you step is read (code shown, "check your email", or nothing) and the code is tried in a Shopify cart.
The welcome email (MX9) is checked by hand in the tester's inbox: this script cannot read it.
"""
from __future__ import annotations

import asyncio
import re
import time
from urllib.parse import quote

CODE = re.compile(r"\b(?=[A-Z0-9-]*\d)(?=[A-Z0-9-]*[A-Z])[A-Z0-9-]{5,20}\b")
CHECK_EMAIL = re.compile(r"check your (email|inbox)|sent (you )?an? (email|code)|on its way to your inbox|in your inbox", re.I)
GAME = re.compile(r"\b(spin|wheel|scratch|mystery|try your luck|reveal|pick a (box|gift|card)|slot)\b", re.I)
PRIZE = re.compile(r"(you('ve| have)? (won|got|unlocked)|congrat\w*|your prize|winner)[^.!]{0,80}", re.I)

STEP_JS = r"""(paId) => {
  const host = document.querySelector(`[data-pa-id="${paId}"]`); if (!host) return null;
  const deep = sel => [...host.querySelectorAll(sel), ...[host, ...host.querySelectorAll('*')].filter(n => n.shadowRoot).flatMap(n => [...n.shadowRoot.querySelectorAll(sel)])];
  const vis = el => { const r = el.getBoundingClientRect(); return r.width > 2 && r.height > 2; };
  const inputs = deep('input, select, textarea').filter(vis);
  const email = inputs.find(i => i.type === 'email' || /email/i.test(i.name + ' ' + i.placeholder + ' ' + (i.autocomplete || '')));
  const tel = inputs.find(i => i.type === 'tel' || /phone/i.test(i.name + ' ' + i.placeholder));
  const buttons = deep('button, [role=button], input[type=submit], a, label').filter(vis)
    .map(b => (b.innerText || b.value || '').replace(/\s+/g, ' ').trim()).filter(t => t && t.length < 60);
  return {text: (host.innerText || '').replace(/\s+/g, ' ').trim().slice(0, 800), has_email: !!email, has_tel: !!tel,
          choices: inputs.filter(i => i.type === 'radio' || i.type === 'checkbox').length, buttons: buttons.slice(0, 12)};
}"""
FILL_JS = r"""([paId, value]) => {
  const host = document.querySelector(`[data-pa-id="${paId}"]`); if (!host) return 'no host';
  const deep = sel => [...host.querySelectorAll(sel), ...[host, ...host.querySelectorAll('*')].filter(n => n.shadowRoot).flatMap(n => [...n.shadowRoot.querySelectorAll(sel)])];
  const email = deep('input').find(i => i.type === 'email' || /email/i.test(i.name + ' ' + i.placeholder + ' ' + (i.autocomplete || '')));
  if (!email) return 'no email field';
  email.focus();
  Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set.call(email, value);
  email.dispatchEvent(new Event('input', {bubbles: true})); email.dispatchEvent(new Event('change', {bubbles: true}));
  const form = email.closest('form');
  const btn = (form ? [...form.querySelectorAll('button, input[type=submit]')] : deep('button, input[type=submit]'))
    .find(b => !/close|dismiss|no,? thanks|×/i.test((b.innerText || b.value || b.getAttribute('aria-label') || '')));
  if (btn) { btn.click(); return 'clicked: ' + (btn.innerText || btn.value || '').trim().slice(0, 40); }
  if (form && form.requestSubmit) { form.requestSubmit(); return 'form submit'; }
  return 'no button';
}"""
CLICK_JS = r"""([paId, pattern]) => {
  const host = document.querySelector(`[data-pa-id="${paId}"]`); if (!host) return null;
  const re = new RegExp(pattern, 'i');
  const all = [...host.querySelectorAll('button, [role=button], a, label, input[type=radio]'),
    ...[host, ...host.querySelectorAll('*')].filter(n => n.shadowRoot).flatMap(n => [...n.shadowRoot.querySelectorAll('button, [role=button], a, label')])];
  const b = all.find(x => { const r = x.getBoundingClientRect(); return r.width > 2 && r.height > 2 && re.test((x.innerText || x.value || x.getAttribute('aria-label') || '').trim()); });
  if (b) { b.click(); return (b.innerText || b.value || '').trim().slice(0, 40) || 'clicked'; }
  return null;
}"""
OPENER = r"^(yes|claim|unlock|get|reveal|spin|continue|next|sign ?up|join|subscribe|i want|count me in|show|let'?s go|play)"
SKIP = r"^(no,? thanks|skip|not now|maybe later|continue without|i don'?t want)"


async def find_capture(s, page, seconds=45):
    import walk
    t0 = time.monotonic()
    while time.monotonic() - t0 < seconds:
        try:
            snap = await page.evaluate(walk.JS['detect'])
        except Exception:
            await asyncio.sleep(0.5)
            continue
        for o in snap['overlays']:
            if o['kind'] == 'capture_form':
                return o
        if time.monotonic() - t0 > 8:
            await s.answer_cookie(page, 'signup', 0)
        await asyncio.sleep(0.5)
    return None


async def current_capture(page):
    import walk
    try:
        snap = await page.evaluate(walk.JS['detect'])
    except Exception:
        return None
    cf = [o for o in snap['overlays'] if o['kind'] in ('capture_form', 'vendor_overlay', 'other_overlay')]
    return cf[0] if cf else None


async def check_code(s, ctx, code):
    prods = s.c.get('products') or []
    if not prods:
        return dict(applied=None, fact='no product to put in the cart')
    origin = s.c['origin']
    page = await ctx.new_page()
    try:
        await page.goto(origin + '/', wait_until='domcontentloaded', timeout=45000)
        await page.evaluate("""async ([b, id]) => fetch(b + '/cart/add.js', {method: 'POST', headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({id, quantity: 1})})""", [origin, prods[0]['variant_id']])
        await page.goto(f'{origin}/discount/{quote(code)}?redirect=/cart', wait_until='domcontentloaded', timeout=45000)
        await page.wait_for_timeout(4000)
        cart = await page.evaluate("async (b) => (await fetch(b + '/cart.js')).json()", origin)
        disc = (cart.get('total_discount') or 0) / 100
        titles = [a.get('title') for a in cart.get('cart_level_discount_applications', [])]
        titles += [a.get('discount_application', {}).get('title') for it in cart.get('items', []) for a in it.get('line_level_discount_allocations', [])]
        applied = disc > 0 or any(code.lower() == (t or '').lower() for t in titles)
        return dict(applied=applied, discount=disc, cart_total=(cart.get('original_total_price') or 0) / 100,
                    screenshot=await s.shot(page, 0, 'code_in_cart'))
    except Exception as e:
        return dict(applied=None, fact=f'code check failed: {e.__class__.__name__}')
    finally:
        await page.close()


async def test_signup(s, page, ctx, email: str) -> dict:
    res: dict = dict(email_used=email, steps=[])
    t0, rec = await s.goto(page, 'signup_home', s.c['origin'] + '/')
    if not s.ok(rec):
        return dict(res, error='homepage did not open')
    form = await find_capture(s, page)
    if not form:
        return dict(res, form_found=False, error='no email pop-up showed on the homepage in 45 s')
    res['form_found'] = True
    submitted = False
    for i in range(6):
        info = await page.evaluate(STEP_JS, form['pa_id'])
        if not info:
            form = await current_capture(page)
            if not form:
                break
            info = await page.evaluate(STEP_JS, form['pa_id'])
            if not info:
                break
        step = dict(n=i + 1, text=info['text'][:400], has_email=info['has_email'], has_tel=info['has_tel'],
                    choices=info['choices'], buttons=info['buttons'], screenshot=await s.shot(page, 0, f'signup_step{i + 1}'))
        res['steps'].append(step)
        if submitted:
            break
        if info['has_email']:
            step['action'] = await page.evaluate(FILL_JS, [form['pa_id'], email])
            submitted = True
            await page.wait_for_timeout(6000)
            # a game revealed after the email: play it with its own button
            if GAME.search(info['text']) or any(GAME.search(b) for b in info['buttons']):
                played = await page.evaluate(CLICK_JS, [form['pa_id'], r'spin|scratch|reveal|play|try your luck|open'])
                if played:
                    res['game_played_with'] = played
                    await page.wait_for_timeout(8000)
            continue
        if info['has_tel']:
            step['action'] = 'phone step recorded, not filled'
            skipped = await page.evaluate(CLICK_JS, [form['pa_id'], SKIP])
            step['skipped_with'] = skipped
            if not skipped:
                break
            await page.wait_for_timeout(2500)
            continue
        if GAME.search(info['text']) and not info['has_email']:
            played = await page.evaluate(CLICK_JS, [form['pa_id'], r'spin|scratch|reveal|play|try your luck|open'])
            step['action'] = f'game: {played}'
            if played:
                res['game_played_with'] = played
            await page.wait_for_timeout(6000)
            continue
        clicked = await page.evaluate(CLICK_JS, [form['pa_id'], OPENER]) or (
            info['choices'] and await page.evaluate(CLICK_JS, [form['pa_id'], r'.+']))
        step['action'] = f'clicked {clicked}' if clicked else 'no way forward found'
        if not clicked:
            break
        await page.wait_for_timeout(2500)
    after = res['steps'][-1]['text'] if res['steps'] else ''
    if submitted:
        cur = await current_capture(page)
        if cur:
            after = (await page.evaluate(STEP_JS, cur['pa_id']) or {}).get('text') or cur['text']
        res['after_text'] = after[:600]
        res['after_screenshot'] = await s.shot(page, 0, 'signup_after')
        codes = [c for c in CODE.findall(after) if c not in ('BLACK', 'FRIDAY')]
        res['code_shown'] = codes[0] if codes else None
        res['check_email'] = bool(CHECK_EMAIL.search(after))
        res['prize_text'] = (PRIZE.search(after) or [None])[0]
        res['asks_phone_next'] = 'phone' in after.lower() or any(st['has_tel'] for st in res['steps'][1:])
        if res['code_shown']:
            res['code_check'] = await check_code(s, ctx, res['code_shown'])
    res['submitted'] = submitted
    res['signed_up_at'] = time.strftime('%Y-%m-%d %H:%M', time.gmtime()) + ' UTC'
    return res
