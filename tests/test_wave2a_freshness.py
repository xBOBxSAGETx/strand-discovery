"""Issue #192: arrivals inside the first 400, thin / stuffed / mostly-missing titles below it, no Hulu bundle on Disney+.
Offline: TMDB is replaced by a fake.

    python -m unittest tests.test_wave2a_freshness
"""
import json, os, sys, tempfile, unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault('TMDB_API_KEY', 'unused-in-tests')
os.environ.setdefault('SD_CACHE', str(Path(tempfile.mkdtemp(prefix='sd-tests-')) / 'sd_cache'))
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'generator'))
import build  # noqa: E402

SPEC = json.loads((ROOT / 'generator' / 'spec.json').read_text(encoding='utf-8'))
CARDS = {c['slug']: c for c in SPEC['catalogs']}
NETFLIX = CARDS['streaming-netflix']


def meta(n, media='movie', votes=500, vote=7.0):
    build._keys[(media, n)] = {'pop': 1, 'votes': votes, 'vote': vote}
    return {'type': media, 'id': f'tmdb:{n}', 'name': f't{n}'}


class Base(unittest.TestCase):
    def setUp(self):
        for d in (build._keys, build._stable, build._names):
            saved = dict(d)
            d.clear()
            self.addCleanup(lambda d=d, s=saved: (d.clear(), d.update(s)))


class Head(Base):
    def test_arrivals_reach_the_first_400_and_nothing_is_lost(self):
        metas = [meta(i) for i in range(1, 2001)]
        new = metas[1500:1560]
        out = build.head_order(NETFLIX, metas, new)
        self.assertTrue(all(m in out[20:400] for m in new))
        self.assertEqual(out[:20], metas[:20])
        self.assertEqual(sorted(m['id'] for m in out), sorted(m['id'] for m in metas))

    def test_thin_and_stuffed_titles_drop_below_the_head(self):
        spike, stuffed, big = meta(1, votes=16), meta(2, votes=200, vote=9.5), meta(3, votes=19000, vote=9.0)
        rest = [meta(i) for i in range(10, 500)]
        fresh_thin, fresh_ok = meta(600, votes=16), meta(601, votes=25)
        metas = [spike, stuffed, big] + rest + [fresh_thin, fresh_ok]
        out = build.head_order(NETFLIX, metas, [fresh_thin, fresh_ok])
        head = out[:400]
        self.assertEqual(head[0], big)
        for m in (spike, stuffed, fresh_thin):
            self.assertNotIn(m, head)
            self.assertIn(m, out)
        self.assertIn(fresh_ok, head[20:])

    def test_hand_additions_are_never_demoted(self):
        spike = meta(1, votes=3)
        out = build.head_order(NETFLIX, [spike, meta(2)], [], {('movie', 'tmdb:1')})
        self.assertEqual(out[0], spike)

    def test_rental_and_other_cards_are_not_reordered_or_cut(self):
        thin = [meta(1, votes=0), meta(2)]
        card = {'slug': 'standup', 'kind': 'union', 'folders': ['standup'], 'parts': [], 'media': ['movie']}
        with mock.patch.object(build, 'union_parts', return_value=[{'sort': 'popular'}]), \
                mock.patch.object(build, 'build_one', return_value=(thin, '')):
            self.assertEqual(build.build_union(card, {})[0], thin)


class Seasons(Base):
    def fake(self, carried, total=12):
        def tmdb(path, **kw):
            if path.endswith('/watch/providers'):
                n = int(path.split('/')[4])
                return {'results': {'US': {'flatrate': [{'provider_id': 8 if n > total - carried else 999}]}}}
            return {'seasons': [{'season_number': n, 'air_date': '2001-01-01'} for n in range(1, total + 1)]}
        return mock.patch.object(build, 'tmdb', side_effect=tmdb)

    def test_mostly_missing_long_series_is_demoted(self):
        for tid, carried, total, missing in ((1, 3, 24, True), (2, 6, 12, False), (3, 12, 12, False),
                                             (4, 0, 12, False), (5, 1, 7, False)):
            with self.fake(carried, total):
                self.assertEqual(build.mostly_missing(NETFLIX, meta(tid, 'series')), missing, (carried, total))
        with self.fake(3, 24):
            out = build.head_order(NETFLIX, [meta(1, 'series'), meta(9)], [])
        self.assertEqual([m['id'] for m in out], ['tmdb:9', 'tmdb:1'])

    def test_a_tmdb_error_keeps_the_series_and_caches_nothing(self):
        with mock.patch.object(build, 'tmdb', side_effect=RuntimeError('down')):
            self.assertFalse(build.mostly_missing(NETFLIX, meta(1, 'series')))
        self.assertEqual(build._stable, {})


class Bundle(Base):
    def test_disney_plus_drops_hulu_only_titles(self):
        card = CARDS['streaming-disneyplus']
        on_both, brand = [10, 11, 12, 456], [11]

        def tmdb(path, **kw):
            self.assertEqual(kw['with_watch_providers'], '337,15')
            ids = brand if 'with_companies' in kw else on_both
            return {'results': [{'id': i} for i in ids], 'total_pages': 1, 'total_results': len(ids)}

        certs = {10: ['R'], 11: ['PG-13'], 12: ['PG'], 456: ['TV-14']}
        with mock.patch.object(build, 'tmdb', side_effect=tmdb), \
                mock.patch.object(build, 'us_ratings', side_effect=lambda m, t: certs[t]):
            for media in ('movie', 'series'):
                gone = [i for i in (10, 11, 12, 456, 99) if build.from_bundle(card, meta(i, media))]
                self.assertEqual(gone, [10] if media == 'series' else [10, 456])

    def test_only_disney_plus_carries_the_rule(self):
        self.assertEqual([s for s, c in CARDS.items() if 'bundle' in c], ['streaming-disneyplus'])
        self.assertTrue(all(p['bundle'] for p in build.union_parts(CARDS['streaming-disneyplus'])))


if __name__ == '__main__':
    unittest.main()
