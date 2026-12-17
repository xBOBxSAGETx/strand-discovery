"""Accuracy frame, Wikidata-truth kind (issue #94, audit job 3 of 6 of #33): Movie series.

Same frame as accuracy_frame.py (seeded cards -> RECALL + PRECISION -> every gap labelled code bug / deliberate rule /
cap / source limit; rows are built with accuracy_frame.summarize so accuracy_check.py prints them in the same table), but
the TRUTH is Wikidata, not a second TMDB discover. Wikidata is a different source from the one the cards are built from.

THE CLAIM and THE RULES in code (generator/build.py):
  series   "Series . Alien" = every film in the series (plus the TV shows named in the card's hand list). Rule: franchise():
           every released part of the card's TMDB collection(s) (collection_ids) in release order, plus the hand-listed
           titles of the card's "ids" (spin-offs TMDB does not group; PR #70). Three universe cards (MCU, DC Universe,
           MonsterVerse) are keyword discover cards instead: TMDB with_keywords, movies + series, release_asc, no vote floor.
           The hand-listed TV universe cards (Star Wars TV, kind "idlist") are not measured here.

TRUTH. Wikidata films (P4947; short films left out: the series cards are feature-film shelves) and TV series (P4983) that
are "part of the series" (P179, followed up through sub-series such as MCU Phase One) of the card's Wikidata series item(s)
(SERIES below) or have it as "media franchise" (P8345). Recall = those found on the card; precision = a seeded 20 of the
card's titles, each must be in that set. A sampled title Wikidata has no statement for ("unconfirmed") is UNJUDGED: left
out of the precision denominator and counted in `unjudged`; only titles Wikidata can judge count.

LABELS here (same four): code bug = the card breaks its own rule, or a rule/hand list that must hold does not;
deliberate rule = a written rule keeps the title out (vote floor, release types, released-only); cap = the card is at its
depth; source limit = TMDB and Wikidata disagree (no collection grouping / no keyword for it), Wikidata cannot confirm a
title (no statement for it: reason starts "unconfirmed"), or no rule explains the miss (TMDB discover paging, issue #25).
A precision gap with an "unconfirmed" or "disagrees" reason is NOT proven wrong: the two sources differ.

The one Wikidata helper here is sparql() (own small function; no key needed). Pure functions (parse_*, classify_*,
pick_*) take plain dicts and are unit-tested offline (tests/test_accuracy_works.py).
"""
import json, random, time, urllib.parse, urllib.request
from pathlib import Path

import accuracy_frame as af
import accuracy_corrections as ac

HERE = Path(__file__).resolve().parent
SPARQL = 'https://query.wikidata.org/sparql'
UA = 'strand-discovery-accuracy/1.0 (https://github.com/xBOBxSAGETx/strand-discovery)'
SHORT_FILM = 'Q24862'
DETAIL_APPEND = 'keywords,release_dates'

# movie-series card slug -> Wikidata series / franchise item(s). Hand-mapped for the seeded cards (a wrong item would
# show as a collapse in recall, so the weekly check notices); the label is the item's English label.
SERIES = {
    'series-kill-bill': ['Q223132'],                    # Kill Bill
    'series-lord-of-the-rings': ['Q190214', 'Q74331'],  # The Lord of the Rings + The Hobbit trilogy
    'series-scream': ['Q388659'],                       # Scream
    'series-star-wars': ['Q22092344', 'Q462'],          # Star Wars (film series) + Star Wars (franchise: the TV shows)
    'series-marvel-cinematic-universe': ['Q642878'],    # Marvel Cinematic Universe
    'series-alien': ['Q1990792'],                       # Alien
    'series-dune': ['Q109300883'],                      # Dune
    'series-indiana-jones': ['Q98018448'],              # Indiana Jones
    'series-mad-max': ['Q3275141'],                     # Mad Max
    'series-the-dark-knight': ['Q12859908'],            # The Dark Knight trilogy
    'series-john-wick': ['Q106544377'],                 # John Wick
    'series-planet-of-the-apes': ['Q731663'],           # Planet of the Apes
    'series-saw': ['Q1145690'],                         # Saw
    'series-terminator': ['Q98063049'],                 # Terminator
    'series-the-godfather': ['Q3225260'],               # The Godfather
}
SERIES_CARDS = 10                  # seeded collection cards; the keyword (universe) card is always measured
# Wikidata only has the wider "Conjuring Universe" (Annabelle, The Nun), so recall against it would be a false miss
NO_SERIES_ITEM = {'series-the-conjuring'}


