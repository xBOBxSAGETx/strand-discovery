"""Write generator/spec.json: every catalog of the Strand Discovery build, in folder order.

  python make_spec.py

One spec entry = one catalog = one AIOStreams Jellyfin library. `folders` lists the Strand folders (shelves) whose
cards point at it. `library` is the library name (unique across the whole server), `title` is the card title shown in
Strand (hidden, the art carries it).
"""
import json, re, sys, unicodedata
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import build                    # the one loader of the hand lists

# ---- folders (order = order in Strand) ---------------------------------------------------------------------------
VARIANTS = [('popular', 'Popular'), ('new', 'New'), ('top', 'Top Rated')]
FOLDERS = [{'key': k, 'title': t, 'shape': 'wide'} for k, t in [
    ('whatsnew', "What's New"), ('streaming', 'Streaming'), ('networks', 'Networks'), ('docs', 'Docs & True Crime'),
    ('series', 'Franchises & Universes')]]


def slugify(s):
    # accents -> ASCII first (é->e, ó->o, ñ->n): slugs become catalog ids and Strand library ids, so they must not
    # lose letters ("Chloé Zhao" was "chlo-zhao")
    s = unicodedata.normalize('NFKD', s).encode('ascii', 'ignore').decode()
    s = s.lower().replace('&', 'and').replace('+', 'plus')
    s = re.sub(r"['’.]", '', s)
    return re.sub(r'[^a-z0-9]+', '-', s).strip('-')


# ---- sources -----------------------------------------------------------------------------------------------------
# dropped by the user 2026-09-28: Crunchyroll, Rakuten Viki, The Roku Channel, Kanopy, Hoopla
# channel provider ids (Amazon / Apple / Roku channels of the same service) added 2026-09-28 only where >= 60% of
# the top-40 titles they add are confirmed on another listing of the service (accuracy/providers/channel_ids.md)
STREAMING = [('Netflix', '8'), ('Disney+', '337'), ('HBO Max', '1899'), ('Apple TV', '350'), ('Paramount+', '2616|2303|582|1853'),
             ('Prime Video', '9'), ('Hulu', '15'), ('Peacock', '386|387'), ('Starz', '43|634|1794'), ('Discovery+', '520'),
             ('AMC+', '526|635|1854')]
# issue #192 (audit Decision #3): TMDB lists Hulu's bundle catalogue under Disney+. brands = Lucasfilm, Disney, Pixar,
# Marvel Studios, Disney Animation; keep = a Disney+ title that is also on Hulu and that neither brand nor rating saves.
DISNEY_BUNDLE = {'provider': '15', 'brands': '1|2|3|420|6125',
                 'keep': [{'type': 'series', 'tmdb': 456, 'title': 'The Simpsons', 'year': 1989}]}
# Networks = cable and broadcast channels only; a streaming service is a STREAMING card (issue #197).
# A network id may be 'a|b|c': TMDB lists one network under several ids (PBS Kids 122 is
# PBS's kids block; 6631 is Paramount+ with Showtime). The FIRST id is the card's network_id (art, logo, accuracy audit).
NETWORKS = [('HBO', 49), ('AMC', 174), ('FX', 88), ('BBC One', 4),
            ('Showtime', '67|6631'), ('Adult Swim', 80), ('Comedy Central', 47), ('Cartoon Network', 56), ('Nickelodeon', 13),
            ('Disney Channel', 54), ('History', 65), ('Discovery', 64), ('National Geographic', 43), ('A&E', 129),
            ('PBS', '14|122'), ('MTV', 33), ('The CW', 71)]
# Movie Series, A–Z. collection ids / keyword / explicit TMDB ids (for franchises TMDB doesn't group): spin(...).
SPIN_SOURCE = "spin-off TMDB doesn't group into the collection"


