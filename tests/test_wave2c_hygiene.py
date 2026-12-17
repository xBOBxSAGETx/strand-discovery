"""Issue #194: no posterless or ghost records, no single-episode director credits, no making-of / LEGO specials on MCU,
Star Wars and person cards, and MCU / Star Wars in release order across movies and series. Stubbed TMDB (no network).

    python -m unittest tests.test_wave2c_hygiene
"""
import datetime as dt, json, os, sys, tempfile, unittest
from pathlib import Path

_tmp = tempfile.mkdtemp(prefix='sd-tests-')
os.environ.setdefault('TMDB_API_KEY', 'unused-in-tests')
os.environ['SD_CACHE'] = str(Path(_tmp) / 'sd_cache')
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'generator'))
import build  # noqa: E402

SPEC = Path(__file__).resolve().parents[1] / 'generator' / 'spec.json'
RECENT = (dt.date.fromisoformat(build.TODAY) - dt.timedelta(days=10)).isoformat()
DIRECTOR = {'slug': 'dir-x', 'kind': 'director', 'person_id': 5, 'media': ['movie', 'series']}
ACTOR = {'slug': 'actor-x', 'kind': 'actor', 'person_id': 5, 'media': ['movie', 'series']}


def film(i, title=None, date='2010-01-01', votes=500, genres=(18,), poster=True, **kw):
    return {'id': i, 'title': title or f'F{i}', 'release_date': date, 'vote_count': votes, 'genre_ids': list(genres),
            'poster_path': f'/p{i}.jpg' if poster else None, **kw}


def show(i, episodes=8, votes=500, date='2012-01-01', genres=(18,), title=None):
    return {'id': i, 'name': title or f'S{i}', 'first_air_date': date, 'vote_count': votes, 'genre_ids': list(genres),
            'poster_path': f'/s{i}.jpg', 'job': 'Director', 'episode_count': episodes}


def run(card, paths, runtimes=None):
    """build_one with TMDB stubbed: `paths` by path, /movie/<id> gives runtimes[id] (None = TMDB error)."""
    def stub(path, **params):
        if path in paths:
            return paths[path]
        if path.startswith('/discover/'):
            rows = paths[path.rsplit('/', 1)[1]]
            return {'page': 1, 'results': rows, 'total_results': len(rows), 'total_pages': 1}
        tid = int(path.rsplit('/', 1)[1])
        runtime = (runtimes or {}).get(tid, 100)
        if runtime is None:
            raise RuntimeError('TMDB HTTP 500')
        return {'id': tid, 'runtime': runtime}

    real, corr = build.tmdb, build.corrections_of
    build.tmdb, build.corrections_of = stub, lambda c: []
    build._stable.clear()
    build._keys.clear()
    try:
        return [m['name'] for m in build.build_one(card, {'depth': {'release_asc': 100}})[0]]
    finally:
        build.tmdb, build.corrections_of = real, corr
        build._stable.clear()


def director(films, shows=(), **kw):
    return run(DIRECTOR, {'/person/5/movie_credits': {'crew': [{**f, 'job': 'Director'} for f in films]},
                          '/person/5/tv_credits': {'crew': list(shows)}}, **kw)


class Hollow(unittest.TestCase):
    def test_posterless_records_are_dropped(self):
        self.assertEqual(director([film(1), film(2, poster=False)]), ['F1'])

    def test_old_movie_with_no_votes_and_no_runtime_is_a_ghost(self):
        films = [film(1, votes=0), film(2, votes=0), film(3, votes=1), film(4, votes=0, date=RECENT), film(5, votes=0)]
        got = director(films, runtimes={1: 0, 2: 45, 3: 0, 4: 0, 5: None})
        self.assertEqual(sorted(got), ['F2', 'F3', 'F4', 'F5'])      # a runtime, a vote, a new release or an error keeps it

    def test_series_without_a_runtime_are_not_ghosts(self):
        self.assertEqual(director([], [show(1, votes=0)], runtimes={1: 0}), ['S1'])


