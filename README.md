# Igor, the pop-up auditor — PopUp Auditor 2.0 'The Only One'. A Claude Code plugin by Claspo

Give Claude a store URL; get an audit of the store's email pop-ups: 49 checks, each with what was seen and
a screenshot, in one HTML report you can send to your team or agency.

This is the public edition of the auditor Claspo's own team runs: the same checks and the same walk of the
store, but on your own optional keys, with the results kept on your machine.

A browser walks the store the way visitors do, on desktop and on a phone, in about 20 separate sessions
(pop-up apps remember a closed pop-up, so every "what does a new visitor get here" is a fresh visit): a first
visit, a visitor landing from an ad on a product page, two categories and two products, someone browsing three
products and leaving, someone leaving with a full cart, the cart and the checkout (opened, never filled), the
same visitor coming back after 1 and after 16 days, another language version of the site.

## What Igor checks

| Group | What |
|---|---|
| Presence | An email pop-up anywhere on the site; pop-ups without a contact field; footer and embedded forms |
| Targeting: lifecycle | New visitor, returning visitor, subscriber |
| Targeting: traffic source | A visitor from an ad; rules by UTM, channel, country, language; where traffic comes from |
| Targeting: on-site behaviour | Different pop-ups by page; browse abandonment; a cart-abandonment pop-up that uses the cart's contents; no welcome pop-up in the cart or at checkout |
| Triggers | Delay, scroll, pages; exit intent on desktop and on mobile; waiting for the cookie banner; teaser after close; overlap with other pop-ups |
| Offer | Incentive type and size; the same offer or not for welcome vs exit, new vs returning, new vs subscribed, direct vs ad visitors; text that fits the page or the ad |
| Mechanics | Multi-step, a question first, quiz or choice, which game and what it really gives, timer, phone field, what happens after signup, the welcome email, the code in the cart |
| Design | Brand colours and a readable button; fit on small and large phones, tablet, desktop; the keyboard; translation; consent text |
| Sales | A sale for the nearest holiday on the site, the pop-up not giving less than the sale, the pop-up carrying the sale's theme |

Igor reports facts only: yes, no, or not verified and why. It does not grade the store or tell it what to do.

## Install

In Claude Code:

```
/plugin marketplace add Claspo/popup-auditor-igor
/plugin install igor@claspo-popup-auditor
```

It needs Python 3.10+ on your machine. On first use Claude checks for Playwright, Chromium, Pillow and
requests and offers to install them (`pip install playwright pillow requests`, `playwright install chromium`).

## Use

```
/igor https://your-store.com
```

or just ask: "audit the pop-ups of your-store.com". Claude asks where most of your customers are and whether
you allow a test signup, then runs for 10-15 minutes. The report lands in
`./igor-audits/<domain>/<date>/report.html`.

## Your own keys (optional)

Igor runs without any key. Each key you add switches on more checks. Put them in a `.env` file in the folder
you run Claude Code from, or in `~/.igor.env`, one per line:

```
OPENROUTER_API_KEY=sk-or-...
RAPIDAPI_KEY=...
APIFY_TOKEN=apify_api_...
DATAFORSEO_LOGIN=...
DATAFORSEO_PASSWORD=...
```

| Key | Where to get it | What it switches on | Cost per store |
|---|---|---|---|
| `OPENROUTER_API_KEY` | [openrouter.ai/keys](https://openrouter.ai/keys) | The checks that need judgement (offer, game, sale theme, screenshots) are answered by the script. Without it, Claude answers them in your session | about $0.04 |
| `IGOR_MODEL` | — | The OpenRouter model for those calls (default `anthropic/claude-sonnet-5.5`) | — |
| `RAPIDAPI_KEY` | [RapidAPI](https://rapidapi.com), subscribe to *similarweb-api-pro* | Similarweb: the store's main market, traffic channels and search keywords | one call of your plan |
| `APIFY_TOKEN` | [console.apify.com](https://console.apify.com/account/integrations) | The store's live Meta ads and their landing links (Igor enters the store the way an ad visitor does), and `--proxy`: browsing from the store's main market | about $0.15, capped by `--ads-usd` |
| `DATAFORSEO_LOGIN`, `DATAFORSEO_PASSWORD` | [dataforseo.com](https://app.dataforseo.com/api-access) | Google paid search results for the brand and its keywords: live Google ad links | about $0.01 |

`python3 <plugin>/skills/igor/scripts/igor.py --keys` shows which keys your machine has, never their values.
Never paste a key into the chat: put it in the file.

Igor never clicks an ad. With Apify or DataForSEO it takes the ads' real landing links from the ad libraries
and opens them, so the merchant pays nothing for its visits.

## What it does not do

- It submits nothing except, if you allow it, one email signup with your own address. Only on your own store
  or one whose owner agreed.
- Without `--proxy` it browses from your own internet connection, so pop-ups shown only to other countries may
  not show.
- It audits what a visitor can see. Your pop-up app's A/B tests and analytics are out of view; Klaviyo's
  display rules are read from what the store's pages load.
- It does not read your inbox: whether the welcome email arrived is yours to check.

## Privacy

Everything runs on your machine. Screenshots and results stay in the output folder. Your keys go only to the
service each belongs to. Nothing is sent to Claspo.

---

Made by [Claspo](https://claspo.io) — AI-managed pop-ups and email capture for e-commerce.