def sparql(query):
    """Wikidata SPARQL -> list of binding dicts. Retries; needs no key."""
    req = urllib.request.Request(SPARQL + '?format=json&query=' + urllib.parse.quote(query), headers={'User-Agent': UA})
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                return json.load(r)['results']['bindings']
        except Exception:
            if attempt == 3:
                raise
            time.sleep(10 * (attempt + 1))


def val(row, key, default=None):
    return row[key]['value'] if key in row else default


# ----- card picks -------------------------------------------------------------------------------------------------

def pick_series_cards(spec, n=SERIES_CARDS, seed='audit-94'):
    """n seeded collection (franchise) cards + all keyword (discover) universe cards."""
    allc = [c for c in spec['catalogs'] if 'series' in c.get('folders', [])]
    coll = sorted((c for c in allc if c['kind'] == 'franchise' and c['slug'] not in NO_SERIES_ITEM), key=lambda c: c['slug'])
    random.Random(f'{seed}-series').shuffle(coll)
    uni = [c for c in allc if c['kind'] == 'discover']
    return sorted(coll[:n] + uni, key=lambda c: c['slug'])


# ----- Wikidata queries and their parsing (pure parse_*) ----------------------------------------------------------

def series_truth_query(qids, media='movie'):
    """One query per medium (P4947 films / P4983 TV): a single query that joins the P179 path with a movie-or-TV branch makes
    WDQS silently drop members (Iron Man, Infinity War, Shazam! in the first version). Members = direct P179, P179 through
    sub-series (MCU Phase One), or P8345 media franchise; short films left out."""
    values = ' '.join('wd:' + q for q in qids)
    prop = 'P4947' if media == 'movie' else 'P4983'
    return """
SELECT ?f ?kind (SAMPLE(?label) AS ?title) (MIN(?date) AS ?released) (GROUP_CONCAT(DISTINCT STR(?id); separator=" ") AS ?tmdbids) (MAX(?links) AS ?sitelinks) WHERE {
  VALUES ?root { %s }
  { ?f wdt:P179 ?root } UNION { ?f wdt:P179/wdt:P179+ ?root } UNION { ?f wdt:P8345 ?root }
  ?f wdt:%s ?id ; wikibase:sitelinks ?links .
  BIND("%s" AS ?kind)
  OPTIONAL { { ?f wdt:P577 ?date } UNION { ?f wdt:P580 ?date } }
  SERVICE wikibase:label { bd:serviceParam wikibase:language "en,mul" . ?f rdfs:label ?label }
  FILTER NOT EXISTS { ?f wdt:P31 wd:%s }
} GROUP BY ?f ?kind""" % (values, prop, media, SHORT_FILM)


def parse_truth(rows, today, kind='movie'):
    """Wikidata binding rows -> {'movie:123': {'name','date','links','qid','alts'}}. One row = one Wikidata item; it may carry
    several TMDB ids (a stale one next to the live one, #129): the lowest is the key, the rest are 'alts' (resolve_alts()
    picks the one on the card). A row without a numeric TMDB id is dropped
    (P4947 is the TMDB *movie* id, P4983 the *TV* id); a film dated after `today` is not yet released: dropped; no date kept."""
    out = {}
    for r in rows:
        ids = sorted({int(x) for x in val(r, 'tmdbids', '').split() if x.isdigit()})
        k = val(r, 'kind', kind)
        if not ids:
            continue
        date = (val(r, 'released') or '')[:10]
        if not (date[:4].isdigit() and date[4:5] == '-'):      # Wikidata "unknown value" is a URI, not a date
            date = ''
        if date and date > today:
            continue
        key = f'{k}:{ids[0]}'
        links = int(val(r, 'sitelinks', 0))
        if key not in out or links > out[key]['links']:
            out[key] = {'name': val(r, 'title'), 'date': date, 'links': links, 'qid': val(r, 'f', '').rsplit('/', 1)[-1],
                        'alts': [f'{k}:{i}' for i in ids[1:]]}
    return out


def resolve_alts(truth, have):
    """An item whose id is not on the card but another id of the same item is: it is found, under the id on the card (#129).
    -> truth with those keys swapped (a key's other ids stay in 'alts')."""
    out = {}
    for key, e in truth.items():
        ids = [key] + list(e.get('alts', []))
        on = next((i for i in ids if i in have), key)
        out[on] = dict(e, alts=[i for i in ids if i != on])
    return out


def top_k(truth, k):
    """The k most-linked titles, ties by id (a stable order); -> ordered list of keys."""
    return [key for key, _ in sorted(truth.items(), key=lambda kv: (-kv[1]['links'], kv[0]))][:k]


