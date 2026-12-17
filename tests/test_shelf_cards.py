"""Issue #210: the What's New, Docs & True Crime and TV universe cards, built with a stubbed TMDB (no network).

    python -m unittest tests.test_shelf_cards
"""
import json, os, sys, tempfile, unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault('TMDB_API_KEY', 'unused-in-tests')
os.environ['SD_CACHE'] = str(Path(tempfile.mkdtemp(prefix='sd-tests-')) / 'sd_cache')
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'generator'))
import build  # noqa: E402

SPEC = json.loads((ROOT / 'generator' / 'spec.json').read_text(encoding='utf-8'))
CARDS = {c['slug']: c for c in SPEC['catalogs']}
AGO = build.days_ago


def movie(i, date=None, pop=1.0, votes=100, **kw):
    return {'id': i, 'title': f'M{i}', 'release_date': date or AGO(20), 'popularity': pop, 'vote_count': votes,
            'genre_ids': [18], 'poster_path': f'/m{i}.jpg', **kw}


def series(i, date='2015-01-01', pop=1.0, votes=100, genres=(18,), **kw):
    return {'id': i, 'name': f'S{i}', 'first_air_date': date, 'popularity': pop, 'vote_count': votes,
            'genre_ids': list(genres), 'poster_path': f'/s{i}.jpg', **kw}


def page(results):
    return {'results': results, 'total_pages': 1, 'total_results': len(results)}


def ids(metas):
    return [m['id'] for m in metas]


class Lineup(unittest.TestCase):
    def test_five_shelves_with_the_agreed_card_counts(self):
        counts = {f['key']: sum(f['key'] in c['folders'] for c in SPEC['catalogs']) for f in SPEC['folders']}
        self.assertEqual(counts, {'whatsnew': 5, 'streaming': 11, 'networks': 17, 'docs': 4, 'series': 22})
        self.assertEqual(len(SPEC['catalogs']), 59)
        self.assertEqual([c['slug'] for c in SPEC['catalogs'] if 'whatsnew' in c['folders']],
                         ['new-digital', 'new-on-streaming', 'new-tv-seasons', 'standup', 'trending'])


    def test_franchises_keep_the_curated_order(self):
        self.assertEqual([c['title'] for c in SPEC['catalogs'] if 'series' in c['folders']], [
                  'Dune', 'Star Wars', 'Star Wars TV', 'Marvel Cinematic Universe', 'The Dark Knight',
                  'Lord of the Rings', 'John Wick', 'Mad Max', 'Alien', 'Predator',
                  'The Matrix', 'Terminator', 'The Godfather', 'Kill Bill', '007',
                  'Mission: Impossible', 'Planet of the Apes', 'The Conjuring', 'Halloween', 'Scream',
                  'Saw', 'Indiana Jones',
        ])


class Trending(unittest.TestCase):
    def test_keeps_released_voted_stories_in_tmdb_order_without_repeats(self):
        rows = [{**series(2), 'media_type': 'tv'}, {**movie(1), 'media_type': 'movie'},
                {'id': 3, 'media_type': 'person', 'name': 'A Person'},
                {**series(4, genres=(10767,)), 'media_type': 'tv'},               # talk show
                {**movie(5, date='2999-01-01'), 'media_type': 'movie'},           # not out yet
                {**movie(6, votes=1), 'media_type': 'movie'},                     # nobody has rated it
                {**movie(1), 'media_type': 'movie'}]
        with mock.patch.object(build, 'tmdb', lambda path, **p: page(rows)):
            self.assertEqual(ids(build.trending(CARDS['trending'])), ['tmdb:2', 'tmdb:1'])


class JustHitDigital(unittest.TestCase):
    def test_orders_by_first_us_digital_date_and_drops_reissues(self):
        first = {1: AGO(30), 2: AGO(5), 3: AGO(400)}       # 3 came out digitally long ago and was re-listed
        asked = {}

        def tmdb(path, **params):
            if path == '/discover/movie':
                asked.update(params)
                return page([movie(1), movie(2), movie(3), movie(4)])
            tid = int(path.split('/')[2])
            days = [d for d in (first.get(tid), AGO(2) if tid == 3 else None) if d]
            return {'results': [{'iso_3166_1': 'US', 'release_dates': [{'type': 4, 'release_date': d + 'T00:00:00.000Z'}
                                                                       for d in days]},
                                {'iso_3166_1': 'FR', 'release_dates': [{'type': 4, 'release_date': AGO(1)}]}]}
        with mock.patch.object(build, 'tmdb', tmdb):
            got = build.digital(CARDS['new-digital'])
        self.assertEqual(ids(got), ['tmdb:2', 'tmdb:1'])               # 3 is old, 4 has no US digital date
        self.assertEqual((asked['with_release_type'], asked['region'], asked['with_runtime.gte']), ('4', 'US', 60))
        self.assertNotIn('with_watch_providers', asked)                # rent / buy films are never culled


