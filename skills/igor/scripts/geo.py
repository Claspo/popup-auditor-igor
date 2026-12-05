"""Make Klaviyo treat the visitor as coming from the store's main market instead of the crawler's own country.

Klaviyo's onsite script reads the visitor's country from the `client-geo-country` / `client-geo-continent`
headers of its full-forms response (or, behind a flag, from /forms/api/v3/geo-ip). Many US stores show
their forms to the US only (GEO_IP whitelist), so a crawl from Portugal would wrongly see no popup.
Shopify's market follows the `localization` cookie; cookie banners and IP-based redirects still follow the crawler's real IP.
"""
CONTINENT = {'US': 'NA', 'CA': 'NA', 'MX': 'NA', 'AU': 'OC', 'NZ': 'OC', 'BR': 'SA', 'JP': 'AS', 'IN': 'AS', 'SG': 'AS', 'AE': 'AS', 'ZA': 'AF'}


def continent(cc):
    return CONTINENT.get(cc, 'EU')


async def pretend_country(ctx, cc, domain=None):
    """Route Klaviyo's geo answers on a browser context to country `cc` (ISO alpha-2). With `domain`, also set
    Shopify's `localization` cookie, so the store serves that market (prices, stock, no "we don't ship to you")."""
    if not cc:
        return
    cont = continent(cc)
    if domain:
        root = domain[4:] if domain.startswith('www.') else domain
        await ctx.add_cookies([dict(name='localization', value=cc, domain=d, path='/') for d in (root, f'www.{root}')])

    async def full_forms(route):
        try:
            resp = await route.fetch()
        except Exception:
            await route.continue_()
            return
        h = dict(resp.headers)
        h['client-geo-country'], h['client-geo-continent'] = cc, cont
        exposed = h.get('access-control-expose-headers', '')
        h['access-control-expose-headers'] = ', '.join(x for x in (exposed, 'client-geo-country', 'client-geo-continent') if x)
        try:
            await route.fulfill(response=resp, headers=h)
        except Exception:  # the page or context closed meanwhile; left unhandled it kills the whole batch
            pass

    await ctx.route('**/forms/api/v*/*/full-forms*', full_forms)
    await ctx.route('**/forms/api/v3/geo-ip*', lambda route: route.fulfill(json={'data': {'countryCode': cc, 'continentCode': cont}}))


# Markets where visitors get a cookie banner (GDPR / UK GDPR / Swiss law): the crawl declines it there.
CONSENT_MARKETS = {'AT', 'BE', 'BG', 'HR', 'CY', 'CZ', 'DK', 'EE', 'FI', 'FR', 'DE', 'GR', 'HU', 'IE', 'IT', 'LV', 'LT', 'LU',
                   'MT', 'NL', 'PL', 'PT', 'RO', 'SK', 'SI', 'ES', 'SE', 'IS', 'LI', 'NO', 'GB', 'UK', 'CH'}
