"""Turns Klaviyo's full-forms JSON (static-forms.klaviyo.com/forms/api/vN/<company>/full-forms) into a flat,
readable list: one entry per live form version with its triggers, targeting, teaser, steps, fields and copy.
Klaviyo's schema varies between forms, so every key is read defensively and the raw JSON is always kept."""
import html, re

INPUT_TYPES = {'EMAIL', 'PHONE_NUMBER', 'TEXT_INPUT', 'DATE', 'DROPDOWN', 'CHECKBOXES', 'RADIO_BUTTONS',
               'SMS_DISCLOSURE', 'BIRTHDAY', 'OPT_IN', 'NUMBER_INPUT'}


def _strip(h):
    return re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', h or ''))).strip()


def _components(o):
    if isinstance(o, dict):
        if isinstance(o.get('component_type'), str):
            yield o
        for v in o.values():
            yield from _components(v)
    elif isinstance(o, list):
        for v in o:
            yield from _components(v)


def _teaser_html(c):
    return c.get('html', '') if isinstance(c, dict) else (c or '')


def _view(v):
    copy, fields, buttons = [], [], []
    for c in _components(v):
        t, d = c['component_type'], c.get('data') or {}
        if t == 'TEXT':
            content = d.get('content')
            txt = _strip(content.get('html') if isinstance(content, dict) else content)
            if txt:
                copy.append(txt)
        elif t == 'BUTTON':
            buttons.append(_strip(d.get('content') if isinstance(d.get('content'), str) else ''))
        elif t in INPUT_TYPES or d.get('field_id'):
            fields.append(dict(type=t, field_id=d.get('field_id'), required=d.get('required'), label=d.get('label') or d.get('placeholder')))
    return dict(name=v.get('name'), position=v.get('position'), copy=copy, fields=fields, buttons=[b for b in buttons if b])


def parse_full_forms(data):
    out = []
    for f in data.get('full_forms', []):
        for v in f.get('live_form_versions') or []:
            triggers = []
            for g in v.get('trigger_groups') or []:
                triggers.append({t.get('trigger_type'): (t.get('data') or {}).get('value') for t in g.get('triggers') or []})
            views = sorted(v.get('views') or [], key=lambda x: x.get('position') or 0)
            parsed_views = [_view(x) for x in views]
            input_views = [pv for pv in parsed_views if pv['fields']]
            out.append(dict(
                form_id=f.get('form_id'), form_name=f.get('name'), version_name=v.get('name'),
                form_type=v.get('form_type'), direction=v.get('form_type_direction'),
                ab_allocation=v.get('allocation'), message_priority=v.get('message_priority'),
                specialties=v.get('form_specialties'),
                trigger_groups=triggers,
                teasers=[dict(type=t.get('type'), position=t.get('direction'), display_order=t.get('display_order'),
                              text=_strip(_teaser_html((t.get('data') or {}).get('content'))))
                         for t in v.get('teasers') or []],
                steps_total=len(parsed_views), steps_with_inputs=len(input_views),
                fields=[fl for pv in parsed_views for fl in pv['fields']],
                views=parsed_views,
            ))
    settings = data.get('form_settings') or {}
    return dict(company_settings=dict(enabled=settings.get('enabled'), one_form_per_session=settings.get('per_session'),
                                      min_gap_between_forms_ms=settings.get('time_delay_milliseconds')),
                live_versions=out)
