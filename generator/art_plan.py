"""Plan the artwork for every catalog: writes generator/art.json from spec.json (titles fetched live from TMDB).

  python art_plan.py

Background rules (per-slug overrides and the avoid list in art_overrides.json win):
  people          -> TMDB profile photo (poster)
  comedians       -> their TMDB profile photo, shown whole as a portrait panel (wide, the Stand-up row; #198)
  franchise       -> first collection's backdrop
  awards lists    -> the list's #1 (newest winner)
  Top Rated cards -> the card's own #1 (classics after the 180-day rule)
  New cards       -> the most-VOTED title of the card's pool released in the last 12 months (stable: no re-render
                     when "New" switches to date-first-seen order)
  every other browse card -> the most-VOTED title of the card's pool (iconic and stable; the art is static, so
                     today's trending title would be baked in forever)
  Always skipped: a backdrop already used by ANY other card (Popular / New / Top of one service must not look alike),
  titles in the avoid list, documentaries on non-documentary cards, and - on documentary cards - titles tagged
  true crime / murder / scandal / abuse (TASTE_KEYWORDS: real people in crimes/scandals make poor card art).
Logos: streaming provider icon, network wordmark, studio wordmark; overrides may swap them (e.g. Paramount+).
"""
import datetime as dt, json, os, re, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build  # noqa: E402  (reuses its throttled, key-safe tmdb() and the durable cache)

HERE = Path(__file__).resolve().parent
LOGO_SOURCES = json.loads((HERE / 'logo_sources.json').read_text(encoding='utf-8'))     if (HERE / 'logo_sources.json').exists() else {}      # written by logo_sources.py
LOOKAHEAD = 40        # candidates tried per card before giving up on a unique, acceptable backdrop
DOCUMENTARY = 99
# TMDB /search/keyword ids (2026-09-28): true crime, murder, scandal, sex scandal, serial killer, sexual abuse,
# rape, sex crime, sexual assault
TASTE_KEYWORDS = {33722, 9826, 3692, 2943, 10714, 739, 570, 189409, 190327}
DOC_CARDS = {'streaming-discoveryplus', 'streaming-discoveryplus-new', 'streaming-discoveryplus-top',
             'streaming-magellantv', 'streaming-magellantv-new', 'network-history', 'network-discovery',
             'network-national-geographic', 'network-pbs', 'network-aande'}


def details(meta):
    """backdrop, genres, keyword ids of one title (durably cached)."""
    media, tid = meta['type'], meta['id'].split(':', 1)[1]
    key = f"artinfo:{media}:{tid}"
    if key not in build._stable:
        path = f"/{'movie' if media == 'movie' else 'tv'}/{tid}"
        d = build.tmdb(path, append_to_response='keywords')
        kw = d.get('keywords', {})
        build._stable[key] = {'backdrop': d.get('backdrop_path'), 'genres': [g['id'] for g in d.get('genres', [])],
                              'keywords': [k['id'] for k in kw.get('keywords', kw.get('results', []))],
                              'votes': d.get('vote_count') or 0}
    if 'votes' not in build._stable[key]:           # entries cached before votes were recorded
        del build._stable[key]
        return details(meta)
    return build._stable[key]


def served(c, spec):
    """The titles the catalog actually serves: build.py's own list for the card, minus deny and card exclusions."""
    metas = build.build_one(c, spec['defaults'])[0]
    gone = {(e['type'], int(e['tmdb'])) for e in build.load_hand_list('deny', spec)['deny']}
    gone |= {(e['type'], int(e['tmdb'])) for e in build.load_hand_list('exclude', spec).get(c['slug'], [])}
    return [m for m in metas if (m['type'], int(m['id'].split(':', 1)[1])) not in gone]


def votes(m):
    media, tid = m['type'], int(m['id'].split(':', 1)[1])
    return (build._keys.get((media, tid)) or {}).get('votes') \
        or (build._stable.get(f'{media}:{tid}') or {}).get('vc') or 0