class NewOnStreaming(unittest.TestCase):
    def test_dated_arrivals_from_every_service_newest_first_then_recent_releases(self):
        card = CARDS['new-on-streaming']
        signals = {'netflix': [{'key': 'movie:1', 'date': AGO(9), 'popularity': 1},
                               {'key': 'movie:3', 'date': AGO(200), 'popularity': 9}],      # outside the window
                   'hulu': [{'key': 'series:2', 'date': AGO(1), 'popularity': 1}]}

        def preview(media, tid):
            return {'id': f'tmdb:{tid}', 'type': media, 'name': f'T{tid}'}
        fill = {'movie': [preview('movie', 1), preview('movie', 7)], 'series': [preview('series', 8)]}
        with mock.patch.object(build, 'SIGNALS', signals), mock.patch.object(build, 'FS_SUMMARY', {'providers': {}}), \
                mock.patch.object(build, 'details_preview', preview), \
                mock.patch.object(build, 'discover', lambda c, m, d, dflt: fill[m]):
            got, note = build.new_on_streaming(card, SPEC['defaults'])
        self.assertEqual(sorted(ids(got)), ['tmdb:1', 'tmdb:2', 'tmdb:7', 'tmdb:8'])        # 1 once, 3 not at all
        self.assertLess(ids(got).index('tmdb:2'), ids(got).index('tmdb:1'))
        self.assertIn('2 dated arrivals', note)

    def test_covers_exactly_the_streaming_shelf_services(self):
        shelf = [c['provider'] for c in SPEC['catalogs'] if 'streaming' in c['folders']]
        self.assertEqual(CARDS['new-on-streaming']['services'], shelf)
        self.assertEqual(len(shelf), 11)


class NewTvSeasons(unittest.TestCase):
    def test_newest_season_premiere_first_and_old_seasons_left_out(self):
        seasons = {1: [(1, AGO(900)), (2, AGO(20))], 2: [(1, AGO(3))],
                   3: [(1, AGO(900)), (0, AGO(2))],          # only a special aired lately
                   4: [(5, AGO(100))]}                        # weekly episodes of a season that began long ago
        asked = {}

        def tmdb(path, **params):
            if path == '/discover/tv':
                asked.update(params)
                return page([series(i) for i in seasons])
            return {'seasons': [{'season_number': n, 'air_date': d} for n, d in seasons[int(path.split('/')[2])]]}
        with mock.patch.object(build, 'tmdb', tmdb):
            got = build.new_seasons(CARDS['new-tv-seasons'])
        self.assertEqual(ids(got), ['tmdb:2', 'tmdb:1'])
        self.assertEqual(asked['with_type'], '2|4')
        for genre in ('99', '10751', '10762', '10763', '10764', '10766', '10767'):   # docs, family, kids, news, reality, soap, talk
            self.assertIn(genre, asked['without_genres'])


class Docs(unittest.TestCase):
    def test_every_docs_card_asks_only_for_documentaries_on_its_subject(self):
        cards = [c for c in SPEC['catalogs'] if 'docs' in c['folders']]
        self.assertEqual(len(cards), 4)
        for card in cards:
            asked = []

            def tmdb(path, **params):
                asked.append((path, params))
                return page([movie(1) if path.endswith('movie') else series(2)])
            with mock.patch.object(build, 'tmdb', tmdb):
                got = build.build_kind(card, SPEC['defaults'])[0]
            self.assertEqual(sorted(ids(got)), ['tmdb:1', 'tmdb:2'], card['slug'])
            for path, params in asked:
                if path.startswith('/discover/'):
                    self.assertEqual(params['with_genres'], '99', card['slug'])
                    self.assertTrue(params['with_keywords'] and params['vote_count.gte'], card['slug'])


    def test_music_card_leaves_out_the_concrete_film(self):
        excluded = build.load_hand_list('exclude', SPEC)['docs-music-and-pop-culture']
        self.assertIn(('movie', 1596296), {(e['type'], e['tmdb']) for e in excluded})


class TvUniverses(unittest.TestCase):
    def test_series_only_newest_first_beside_their_films(self):
        order = [c['slug'] for c in SPEC['catalogs'] if 'series' in c['folders']]
        for tv, films in (('series-star-wars-tv', 'series-star-wars'),):
            self.assertIn(films, order)
            self.assertEqual(order.index(tv), order.index(films) + 1)
            card = CARDS[tv]
            self.assertEqual({e['type'] for e in card['ids']}, {'series'}, tv)
            self.assertEqual(len({e['tmdb'] for e in card['ids']}), len(card['ids']), tv)
            years = {e['tmdb']: f"{e['year']}-01-01" for e in card['ids']}

            def preview(media, tid):
                return {'id': f'tmdb:{tid}', 'type': media, 'name': str(tid), 'releaseInfo': years[tid][:4]}
            with mock.patch.object(build, 'details_preview', preview):
                got = build.build_kind(card, SPEC['defaults'])[0]
            self.assertEqual(len(got), len(card['ids']), tv)
            shown = [m['releaseInfo'] for m in got]
            self.assertEqual(shown, sorted(shown, reverse=True), tv)


if __name__ == '__main__':
    unittest.main()
