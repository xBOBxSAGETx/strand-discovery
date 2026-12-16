"""Issue #171: only a TMDB 404 means a dead / merged id. A timeout, 429, 5xx or dropped connection is a fetch error: the
kind is not measured, never a gap. Errors go through the real accuracy_check.tmdb with urlopen stubbed (no network).

    python -m unittest tests.test_accuracy_transient_errors
"""
import io, os, sys, unittest, urllib.error
from pathlib import Path
from unittest import mock

os.environ.setdefault('TMDB_API_KEY', 'unused-in-tests')
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'generator'))
import accuracy_check as ac  # noqa: E402
import accuracy_works as aw  # noqa: E402

TODAY = '2026-10-15'
SPEC = {'defaults': {'depth': {'popular': 3, 'release_asc': 3}, 'without_keywords': '111', 'deny': []}, 'catalogs': []}
CARD = {'slug': 'studio-x', 'kind': 'discover', 'folders': ['studios'], 'media': ['movie'], 'sort': 'popular',
        'min_votes': 10, 'movie': {'with_companies': '7'}}
TRUTH = {'movie:2': {'name': 'Missing', 'date': '2015-01-01', 'links': 1, 'qid': 'Q2', 'alts': []}}


def http(code):
    return urllib.error.HTTPError('https://api.themoviedb.org/3/movie/2', code, 'x', {}, io.BytesIO())


def run(error, order):
    """measure() one studio card while every TMDB request fails with `error`. order = [] -> the recall side asks TMDB for
    movie:2; TRUTH empty and order = ['movie:2'] -> the precision side does."""
    with mock.patch('urllib.request.urlopen', side_effect=error), mock.patch('time.sleep'):
        return aw.measure('studio', [CARD], SPEC, lambda slug: order, ac.tmdb, TODAY, 20, 'seed',
                          truth_for=lambda c: {} if order else TRUTH, lookup=lambda m, ids: {}, excluded={},
                          hand_for=lambda s: set())


class TransientErrors(unittest.TestCase):
    def test_404_is_a_dead_id(self):
        for order, side in (([], 'recall'), (['movie:2'], 'precision')):
            _, gaps = run(http(404), order)
            self.assertEqual([(g['side'], g['label']) for g in gaps], [(side, 'source limit')])

    def test_transient_errors_raise_instead_of_becoming_gaps(self):
        for error in (http(429), http(500), http(503), TimeoutError(), urllib.error.URLError('refused')):
            for order in ([], ['movie:2']):
                with self.subTest(error=error, order=order), self.assertRaisesRegex(RuntimeError, 'TMDB'):
                    run(error, order)

    def test_one_transient_error_is_retried(self):
        replies = [http(503), io.BytesIO(b'{"id": 2}')]
        with mock.patch('urllib.request.urlopen', side_effect=replies), mock.patch('time.sleep'):
            self.assertIsNotNone(aw.detail_facts(ac.tmdb, 'movie', 2))


if __name__ == '__main__':
    unittest.main()