def pool(c, items):
    """Candidate titles for the background, in preference order. Only ever re-orders the served `items`."""
    if c['kind'] in ('mdblist', 'idlist') or c.get('sort') == 'top':
        return items
    if c.get('sort') == 'new':
        since = (dt.datetime.now(dt.timezone.utc).date() - dt.timedelta(days=365)).isoformat()
        items = [m for m in items if m.get('released', '') >= since] or items
    # most-voted first per medium, then interleaved so a mixed card compares movies with TV
    return build.interleave([sorted((m for m in items if m['type'] == t), key=lambda m: -votes(m))
                             for t in ('movie', 'series')])


def pin_served(pin, items):
    """An approved still stays only while the title it comes from is served (collection / person pins name no title)."""
    if pin.get('kind') == 'path' and 'from' in pin:
        tid = re.search(r'\((tmdb:\d+)\)$', pin['from'])
        return not tid or any(m['id'] == tid.group(1) for m in items)
    return True


WINDOW = 6            # candidates are vote-ordered per medium and interleaved; re-ranked by votes per window of 6


def apply_rules(cards):
    """Cross-card rules: label only names shared by two categories, and one field colour per brand."""
    kinds = {}
    for c in cards:
        kinds.setdefault(c['title'].casefold(), set()).add(c['eyebrow'])
    brand = {c['title']: c.get('icon_provider') for c in cards if c['eyebrow'] == 'Streaming'}
    for c in cards:
        c.pop('disambiguate', None)
        if len(kinds[c['title'].casefold()]) > 1:
            c['disambiguate'] = True
        if c.get('style') == 'logo' and brand.get(c['title']):
            c['icon_provider'] = brand[c['title']]
    return cards


