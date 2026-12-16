"""#169: arrivals thread safety, subscription vs rental presence, New Year date rollover (no network, no key)."""
import datetime as dt, os, sys, tempfile, threading, unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest import mock

_tmp = tempfile.mkdtemp(prefix='sd-tests-p0-')
os.environ.setdefault('TMDB_API_KEY', 'unused-in-tests')
for var in ('SD_HTTP_CACHE', 'SD_CACHE', 'SD_STATE'):
    os.environ[var] = str(Path(_tmp) / var.lower())
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'generator'))
import arrivals as a  # noqa: E402

build = a.build


def together(n, fn):
    with ThreadPoolExecutor(n) as pool:
        return list(pool.map(lambda i: fn(), range(n)))


class Threads(unittest.TestCase):
    def test_racing_presence_lookups_agree_and_an_error_never_passes_as_no(self):
        gate, n = threading.Barrier(2), [0]

        def tmdb(path, **p):
            gate.wait(5)                               # both requests are in flight (so no lock is held over them)
            n[0] += 1
            if threading.current_thread().name.endswith('_0'):
                raise RuntimeError('boom')
            return {'results': {'US': {'flatrate': [{'provider_id': 8}]}}}

        present = a.Presence(None, {'netflix': {'8'}})

        def ask():
            try:
                return present.checked('netflix', 'movie', 1)
            except RuntimeError:
                return 'error'

        with mock.patch.object(build, 'tmdb', tmdb):
            got = together(2, ask)
        self.assertEqual(n[0], 2)
        self.assertIn(got, ([True, True], ['error', 'error']))
        self.assertEqual(present.failed('netflix', 'movie', 1), got[0] == 'error')

    def test_a_stale_no_result_is_asked_again_once_across_threads(self):
        r = {'title': 'Ghost Reel', 'service': 'netflix', 'media': 'movie', 'year': None, 'season': None}
        key = f"arr2:movie|{a.norm(r['title'])}|None|None|netflix"
        asked, release = [], threading.Event()

        def slow(row, present):
            asked.append(1)
            release.wait(0.3)
            return (False, 'movie', None, '', None, 0, a.NEG_HOW)

        with mock.patch.dict(build._stable, {key: [False, 'movie', None, '', None, 0, a.NEG_HOW, '2000-01-01']}), \
                mock.patch.object(a, '_resolve', slow), mock.patch.object(a, '_neg_rechecks', [0]):
            together(6, lambda: a.resolve(r, None))
            self.assertEqual((len(asked), a._neg_rechecks[0]), (1, 1))


class RentalIsNotSubscription(unittest.TestCase):
    def on(self, svc, pid, kind):
        wp = {'results': {'US': {kind: [{'provider_id': int(pid)}]}}}
        with mock.patch.object(build, 'tmdb', lambda path, **p: wp):
            return a.Presence(None, {svc: {pid}})(svc, 'movie', 1)

    def test_kinds_follow_the_card(self):
        for svc, pid, kind, want in (('prime-video', '9', 'flatrate', True), ('prime-video', '9', 'rent', False),
                                     ('prime-video', '9', 'buy', False), ('apple-tv', '350', 'free', False),
                                     ('tubi', '73', 'ads', True), ('tubi', '73', 'free', True),
                                     ('tubi', '73', 'rent', False), ('plex', '538', 'rent', True),
                                     ('plex', '538', 'buy', False)):
            with self.subTest(svc=svc, kind=kind):
                self.assertIs(self.on(svc, pid, kind), want)

    def test_tmdb_error_keeps_the_stored_status(self):
        v = {'o': [['2026-12-01', 'day', 'won', 0, 0, a.PARSER_VERSION, 'u']], 'p': 1, 'k': 'title', 's': 'confirmed'}
        state = {'providers': {'netflix': {'items': {}, 'signals': {'movie:1': v}}}}

        def boom(path, **p):
            raise RuntimeError('boom')

        with mock.patch.object(build, 'tmdb', boom):
            a.refresh(state, '2026-12-15', a.Presence(state, {'netflix': {'8'}}))
        self.assertEqual(v['s'], 'confirmed')


class NewYear(unittest.TestCase):
    def dates(self, lines, year, month, **kw):
        rows = a.dated_rows(lines, 'netflix', year, month, 'vt', 'u', **kw)
        return [(r['title'], r['date']) for r in rows]

    def test_december_post_reaching_into_january(self):
        got = self.dates(['December 31', 'Old Lantern', 'January 1', 'New Harbor', 'January 2 - Second Tide',
                          'Third Comet - 1/3'], 2026, 12)
        self.assertEqual(got, [('Old Lantern', '2026-12-31'), ('New Harbor', '2027-01-01'),
                               ('Second Tide', '2027-01-02'), ('Third Comet', '2027-01-03')])

    def test_january_post_reaching_back_into_december(self):
        got = self.dates(['December 31', 'Old Lantern', 'December 30 - Second Tide', 'January 1', 'New Harbor'],
                         2027, 1)
        self.assertEqual(got, [('Old Lantern', '2026-12-31'), ('Second Tide', '2026-12-30'),
                               ('New Harbor', '2027-01-01')])

    def test_trailing_dates_and_written_years(self):
        got = self.dates(['Cold Orchard - Premieres Friday, January 8'], 2026, 12, trailing=True)
        self.assertEqual(got, [('Cold Orchard', '2027-01-08')])
        got = self.dates(['Cold Orchard - Premieres December 28'], 2027, 1, trailing=True)
        self.assertEqual(got, [('Cold Orchard', '2026-12-28')])
        self.assertEqual(self.dates(['January 4, 2027 - Second Tide'], 2026, 12), [('Second Tide', '2027-01-04')])

    def test_feed_posts_published_across_new_year(self):
        self.assertEqual(a._plex_month({'title': 'New on Plex in December', 'pub': dt.date(2027, 1, 2)}), (2026, 12))
        self.assertEqual(a._plex_month({'title': 'New on Plex in January', 'pub': dt.date(2026, 12, 29)}), (2027, 1))
        rows = a._won_item_rows({'title': 'What Netflix adds for January 1st', 'pub': dt.date(2026, 12, 30),
                                 'link': 'u', 'content': '<p>Full list of new releases</p><ul><li>New Harbor</li></ul>'})
        self.assertEqual([r['date'] for r in rows], ['2027-01-01'])


if __name__ == '__main__':
    unittest.main()
