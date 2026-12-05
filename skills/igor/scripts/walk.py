"""Igor's walk: the watched sessions S1-S14.

Every session is a fresh browser context (pop-up apps remember a shown or closed pop-up for 1-14 days), except
the ones that continue another visitor on purpose: S2/S3 continue S1's storage with the clock moved ahead, S14
continues S13's subscriber. The watcher (`Session.watch`): for the first 15 s nothing
is clicked, so stacked layers stay visible (TR6); then the cookie banner is answered and pop-ups are closed the
way a visitor would; every appearing layer is logged with a screenshot, seconds since load and scroll depth.
Nothing is ever submitted, except the test signup in S13, which runs only with permission.
"""
from __future__ import annotations

import asyncio
import json
import re
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlparse, urlunparse

from geo import pretend_country

HERE = Path(__file__).parent
JS = {n: (HERE / 'js' / f'{n}.js').read_text(encoding='utf-8') for n in ('detect', 'cookies', 'close_popup', 'mobile_check')}

DESKTOP = dict(viewport={'width': 1440, 'height': 900}, device_scale_factor=1,
               user_agent='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/141.0.0.0 Safari/537.36')
MOBILE = dict(viewport={'width': 390, 'height': 844}, device_scale_factor=2, is_mobile=True, has_touch=True,
              user_agent='Mozilla/5.0 (iPhone; CPU iPhone OS 18_5 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.5 Mobile/15E148 Safari/604.1')
SWEEP = {'mobile': [('phone_small', 360, 740), ('phone_large', 430, 932)], 'desktop': [('tablet', 820, 1180)]}
HANDS_OFF_S = 15
CONSENT_WAIT_S = 40          # mobile S1: the cookie banner is left unanswered this long (TR4)
EXIT_AT_S = (7, 10, 13)      # exit attempts, before most pop-ups' own delay
SCROLL_PLAN = [(4, 10), (8, 25), (12, 40), (16, 55), (20, 70), (25, 85), (30, 100), (45, 60)]
BLOCKING = {'cookie_banner', 'capture_form', 'vendor_overlay', 'other_overlay', 'geo_notice'}
POPUPS = ('capture_form', 'vendor_overlay', 'other_overlay')

PAGE_JS = r"""() => {
  const vis = el => { if (!el) return false; const r = el.getBoundingClientRect(), cs = getComputedStyle(el);
    return r.width > 2 && r.height > 2 && cs.visibility !== 'hidden' && cs.display !== 'none'; };
  const txt = (el, n) => ((el && el.innerText) || '').replace(/\s+/g, ' ').trim().slice(0, n);
  const inFixed = el => { for (let n = el; n && n !== document.body; n = n.parentElement) if (getComputedStyle(n).position === 'fixed') return true; return false; };
  const footer = [...document.querySelectorAll('footer, [role=contentinfo], #shopify-section-footer, .site-footer')].filter(vis).pop() || null;
  const emailIn = root => [...root.querySelectorAll('input[type=email], input[name*="email" i]')].filter(i => vis(i) && !inFixed(i));
  const footerForm = footer ? emailIn(footer) : [];
  const embedded = emailIn(document.body).filter(i => !(footer && footer.contains(i)));
  const H = innerHeight;
  const firstScreen = [...document.querySelectorAll('body *')].filter(el => { if (!vis(el) || inFixed(el)) return false;
    const r = el.getBoundingClientRect(); return r.top + scrollY < H && el.children.length === 0 && (el.innerText || '').trim().length > 2; })
    .map(el => el.innerText.trim()).join(' | ').replace(/\s+/g, ' ').slice(0, 1500);
  const bars = [...document.querySelectorAll('[class*="announcement" i], [id*="announcement" i], [class*="promo-bar" i], [class*="top-bar" i]')]
    .filter(vis).map(el => txt(el, 200)).filter(Boolean).slice(0, 4);
  const h1 = txt(document.querySelector('h1'), 160);
  return {url: location.href, title: document.title, h1, first_screen_text: firstScreen, announcement_bars: bars,
          footer_signup_form: footerForm.length > 0, footer_text: txt(footer, 400),
          embedded_signup_forms: embedded.length, embedded_klaviyo: [...document.querySelectorAll('div[class*="klaviyo-form-"]')].length,
          brand_colors: (() => { const b = [...document.querySelectorAll('button, .button, [class*="btn"]')].filter(vis).filter(e => !inFixed(e))[0];
              const cs = b ? getComputedStyle(b) : null; return {button_bg: cs && cs.backgroundColor, button_fg: cs && cs.color,
              body_bg: getComputedStyle(document.body).backgroundColor, text: getComputedStyle(document.body).color}; })()};
}"""
POPUP_STYLE_JS = r"""(paId) => {
  const host = document.querySelector(`[data-pa-id="${paId}"]`); if (!host) return null;
  const all = [host, ...host.querySelectorAll('*')];
  const btn = all.filter(e => /^(BUTTON|INPUT)$/.test(e.tagName) || e.getAttribute('role') === 'button')
    .filter(e => { const r = e.getBoundingClientRect(); return r.width > 20 && r.height > 15; })
    .sort((a, b) => b.getBoundingClientRect().width * b.getBoundingClientRect().height - a.getBoundingClientRect().width * a.getBoundingClientRect().height)
    .find(e => !(e.type === 'email' || e.type === 'text' || e.type === 'tel'));
  const card = all.find(e => { const r = e.getBoundingClientRect(); const bg = getComputedStyle(e).backgroundColor;
    return r.width > 200 && r.height > 150 && bg && !/rgba\(0, 0, 0, 0\)|transparent/.test(bg); });
  const cs = btn ? getComputedStyle(btn) : null;
  return {button_text: btn ? (btn.innerText || btn.value || '').trim().slice(0, 50) : null, button_bg: cs && cs.backgroundColor,
          button_fg: cs && cs.color, card_bg: card ? getComputedStyle(card).backgroundColor : null,
          consent_text: ((host.innerText || '').match(/[^.\n]*(consent|agree|terms|privacy|unsubscribe|msg ?& ?data|message frequency)[^.\n]*[.]?/ig) || []).slice(0, 3)};
}"""


