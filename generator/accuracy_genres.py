"""Accuracy audit 4/6 (issue #95, loop #33): Theme cards (13), measured against WIKIDATA, not against TMDB keywords.

The cards are built from TMDB keywords (build.discover), so TMDB's own tags would be a circular truth.
Wikidata is edited separately: a film's or series' genre (P136), with its TMDB id (P4947 movie / P4983 TV series).
Same frame as accuracy_frame.py / accuracy_people.py: RECALL, PRECISION, one label per gap (code bug / deliberate rule /
cap / source limit); the summary row has the same shape, so the check, the baseline and the report table treat this kind
like the others.

THE CLAIM (what the card name promises, in plain words) and THE RULES in code:
  theme          "Theme . Zombies" = titles about zombies: TMDB /discover with_keywords (one keyword or several,
                 spec.json), popular first, at least 10 votes, released only, movies with a digital / physical / TV
                 release, series with a normal status, no talk / news or adult-adjacent keywords, at most 1000 per
                 medium, PLUS the hand-picked must-have titles of generator/theme_must_haves.json put first and never
                 cut (build.add_must_haves, build_one).

TRUTH. Genre of a title = Wikidata P136 (or its instance-of P31), counted for a card when the value is the mapped class
or one of its subclasses (P279*). THEMES below maps each card to Wikidata classes; the mapping is ours, and genre is
partly a matter of taste, so a disagreement is a source limit, never a card error.
  recall    the first 20 Wikidata items of the theme's genre with a TMDB id per medium, most notable first (most
            Wikipedia language editions = the sitelinks count), all time (superhero film, zombie film, ...). How many
            are on the card, anywhere. Two themes have no Wikidata genre (Robots & AI, Myths & Legends): no truth, listed.
  precision Wikidata can confirm a theme but never contradict it (it files a film under "drama film", not under every
            topic), so there is NO TRUTH for theme precision: 20 seeded card titles per card are reported as confirmed /
            not confirmed counts, and as an own-rule check (is the keyword on the title; must-haves excused). The
            must-have list IS what the build adds, so its recall only shows the build applies it (reported apart, not in
            the headline recall).

LABELS of a missing title (recall): TMDB does not tag it with the card's keyword = source limit (Wikidata and TMDB
disagree); a rule above drops it = deliberate rule (the reason says which); it passes every rule, the card holds its
depth = cap; it passes every rule and the card is under its depth = source limit (TMDB discover paging snapshot, issue #25).

Pure functions take plain dicts and are unit-tested offline (tests/test_accuracy_genres.py).
"""
import random, re
import build
import accuracy_frame as af

KINDS = ('theme',)
TRUTH_K = 20                 # claim titles per medium
CANDIDATES = 40              # Wikidata rows read per query
FILM, TV = 'movie', 'series'

# Theme card slug -> Wikidata classes (same for both media). None = Wikidata has no genre for the theme: no truth.
THEMES = {
    'theme-superheroes': ['Q1535153'],                                      # superhero film
    'theme-zombies': ['Q3072049'],                                          # zombie film
    'theme-space-epics': ['Q468478'],                                       # space opera
    'theme-spies': ['Q2297927'],                                            # spy film
    'theme-aliens': None,                                                   # Wikidata's alien classes hold 1 TMDB-id title: no truth
    'theme-robots-and-ai': None,                                            # no Wikidata genre found
    'theme-dystopian': ['Q20443008'],                                       # dystopian film
    'theme-disaster': ['Q846544'],                                          # disaster film
    'theme-creature-features': ['Q1342372'],                                # monster film (zombie film is a subclass)
    'theme-psychological': ['Q109733304', 'Q109629396', 'Q590103'],         # psychological thriller film / horror film / psychological thriller
    'theme-myths-and-legends': None,                                        # no Wikidata genre found
    'theme-heist': ['Q496523'],                                             # heist film
    'theme-time-travel': ['Q104765957'],                                    # time-travel film
}