def main():
    spec = json.loads(Path(os.environ.get('SD_SPEC', HERE / 'spec.json')).read_text(encoding='utf-8'))
    shapes = {f['key']: f['shape'] for f in spec['folders']}
    overrides = json.loads((HERE / 'art_overrides.json').read_text(encoding='utf-8')) \
        if (HERE / 'art_overrides.json').exists() else {}
    avoid = set(overrides.pop('_avoid', {}).get('titles', []))
    pinned = json.loads((HERE / 'art_pinned.json').read_text(encoding='utf-8'))['pinned']         if (HERE / 'art_pinned.json').exists() else {}
    # approved backgrounds stay as they are and are reserved first, so no other card can take them
    used = {b['path'] for b in pinned.values() if b.get('kind') == 'path'}
    by_slug = {}                    # served lists of the cards whose pin names a title

    def items_of(c):
        if c['slug'] not in by_slug:
            by_slug[c['slug']] = served(c, spec)
        return by_slug[c['slug']]

    cards, problems, skipped = [], [], {'documentary': 0, 'taste': 0, 'avoid': 0, 'duplicate': 0}
    try:
        for c in spec['catalogs']:
            shape = {shapes[f] for f in c['folders']}
            assert len(shape) == 1, f"{c['slug']}: folders with different shapes {c['folders']}"
            shape = shape.pop()
            assert (shape == 'poster') == (c['kind'] in ('director', 'actor')), f"{c['slug']}: people must be poster"
            card = {'slug': c['slug'], 'shape': shape, 'eyebrow': c['eyebrow'], 'title': c.get('art_title', c['title'])}
            logo_key = (f"streaming:{c['provider']}" if c.get('provider') else
                        f"streaming:{c['slug'][len('streaming-'):].rsplit('-top', 1)[0]}" if c['slug'].startswith('streaming-')
                        else c['slug'] if c['slug'].startswith(('network-', 'studio-')) else None)
            if logo_key and logo_key in LOGO_SOURCES:
                # service / network / studio cards: the brand's own logo, never a movie still (static art can't go stale)
                src = LOGO_SOURCES[logo_key]
                card.update(style='logo', logo_src={'kind': src['kind'], 'id': src['id']},
                            icon_provider=src.get('icon_provider'),
                            badge={'new': 'New', 'top': 'Top Rated'}.get(c.get('sort')),
                            eyebrow={'streaming': 'Streaming', 'network': 'Network', 'studio': 'Studio'}[
                                'streaming' if logo_key.startswith('streaming:') else c['slug'].split('-')[0]])
                base = re.sub(r'-(new|top)$', '', c['slug'])
                card.update({k: v for k, v in overrides.get(base, {}).items() if not k.startswith('_')})
                cards.append(card)
                continue
            pin = pinned.get(c['slug'])
            if pin and 'from' in pin and c['kind'] not in ('director', 'actor', 'franchise') \
                    and not pin_served(pin, items_of(c)):
                used.discard(pin['path'])
                print(f"pin dropped, title no longer served: {c['slug']}: {pin['from']}")
                pin = None
            if pin:
                card['bg'] = pin
            elif c['kind'] in ('director', 'actor', 'comedian'):     # comedians: never a distant stage still
                card['bg'] = {'kind': 'person', 'id': c['person_id']}
            elif c['kind'] == 'franchise':
                card['bg'] = {'kind': 'collection', 'id': c['collection_ids'][0]}
            else:
                doc_card = c['slug'] in DOC_CARDS
                cands = pool(c, items_of(c))[:LOOKAHEAD * 2]
                if c['kind'] == 'discover' and c['sort'] != 'top':   # most-voted first, movies vs TV compared
                    cands = [m for i in range(0, len(cands), WINDOW)
                             for m in sorted(cands[i:i + WINDOW], key=lambda m: -details(m)['votes'])]
                pick = None
                for m in cands:
                    if f"{m['type']}:{m['id'].split(':', 1)[1]}" in avoid:
                        skipped['avoid'] += 1
                        continue
                    info = details(m)
                    if not info['backdrop']:
                        continue
                    if not doc_card and DOCUMENTARY in info['genres']:
                        skipped['documentary'] += 1
                        continue
                    if doc_card and TASTE_KEYWORDS & set(info['keywords']):
                        skipped['taste'] += 1
                        continue
                    if info['backdrop'] in used:
                        skipped['duplicate'] += 1
                        continue
                    pick = (m, info['backdrop'])
                    break
                if pick:
                    used.add(pick[1])
                    card['bg'] = {'kind': 'path', 'path': pick[1], 'from': f"{pick[0]['name']} ({pick[0]['id']})"}
                else:
                    problems.append(f"{c['slug']}: no acceptable unused backdrop among {len(cands)} candidates")
            if c['kind'] == 'comedian':
                card['portrait'] = True
            p = c.get('movie', {}) if c['kind'] == 'discover' else {}
            q = c.get('series', {}) if c['kind'] == 'discover' else {}
            if 'with_watch_providers' in p:
                card['logo'] = {'kind': 'provider', 'id': int(p['with_watch_providers'].split('|')[0])}
            elif 'with_networks' in q:
                card['logo'] = {'kind': 'network', 'id': int(q['with_networks'].split('|')[0])}
            elif 'with_companies' in p:
                card['logo'] = {'kind': 'company', 'id': int(p['with_companies'].split('|')[0])}
            base = re.sub(r'-(new|top)$', '', c['slug'])   # one override covers all three variants
            card.update(overrides.get(base, {}))
            card.update(overrides.get(c['slug'], {}))
            cards.append(card)
    finally:
        build.save_cache()
    (HERE / 'art.json').write_text(json.dumps({'_note': 'generated by art_plan.py; edit art_overrides.json instead',
                                               'cards': apply_rules(cards)}, indent=1, ensure_ascii=False) + '\n', encoding='utf-8')
    print(f"art plan: {len(cards)} cards ({sum(c['shape'] == 'wide' for c in cards)} wide, "
          f"{sum(c['shape'] == 'poster' for c in cards)} poster), {build._calls[0]} TMDB requests, skipped {skipped}")
    for p in problems:
        print('PROBLEM', p)
    sys.exit(1 if problems else 0)


if __name__ == '__main__':
    main()