def spin(media, tmdb, title, year):
    return build.hand_entry(media, tmdb, title, year, f'{SPIN_SOURCE} (https://www.themoviedb.org/'
                            f"{'movie' if media == 'movie' else 'tv'}/{tmdb})")


SERIES = {
    '007': {'collections': [645]},
    'Alien': {'collections': [8091], 'ids': [
        spin('movie', 70981, 'Prometheus', 2012),
        spin('movie', 126889, 'Alien: Covenant', 2017),
        spin('movie', 945961, 'Alien: Romulus', 2024)]},   # spin-offs TMDB doesn't group: Prometheus, Covenant, Romulus
    'Avatar': {'collections': [87096]},
    'Back to the Future': {'collections': [264]},
    'Bad Boys': {'collections': [14890]},
    'Cars': {'collections': [87118]},
    'Creed': {'collections': [553717]},
    'DC Universe': {'keywords': '229266|312528'},
    'Despicable Me': {'collections': [86066]},
    'Die Hard': {'collections': [1570]},
    'Dune': {'collections': [726871]},
    'Fast & Furious': {'collections': [9485]},
    'Frozen': {'collections': [386382]},
    'Ghostbusters': {'collections': [2980], 'ids': [spin('movie', 43074, 'Ghostbusters', 2016)]},   # spin-offs TMDB doesn't group: 2016
    'Halloween': {'collections': [91361], 'ids': [spin('movie', 2082, 'Halloween', 2007), spin('movie', 24150, 'Halloween II', 2009)]},   # spin-offs TMDB doesn't group: Rob Zombie 2007, Halloween II 2009
    'Harry Potter': {'collections': [1241, 435259]},
    'How to Train Your Dragon': {'collections': [89137, 1458864]},
    'Ice Age': {'collections': [8354]},
    'Indiana Jones': {'collections': [84]},
    'Jason Bourne': {'collections': [31562]},
    'John Wick': {'collections': [404609]},
    'Jurassic Park': {'collections': [328]},
    'Kill Bill': {'collections': [2883]},
    'Knives Out': {'collections': [722971]},
    'Kung Fu Panda': {'collections': [77816]},
    'Lethal Weapon': {'collections': [945]},
    'Lord of the Rings': {'collections': [119, 121938], 'ids': [spin('movie', 839033, 'The Lord of the Rings: The War of the Rohirrim', 2024)]},   # spin-offs TMDB doesn't group: The War of the Rohirrim
    'Mad Max': {'collections': [8945]},
    'Madagascar': {'collections': [14740], 'ids': [spin('movie', 270946, 'Penguins of Madagascar', 2014)]},   # spin-offs TMDB doesn't group: Penguins of Madagascar
    'Marvel Cinematic Universe': {'keywords': '180547'},
    'Maze Runner': {'collections': [295130]},
    'Men in Black': {'collections': [86055], 'ids': [spin('movie', 479455, 'Men in Black: International', 2019)]},   # spin-offs TMDB doesn't group: International
    'Mission: Impossible': {'collections': [87359]},
    'MonsterVerse': {'keywords': '380322'},
    "Ocean's": {'collections': [304], 'ids': [spin('movie', 402900, "Ocean's Eight", 2018)]},   # spin-offs TMDB doesn't group: Ocean's 8
    'Pirates of the Caribbean': {'collections': [295]},
    'Planet of the Apes': {'collections': [1709, 173710], 'ids': [spin('movie', 869, 'Planet of the Apes', 2001)]},   # spin-offs TMDB doesn't group: 2001
    'Predator': {'collections': [399], 'ids': [spin('movie', 1376434, 'Predator: Killer of Killers', 2025)]},   # spin-offs TMDB doesn't group: Killer of Killers
    'Rocky': {'collections': [1575]},
    'Rush Hour': {'collections': [90863]},
    'Saw': {'collections': [656]},
    'Scary Movie': {'collections': [4246]},
    'Scream': {'collections': [2602]},
    'Shrek': {'collections': [2150], 'ids': [spin('movie', 417859, 'Puss in Boots', 2011), spin('movie', 315162, 'Puss in Boots: The Last Wish', 2022)]},   # spin-offs TMDB doesn't group: Puss in Boots 2011, The Last Wish
    'Spider-Man': {'collections': [556, 125574, 531241, 573436]},
    'Star Wars': {'collections': [10], 'ids': [
        spin('movie', 330459, 'Rogue One: A Star Wars Story', 2016),
        spin('movie', 348350, 'Solo: A Star Wars Story', 2018),
        spin('series', 82856, 'The Mandalorian', 2019),
        spin('series', 83867, 'Andor', 2022),
        spin('series', 114461, 'Ahsoka', 2023),
        spin('series', 4194, 'Star Wars: The Clone Wars', 2008),
        spin('series', 115036, 'The Book of Boba Fett', 2021),
        spin('series', 92830, 'Obi-Wan Kenobi', 2022),
        spin('series', 105971, 'Star Wars: The Bad Batch', 2021),
        spin('series', 60554, 'Star Wars Rebels', 2014),
        spin('series', 202879, 'Star Wars: Skeleton Crew', 2024),
        spin('series', 114479, 'The Acolyte', 2024)]},
    'Terminator': {'collections': [528]},
    'The Conjuring': {'collections': [313086]},
    'The Dark Knight': {'collections': [263]},
    'The Godfather': {'collections': [230]},
    'The Hangover': {'collections': [86119]},
    'The Hunger Games': {'collections': [131635, 1701563]},
    'The Matrix': {'collections': [2344]},
    'Toy Story': {'collections': [10194], 'ids': [spin('movie', 718789, 'Lightyear', 2022)]},   # spin-offs TMDB doesn't group: Lightyear
    'Transformers': {'collections': [8650], 'ids': [
        spin('movie', 424783, 'Bumblebee', 2018),
        spin('movie', 667538, 'Transformers: Rise of the Beasts', 2023),
        spin('movie', 698687, 'Transformers One', 2024)]},   # spin-offs TMDB doesn't group: Bumblebee, Rise of the Beasts, Transformers One
    'Twilight': {'collections': [33514]},
    'X-Men': {'collections': [748], 'ids': [
        spin('movie', 76170, 'The Wolverine', 2013),
        spin('movie', 2080, 'X-Men Origins: Wolverine', 2009),
        spin('movie', 263115, 'Logan', 2017),
        spin('movie', 293660, 'Deadpool', 2016),
        spin('movie', 383498, 'Deadpool 2', 2018),
        spin('movie', 533535, 'Deadpool & Wolverine', 2024),
        spin('movie', 340102, 'The New Mutants', 2020)]},   # spin-offs TMDB doesn't group: The Wolverine, Origins, Logan, Deadpool 1-3, The New Mutants
}
# ---- TV universes: series only, listed by TMDB id (each checked by name 2026-12-17), newest first -------------------
TV_UNIVERSES = {
    'Marvel TV': ('Marvel Cinematic Universe', [
        (198178, 'Wonder Man', 2026), (202555, 'Daredevil: Born Again', 2025), (138505, 'Marvel Zombies', 2025),
        (241388, 'Eyes of Wakanda', 2025), (114471, 'Ironheart', 2025), (138503, 'Your Friendly Neighborhood Spider-Man', 2025),
        (138501, 'Agatha All Along', 2024), (138502, "X-Men '97", 2024), (122226, 'Echo', 2024),
        (91363, 'What If...?', 2021), (114472, 'Secret Invasion', 2023), (92783, 'She-Hulk: Attorney at Law', 2022),
        (92782, 'Ms. Marvel', 2022), (92749, 'Moon Knight', 2022), (88329, 'Hawkeye', 2021), (84958, 'Loki', 2021),
        (88396, 'The Falcon and the Winter Soldier', 2021), (85271, 'WandaVision', 2021), (88987, 'Helstrom', 2020),
        (66190, 'Cloak & Dagger', 2018), (67466, 'Runaways', 2017), (68716, 'Inhumans', 2017), (69629, 'The Gifted', 2017),
        (67195, 'Legion', 2017), (67178, 'The Punisher', 2017), (62285, 'The Defenders', 2017), (62127, 'Iron Fist', 2017),
        (62126, 'Luke Cage', 2016), (38472, 'Jessica Jones', 2015), (61889, 'Daredevil', 2015),
        (61550, 'Agent Carter', 2015), (1403, "Agents of S.H.I.E.L.D.", 2013)]),
    'Star Wars TV': ('Star Wars', [
        (289219, 'Star Wars: Maul - Shadow Lord', 2026), (288055, 'Star Wars: Tales of the Underworld', 2025),
        (202879, 'Star Wars: Skeleton Crew', 2024), (251091, 'Star Wars: Tales of the Empire', 2024),
        (114479, 'The Acolyte', 2024), (114461, 'Ahsoka', 2023), (203085, 'Star Wars: Tales of the Jedi', 2022),
        (83867, 'Andor', 2022), (92830, 'Obi-Wan Kenobi', 2022), (115036, 'The Book of Boba Fett', 2021),
        (105971, 'Star Wars: The Bad Batch', 2021), (114478, 'Star Wars: Visions', 2021), (82856, 'The Mandalorian', 2019),
        (79093, 'Star Wars Resistance', 2018), (60554, 'Star Wars Rebels', 2014), (4194, 'Star Wars: The Clone Wars', 2008),
        (3122, 'Star Wars: Clone Wars', 2003)]),
    'DC TV': ('DC Universe', [
        (95350, 'Lanterns', 2026), (194764, 'The Penguin', 2024), (219543, 'Creature Commandos', 2024),
        (125909, 'Batman: Caped Crusader', 2024), (125928, 'My Adventures with Superman', 2023), (110492, 'Peacemaker', 2022),
        (95057, 'Superman & Lois', 2021), (80986, "Stargirl", 2020), (79788, 'Watchmen', 2019), (79501, 'Doom Patrol', 2019),
        (89247, 'Batwoman', 2019), (74440, 'Harley Quinn', 2019), (79240, 'Swamp Thing', 2019), (79588, 'Pennyworth', 2019),
        (75450, 'Titans', 2018), (71340, 'Krypton', 2018), (71663, 'Black Lightning', 2018), (62643, "Legends of Tomorrow", 2016),
        (63174, 'Lucifer', 2016), (62688, 'Supergirl', 2015), (60735, 'The Flash', 2014), (60743, 'Constantine', 2014),
        (60708, 'Gotham', 2014), (1412, 'Arrow', 2012), (33217, 'Young Justice', 2010), (84200, 'Justice League Unlimited', 2004),
        (604, 'Teen Titans', 2003), (4604, 'Smallville', 2001), (1618, 'Justice League', 2001), (513, 'Batman Beyond', 1999),
        (4303, 'Superman: The Animated Series', 1996), (2098, 'Batman: The Animated Series', 1992)]),
}

