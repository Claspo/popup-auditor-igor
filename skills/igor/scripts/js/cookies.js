// Answers a cookie banner. Known CMPs first, then a text match (including open shadow roots).
// mode: 'decline' (default) clicks reject / necessary only; 'accept' clicks accept, which is how a crawl
// imitates a visitor from a market where the banner would not be shown at all (the US);
// true / 'dry' only reports the reject button it would click (to spot a banner hidden under another layer).
// Returns what was clicked, or null if nothing was found.
async (mode) => {
  const dry = mode === true || mode === 'dry';
  const accept = mode === 'accept';
  const KNOWN = [
    ['onetrust', '#onetrust-reject-all-handler'],
    ['cookiebot', '#CybotCookiebotDialogBodyButtonDecline'],
    ['shopify_privacy', '#shopify-pc__banner__btn-decline'],
    ['didomi', '#didomi-notice-disagree-button'],
    ['usercentrics', '[data-testid="uc-deny-all-button"]'],
    ['pandectes', '.cc-deny, .cc-btn.cc-deny'],
    ['consentmo', '.cmp-reject, #cookie-bar .reject, .isense-cc-reject, [class*="decline"][class*="cookie"]'],
    ['termly', '[data-tid="banner-decline"]'],
    ['iubenda', '.iubenda-cs-reject-btn'],
    ['complianz', '.cmplz-deny'],
    ['axeptio', '#axeptio_btn_dismiss'],
  ];
  const visible = el => { const r = el.getBoundingClientRect(); const cs = getComputedStyle(el);
    return r.width > 0 && r.height > 0 && cs.visibility !== 'hidden' && cs.display !== 'none'; };
  const roots = [document];
  for (const el of document.querySelectorAll('*')) if (el.shadowRoot) roots.push(el.shadowRoot);
  if (accept) {
    const ACCEPT_KNOWN = [['onetrust', '#onetrust-accept-btn-handler'], ['cookiebot', '#CybotCookiebotDialogBodyLevelButtonLevelOptinAllowAll'],
      ['shopify_privacy', '#shopify-pc__banner__btn-accept'], ['didomi', '#didomi-notice-agree-button'],
      ['usercentrics', '[data-testid="uc-accept-all-button"]'], ['pandectes', '.cc-allow, .cc-btn.cc-allow'], ['complianz', '.cmplz-accept']];
    for (const [vendor, sel] of ACCEPT_KNOWN) for (const root of roots) {
      const b = [...root.querySelectorAll(sel)].find(visible);
      if (b) { b.click(); return { vendor, method: 'accept_selector', text: (b.innerText || '').trim().slice(0, 60) }; }
    }
    const ACC = /^(accept( all| non-essential)?( cookies)?|allow( all)?( cookies)?|i agree|agree|ok|got it|aceptar( todo)?|accepter( tout)?|akzeptieren|alle akzeptieren|aceitar( tudo)?|accetta( tutto)?)$/i;
    for (const root of roots) for (const b of [...root.querySelectorAll('button, a, [role=button]')].filter(visible)) {
      const t = (b.innerText || b.getAttribute('aria-label') || '').replace(/\s+/g, ' ').trim();
      if (!ACC.test(t) || b.closest('[data-testid^="klaviyo-form-"], [class*="klaviyo"]')) continue;
      let p = b, ok = false;
      for (let i = 0; i < 8 && p; i++, p = p.parentElement || (p.getRootNode && p.getRootNode().host)) {
        if (/cookie|consent|privacy|gdpr/i.test((p.innerText || '') + (p.id || '') + (typeof p.className === 'string' ? p.className : ''))) { ok = true; break; }
      }
      if (ok) { b.click(); return { vendor: 'generic', method: 'accept_text', text: t.slice(0, 60) }; }
    }
    return null;
  }
  for (const [vendor, sel] of KNOWN) {
    for (const root of roots) {
      const b = [...root.querySelectorAll(sel)].find(visible);
      if (b) { if (!dry) b.click(); return { vendor, method: 'selector', text: (b.innerText || '').trim().slice(0, 60) }; }
    }
  }
  const RX = /^(reject( all| optional| non-essential)?( cookies)?|decline( all)?|deny( all)?|refuse( all)?|disagree|only (necessary|essential|required)( cookies)?|(use )?(necessary|essential|required) (cookies )?only|continue without accepting|no,? thanks|rechazar( todo| todas)?|refuser( tout)?|ablehnen|alle ablehnen|rifiuta( tutto)?|rejeitar( tudo)?|weigeren)$/i;
  for (const root of roots) {
    const btns = [...root.querySelectorAll('button, a, [role=button]')].filter(visible);
    for (const b of btns) {
      const t = (b.innerText || b.getAttribute('aria-label') || '').replace(/\s+/g, ' ').trim();
      if (!RX.test(t)) continue;
      // signup forms say "privacy policy" too: never touch a button inside a Klaviyo form or anything holding an email field
      if (b.closest('[data-testid^="klaviyo-form-"], [class*="klaviyo"], form:has(input[type=email]), [role=dialog]:has(input[type=email])')) continue;
      // only inside something that talks about cookies, so we never click a popup's "No thanks"
      let p = b, ok = false;
      for (let i = 0; i < 8 && p; i++, p = p.parentElement || (p.getRootNode && p.getRootNode().host)) {
        if (/cookie|consent|privacy|gdpr/i.test((p.innerText || '') + (p.id || '') + (typeof p.className === 'string' ? p.className : ''))) { ok = true; break; }
      }
      if (ok) { if (!dry) b.click(); return { vendor: 'generic', method: 'text', text: t.slice(0, 60) }; }
    }
  }
  // No reject button (e.g. only "Accept" and "Preferences"): open the preferences and save with the
  // optional categories left off, which is the same answer as "reject".
  const PREFS = /^(preferences|cookie preferences|settings|cookie settings|manage( cookies| preferences| settings)?|customi[sz]e)$/i;
  const SAVE = /^(save( my)? (choices|preferences|settings)|confirm( my)? (choices|selection)|reject all|decline all|only necessary|necessary only)$/i;
  const inCookieUi = b => { let p = b; for (let i = 0; i < 8 && p; i++, p = p.parentElement || (p.getRootNode && p.getRootNode().host)) {
    if (/cookie|consent|privacy|gdpr/i.test((p.innerText || '') + (p.id || '') + (typeof p.className === 'string' ? p.className : ''))) return true; } return false; };
  const btnsIn = () => { const rs = [document]; for (const el of document.querySelectorAll('*')) if (el.shadowRoot) rs.push(el.shadowRoot);
    return rs.flatMap(r => [...r.querySelectorAll('button, a, [role=button]')]).filter(visible); };
  const label = b => (b.innerText || b.getAttribute('aria-label') || '').replace(/\s+/g, ' ').trim();
  const pref = btnsIn().find(b => PREFS.test(label(b)) && inCookieUi(b) && !b.closest('[data-testid^="klaviyo-form-"]'));
  if (pref) {
    if (dry) return { vendor: 'generic', method: 'preferences', text: label(pref).slice(0, 60) };
    pref.click();
    await new Promise(r => setTimeout(r, 900));
    const save = btnsIn().find(b => SAVE.test(label(b)));
    if (save) { save.click(); return { vendor: 'generic', method: 'preferences_saved_without_optional', text: label(save).slice(0, 60) }; }
  }
  return null;
}