def classes_for(card, media):
    """The Wikidata classes that stand for this card's theme, or [] (no truth available)."""
    return THEMES.get(card['slug']) or []


def card_tag(card, media):
    """('with_genres' | 'with_keywords', {ids}) the card's TMDB filter for this medium (OR list)."""
    p = card.get(media, {})
    for field in ('with_genres', 'with_keywords'):
        if p.get(field):
            return field, {int(x) for x in re.split(r'[|,]', str(p[field])) if x.strip().isdigit()}
    return None, set()


def pick_cards(spec, kind, n, seed):
    """All the theme cards (n and seed are not used: there are few enough to measure every one)."""
    return sorted((c for c in spec['catalogs'] if 'themes' in c.get('folders', [])), key=lambda c: c['slug'])


# ---------- Wikidata ----------

def _values(qs):
    return ' '.join(f'wd:{q}' for q in qs)


def truth_query(media, qs, limit=CANDIDATES, since=None):
    """The most notable (sitelinks) items of the genre classes (and their subclasses) with a TMDB id: one row per TMDB id."""
    p = 'P4947' if media == FILM else 'P4983'
    having = f' HAVING (MIN(?d0) >= "{since}T00:00:00Z"^^xsd:dateTime)' if since else ''
    floor = '' if since else ' FILTER(?sl0 >= 3)'
    return (f'SELECT ?id (MAX(?sl0) AS ?sl) (MIN(?d0) AS ?d) WHERE {{ VALUES ?G {{ {_values(qs)} }} ?g wdt:P279* ?G. '
            f'?w (wdt:P136|wdt:P31) ?g. ?w wdt:{p} ?id. ?w wikibase:sitelinks ?sl0.{floor} '
            f'OPTIONAL {{ ?w wdt:P577 ?d1 }} OPTIONAL {{ ?w wdt:P580 ?d2 }} BIND(COALESCE(?d1, ?d2) AS ?d0) }} '
            f'GROUP BY ?id{having} ORDER BY DESC(?sl) LIMIT {int(limit)}')


def parse_truth(rows, media, today):
    """-> [(key, sitelinks, date)] in notability order, unreleased dropped."""
    out = []
    for r in rows:
        date = (r.get('d') or '')[:10]
        if date and date > today:
            continue
        out.append((f"{media}:{r['id']}", int(r.get('sl') or 0), date))
    return out


def judge_query(media, qs, ids):
    """One row per TMDB id: how many genre statements (P136) its item has, and whether it is (a subclass of) the classes."""
    p = 'P4947' if media == FILM else 'P4983'
    vals = ' '.join(f'"{i}"' for i in ids)
    return (f'SELECT ?id (MAX(?hit0) AS ?hit) (COUNT(DISTINCT ?x) AS ?n) WHERE {{ VALUES ?id {{ {vals} }} ?w wdt:{p} ?id. '
            f'OPTIONAL {{ ?w wdt:P136 ?x }} '
            f'BIND(IF(EXISTS {{ VALUES ?G {{ {_values(qs)} }} ?w (wdt:P136|wdt:P31) ?g. ?g wdt:P279* ?G }}, 1, 0) AS ?hit0) }} '
            f'GROUP BY ?id')


def parse_judge(rows, media):
    """-> {key: (genre statements, is_the_genre)}; a TMDB id with no Wikidata item is absent."""
    out = {}
    for r in rows:
        k = f"{media}:{r['id']}"
        n, hit = out.get(k, (0, False))
        out[k] = (max(n, int(r.get('n') or 0)), hit or r.get('hit') == '1')
    return out


# ---------- the card rules, read off the title's TMDB details ----------

def title_facts(det, media):
    f = af.facts(det, media)
    f['order'] = [g['id'] for g in det.get('genres', [])]        # TMDB lists the main genre first
    return f


def tag_missing(f, card, media):
    """True when the title does not carry the card's genre / keyword in TMDB's data."""
    field, ids = card_tag(card, media)
    return not ((f['genres'] if field == 'with_genres' else f['keywords']) & ids)