OFFER = re.compile(r'\d+\s?%|[$£€]\s?\d+|\boff\b|discount|free shipping|free gift|giveaway|exclusive|reward', re.I)
NO_BUTTON = re.compile(r"^no\b|no,? thanks|not now|maybe later|i'?ll pay full|i don'?t|i (like|prefer) (my|paying|full)", re.I)


def email_popup(o) -> bool:
    """An email pop-up: a layer with a contact field, or its first step: an offer asked as a yes/no question
    ("Want 15% off? Yes please / No thanks") that leads to the contact field after the yes."""
    if o['kind'] == 'capture_form':
        return True
    if o['kind'] not in ('vendor_overlay', 'other_overlay'):
        return False
    return bool(o.get('has_email') or o.get('has_tel')) or bool(
        OFFER.search(o.get('text') or '') and any(NO_BUTTON.search(b or '') for b in o.get('buttons') or []))


def now_iso():
    return datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def strip_query(url: str) -> str:
    u = urlparse(url)
    return urlunparse(u._replace(query='', fragment=''))


class Session:
    """One watched session. `name` is the method's session id (S1, S4...), `device` desktop or mobile."""

    def __init__(self, ctx_args: dict, name: str, device: str, out: Path):
        self.c = ctx_args            # domain, origin, market, products, categories...
        self.name, self.device, self.out = name, device, out
        self.events, self.steps, self.layers, self.facts, self.extra = [], [], [], {}, {}
        self.cookie, self.shot_n = None, 0
        self.capture_hook = None     # async (page, step, overlay) on the first email pop-up of the session

    # ---------- primitives ----------
    @property
    def key(self):
        return f'{self.name}_{self.device}'

    async def shot(self, page, t, label, full=False):
        self.shot_n += 1
        name = f'{self.key}_{self.shot_n:02d}_{t:05.1f}s_{label}.jpg'
        try:
            await page.screenshot(path=str(self.out / 'shots' / name), timeout=15000, type='jpeg', quality=70, full_page=full)
            return f'shots/{name}'
        except Exception as e:
            return f'screenshot failed: {e.__class__.__name__}'

    async def goto(self, page, step, url):
        rec = dict(step=step, requested=url)
        t0 = time.monotonic()
        try:
            r = await page.goto(url, wait_until='domcontentloaded', timeout=90000)
            rec.update(status=r.status if r else None, final_url=page.url, title=(await page.title())[:120])
        except Exception as e:
            rec.update(error=f'{e.__class__.__name__}: {str(e)[:150]}')
        rec['blocked'] = bool(re.search(r'just a moment|attention required|access denied|captcha', rec.get('title', ''), re.I))
        self.steps.append(rec)
        return t0, rec

    def ok(self, rec):
        return 'error' not in rec and not rec['blocked']

    async def exit_intent(self, page, step, t):
        """Desktop: the pointer leaves through the top edge (mouseleave on body, as Klaviyo listens for).
        Mobile: a short scroll down and straight back up, which pop-up apps treat as exit on phones."""
        try:
            if self.device == 'desktop':
                await page.mouse.move(700, 400)
                await page.mouse.move(700, 2, steps=8)
                await page.evaluate('''() => { const e = {bubbles: false, cancelable: true, clientX: 700, clientY: -5, relatedTarget: null};
                    document.body.dispatchEvent(new MouseEvent('mouseleave', e));
                    document.dispatchEvent(new MouseEvent('mouseout', Object.assign({}, e, {bubbles: true}))); }''')
                how = 'pointer out through the top edge'
            else:
                d = await page.evaluate('''async () => { const h = document.scrollingElement.scrollHeight - innerHeight;
                    const d = Math.round(Math.max(120, Math.min(600, h * 0.08))); window.scrollTo(0, d);
                    await new Promise(r => setTimeout(r, 700)); window.scrollTo(0, 0); return d; }''')
                how = f'scroll down {d} px, then back up at once'
            self.events.append(dict(step=step, event='exit_intent', t_from_load_s=t, how=how))
        except Exception:
            pass

    async def close(self, page, step, o):
        res = None
        try:
            res = await page.evaluate(JS['close_popup'], o['pa_id'])
        except Exception:
            pass
        if not res:
            try:
                await page.keyboard.press('Escape')
            except Exception:
                pass
            res = {'method': 'escape'}
        self.events.append(dict(step=step, event='closed', kind=o['kind'], vendor=o['vendor'], form=o['klaviyo_form_id'], how=res))

    async def answer_cookie(self, page, step, ts):
        if self.cookie:
            return
        try:
            res = await page.evaluate(JS['cookies'], self.c['market']['cookie_mode'])
        except Exception:
            res = None
        if res:
            self.cookie = dict(step=step, t_from_load_s=ts, answered=self.c['market']['cookie_mode'], how=res)
            await asyncio.sleep(1)

    async def watch(self, page, step, seconds, t0, scroll=True, exit_at=None, hands_off=HANDS_OFF_S, close=True):
        """Watch the page for `seconds`. Hands off for `hands_off` s, then answer the cookie banner and close pop-ups.
        `exit_at`: seconds of exit-intent attempts."""
        visible, plan, last_url = {}, list(SCROLL_PLAN) if scroll else [], page.url
        acted, overlap_keys, last_sig = False, set(), None
        exits = list(exit_at or [])
        while (t := time.monotonic() - t0) < seconds:
            if page.url != last_url:
                self.events.append(dict(step=step, event='navigated', t_from_load_s=round(t, 1), url=page.url))
                last_url = page.url
                try:
                    await page.wait_for_load_state('domcontentloaded', timeout=20000)
                except Exception:
                    pass
            try:
                if plan and t >= plan[0][0]:
                    _, pct = plan.pop(0)
                    await page.evaluate(f'window.scrollTo({{top: (document.scrollingElement.scrollHeight - innerHeight) * {pct / 100}}})')
                if exits and t >= exits[0]:
                    exits.pop(0)
                    await self.exit_intent(page, step, round(t, 1))
            except Exception:
                pass
            try:
                snap = await page.evaluate(JS['detect'])
            except Exception:
                await asyncio.sleep(0.5)
                continue
            ts = snap['since_nav_start_s']
            current = {o['key']: o for o in snap['overlays']}
            sig = tuple(sorted(current))
            if sig != last_sig:
                self.layers.append(dict(step=step, t_from_load_s=ts, layers=[dict(kind=o['kind'], vendor=o['vendor'], form=o['klaviyo_form_id'],
                                         coverage_pct=o['coverage_pct'], text=o['text'][:60]) for o in current.values()]))
                last_sig = sig
            for key, o in current.items():
                if key in visible:
                    continue
                visible[key] = o
                await asyncio.sleep(0.8)  # entrance animation
                ev = dict(step=step, url=page.url, t_from_load_s=ts, scroll_pct=snap['scroll_pct'], event='appeared',
                          during_hands_off=t < hands_off, cookie_answered=bool(self.cookie), **{k: v for k, v in o.items() if k != 'key'})
                ev['screenshot'] = await self.shot(page, t, o['kind'])
                ev['email_popup'] = email_popup(o)
                ev['first_step_question'] = ev['email_popup'] and not (o.get('has_email') or o.get('has_tel'))
                if ev['email_popup'] or o['kind'] == 'vendor_overlay':
                    try:
                        ev['style'] = await page.evaluate(POPUP_STYLE_JS, o['pa_id'])
                    except Exception:
                        ev['style'] = None
                    if self.device == 'mobile':
                        try:
                            ev['mobile_fit'] = await page.evaluate(JS['mobile_check'], o['pa_id'])
                        except Exception:
                            ev['mobile_fit'] = None
                self.events.append(ev)
                if ev['email_popup'] and self.capture_hook:
                    hook, self.capture_hook = self.capture_hook, None
                    try:
                        await hook(page, step, o, ev)
                    except Exception as e:
                        ev['hook_error'] = f'{e.__class__.__name__}: {str(e)[:120]}'
                if o['kind'] == 'geo_notice':
                    await self.close(page, step, o)
                elif acted and close and o['kind'] in POPUPS:
                    await asyncio.sleep(1)
                    await self.close(page, step, o)
                elif acted and o['kind'] == 'cookie_banner':
                    await self.answer_cookie(page, step, ts)
            blocking = [o for o in current.values() if o['kind'] in BLOCKING]
            if len(blocking) >= 2:
                k = tuple(sorted(o['key'] for o in blocking))
                if k not in overlap_keys:
                    overlap_keys.add(k)
                    self.events.append(dict(step=step, event='overlap', t_from_load_s=ts, layers=[
                        dict(kind=o['kind'], vendor=o['vendor'], form=o['klaviyo_form_id'], on_top=o['on_top'], text=o['text'][:60]) for o in blocking],
                        screenshot=await self.shot(page, t, 'overlap')))
            if self.c['market']['cookie_mode'] == 'accept' and not self.cookie and hands_off < 900 and t >= 1:
                await self.answer_cookie(page, step, ts)  # a market without banners: answered at once, as if never there
            if not acted and t >= hands_off:
                acted = True
                await self.answer_cookie(page, step, ts)
                if close:
                    for o in list(current.values()):
                        if o['kind'] in POPUPS:
                            await self.close(page, step, o)
            for key in [k for k in visible if k not in current]:
                o = visible.pop(key)
                self.events.append(dict(step=step, t_from_load_s=ts, event='disappeared', kind=o['kind'], vendor=o['vendor'],
                                        form=o['klaviyo_form_id'], text=o['text'][:80]))
            await asyncio.sleep(0.5)

    async def page_facts(self, page, step):
        try:
            await page.evaluate('window.scrollTo(0, 0)')
            await asyncio.sleep(1)
            f = await page.evaluate(PAGE_JS)
        except Exception as e:
            f = dict(error=f'{e.__class__.__name__}: {str(e)[:120]}')
        self.facts[step] = f
        return f

    async def cart_via_api(self, ctx, product):
        """Put a product in the cart without rendering a page, so no pop-up gets a chance to show first."""
        base = self.c['origin']
        try:
            await ctx.request.get(base + '/', timeout=30000)
            r = await ctx.request.post(base + '/cart/add.js', timeout=20000, headers={'Content-Type': 'application/json'},
                                       data=json.dumps({'id': product['variant_id'], 'quantity': 1}))
            c = await (await ctx.request.get(base + '/cart.js', timeout=15000)).json()
            rec = dict(step='cart_via_api', status=r.status, cart_items=c.get('item_count'),
                       cart_total=c.get('total_price') and c['total_price'] / 100, currency=c.get('currency'),
                       items=[dict(title=i.get('product_title'), price=i.get('price') and i['price'] / 100) for i in c.get('items') or []])
        except Exception as e:
            rec = dict(step='cart_via_api', error=f'{e.__class__.__name__}: {str(e)[:120]}')
        self.steps.append(rec)
        return rec

    def record(self):
        return dict(session=self.name, device=self.device, steps=self.steps, cookie=self.cookie, layers=self.layers,
                    events=self.events, facts=self.facts, extra=self.extra)