# ---- Docs & True Crime: documentaries (genre 99) carrying one of these TMDB keywords (/search/keyword, 2026-12-17) ------
DOCS = [('True Crime', '33722|9826|10714|157241'),
        ('Sports Docs', '6075|13042|6496|579|209476|2070|1480|1488'),
        ('Nature & Science', '18330|9902|221355|287067|9882|160330|270|18165'),
        ('Music & Pop Culture', '283297|311916|4048|6029|1740|11700|898|10229')]

VOTES = {'popular': 10, 'new': 5, 'top': {'movie': 300, 'series': 150}}
TOP_MIN_AGE = 180            # days: early-rating inflation put this month's releases on top of every Top Rated card
NO_TOP = {'Discovery+'}      # Top Rated had 1-15 items (run 1)


def disc(slug, library, title, eyebrow, folder, media, sort, movie=None, series=None, min_votes=None, depth=None):
    e = {'slug': slug, 'library': library, 'title': title, 'eyebrow': eyebrow, 'folders': [folder], 'kind': 'discover',
         'media': media, 'sort': sort, 'min_votes': VOTES.get(sort, 10) if min_votes is None else min_votes}
    if movie is not None:
        e['movie'] = movie
    if series is not None:
        e['series'] = series
    if depth:
        e['depth'] = depth
    if sort == 'top':
        e['min_age_days'] = TOP_MIN_AGE
    return e