def lookup_query(media, ids, props):
    """The Wikidata item (if any) of each TMDB id: for each of `props`, the company/series item ids (?i, taken OUTSIDE the
    label filter, so an item with only a "mul" label still counts as a statement) and their English labels (?v)."""
    idp = 'P4947' if media == 'movie' else 'P4983'
    sel = ' '.join(f'(GROUP_CONCAT(DISTINCT ?l{i}; separator="; ") AS ?v{i}) (GROUP_CONCAT(DISTINCT STR(?o{i}); separator=" ") AS ?i{i})'
                   for i in range(len(props)))
    opt = ' '.join('OPTIONAL { ?f wdt:%s ?o%d . OPTIONAL { ?o%d rdfs:label ?l%d . FILTER(lang(?l%d) IN ("en", "mul")) } }'
                   % (p, i, i, i, i) for i, p in enumerate(props))
    return 'SELECT ?id ?f %s WHERE { VALUES ?id { %s } ?f wdt:%s ?id . %s } GROUP BY ?id ?f' % (
        sel, ' '.join('"%d"' % i for i in ids), idp, opt)


def parse_lookup(rows, props):
    """-> {tmdb id (int): {'qid', 'statements': 'label; label' over all props (an unlabelled item shows as its Q-id),
    'by': {prop: (labels, {item qids})}}}; an id absent from the result has no Wikidata item."""
    out = {}
    for r in rows:
        by = {}
        for i, p in enumerate(props):
            items = {u.rsplit('/', 1)[-1] for u in val(r, f'i{i}', '').split()}
            by[p] = (val(r, f'v{i}', '') or '; '.join(sorted(items)), items)
        txt = '; '.join(x for x in (b[0] for b in by.values()) if x)
        out[int(val(r, 'id'))] = {'qid': val(r, 'f', '').rsplit('/', 1)[-1], 'statements': txt, 'by': by}
    return out


def company_ids(card):
    return {int(x) for x in str(card['movie']['with_companies']).split('|') if x}


def keyword_ids(card, media):
    return {int(x) for x in str(card.get(media, {}).get('with_keywords', '')).split('|') if x}


def classify_series_missing(f, media, card, r, today, mcount, ctx):
    """ONE Wikidata series member the card lacks. ctx = {'collections': {int}, 'hand': {key}}. -> (label, reason)."""
    keyword_card = card['kind'] == 'discover'
    if not f['date'] or f['date'] > today:
        return 'deliberate rule', 'not released yet (released-only rule)'
    if keyword_card:
        breaks = af.rule_breaks(f, media, r, today)
        if breaks:
            return 'deliberate rule', '; '.join(breaks)
        if not f['keywords'] & keyword_ids(card, media):
            return 'source limit', 'TMDB has not tagged it with the card\'s keyword (Wikidata lists it in the series)'
        if mcount >= r['depth']:
            return 'cap', f"the card is at its cap of {r['depth']}"
        return 'source limit', 'passes every rule and the card is under its cap: TMDB discover paging snapshot (issue #25)'
    if media == 'series':
        return 'source limit', "TMDB collections hold films only and the card's hand list does not name this show"
    if f['collection'] in ctx['collections']:
        return 'code bug', 'in the card\'s TMDB collection and released, yet not on the card'
    return 'source limit', "TMDB does not group it into the card's collection (Wikidata does); a hand-list id would add it"


def classify_series_extra(f, media, card, r, today, wd):
    """ONE sampled series-card title that is not in the Wikidata set. -> (label, reason)."""
    if not f['date'] or f['date'] > today:
        return 'code bug', 'on the card but not released yet (released-only rule)'
    if card['kind'] == 'discover':
        breaks = af.rule_breaks(f, media, r, today)
        if breaks:
            return 'code bug', 'on the card but breaks its own rule: ' + '; '.join(breaks)
    if not wd:
        return 'source limit', 'unconfirmed: no Wikidata item for this TMDB id'
    if not wd['statements']:
        return 'source limit', f"unconfirmed: Wikidata item {wd['qid']} is in no series / franchise"
    return 'source limit', f"disagrees: Wikidata {wd['qid']} is part of {wd['statements']}, not the card's series"


# ----- the measure -------------------------------------------------------------------------------------------------

def wd_series_truth(slug, today):
    rows = sparql(series_truth_query(SERIES[slug], 'movie')) + sparql(series_truth_query(SERIES[slug], 'series'))
    return parse_truth(rows, today)


def wd_lookup(media, ids, props):
    ids = sorted(ids)
    out = {}
    for i in range(0, len(ids), 40):
        out.update(parse_lookup(sparql(lookup_query(media, ids[i:i + 40], props)), props))
    return out


