---
name: igor
description: >-
  Igor (PopUp Auditor 2.0 'The Only One', by Claspo): audit an online store's email pop-ups from its URL.
  A browser walks the store like visitors do, on desktop and mobile, in about 20 separate sessions: a first
  visit, a visitor from an ad landing on a product, browsing and leaving, leaving with a full cart, cart and
  checkout, coming back after 1 and 16 days, other language versions, the store's own ad links. Igor answers
  49 checks in nine groups - presence, targeting by lifecycle, traffic source and on-site behaviour, triggers,
  offer, mechanics, design, sales - each with what was seen and a screenshot, and writes an HTML report. Use
  for "audit my popups", "audit this store's email capture", "check the welcome popup", "popup audit",
  "Igor", "аудит попапів", "перевір попапи магазину".
---

# Igor: email pop-up audit

You run the audit for the person in front of you, from a store URL. Scripts walk the store and decide what
code can; you answer the checks that need judgement when the person has no model key of their own; the
script then writes the report. Everything runs on this machine.

The scripts are in `scripts/` next to this file (Claude Code shows this skill's base directory when it loads;
use that absolute path as `<skill>`). Call Python as `python3` on macOS/Linux and `python` on Windows.

## Words Igor uses

- **Email pop-up**: a layer over the page with an email or phone field, or a yes/no offer step that leads to
  one ("Want 15% off? Yes please / No thanks"). A form embedded in the page or the footer is not a pop-up.
  A pop-up with no contact field (announcement, country picker, social proof) is a different thing.
- **Welcome pop-up**: an email pop-up that gives an incentive for the first or next purchase in exchange for
  a contact.
- **Facts only.** Every check reports what was seen, with a screenshot: yes, no, or not verified and why.
  No "good" or "bad", no advice in the audit itself. A pop-up that covers the screen, the product or the buy
  button is not a finding: it exists to do so.

## 1. Ask once, then work

In one message (skip what the person already said):

1. The store URL.
2. Where most of the store's customers are (a country), unless they have Similarweb set up: Igor imitates a
   visitor from there. Default: United States.
3. Test signup: "May I sign up on the store's pop-up with your email to check the thank-you step, the code
   and what a subscriber sees next? Only on your own store, or one whose owner agreed." Default **no**. With
   yes, take the email address they give; never invent one, never use a phone number.

Then run without further questions.

## 2. Check the machine and the keys

```bash
python3 <skill>/scripts/doctor.py
python3 <skill>/scripts/igor.py --keys
```

On NOT READY, tell the person what you are installing, run the install commands doctor prints, run it again.
`--keys` shows which optional keys this machine has. Igor works without any; say in one line which checks
will stay "not verified" for want of a key, and that the README lists where to put each key. Never ask the
person to paste a key into the chat.

## 3. Walk the store (10-15 minutes)

```bash
python3 <skill>/scripts/igor.py <url> --market <CC> [--signup-email <their email>] --no-open-browser
```

Run it in the background and say it takes 10-15 minutes. Results go to `./igor-audits/<domain>/<date>/`.
A stop on the homepage (a bot check, a password page) ends the audit: say so and offer `--headed`.

- Exit code 0: the report is ready (the person has OPENROUTER_API_KEY). Go to step 5.
- Exit code 3: the checks that need judgement wait for you. Go to step 4.

## 4. Judge the remaining checks (no model key)

Read `judge_request.json` in the results folder. It holds `system` (your role for this step), the `text`
checks with the pop-ups' texts as evidence, the `vision` checks with the page facts and the absolute paths of
the screenshots each one needs, and `answer_format`. Open every screenshot listed under `vision.screenshots`.
Answer every check in `text.checks` and `vision.checks`, facts only, quoting the store's own words, and write
one JSON file to `write_answers_to`:

```json
{"answers": {"OF1": {"answer": "yes", "fact": "...", "detail": {...}}, "SL1": {"answer": "no", "fact": "..."}}}
```

`answer` is `yes`, `no` or `unclear` (unclear becomes "not verified"). Then:

```bash
python3 <skill>/scripts/igor.py <url> --finish --no-open-browser
```

## 5. Hand over

Give the path of `report.html` and open it for the person. In the chat, list the facts that matter most:
the "no" answers of the targeting, trigger and offer groups first, each in one line with its check id. Then
one line on what stayed "not verified" and why (no permission for a test signup, no key, no pop-up seen).
No advice unless the person asks for it.