# ---------- the walk ----------

class Walk:
    def __init__(self, browser, prep: dict, out: Path, parallel: int = 2, proxy=None):
        self.browser, self.p, self.out = browser, prep, out
        self.sem = asyncio.Semaphore(parallel)
        self.proxy = proxy  # callable(country) -> playwright proxy dict, or None
        self.results: dict[str, dict] = {}
        self.states: dict[str, dict] = {}
        (out / 'shots').mkdir(parents=True, exist_ok=True)

    async def context(self, device, storage_state=None, country=None):
        kw = dict(**(DESKTOP if device == 'desktop' else MOBILE), locale='en-US')
        if storage_state:
            kw['storage_state'] = storage_state
        if self.proxy:
            kw['proxy'] = self.proxy(country or self.p['market']['country'])
        ctx = await self.browser.new_context(**kw)
        await pretend_country(ctx, country or self.p['market']['country'], self.p['domain'])
        return ctx

    def session(self, name, device):
        return Session(self.p, name, device, self.out)

    async def run(self, coro_fn, name, device):
        async with self.sem:
            s = self.session(name, device)
            started = time.monotonic()
            try:
                await coro_fn(s)
            except Exception as e:
                s.steps.append(dict(step='session_error', error=f'{e.__class__.__name__}: {str(e)[:200]}'))
            rec = s.record()
            rec['seconds'] = round(time.monotonic() - started)
            self.results[s.key] = rec
            print(f'  [{s.key}] {rec["seconds"]} s, pop-ups: '
                  + ', '.join(f"{e['kind']}@{e['t_from_load_s']}s" for e in s.events if e.get('event') == 'appeared' and e['kind'] != 'cookie_banner')
                  or '-', flush=True)
            return s

    # S1: home, new visitor ---------------------------------------------------
    async def s1(self, s: Session):
        ctx = await self.context(s.device)
        page = await ctx.new_page()

        async def on_capture(page, step, o, ev):
            """The first email pop-up: device sweep (DS2) and the keyboard position (DS3) while it is open."""
            sweep = []
            base_vp = page.viewport_size
            for label, w, h in SWEEP[s.device]:
                await page.set_viewport_size({'width': w, 'height': h})
                await asyncio.sleep(1.2)
                fit = await page.evaluate(JS['mobile_check'], o['pa_id'])
                sweep.append(dict(size=label, width=w, height=h, fit=fit, screenshot=await s.shot(page, 0, f'sweep_{label}')))
            await page.set_viewport_size(base_vp)
            ev['device_sweep'] = sweep

        s.capture_hook = on_capture
        t0, rec = await s.goto(page, 'home', self.p['origin'] + '/')
        if s.ok(rec):
            hands_off = CONSENT_WAIT_S if s.device == 'mobile' and self.p['market']['cookie_mode'] == 'decline' else HANDS_OFF_S
            await s.watch(page, 'home', 60, t0, hands_off=hands_off)
            await s.page_facts(page, 'home')
            s.extra['first_screen'] = await s.shot(page, 0, 'first_screen')
            try:
                await page.evaluate('window.scrollTo(0, document.scrollingElement.scrollHeight)')
                await asyncio.sleep(1.5)
                s.extra['footer'] = await s.shot(page, 0, 'footer')
            except Exception:
                pass
            # TR5: after the pop-up was closed, does a teaser stay on the next page?
            cat = (self.p.get('categories') or [{}])[0].get('path')
            nxt = self.p['origin'] + (cat or '/')
            t0, rec2 = await s.goto(page, 'home_next_page', nxt)
            if s.ok(rec2):
                await s.watch(page, 'home_next_page', 12, t0, scroll=False, hands_off=0)
        self.states[s.key] = await ctx.storage_state()
        await ctx.close()

    # S2, S3: the same visitor returns ------------------------------------------
    def returner(self, days):
        async def run(s: Session):
            state = self.states.get(f'S1_{s.device}')
            if not state:
                s.steps.append(dict(step='return', skipped='S1 did not finish'))
                return
            ctx = await self.context(s.device, storage_state=state)
            page = await ctx.new_page()
            await page.clock.install(time=datetime.now(timezone.utc) + timedelta(days=days))
            s.extra['clock_days_ahead'] = days
            t0, rec = await s.goto(page, 'home', self.p['origin'] + '/')
            if s.ok(rec):
                await s.watch(page, 'home', 45, t0)
            await ctx.close()
        return run

    # S4: product landing, then browse abandonment --------------------------------
    async def s4(self, s: Session):
        prods = self.p.get('products') or []
        if not prods:
            s.steps.append(dict(step='product', skipped='no product found'))
            return
        ctx = await self.context(s.device)
        page = await ctx.new_page()
        a = prods[0]
        t0, rec = await s.goto(page, 'product_a', f"{self.p['origin']}/products/{a['handle']}")
        rec['product'] = a
        if s.ok(rec):
            await s.watch(page, 'product_a', 60, t0)
            await s.page_facts(page, 'product_a')
            for i, p in enumerate(prods[1:3]):
                t0, rec = await s.goto(page, f'browse_{i + 2}', f"{self.p['origin']}/products/{p['handle']}")
                rec['product'] = p
                if not s.ok(rec):
                    break
                last = i == len(prods[1:3]) - 1
                await s.watch(page, f'browse_{i + 2}', 45 if last else 15, t0, hands_off=3, scroll=not last,
                              exit_at=EXIT_AT_S if last else None)
        await ctx.close()

    # S5-S7: one page as the first contact, exit at the end -----------------------
    def landing(self, path, label, wait=40):
        async def run(s: Session):
            if not path:
                s.steps.append(dict(step=label, skipped='nothing to open'))
                return
            ctx = await self.context(s.device)
            page = await ctx.new_page()
            t0, rec = await s.goto(page, label, self.p['origin'] + path)
            if s.ok(rec):
                await s.watch(page, label, wait, t0)
                await s.page_facts(page, label)
                t1 = time.monotonic()
                await s.watch(page, f'{label}_exit', 20, t1, scroll=False, hands_off=0, exit_at=[1, 4, 7])
            await ctx.close()
        return run

    # S8: exit on the homepage before the pop-up's own delay ------------------------
    async def s8(self, s: Session):
        ctx = await self.context(s.device)
        page = await ctx.new_page()
        t0, rec = await s.goto(page, 'exit_home', self.p['origin'] + '/')
        if s.ok(rec):
            await s.watch(page, 'exit_home', 30, t0, scroll=False, hands_off=3, exit_at=EXIT_AT_S)
        await ctx.close()

    # S9: exit with a full cart ------------------------------------------------------
    async def s9(self, s: Session):
        prods = self.p.get('products') or []
        if not prods:
            s.steps.append(dict(step='exit_cart', skipped='no product found'))
            return
        ctx = await self.context(s.device)
        cart = await s.cart_via_api(ctx, prods[0])
        s.extra['cart'] = cart
        if cart.get('cart_items'):
            page = await ctx.new_page()
            t0, rec = await s.goto(page, 'exit_cart', self.p['origin'] + '/')
            if s.ok(rec):
                await s.watch(page, 'exit_cart', 30, t0, scroll=False, hands_off=3, exit_at=EXIT_AT_S)
        await ctx.close()

    # S10: cart, then checkout (S10b: checkout alone when the cart showed a pop-up) ---
    async def s10(self, s: Session, checkout_only=False):
        prods = self.p.get('products') or []
        if not prods:
            s.steps.append(dict(step='cart', skipped='no product found'))
            return
        ctx = await self.context(s.device)
        cart = await s.cart_via_api(ctx, prods[0])
        if cart.get('cart_items'):
            page = await ctx.new_page()
            if not checkout_only:
                t0, rec = await s.goto(page, 'cart', self.p['origin'] + '/cart')
                if s.ok(rec):
                    await s.watch(page, 'cart', 30, t0)
            t0, rec = await s.goto(page, 'checkout', self.p['origin'] + '/checkout')
            if s.ok(rec):
                await s.watch(page, 'checkout', 20, t0, scroll=False)
        await ctx.close()

    # S11: an ad's real landing link, and the same page without its parameters -------
    def ad_entry(self, link, channel, with_params=True):
        async def run(s: Session):
            url = link if with_params else strip_query(link)
            s.extra.update(channel=channel, link=url, with_params=with_params)
            ctx = await self.context(s.device)
            page = await ctx.new_page()
            t0, rec = await s.goto(page, 'ad_landing', url)
            if s.ok(rec):
                await s.watch(page, 'ad_landing', 45, t0)
                await s.page_facts(page, 'ad_landing')
            await ctx.close()
        return run

    # S12: one other language version ------------------------------------------------
    def language(self, href, lang):
        async def run(s: Session):
            s.extra['lang'] = lang
            ctx = await self.context(s.device)
            page = await ctx.new_page()
            t0, rec = await s.goto(page, 'lang_home', href)
            if s.ok(rec):
                await s.watch(page, 'lang_home', 40, t0)
                await s.page_facts(page, 'lang_home')
            await ctx.close()
        return run

    # S13 + S14: test signup and the subscriber's return (only with permission) -------
    def signup(self, email):
        async def run(s: Session):
            from signup import test_signup
            ctx = await self.context(s.device)
            page = await ctx.new_page()
            s.extra['signup'] = await test_signup(s, page, ctx, email)
            self.states[s.key] = await ctx.storage_state()
            await ctx.close()
        return run

    async def s14(self, s: Session):
        state = self.states.get('S13_desktop')
        if not state:
            s.steps.append(dict(step='subscriber_return', skipped='S13 did not finish'))
            return
        ctx = await self.context(s.device, storage_state=state)
        page = await ctx.new_page()
        await page.clock.install(time=datetime.now(timezone.utc) + timedelta(days=1))
        t0, rec = await s.goto(page, 'subscriber_home', self.p['origin'] + '/')
        if s.ok(rec):
            await s.watch(page, 'subscriber_home', 45, t0, exit_at=[40, 43])
        await ctx.close()

    async def all(self, signup_email=None, max_ads=3):
        both = ('desktop', 'mobile')
        cats = self.p.get('categories') or []
        prods = self.p.get('products') or []
        print('[walk] S1', flush=True)
        await asyncio.gather(*(self.run(self.s1, 'S1', d) for d in both))
        jobs = []
        for d in both:
            jobs += [self.run(self.returner(1), 'S2', d), self.run(self.returner(16), 'S3', d), self.run(self.s4, 'S4', d),
                     self.run(self.s8, 'S8', d), self.run(self.s9, 'S9', d), self.run(self.s10, 'S10', d)]
        jobs.append(self.run(self.landing(prods[1:2] and f"/products/{prods[1]['handle']}", 'product_b'), 'S5', 'desktop'))
        jobs.append(self.run(self.landing(cats[0]['path'] if cats else None, 'category_1'), 'S6', 'desktop'))
        jobs.append(self.run(self.landing(cats[1]['path'] if len(cats) > 1 else None, 'category_2'), 'S7', 'desktop'))
        other = (self.p.get('language') or {})
        if other.get('href'):
            jobs.append(self.run(self.language(other['href'], other['lang']), 'S12', 'desktop'))
        n = 0
        for channel, info in (self.p.get('ads') or {}).items():
            link = (info.get('links') or [None])[0]
            if not link or n >= max_ads:
                continue
            n += 1
            dev = 'desktop' if channel == 'google' else 'mobile'
            jobs.append(self.run(self.ad_entry(link, channel, True), f'S11{channel[0]}', dev))
            jobs.append(self.run(self.ad_entry(link, channel, False), f'S11{channel[0]}b', dev))
        print(f'[walk] {len(jobs)} more sessions, {self.sem._value} at a time', flush=True)
        await asyncio.gather(*jobs)
        # S10b: checkout alone, where the cart showed a pop-up (a closed one would hide it at checkout)
        redo = [d for d in both if any(e.get('event') == 'appeared' and e['kind'] in POPUPS and e['step'] == 'cart'
                                       for e in self.results.get(f'S10_{d}', {}).get('events', []))]
        if redo:
            await asyncio.gather(*(self.run(lambda s: self.s10(s, checkout_only=True), 'S10b', d) for d in redo))
        if signup_email:
            await self.run(self.signup(signup_email), 'S13', 'desktop')
            await self.run(self.s14, 'S14', 'desktop')
        return self.results
