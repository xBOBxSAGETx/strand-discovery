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


if __name__ == '__main__':
    unittest.main()