# issue #143: one card per streaming service / stand-up = the union of its Popular + New + Top Rated parts (build.py kind
# 'union'). Each part is the discover card it was before the cut, kept verbatim under its old slug (the Popular part under
# the card's own slug), so every hand list and correction keyed by those slugs still applies. A union holds at most
# UNION_CAP titles: the AIOStreams server reads only the first JELLYFIN_MAX_SORT_ITEMS=2000 for a sort (year, date, rating).
UNION_CAP = 2000
PART_KEYS = ('slug', 'sort', 'min_votes', 'min_age_days', 'tv_air_window', 'provider', 'depth')


def union_card(cards, folder, title=None, order=None):
    """cards = the discover cards (Popular first, then New, then Top Rated) -> ONE union catalog under the Popular slug.
    title: the card's own title when the Popular part's title names its variant (library name and id stay).
    order: 'newest' = newest release first (#150 New Stand-up); default popularity."""
    base = cards[0]
    assert base['sort'] == 'popular'
    u = {k: base[k] for k in ('slug', 'library', 'title', 'eyebrow')}
    if title:
        u['title'] = title
    u.update(folders=[folder], kind='union', media=base['media'], sort='popular', min_votes=base['min_votes'], cap=UNION_CAP)
    for k in ('movie', 'series'):
        if k in base:
            u[k] = base[k]
    if any(c.get('provider') for c in cards):                  # the New part's service: arrival / first_seen order, watch triggers
        u['provider'] = next(c['provider'] for c in cards if c.get('provider'))
    u['parts'] = [{k: c[k] for k in PART_KEYS if k in c} for c in cards]
    if order:
        u['order'] = order
    return u


