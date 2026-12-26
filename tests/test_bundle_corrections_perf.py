"""Issue #218: from_bundle must not re-read corrections.json for every title. Offline: a temp corrections.json,
the bundle id set preloaded, every title rated R.

    python -m unittest tests.test_bundle_corrections_perf
"""
import json, os, sys, tempfile, unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault('TMDB_API_KEY', 'unused-in-tests')
os.environ.setdefault('SD_CACHE', str(Path(tempfile.mkdtemp(prefix='sd-tests-')) / 'sd_cache'))
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'generator'))
import build  # noqa: E402

CARD = {'slug': 'perf-card', 'kind': 'discover', 'sort': 'popular', 'depth': 500, 'media': ['movie'],
        'bundle': {'provider': '15', 'brands': '2', 'keep': [{'type': 'movie', 'tmdb': 2}]}}
ADD = {'type': 'movie', 'tmdb': 1, 'side': 'add', 'title': 't1'}


def meta(n):
    return {'type': 'movie', 'id': f'tmdb:{n}', 'name': f't{n}', 'poster': 'p'}


class BundleCorrections(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.write()
        for p in (mock.patch.object(build, 'HERE', self.dir),
                  mock.patch.dict(build._names, {('bundled', CARD['slug'], 'movie'): set(range(1, 1001))}),
                  mock.patch.object(build, 'us_ratings', return_value=['R']),
                  mock.patch.object(build, 'tmdb', side_effect=AssertionError('no network in this test'))):
            p.start()
            self.addCleanup(p.stop)

    def write(self, *entries):
        (self.dir / 'corrections.json').write_text(json.dumps({CARD['slug']: list(entries)}), encoding='utf-8')

    def build(self, ids):
        with mock.patch.object(build, 'build_kind', return_value=([meta(n) for n in ids], '')):
            return [m['id'] for m in build.build_one(CARD, {})[0]]

    def test_a_hand_added_r_title_stays_and_without_the_add_it_leaves(self):
        self.write(ADD)
        self.assertEqual(self.build([1, 3]), ['tmdb:1'])
        self.write()
        self.assertEqual(self.build([1, 3]), [])

    def test_bundle_keep_still_keeps_its_title(self):
        self.assertEqual(self.build([2, 3]), ['tmdb:2'])

    def test_changed_corrections_apply_on_the_next_build(self):
        self.assertEqual(self.build([3]), [])
        self.write({**ADD, 'tmdb': 3})
        self.assertEqual(self.build([3]), ['tmdb:3'])

    def test_list_reads_do_not_grow_with_the_number_of_titles(self):
        self.write(ADD)
        reads = []
        for n in (2, 200):
            with mock.patch.object(build, 'load_hand_list', wraps=build.load_hand_list) as load:
                self.build(range(1, n + 1))
            reads.append(load.call_count)
        self.assertEqual(reads[0], reads[1])

    def test_two_argument_call_still_reads_the_list(self):
        self.write(ADD)
        self.assertFalse(build.from_bundle(CARD, meta(1)))
        self.assertTrue(build.from_bundle(CARD, meta(3)))


if __name__ == '__main__':
    unittest.main()
