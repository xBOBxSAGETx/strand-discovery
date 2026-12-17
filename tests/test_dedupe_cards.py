"""Issue #197: no duplicate cards, and a hand override that lands nowhere stops the build. Offline (TMDB stubbed):

    python -m unittest tests.test_dedupe_cards
"""
import json, os, sys, tempfile, unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault('TMDB_API_KEY', 'unused-in-tests')
ROOT = Path(__file__).resolve().parents[1]
GEN = ROOT / 'generator'
sys.path.insert(0, str(GEN))
import build, make_spec  # noqa: E402

SPEC = json.loads((GEN / 'spec.json').read_text(encoding='utf-8'))
BY = {c['slug']: c for c in SPEC['catalogs']}
ART = {c['slug']: c for c in json.loads((GEN / 'art.json').read_text(encoding='utf-8'))['cards']}
BRANDS = {'netflix': 'Netflix', 'hbo-max': 'HBO Max', 'apple-tv': 'Apple TV', 'paramountplus': 'Paramount+',
          'prime-video': 'Prime Video', 'hulu': 'Hulu', 'peacock': 'Peacock', 'starz': 'Starz'}
SPLIT = ('Adam Sandler', 'Eddie Murphy', 'Richard Pryor', 'Robin Williams', 'Steve Martin')
GONE = [f'network-{b}' for b in BRANDS] + [f'acclaimed-{x}' for x in
                                            ('acclaimed-movies', 'acclaimed-tv', 'hidden-gem-movies', 'hidden-gem-tv')]


class NoDuplicateCards(unittest.TestCase):
    def test_the_eight_services_are_streaming_only(self):
        logos = json.loads((GEN / 'logo_sources.json').read_text(encoding='utf-8'))
        for slug, name in BRANDS.items():
            self.assertIn(f'streaming-{slug}', BY)
            self.assertNotIn(name, [n for n, _ in make_spec.NETWORKS])
            self.assertNotIn(f'network-{slug}', logos)
            self.assertNotIn('disambiguate', ART[f'streaming-{slug}'])

    def test_dropped_cards_leave_nothing_behind(self):
        for slug in GONE:
            self.assertNotIn(slug, BY)
            self.assertNotIn(slug, ART)
            self.assertFalse((ROOT / 'art' / 'cards' / f'{slug}.jpg').exists(), slug)
        self.assertEqual(set(ART), set(BY))

    def test_acclaimed_is_one_card_each_for_movies_and_tv(self):
        cards = [c for c in SPEC['catalogs'] if c['folders'] == ['acclaimed']]
        self.assertEqual([(c['slug'], c['media']) for c in cards],
                         [('acclaimed-acclaimed', ['movie', 'series']), ('acclaimed-hidden-gems', ['movie', 'series'])])
        self.assertEqual(build.min_age_of(cards[1], 'movie'), 730)
        self.assertEqual(build.min_age_of(cards[1], 'series'), 365)
        self.assertTrue((ROOT / 'art' / 'cards' / 'acclaimed-hidden-gems.jpg').exists())

    def test_the_five_have_movie_only_actor_and_comedian_cards(self):
        for name in SPLIT:
            got = {c['kind']: c['media'] for c in SPEC['catalogs'] if c['title'] == name and c['kind'] in ('actor', 'comedian')}
            self.assertEqual(got, {'actor': ['movie'], 'comedian': ['movie']}, name)

    def test_actor_is_the_movies_and_comedian_the_specials_with_no_overlap(self):
        def credit(i, title, character, media='movie', **kw):
            return {'id': i, 'title': title, 'name': title, 'release_date': '1990-01-01', 'first_air_date': '1990-01-01',
                    'character': character, 'order': 0, 'genre_ids': [35], 'original_language': 'en', 'media_type': media,
                    'vote_count': 100, 'popularity': 1, 'episode_count': 20, **kw}
        cast = [credit(1, 'Steve Martin: Live', 'Himself'), credit(2, 'Steve Martin: Blank', ''),
                credit(3, 'Roxanne', 'C.D. Bales'), credit(4, 'A Sitcom', 'Bob', media='tv')]
        with mock.patch.object(build, 'tmdb', return_value={'cast': cast}):
            def built(kind, media):
                card = {'slug': 'x', 'title': 'Steve Martin', 'kind': kind, 'person_id': 1, 'media': media}
                return sorted(m['name'] for m in build.build_kind(card, {})[0])
            self.assertEqual(built('actor', ['movie']), ['Roxanne'])
            self.assertEqual(built('comedian', ['movie']), ['Steve Martin: Blank', 'Steve Martin: Live'])
            self.assertIn('Roxanne', built('comedian', ['movie', 'series']))       # control: everyone else is unchanged


class OverridesFailLoud(unittest.TestCase):
    FILES = {'corrections': {'dead-card': [{'side': 'remove', 'type': 'movie', 'tmdb': 1, 'title': 't', 'why': 'w'}]},
             'art_overrides': {'_avoid': {}, 'dead-card': {}},
             'logo_sources': {'dead-card': {}},
             'art_pinned': {'pinned': {'dead-card': {}}}}

    def test_the_real_files_name_only_real_cards(self):
        self.assertEqual(build.override_problems(SPEC), [])

    def test_each_file_is_checked_and_the_build_stops(self):
        for name, body in self.FILES.items():
            with tempfile.TemporaryDirectory() as tmp:
                t = Path(tmp)
                (t / 'spec.json').write_text(json.dumps(SPEC), encoding='utf-8')
                (t / f'{name}.json').write_text(json.dumps(body), encoding='utf-8')
                self.assertEqual(build.override_problems(SPEC, t), [f'{name}: dead-card'])
                with mock.patch.object(build, 'HERE', t), mock.patch.object(sys, 'argv', ['build.py', str(t / 'out')]):
                    with self.assertRaises(SystemExit) as e:
                        build.main()
                self.assertIn('name no card', str(e.exception.code), name)

    def test_a_skipped_addition_is_recorded(self):
        card = {'slug': 'theme-x', 'kind': 'idlist', 'media': ['movie']}
        entry = {'side': 'add', 'type': 'movie', 'tmdb': 7, 'title': 'Too Small'}
        with mock.patch.object(build, 'corrections_of', lambda c: [entry]), \
                mock.patch.object(build, 'correction_details', return_value={'id': 7}), \
                mock.patch.object(build, 'correction_rule', return_value='under the vote floor'):
            build._missed.clear()
            build.apply_corrections(card, [], 10, {})
        self.assertEqual(build._missed, ['theme-x movie:7 Too Small (under the vote floor)'])
        build._missed.clear()

    def test_a_must_have_tmdb_does_not_know_is_recorded_but_an_outage_is_not(self):
        card = {'slug': 'theme-x'}
        with mock.patch.object(build, 'must_haves', return_value=[7]), mock.patch.dict(build._stable, {}, clear=True):
            build._missed.clear()
            with mock.patch.object(build, 'tmdb', side_effect=RuntimeError('down')):
                build.add_must_haves(card, 'movie', [])
            self.assertEqual(build._missed, [])
            with mock.patch.object(build, 'tmdb', return_value={}):
                build.add_must_haves(card, 'movie', [])
        self.assertEqual(build._missed, ['theme-x movie:7 (must-have unknown to TMDB or not released)'])
        build._missed.clear()


if __name__ == '__main__':
    unittest.main()