def whats_new(standup, services):
    """The What's New shelf: recent digital releases, arrivals and new seasons across the kept services, New Stand-up,
    Trending. services = [(provider slug, TMDB provider ids), ...] of the Streaming cards."""
    p = {'watch_region': 'US', 'with_watch_providers': '|'.join(ids for _, ids in services),
         'with_watch_monetization_types': 'flatrate'}
    base = {'eyebrow': "What's New", 'folders': ['whatsnew']}
    digital = {'slug': 'new-digital', 'library': 'New · Just Hit Digital', 'title': 'Just Hit Digital', **base,
               'kind': 'digital', 'media': ['movie'], 'depth': 100, 'window': 45, 'min_votes': 10,
               'movie': {'with_runtime.gte': 60}}
    arrivals = {'slug': 'new-on-streaming', 'library': 'New · On Streaming', 'title': 'New on Streaming', **base,
                'kind': 'arrivals', 'media': ['movie', 'series'], 'depth': 150, 'sort': 'new', 'min_votes': 5,
                'tv_air_window': 45, 'services': [s for s, _ in services], 'movie': p, 'series': p}
    seasons = {'slug': 'new-tv-seasons', 'library': 'New · TV Seasons', 'title': 'New TV Seasons', **base,
               'kind': 'seasons', 'media': ['series'], 'depth': 100, 'window': 45, 'min_votes': 5,
               # scripted + miniseries only; no documentary / family / kids / news / reality / soap / talk
               'series': {**p, 'with_type': '2|4', 'without_genres': '99|10751|10762|10763|10764|10766|10767'}}
    standup.update(folders=['whatsnew'])
    trending = {'slug': 'trending', 'library': 'New · Trending', 'title': 'Trending', **base, 'kind': 'trending',
                'media': ['movie', 'series'], 'depth': 60, 'min_votes': 10}
    return [digital, arrivals, seasons, standup, trending]