class DirectorTV(unittest.TestCase):
    def test_single_episode_credits_are_dropped(self):
        got = director([film(i) for i in range(1, 6)], [show(10, episodes=1), show(11, episodes=2)])
        self.assertEqual(got, ['F1', 'F2', 'F3', 'F4', 'F5', 'S11'])

    def test_a_short_card_keeps_best_known_single_episodes_up_to_five(self):
        shows = [show(10 + n, episodes=1, votes=100 - n) for n in range(5)]
        self.assertEqual(director([film(1), film(2), film(3)], shows), ['F1', 'F2', 'F3', 'S10', 'S11'])


class Clutter(unittest.TestCase):
    def test_person_cards_drop_making_of_and_lego_specials_only(self):
        films = [film(1, 'The Making of Jaws', genres=[99]), film(2, 'LEGO Star Wars: The Empire Strikes Out'),
                 film(3, 'The Lego Movie'), film(4, 'The Making of a Lady'), film(5, 'Free Solo', genres=[99])]
        self.assertEqual(sorted(director(films)), ['Free Solo', 'The Lego Movie', 'The Making of a Lady'])
        cast = [{**f, 'media_type': 'movie', 'order': 0, 'character': 'X'} for f in films]
        got = run(ACTOR, {'/person/5/combined_credits': {'cast': cast}})
        self.assertEqual(sorted(got), ['Free Solo', 'The Lego Movie', 'The Making of a Lady'])

    def test_no_extras_card_drops_documentaries_and_lego(self):
        card = {'slug': 'series-u', 'kind': 'discover', 'folders': ['series'], 'media': ['movie'], 'sort': 'release_asc',
                'min_votes': 0, 'no_extras': True}
        movies = [film(1), film(2, 'Marvel Studios Assembled: The Making of Loki', genres=[99]),
                  film(3, "A Fan's Guide to Ms. Marvel", genres=[99]), film(4, 'LEGO Marvel Avengers: Code Red'),
                  film(5, 'Team Thor'),
                  film(6, 'VisionQuest Official Podcast', genres=[])]
        self.assertEqual(run(card, {'movie': movies}), ['F1', 'Team Thor'])


class ReleaseOrder(unittest.TestCase):
    def test_mcu_and_star_wars_are_flagged_in_the_spec(self):
        cards = {c['slug']: c for c in json.loads(SPEC.read_text(encoding='utf-8'))['catalogs']}
        for slug in ('series-marvel-cinematic-universe', 'series-star-wars'):
            self.assertTrue(cards[slug]['release_order'] and cards[slug]['no_extras'], slug)

    def test_keyword_card_orders_movies_and_series_together(self):
        card = {'slug': 'series-u', 'kind': 'discover', 'folders': ['series'], 'media': ['movie', 'series'],
                'sort': 'release_asc', 'min_votes': 0, 'release_order': True}
        tv = [{**show(10, date='2009-01-01'), }, show(11, date='2015-01-01')]
        got = run(card, {'movie': [film(1, date='2008-01-01'), film(2, date='2010-01-01'), film(3, date='2011-01-01')],
                         'tv': tv})
        self.assertEqual(got, ['F1', 'S10', 'F2', 'F3', 'S11'])

    def test_franchise_card_orders_movies_and_series_together(self):
        card = {'slug': 'series-f', 'kind': 'franchise', 'media': ['movie', 'series'], 'collection_ids': [9],
                'ids': [build.hand_entry('series', 10)]}
        paths = {'/collection/9': {'parts': [film(1, date='1977-05-25'), film(2, date='1999-05-19')]},
                 '/tv/10': show(10, date='1985-09-07')}
        self.assertEqual(run(card, paths), ['F1', 'S10', 'F2'])


if __name__ == '__main__':
    unittest.main()
