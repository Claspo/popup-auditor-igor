"""Igor's two model calls per store: one over the pop-ups' text, one over the screenshots, each returning JSON
answers keyed by check id.

With your OPENROUTER_API_KEY (keys.py) the script makes both calls itself. Without it, `request()` writes
judge_request.json (the questions, the evidence and the screenshot paths) and Claude, in your session, answers it
into judge_answers.json; `igor.py --finish` then builds the report from those answers.
"""
from __future__ import annotations

import base64
import io
import json
import re
from pathlib import Path

DEFAULT_MODEL = 'anthropic/claude-sonnet-5.5'

SYSTEM = """You are Igor, an auditor of e-commerce email pop-ups. You report facts only: what the evidence shows,
never advice and never a judgement such as good or bad. Quote the store's own words where they matter.
An email pop-up is a layer with an email or phone field. A welcome pop-up gives an incentive for the first or next
purchase in exchange for a contact. Answer every check you are asked, in JSON only."""

TEXT_QUESTIONS = {
    'OF1': 'Which incentive types do the email pop-ups offer? Types: discount, BOGO, bonus or gift, lead magnet or freebie, free shipping, entry to a giveaway, none. "yes" when at least one pop-up offers an incentive. Put per pop-up types in detail.',
    'OF2': 'What discount size do the pop-ups offer (percent or amount, "up to" kept as written)? "yes" when a size is stated. Put the sizes in detail.',
    'OF4': 'Do the welcome pop-up (homepage, new visitor) and the exit pop-up offer the same incentive and size? "yes" = the same offer. If there is no exit pop-up, answer "unclear".',
    'OF5': 'Does a returning visitor (+1 and +16 days) get the same offer as a new visitor? "yes" = the same offer. No pop-up for the returning visitor counts as a different treatment: answer "no" and say so.',
    'OF6': 'Does a subscribed visitor get the same offer as a new visitor? "yes" = the same offer; no pop-up after subscribing = "no".',
    'OF7': "For each ad: does the pop-up on the ad's landing page with the ad's parameters offer the same as the same page without parameters? \"yes\" = the same offer everywhere.",
    'OF8': 'Do the pop-up texts on the category and product pages refer to that category or product (by name, product type or theme), as opposed to one generic text? "yes" = at least one page\'s pop-up fits its page. page_name_found_in lists pages where code already found the name.',
    'OF9': "Does the pop-up on an ad's landing page refer to that ad's keyword, campaign or channel (from the link's parameters or the landing page)? \"yes\" = it does.",
    'BH3': "Does the pop-up shown on exit with a full cart refer to what is in the cart: the product, the total, a threshold to free shipping or a gift? \"yes\" = it uses the cart's contents.",
    'MX5': 'The game during the test signup: what did it promise (e.g. "up to 30%"), which prizes did it show, what was actually won, and was a code given at once? "yes" = the real prize matches the top promise; "no" = it is lower or different. Facts in detail.',
    'MX8': 'After the test signup, what did the thank-you step do? One of: "code now" (a code shown), "check your email", "nothing". Answer "yes" when a code is shown now, "no" otherwise, and put the three-way answer in detail.',
    'SL3': "Does any email pop-up's text carry the nearest sale's theme (its name, keywords, dates)? sale gives the event and its keywords. \"yes\" = it does.",
}
VISION_QUESTIONS = {
    'E2': 'Pop-ups without a contact field: what kind is each (announcement, promo, geo or country picker, social proof, age gate, other)? "yes" when at least one such pop-up is shown. Kinds in detail.',
    'E3': 'Does this footer contain a newsletter or email signup form? "yes" or "no".',
    'OF3': "Is the welcome pop-up's offer (its incentive and size) repeated in the site's first screen: hero, banner or announcement bar? \"yes\" = repeated.",
    'MX4': 'Which Luck & Chance game is this: wheel, scratch card, mystery box, slot machine, pick-a-gift, or other? How does it work: what must the visitor do and in how many steps? "yes" = a game is shown. Game type and steps in detail.',
    'SL1': 'Does the site run a sale for the nearest event given in sale (or any sale now) on its first screen, announcement bar or hero? Report the event named, the discount and an end date if shown. "yes" = a sale is announced.',
    'SL2': "Compare the site's sale with the welcome pop-up's offer: does the pop-up give less than the sale or contradict its terms? \"yes\" = no conflict (or no sale on the site); \"no\" = it gives less or contradicts. Facts in detail.",
}
FORMAT = """Return JSON: {"answers": {"<check id>": {"answer": "yes" | "no" | "unclear", "fact": "<one sentence of what the evidence shows>", "detail": <optional object or string>}}}"""