def franchise_cards():
    """A-Z ignoring "the"; each TV universe card right after its movie counterpart."""
    out = []
    for name, spec in sorted(SERIES.items(), key=lambda kv: re.sub(r'^the ', '', kv[0].lower())):
        e = {'slug': f'series-{slugify(name)}', 'library': f'Series · {name}', 'title': name, 'eyebrow': 'Movie Series',
             'folders': ['series']}
        if 'keywords' in spec:
            e.update(kind='discover', media=['movie', 'series'], sort='release_asc', min_votes=0,
                     movie={'with_keywords': spec['keywords']}, series={'with_keywords': spec['keywords']})
        else:
            e.update(kind='franchise', media=['movie', 'series'] if any(x['type'] == 'series' for x in spec.get('ids', [])) else ['movie'],
                     collection_ids=spec['collections'], ids=spec.get('ids', []))
        if name in ('Marvel Cinematic Universe', 'Star Wars'):      # issue #194
            e.update(release_order=True, no_extras=True)
        out.append(e)
        for tv, (counterpart, shows) in TV_UNIVERSES.items():
            if counterpart == name:
                out.append({'slug': f'series-{slugify(tv)}', 'library': f'Series · {tv}', 'title': tv,
                            'eyebrow': 'TV Universe', 'folders': ['series'], 'kind': 'idlist', 'media': ['series'],
                            'order': 'newest',
                            'ids': [build.hand_entry('series', i, t, y, f'{tv} (https://www.themoviedb.org/tv/{i})')
                                    for i, t, y in shows]})
    return out


