"""Igor's sales calendar: the nearest big holiday or sale for a store's main market (checks SL1, SL3).

Dates are computed from the rules below, so the calendar never goes stale.
"""
from __future__ import annotations

import datetime as dt

LEAD_DAYS = 45  # an event is "nearest" when its window opens within this many days, or is open now
ALL = None      # every market

EU = {'AT', 'BE', 'BG', 'HR', 'CY', 'CZ', 'DK', 'EE', 'FI', 'FR', 'DE', 'GR', 'HU', 'IE', 'IT', 'LV', 'LT', 'LU',
      'MT', 'NL', 'PL', 'PT', 'RO', 'SK', 'SI', 'ES', 'SE', 'NO', 'CH', 'IS'}


def nth_weekday(year, month, weekday, n):
    """n-th (1-based) weekday (Mon=0) of a month; n=-1 is the last one."""
    if n > 0:
        d = dt.date(year, month, 1)
        d += dt.timedelta(days=(weekday - d.weekday()) % 7)
        return d + dt.timedelta(weeks=n - 1)
    d = dt.date(year + (month == 12), month % 12 + 1, 1) - dt.timedelta(days=1)
    return d - dt.timedelta(days=(d.weekday() - weekday) % 7)


def easter(year):
    a, b, c = year % 19, year // 100, year % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    month = (h + l - 7 * m + 114) // 31
    return dt.date(year, month, (h + l - 7 * m + 114) % 31 + 1)


def events(year):
    """(name, keywords, day, window_start, window_end, markets) for one year."""
    bf = nth_weekday(year, 11, 3, 4) + dt.timedelta(days=1)
    cm = bf + dt.timedelta(days=3)
    us_mom = nth_weekday(year, 5, 6, 2)
    uk_mom = easter(year) - dt.timedelta(days=21)  # 4th Sunday of Lent: three weeks before Easter
    memorial = nth_weekday(year, 5, 0, -1)
    father = nth_weekday(year, 6, 6, 3)
    labor = nth_weekday(year, 9, 0, 1)
    d = dt.date
    return [
        ('Black Friday / Cyber Monday', ['black friday', 'cyber monday', 'bfcm', 'cyber week', 'black week'], bf, d(year, 11, 1), cm, ALL),
        ('Christmas', ['christmas', 'xmas', 'holiday', 'gift guide', 'festive', 'noel', 'weihnacht'], d(year, 12, 25), d(year, 12, 1), d(year, 12, 24), ALL),
        ('Boxing Day', ['boxing day', 'after christmas', 'end of year'], d(year, 12, 26), d(year, 12, 26), d(year, 12, 31), {'GB', 'CA', 'AU', 'NZ'} | EU),
        ('January sale', ['new year', 'january sale', 'winter sale', 'end of season'], d(year, 1, 1), d(year - 1, 12, 26), d(year, 1, 31), ALL),
        ("Valentine's Day", ['valentine', "valentine's", 'galentine'], d(year, 2, 14), d(year, 2, 1), d(year, 2, 14), ALL),
        ("International Women's Day", ["women's day", 'womens day', '8 march', '8th march'], d(year, 3, 8), d(year, 3, 1), d(year, 3, 8), EU | {'UA'}),
        ("Mother's Day (US)", ["mother's day", 'mothers day', 'for mom'], us_mom, us_mom - dt.timedelta(days=14), us_mom, {'US', 'CA', 'AU'}),
        ("Mother's Day (UK)", ["mother's day", 'mothers day', 'for mum'], uk_mom, uk_mom - dt.timedelta(days=14), uk_mom, {'GB', 'IE'}),
        ('Easter', ['easter'], easter(year), easter(year) - dt.timedelta(days=14), easter(year) + dt.timedelta(days=1), {'GB'} | EU),
        ('Memorial Day', ['memorial day'], memorial, memorial - dt.timedelta(days=10), memorial, {'US'}),
        ("Father's Day", ["father's day", 'fathers day', 'for dad'], father, father - dt.timedelta(days=14), father, {'US', 'GB', 'CA'}),
        ('Back to school', ['back to school', 'back-to-school'], d(year, 8, 31), d(year, 7, 15), d(year, 8, 31), {'US', 'GB'}),
        ('Labor Day', ['labor day', 'labour day'], labor, labor - dt.timedelta(days=7), labor, {'US'}),
        ('Halloween', ['halloween', 'spooky'], d(year, 10, 31), d(year, 10, 15), d(year, 10, 31), {'US', 'GB'}),
        ("Singles' Day", ["singles' day", 'singles day', '11.11'], d(year, 11, 11), d(year, 11, 1), d(year, 11, 11), ALL),
    ]


def nearest(country: str, today: dt.date | None = None) -> dict | None:
    """The first event for this market whose window is open today or opens within LEAD_DAYS."""
    today = today or dt.date.today()
    cc = 'GB' if (country or '').upper() == 'UK' else (country or 'US').upper()
    cands = []
    for year in (today.year, today.year + 1):
        for name, kws, day, start, end, markets in events(year):
            if markets is not ALL and cc not in markets:
                continue
            if end < today or start > today + dt.timedelta(days=LEAD_DAYS):
                continue
            cands.append(dict(name=name, keywords=kws, date=day.isoformat(), window_start=start.isoformat(),
                              window_end=end.isoformat(), open_now=start <= today <= end))
    cands.sort(key=lambda e: (not e['open_now'], e['window_start']))
    return dict(cands[0], also=[c['name'] for c in cands[1:3]]) if cands else None


if __name__ == '__main__':
    import json, sys
    print(json.dumps(nearest(sys.argv[1] if len(sys.argv) > 1 else 'US'), indent=1))