def to_data_url(p: Path, max_w=900, max_h=1800):
    from PIL import Image
    im = Image.open(p).convert('RGB')
    if im.width > max_w:
        im = im.resize((max_w, int(im.height * max_w / im.width)))
    im = im.crop((0, 0, im.width, min(im.height, max_h)))
    buf = io.BytesIO()
    im.save(buf, 'JPEG', quality=70)
    return 'data:image/jpeg;base64,' + base64.b64encode(buf.getvalue()).decode()


def call(content, model):
    import keys
    import requests
    key = keys.get('OPENROUTER_API_KEY')
    last = None
    for _ in range(3):
        try:
            r = requests.post('https://openrouter.ai/api/v1/chat/completions', timeout=240,
                              headers={'Authorization': f'Bearer {key}', 'Content-Type': 'application/json'},
                              json=dict(model=model, max_tokens=6000, temperature=0.1, response_format={'type': 'json_object'}, usage={'include': True},
                                        messages=[{'role': 'system', 'content': SYSTEM}, {'role': 'user', 'content': content}]))
            data = r.json()
            if r.status_code != 200:
                raise RuntimeError(str(data.get('error') or data)[:200])
            u = data.get('usage') or {}
            raw = data['choices'][0]['message']['content'] or ''
            m = re.search(r'\{.*\}', raw, re.S)
            ans = json.loads(m.group(0) if m else raw)
            return dict(answers=ans.get('answers') or {}, usage=dict(input_tokens=u.get('prompt_tokens'), output_tokens=u.get('completion_tokens'),
                                                                  cost_usd=u.get('cost')))
        except Exception as e:  # noqa: BLE001 - retried, then reported as a failed call
            last = e
    return dict(answers={}, error=f'{last.__class__.__name__}: {str(last)[:200]}')


def request(text_payload: dict, need_text: list, vision_payload: dict, need_vision: list, out: Path) -> Path:
    """Without a model key: everything the session's Claude needs to answer, in one file."""
    req = dict(system=SYSTEM, answer_format=FORMAT,
               text=dict(checks={c: TEXT_QUESTIONS[c] for c in need_text}, evidence=text_payload),
               vision=dict(checks={c: VISION_QUESTIONS[c] for c in need_vision},
                           page_facts={k: v for k, v in vision_payload.items() if k != 'shots'},
                           screenshots={c: [str((out / s).resolve()) for s in (vision_payload['shots'].get(c) or [])[:2] if (out / s).exists()]
                                        for c in need_vision}),
               write_answers_to=str((out / 'judge_answers.json').resolve()))
    p = out / 'judge_request.json'
    p.write_text(json.dumps(req, ensure_ascii=False, indent=1), encoding='utf-8')
    return p


def text_call(payload: dict, need: list[str], model=DEFAULT_MODEL):
    if not need:
        return dict(answers={}, skipped='nothing to ask')
    qs = {c: TEXT_QUESTIONS[c] for c in need}
    content = f"Checks:\n{json.dumps(qs, ensure_ascii=False, indent=1)}\n\nEvidence (texts of the store's pop-ups by session):\n" \
              f"{json.dumps(payload, ensure_ascii=False, indent=1)[:60000]}\n\n{FORMAT}"
    return call(content, model)


def vision_call(payload: dict, need: list[str], out: Path, model=DEFAULT_MODEL):
    if not need:
        return dict(answers={}, skipped='nothing to ask')
    qs = {c: VISION_QUESTIONS[c] for c in need}
    ctx = {k: v for k, v in payload.items() if k != 'shots'}
    content = [{'type': 'text', 'text': f"Checks:\n{json.dumps(qs, ensure_ascii=False, indent=1)}\n\nPage facts:\n"
                                        f"{json.dumps(ctx, ensure_ascii=False, indent=1)[:20000]}\n\nScreenshots follow, each labelled with the check it serves.\n{FORMAT}"}]
    sent = set()
    for cid in need:
        for s in (payload['shots'].get(cid) or [])[:2]:
            p = out / s
            if not p.exists():
                continue
            content.append({'type': 'text', 'text': f'{cid}: {Path(s).name}' + (' (also shown above)' if s in sent else '')})
            if s not in sent:
                content.append({'type': 'image_url', 'image_url': {'url': to_data_url(p)}})
                sent.add(s)
    return call(content, model)