def main():
    streaming = []
    for name, ids in STREAMING:                              # one union card per service (issue #143)
        p = {'watch_region': 'US', 'with_watch_providers': ids, 'with_watch_monetization_types': 'flatrate'}
        parts = []
        for v, n in VARIANTS:
            if v == 'top' and name in NO_TOP:
                continue
            eyebrow = {'popular': 'Streaming', 'new': 'New on Streaming', 'top': 'Top Rated · Streaming'}[v]
            parts.append(disc(f'streaming-{slugify(name)}' + ('' if v == 'popular' else f'-{v}'), f'{name} · {n}', name,
                              eyebrow, 'streaming', ['movie', 'series'], v, movie=p, series=p))
            if v == 'new':
                # TV "New" = episodes aired in the last 45 days (new seasons count), until the provider's first_seen
                # history is long enough; then build.py orders the whole part by date first seen on the service
                parts[-1]['tv_air_window'] = 45
                parts[-1]['provider'] = slugify(name)
        streaming.append(union_card(parts, 'streaming'))
        if name == 'Disney+':
            streaming[-1]['bundle'] = DISNEY_BUNDLE   # build.py: no Hulu-only bundle titles (issue #192)
    p = {'with_keywords': '9716'}                            # Stand-up: Popular + New in one card (Top Rated stays cut)
    mp = {**p, 'with_runtime.gte': 20}                       # half-hour specials count; clips don't
    sp = {**p, 'without_genres': '10767|10763|10764'}        # no talent/reality shows ("India's Got Latent")
    standup = union_card([disc('standup' + ('' if v == 'popular' else f'-{v}'), f'Stand-up · {n}', f'Stand-up · {n}',
                               {'popular': 'Stand-up', 'new': 'New · Stand-up'}[v], 'whatsnew', ['movie', 'series'], v,
                               movie=mp, series=sp, min_votes={'popular': 10, 'new': 3}[v])
                          for v, n in VARIANTS[:2]], 'whatsnew', title='New Stand-up', order='newest')   # #150: newest first
    cats = whats_new(standup, [(c['provider'], c['movie']['with_watch_providers']) for c in streaming])
    cats += streaming
    for name, nid in NETWORKS:
        # defining shows first: popularity put The Scandal / WWE Raw / Sesame Street on top of Network · Netflix
        cats.append(disc(f'network-{slugify(name)}', f'Network · {name}', name, 'Network', 'networks', ['series'],
                         'votes', series={'with_networks': str(nid)}, min_votes=10))
        cats[-1]['network_id'] = int(str(nid).split('|')[0])
    for name, kw in DOCS:
        p = {'with_genres': '99', 'with_keywords': kw}
        cats.append(disc(f'docs-{slugify(name)}', f'Docs · {name}', name, 'Docs & True Crime', 'docs', ['movie', 'series'],
                         'popular', movie={**p, 'with_runtime.gte': 40}, series=p, min_votes={'movie': 20, 'series': 5},
                         depth=500))
        if name == 'Music & Pop Culture':       # TMDB tags this comedy about concrete "musician"; it ranked first
            cats[-1]['exclude'] = [build.hand_entry('movie', 1596296, 'The History of Concrete', 2026,
                                                    'not about music or pop culture')]
    cats += franchise_cards()

    # structural asserts
    keys = {f['key'] for f in FOLDERS}
    slugs = [c['slug'] for c in cats]
    libs = [c['library'] for c in cats]
    assert len(slugs) == len(set(slugs)), 'duplicate slug'
    bad = [s for s in slugs if not re.fullmatch(r'[a-z0-9-]+', s)]
    assert not bad, f'non-ASCII / invalid slugs (they become permanent library ids): {bad}'
    assert len(libs) == len(set(libs)), 'duplicate library name'
    for c in cats:
        assert set(c['folders']) <= keys, c
        assert 'collection' not in f"sd-{c['slug']} {c['library']}".lower(), c['slug']
    cards = sum(len(c['folders']) for c in cats)
    spec = json.loads((HERE / 'spec.json').read_text(encoding='utf-8'))
    spec['defaults'] = {'page_size': 100, 'depth': {'popular': 1000, 'new': 500, 'top': 500, 'release_asc': 1000,
                                                    'votes': 1000},
                        'region': 'US',
                        # every discover card, movie + tv. TMDB /search/keyword ids (2026-09-27): ecchi, etchi, hentai,
                        # hentai adaptation, softcore, gay softcore, sexploitation, sexsploitation, pantsu, animated porn
                        'without_keywords': '195669|285672|198385|384581|155477|382870|10053|335048|281749|378816',
                        # manual deny-list for leaks the keywords miss: hand entries, the source = why it is denied
                        # TV only: 'erotic' (256466). On movies it also removes Quills / Fair Play (run-1 measurement)
                        'without_keywords_tv': '256466',
                        'deny': [build.hand_entry('series', 95897, 'Overflow', 2020, 'Overflow (2020): ecchi anime not flagged adult'),
                                 build.hand_entry('series', 70998, 'Souryo to Majiwaru Shikiyoku no Yoru ni', 2017,
                                                  'Souryo to Majiwaru Shikiyoku no Yoru ni (2017): explicit')]}
    spec['folders'] = FOLDERS
    spec.pop('cards', None)
    spec['catalogs'] = cats
    (HERE / 'spec.json').write_text(json.dumps(spec, indent=1, ensure_ascii=False) + '\n', encoding='utf-8')
    by_folder = {f['key']: 0 for f in FOLDERS}
    for c in cats:
        for f in c['folders']:
            by_folder[f] += 1
    print(f'catalogs={len(cats)} cards={cards} folders={len(FOLDERS)}')
    for f in FOLDERS:
        print(f"  {f['title']:<28} {f['shape']:<6} {by_folder[f['key']]}")


if __name__ == '__main__':
    main()