def rule_breaks(f, media, card, r, today):
    """The card's own rules the title fails (empty = it may be on the card), tag presence NOT included."""
    out = af.rule_breaks(f, media, r, today)
    own = card.get(media, {})
    if f['keywords'] & {int(x) for x in str(own.get('without_keywords', '')).split('|') if x}:
        out.append("card's own excluded keyword")
    if f['genres'] & {int(x) for x in str(own.get('without_genres', '')).split('|') if x}:
        out.append("card's own excluded genre")
    return out


def classify_missing(f, media, card, r, today, mcount):
    """Label ONE claim title the card lacks. -> (label, reason)."""
    field, ids = card_tag(card, media)
    if tag_missing(f, card, media):
        what = 'genre' if field == 'with_genres' else 'keyword'
        return 'source limit', f'Wikidata files it under the genre; TMDB has no {what} {sorted(ids)} on it (the two sources disagree)'
    breaks = rule_breaks(f, media, card, r, today)
    if breaks:
        return 'deliberate rule', '; '.join(breaks)
    if mcount >= r['depth']:
        return 'cap', f"{media} part of the card is at its cap of {r['depth']}"
    return 'source limit', 'passes every rule and the card is under its cap: TMDB discover paging snapshot (issue #25)'


def classify_extra(f, media, card, r, today):
    """Label ONE sampled card title that breaks the card's own rules, or None. -> (label, reason) | None."""
    breaks = (['no longer carries the card tag'] if tag_missing(f, card, media) else []) + rule_breaks(f, media, card, r, today)
    return ('code bug', 'on the card but breaks its own rule: ' + '; '.join(breaks)) if breaks else None


# ---------- the measurement ----------

