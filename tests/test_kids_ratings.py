"""Issue #187: Kids cards admit only kids US ratings, adult streaming cards carry no preschool TV, MDBList retries."""
import io, json, os, sys, unittest, urllib.error
from pathlib import Path
from unittest import mock

os.environ.setdefault('TMDB_API_KEY', 'unused-in-tests')
GEN = Path(__file__).resolve().parents[1] / 'generator'
sys.path.insert(0, str(GEN))
import build

# tmdb id -> (media, US rating; '' = unrated)
TITLES = {1: ('series', 'TV-MA'), 2: ('movie', 'R'), 3: ('movie', ''), 4: ('series', 'TV-14'), 5: ('movie', 'NC-17'),
          6: ('movie', 'G'), 7: ('movie', 'PG'), 8: ('series', 'TV-Y'), 9: ('series', 'TV-Y7'), 10: ('series', 'TV-G'),
          11: ('series', 'TV-PG')}


def fake_tmdb(path, **params):
    tid = int(path.split('/')[2])
    cert = TITLES[tid][1]
    if path.endswith('/release_dates'):
        return {'results': [{'iso_3166_1': 'DE', 'release_dates': [{'certification': '0'}]},
                            {'iso_3166_1': 'US', 'release_dates': [{'certification': ''}, {'certification': cert}]}]}
    return {'results': [{'iso_3166_1': 'US', 'rating': cert}] if cert else []}


def metas():
    return [{'id': f'tmdb:{i}', 'type': m, 'name': str(i), 'poster': 'p', '_g': ['Family']} for i, (m, _) in TITLES.items()]


def built(card, tmdb=fake_tmdb):
    with mock.patch.object(build, 'tmdb', tmdb), mock.patch.object(build, 'build_kind', lambda c, d: (metas(), '')), \
            mock.patch.object(build, '_stable', {}), mock.patch.object(build, '_names', {}), \
            mock.patch.object(build, 'corrections_of', lambda c: []):
        out, _ = build.build_one(card, {'depth': {'popular': 1000}})
    return {int(m['id'][5:]) for m in out}


class RatingRules(unittest.TestCase):
    def test_kids_card_admits_only_kids_ratings(self):
        spec = json.loads((GEN / 'spec.json').read_text(encoding='utf-8'))
        card = next(c for c in spec['catalogs'] if c['slug'] == 'streaming-netflix-kids')
        for c in [card] + build.union_parts(card)[:1]:
            self.assertEqual(built({**c, 'kind': 'discover', 'sort': 'popular'}), {6, 7, 8, 9, 10, 11})

    def test_kids_card_blocks_a_title_whose_lookup_failed(self):
        def down(path, **params):
            raise RuntimeError('TMDB HTTP 500')
        self.assertEqual(built({'slug': 'k', 'kind': 'discover', 'kids': True}, down), set())

    def test_adult_streaming_card_drops_preschool_tv_only(self):
        card = {'slug': 'streaming-disneyplus', 'kind': 'discover', 'folders': ['streaming']}
        self.assertEqual(built(card), set(TITLES) - {8, 9})

    def test_other_rows_are_untouched(self):
        self.assertEqual(built({'slug': 'network-x', 'kind': 'discover', 'folders': ['networks']}), set(TITLES))


class MdblistRetry(unittest.TestCase):
    def test_transient_errors_are_retried_with_backoff(self):
        fails = [urllib.error.HTTPError('u', 429, 'slow', {}, None), urllib.error.HTTPError('u', 503, 'down', {}, None),
                 TimeoutError()]
        waits = []

        def urlopen(req, timeout=None):
            if fails:
                raise fails.pop(0)
            return io.BytesIO(json.dumps([{'id': 6, 'mediatype': 'movie'}]).encode())
        with mock.patch.object(build.urllib.request, 'urlopen', urlopen), mock.patch.object(build.time, 'sleep', waits.append), \
                mock.patch.object(build, 'details_preview', lambda media, tid: {'id': f'tmdb:{tid}'}):
            self.assertEqual(build.mdblist({'list': 'a/b'}, 'movie'), [{'id': 'tmdb:6'}])
        self.assertEqual(waits, [2, 4, 8])


if __name__ == '__main__':
    unittest.main()
