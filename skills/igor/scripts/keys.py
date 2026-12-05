"""Your own API keys, all optional. Igor runs without any of them; each key you add switches on more checks.

A key is read from the environment, or from a `.env` file in the folder you run Igor from, or from
`~/.igor.env` (one `NAME=value` per line). Nothing is sent anywhere except to the service the key belongs to.

    OPENROUTER_API_KEY   the model calls run in the script (text + screenshots, about $0.04 a store);
                         without it, Claude judges those checks in your session
    IGOR_MODEL           the OpenRouter model for those calls (default anthropic/claude-sonnet-5.5)
    RAPIDAPI_KEY         Similarweb through RapidAPI (similarweb-api-pro): the store's main market, channels,
                         search keywords (TS4, and the market the walk imitates)
    APIFY_TOKEN          Meta Ad Library (the store's live Meta ads and their landing links: TS2, OF7, OF9),
                         and --proxy, which browses from the store's main market
    DATAFORSEO_LOGIN, DATAFORSEO_PASSWORD
                         Google paid search results for the brand and its keywords (live Google ad links)
"""
from __future__ import annotations

import os
from pathlib import Path

NAMES = ('OPENROUTER_API_KEY', 'IGOR_MODEL', 'RAPIDAPI_KEY', 'APIFY_TOKEN', 'DATAFORSEO_LOGIN', 'DATAFORSEO_PASSWORD')
_loaded = False


def _load():
    global _loaded
    if _loaded:
        return
    _loaded = True
    for f in (Path.cwd() / '.env', Path.home() / '.igor.env'):
        if not f.exists():
            continue
        for line in f.read_text(encoding='utf-8', errors='ignore').splitlines():
            line = line.strip()
            if not line or line.startswith('#') or '=' not in line:
                continue
            k, v = line.split('=', 1)
            k, v = k.strip(), v.strip().strip('"').strip("'")
            if k in NAMES and k not in os.environ:
                os.environ[k] = v


def get(name: str) -> str | None:
    _load()
    v = os.environ.get(name)
    return v or None


def which() -> dict:
    """Which optional features this machine has a key for (never the values)."""
    return {
        'model in the script (OPENROUTER_API_KEY)': bool(get('OPENROUTER_API_KEY')),
        'Similarweb (RAPIDAPI_KEY)': bool(get('RAPIDAPI_KEY')),
        'Meta Ad Library and proxy (APIFY_TOKEN)': bool(get('APIFY_TOKEN')),
        'Google paid results (DATAFORSEO_LOGIN + DATAFORSEO_PASSWORD)': bool(get('DATAFORSEO_LOGIN') and get('DATAFORSEO_PASSWORD')),
    }
