"""Issue #177: "today" is the UTC date everywhere, and a union card applies each correction once.

    python -m unittest tests.test_p1_utc_union
"""
import datetime as dt, os, sys, unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'generator'))
import arrivals, build, first_seen, watch  # noqa: E402

REAL_DATE = dt.date
UTC_DAY = REAL_DATE(2031, 1, 1)          # UTC is already in 2031 while the local clock still says 2030


class FakeDateTime(dt.datetime):
    @classmethod
    def now(cls, tz=None):
        return cls(2031, 1, 1, 2, tzinfo=tz) if tz else cls(2030, 12, 31, 20)


class FakeDate(REAL_DATE):
    @classmethod
    def today(cls):
        return cls(2030, 12, 31)


def reload_with_clock(module):
    """Execute a fresh copy of the module's source (leaves the imported one alone) under the fake clock, no SD_TODAY."""
    ns = {'__name__': 'clock_copy', '__file__': module.__file__}
    env = {k: v for k, v in os.environ.items() if k != 'SD_TODAY'}
    with mock.patch.object(dt, 'datetime', FakeDateTime), mock.patch.object(dt, 'date', FakeDate), \
            mock.patch.dict(os.environ, env, clear=True):
        exec(compile(Path(module.__file__).read_text(encoding='utf-8'), module.__file__, 'exec'), ns)
    return ns


class UtcToday(unittest.TestCase):
    def test_build_and_first_seen_read_the_utc_date(self):
        self.assertEqual(reload_with_clock(build)['TODAY'], '2031-01-01')
        self.assertEqual(reload_with_clock(first_seen)['TODAY'], UTC_DAY)

    def test_sd_today_still_overrides(self):
        with mock.patch.dict(os.environ, {'SD_TODAY': '2020-02-02'}):
            ns = {'__name__': 'clock_copy', '__file__': first_seen.__file__}
            exec(Path(first_seen.__file__).read_text(encoding='utf-8'), ns)
        self.assertEqual(ns['TODAY'], REAL_DATE(2020, 2, 2))

    def test_watch_and_negative_cache_use_the_utc_date(self):
        with mock.patch.object(dt, 'datetime', FakeDateTime), mock.patch.object(dt, 'date', FakeDate):
            self.assertEqual(watch.Watch({'catalogs': [], 'defaults': {}}, {}).today, '2031-01-01')
            age = arrivals.NEG_RECHECK_DAYS
            entry = lambda days: [None] * 7 + [(UTC_DAY - dt.timedelta(days=days)).isoformat()]
            self.assertTrue(arrivals._neg_fresh(entry(age - 1)))
            self.assertFalse(arrivals._neg_fresh(entry(age)))


def meta(i, pop):
    build._keys[('movie', i)] = {'pop': pop}
    return {'type': 'movie', 'id': f'tmdb:{i}', 'name': f'T{i}', 'releaseInfo': '2000', 'poster': 'p'}


def details(tid, votes):
    return {'id': tid, 'title': f'T{tid}', 'poster_path': '/p.jpg', 'release_date': '2000-01-01', 'vote_count': votes, 'popularity': 1,
            'release_dates': {'results': [{'release_dates': [{'type': 4}]}]}, 'keywords': {'keywords': []}}


CARD = {'slug': 'u', 'kind': 'union', 'folders': ['standup'], 'media': ['movie'], 'sort': 'popular', 'min_votes': 10,
        'movie': {}, 'parts': [{'slug': 'u', 'sort': 'popular', 'min_votes': 10}, {'slug': 'u-new', 'sort': 'new'}]}
DFLT = {'depth': {'popular': 10, 'new': 10}}


class UnionCorrections(unittest.TestCase):
    def build_card(self, entries, lists, votes=100, **card):
        fetched = []

        def fetch(c, media, tid, f=None):
            fetched.append(tid)
            return details(tid, votes)

        with mock.patch.object(build, 'build_kind', wraps=build.build_kind) as kind, \
                mock.patch.object(build, 'corrections_of', lambda c: entries if c['slug'] == 'u' else []), \
                mock.patch.object(build, 'correction_details', fetch), \
                mock.patch.object(build, 'preview', lambda d, m: meta(d['id'], 1)):
            kind.side_effect = lambda c, d: (build.build_union(c, d) if c['kind'] == 'union' else (list(lists[c['slug']]), ''))
            metas, notes = build.build_one(dict(CARD, **card), DFLT)
        return [int(m['id'][5:]) for m in metas], notes, fetched

    def add(self, tid):
        return {'type': 'movie', 'tmdb': tid, 'title': f'T{tid}', 'side': 'add'}

    def test_a_rejected_add_is_judged_once_and_stays_off(self):
        ids, notes, fetched = self.build_card([self.add(9)], {'u': [meta(1, 5)], 'u-new': []}, votes=1)
        self.assertEqual((ids, fetched), ([1], [9]))            # the second pass used to re-add it with no rules
        self.assertEqual(notes.count('correction skipped'), 1)

    def test_an_accepted_add_is_there_once_and_survives_the_cap(self):
        ids, _, fetched = self.build_card([self.add(9)], {'u': [meta(1, 5), meta(2, 4)], 'u-new': [meta(3, 3)]}, cap=2)
        self.assertEqual((sorted(ids), fetched), ([3, 9], [9]))

    def test_a_remove_reaches_every_part(self):
        gone = [{'type': 'movie', 'tmdb': 3, 'side': 'remove'}]
        ids, _, _ = self.build_card(gone, {'u': [meta(1, 5)], 'u-new': [meta(3, 3)]})
        self.assertEqual(ids, [1])

    def test_the_accuracy_check_judges_a_union_add_by_the_popular_part(self):
        self.assertEqual(build.correction_rule(CARD, DFLT, 'movie', details(9, 1)), 'min_votes')


if __name__ == '__main__':
    unittest.main()