def measure_cards(kind, cards, spec, order_of, tmdb, sparql, today, n_sample, seed):
    """Walk the picked cards. order_of(slug) -> ordered keys of the card; tmdb(path, **params) -> json; sparql(query) -> rows.
    Returns (summary row, gap rows). Precision has no truth (see the module doc)."""
    gaps, rf, rt, unjudged = [], 0, 0, 0
    confirmed = not_confirmed = own_n = own_ok = 0
    mh_found = mh_total = cr_found = cr_total = filled_total = 0
    per_card, no_truth = [], []
    cache = {}

    wd_failed, asked = [], {}

    def ask(query, what):
        """One Wikidata query, asked once per distinct text . The big parent classes can time out
        (HTTP 504): that card/medium is listed as not measured, never a crash of the whole kind."""
        if query not in asked:
            try:
                asked[query] = sparql(query)
            except RuntimeError as e:
                if 'Wikidata' not in str(e):
                    raise
                asked[query] = None
                wd_failed.append(f'{what}: {e}')
        return asked[query]

    def detail(media, tid):
        """The title's facts, or None when TMDB does not know the id (a Wikidata id TMDB dropped / merged): never a crash."""
        if (media, tid) not in cache:
            try:
                cache[(media, tid)] = title_facts(tmdb(f"/{'movie' if media == FILM else 'tv'}/{tid}", append_to_response=af.DETAIL_APPEND), media)
            except RuntimeError as e:
                if 'HTTPError 404' not in str(e):        # only a 404 means 'TMDB does not know it'; 429 / 5xx stay errors
                    raise
                cache[(media, tid)] = None
        return cache[(media, tid)]
    for card in cards:
        slug, order = card['slug'], order_of(card['slug'])
        have = set(order)
        c = {'card': slug, 'items': len(order), 'truth': 0, 'found': 0, 'filled': 0, 'judged': 0, 'ok': 0, 'confirmed': 0, 'own_ok': 0, 'own_n': 0}
        must = set()
        for media in card['media']:
            r = af.card_rules(kind, card, media, spec)
            mcount = sum(1 for k in order if k.startswith(media + ':'))
            must |= {f'{media}:{i}' for i in build.must_haves(card, media) + build.corrections(card, media)}   # OUR lists
            qs = classes_for(card, media)
            if not qs:
                no_truth.append(f'{slug}:{media}')
                continue
            rows = ask(truth_query(media, qs), f'{slug}:{media}')
            if rows is None:
                continue
            cand = parse_truth(rows, media, today)
            keys = [k for k, _, _ in cand]
            truth = keys[:TRUTH_K]
            found, total, missing = af.score(truth, have)
            filled = sum(1 for k in truth if k in have and k in must)       # on the card because OUR list put it there (#117), not TMDB
            c['filled'] += filled
            filled_total += filled
            c['found'] += found
            c['truth'] += total
            for k in missing:
                f = detail(media, int(k.split(':')[1]))
                lab, why = classify_missing(f, media, card, r, today, mcount) if f else ('source limit', 'TMDB answers 404 for this id (Wikidata lists it)')
                gaps.append({'kind': kind, 'card': slug, 'side': 'recall', 'key': k, 'name': f['name'] if f else k, 'label': lab, 'reason': why})
        for media in card['media']:                   # the hand list the build adds: recall shows the build applies it
            ids = build.must_haves(card, media)
            mh_total += len(ids)
            mh_found += sum(1 for i in ids if f'{media}:{i}' in have)
            for i in ids:
                if f'{media}:{i}' not in have:
                    f = detail(media, i)
                    released = bool(f) and bool(f['date']) and f['date'] <= today
                    gaps.append({'kind': kind, 'card': slug, 'side': 'must_have', 'key': f'{media}:{i}', 'name': f['name'] if f else f'{media}:{i}',
                                 'label': 'code bug' if released else 'source limit',
                                 'reason': 'hand-picked must-have is not on its card' if released else 'not released / unknown to TMDB'})
        for media in card['media']:                   # #117: the build applies our corrections (a released one that is missing = a code bug)
            for i in build.corrections(card, media):
                cr_total += 1
                if f'{media}:{i}' in have:
                    cr_found += 1
                    continue
                # a correction missing from its card is judged by accuracy_corrections.settle (#129): a deliberate rule or a code bug
        rf += c['found']
        rt += c['truth']
        sample = random.Random(f'{seed}-{slug}').sample(list(order), min(n_sample, len(order)))
        judge = {}
        for media in card['media']:
            qs = classes_for(card, media)
            ids = [k.split(':')[1] for k in sample if k.startswith(media + ':')]
            if qs and ids:
                judge.update(parse_judge(ask(judge_query(media, qs, ids), f'{slug}:{media} judge') or [], media))
        for k in sample:
            media, tid = k.split(':')
            f = detail(media, int(tid))
            if not f:                                 # on the card but TMDB no longer knows the id: not judged
                unjudged += 1
                continue
            r = af.card_rules(kind, card, media, spec)
            bad = None if k in must else classify_extra(f, media, card, r, today)      # a must-have is excused from the rules
            c['own_n'] += 1
            own_n += 1
            if bad:
                gaps.append({'kind': kind, 'card': slug, 'side': 'precision', 'key': k, 'name': f['name'], 'label': bad[0], 'reason': bad[1]})
            else:
                c['own_ok'] += 1
                own_ok += 1
            _, hit = judge.get(k, (0, False))
            confirmed += hit
            not_confirmed += not hit
            c['confirmed'] += hit
        c['recall'] = af.pct(c['found'], c['truth'])
        c['precision'] = None
        per_card.append(c)
    row = af.summarize(kind, cards, rf, rt, 0, 0, gaps)
    row.update({'per_card': per_card, 'unjudged': unjudged, 'no_truth': no_truth, 'wd_failed': wd_failed})
    row.update({'precision': None, 'confirmed': confirmed, 'not_confirmed': not_confirmed,
                'filled': filled_total, 'tmdb_found': rf - filled_total, 'tmdb_recall': af.pct(rf - filled_total, rt),
                'corrections': {'found': cr_found, 'total': cr_total},
                'own_rule': {'ok': own_ok, 'n': own_n}, 'must_have': {'found': mh_found, 'total': mh_total, 'recall': af.pct(mh_found, mh_total)}})
    return row, gaps