def detail_facts(tmdb, media, tid):
    """One title's facts; None when TMDB answers 404 twice (a dead / merged TMDB id on Wikidata). Any other failure
    (timeout, 429, 5xx) raises after one retry: accuracy_check then notes the kind as not measured, never a gap."""
    for attempt in (1, 2):
        try:
            det = tmdb(f"/{'movie' if media == 'movie' else 'tv'}/{tid}", append_to_response=DETAIL_APPEND)
            break
        except RuntimeError as e:
            if attempt == 2:
                if 'HTTPError 404' not in str(e):
                    raise
                return None
            time.sleep(3)
    f = af.facts(det, media)
    f['collection'] = (det.get('belongs_to_collection') or {}).get('id')
    return f


def measure(kind, cards, spec, order_of, tmdb, today, n_sample, seed, truth_for=None, lookup=None):
    """kind = 'series'. order_of(slug) -> ordered keys of the whole card; tmdb(path, **p) ->
    json; truth_for(card) -> parse_truth dict; lookup(media, ids) -> parse_lookup dict. -> (summary row, gap rows)."""
    truth_for = truth_for or (lambda c: wd_series_truth(c['slug'], today))
    lookup = lookup or (lambda media, ids: wd_lookup(media, ids, ('P179', 'P8345')))
    gaps, rf, rt, samp, ok, at_cap, cache, filled = [], 0, 0, 0, 0, [], {}, 0
    prec = {'unconfirmed': 0, 'disagrees': 0}
    unj = 0

    def detail(media, tid):
        if (media, tid) not in cache:
            cache[(media, tid)] = detail_facts(tmdb, media, tid)
        return cache[(media, tid)]
    for card in cards:
        slug, order = card['slug'], order_of(card['slug'])
        have = set(order)
        truth = resolve_alts(truth_for(card), have)
        known = set(truth) | {a for e in truth.values() for a in e.get('alts', ())}      # every id of every claim item
        medias = sorted({m for m in card['media']} | {e['type'] for e in card.get('ids', [])})
        ctx = {'collections': {int(c) for c in card.get('collection_ids', [])}}
        r = {m: af.card_rules('popular', {**card, 'sort': card['sort'] if card['kind'] == 'discover' else 'popular'}, m, spec)
             for m in medias}
        counts = {m: sum(1 for k in order if k.startswith(m + ':')) for m in medias}
        claim = top_k({k: v for k, v in truth.items() if k.split(':')[0] in medias}, 10 ** 6)
        for m in medias:
            if card['kind'] == 'discover' and counts[m] >= r[m]['depth']:
                at_cap.append(f'{slug}:{m}')
        found, total, missing = af.score(claim, have)
        filled += ac.filled(slug, claim, have)
        rf += found
        rt += total
        for k in missing:
            media, tid = k.split(':')
            f = detail(media, int(tid))
            if f is None:
                lab, why = 'source limit', 'TMDB has no title with the id Wikidata carries (dead or merged id)'
            else:
                lab, why = classify_series_missing(f, media, card, r[media], today, counts[media], ctx)
            gaps.append({'kind': kind, 'card': slug, 'side': 'recall', 'key': k, 'name': truth[k]['name'], 'label': lab, 'reason': why})
        pool = list(order)
        picked = random.Random(f'{seed}-{slug}').sample(pool, min(n_sample, len(pool)))
        bad = [k for k in picked if k not in known]
        samp += len(picked)
        ok += len(picked) - len(bad)
        wd = {m: lookup(m, [int(k.split(':')[1]) for k in bad if k.startswith(m + ':')]) for m in ('movie', 'series')} if bad else {}
        for k in bad:
            media, tid = k.split(':')
            f = detail(media, int(tid))
            w = wd[media].get(int(tid))
            if f is None:
                lab, why = 'source limit', 'TMDB returned no such title'
            else:
                lab, why = classify_series_extra(f, media, card, r.get(media) or r[medias[0]], today, w)
            for tag in prec:
                if why.startswith(tag):
                    prec[tag] += 1
            if why.startswith('unconfirmed'):          # Wikidata has nothing to compare with: unjudged, not a gap
                unj += 1
                continue
            gaps.append({'kind': kind, 'card': slug, 'side': 'precision', 'key': k, 'name': f['name'] if f else k, 'label': lab, 'reason': why})
    row = af.summarize(kind, cards, rf, rt, samp, ok, gaps, filled)
    row['unjudged'] = unj
    row['sample'] = samp - unj                           # only titles Wikidata can judge count
    row['precision'] = af.pct(ok, samp - unj)
    row['at_cap'] = at_cap
    row['precision_disagrees'] = prec['disagrees']
    return row, gaps
