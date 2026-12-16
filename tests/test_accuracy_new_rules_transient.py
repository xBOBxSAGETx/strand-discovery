"""Issue #173: in the New and rule-based frames only a TMDB 404 is a missing title. A timeout, 429, 5xx or dropped
connection is retried once, then the card / kind is not measured, never a gap. Errors go through the real
accuracy_check.tmdb with urlopen stubbed (no network).

    python -m unittest tests.test_accuracy_new_rules_transient
"""
import io, os, sys, unittest, urllib.error
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'generator'))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import accuracy_check as ck
import accuracy_new as an
import accuracy_rules as ar
from test_accuracy_new import NF, SPEC as NEW_SPEC, TODAY as NEW_TODAY
from test_accuracy_rules import CARDS, SPEC as RULES_SPEC, TODAY as RULES_TODAY

TRANSIENT = {'429': 429, '500': 500, '503': 503, 'timeout': TimeoutError('timed out'),
             'connection': urllib.error.URLError('reset')}


def http(url, code):
    return urllib.error.HTTPError(url, code, 'x', {}, None)


class Base(unittest.TestCase):
    def setUp(self):
        self.calls = []
        for p in (mock.patch.dict(os.environ, {'TMDB_API_KEY': 'k'}), mock.patch.object(ck.time, 'sleep')):
            p.start()
            self.addCleanup(p.stop)

    def fail_with(self, failure, times=99):
        """urlopen: the first `times` calls fail with `failure` (status code or exception), later ones answer {}."""
        def urlopen(url, timeout=0):
            self.calls.append(url)
            if len(self.calls) > times:
                return io.BytesIO(b'{}')
            raise http(url, failure) if isinstance(failure, int) else failure
        p = mock.patch.object(ck.urllib.request, 'urlopen', urlopen)
        p.start()
        self.addCleanup(p.stop)


class New(Base):
    def measure(self):
        """One card title, no truth titles: the only detail read is the precision one, through the real tmdb."""
        def tmdb(path, **p):
            return {'results': [], 'total_pages': 1} if path.startswith('/discover') else ck.tmdb(path, **p)
        return an.measure(NF, ['movie:1'], NEW_SPEC, tmdb, NEW_TODAY, 'release_date', {}, {}, 'seed', n_sample=20, truth_k=20)

    def test_404_is_no_such_title(self):
        self.fail_with(404)
        _, gaps = self.measure()
        self.assertEqual([(g['key'], g['reason']) for g in gaps], [('movie:1', 'TMDB returned no such title')])
        self.assertEqual(len(self.calls), 1)

    def test_transient_errors_raise_after_one_retry(self):
        for name, failure in TRANSIENT.items():
            with self.subTest(name):
                self.calls.clear()
                self.fail_with(failure)
                with self.assertRaises(RuntimeError):
                    self.measure()
                self.assertEqual(len(self.calls), 2)

    def test_one_off_error_is_recovered_by_the_retry(self):
        self.fail_with(429, times=1)
        _, gaps = self.measure()
        self.assertEqual(len(self.calls), 2)
        self.assertNotIn('TMDB returned no such title', [g['reason'] for g in gaps])


class Rules(Base):
    def run_all(self):
        """One Wikidata truth series missing from the card: its detail read goes through the real tmdb."""
        def sparql(q):
            return [{'id': '99', 'sl': '3'}] if 'ORDER BY DESC(?sl)' in q else []
        return ar.run_all({'network': [CARDS['network-hbo']]}, RULES_SPEC, lambda s: [], ck.tmdb, sparql, RULES_TODAY, 0, 'x')

    def test_404_is_unknown_id(self):
        self.fail_with(404)
        rows, gaps, notes = self.run_all()
        self.assertEqual([(g['key'], g['reason']) for g in gaps], [('series:99', 'TMDB does not know this id')])
        self.assertEqual((len(rows), notes, len(self.calls)), (1, [], 1))

    def test_transient_errors_are_a_note_not_a_gap(self):
        for name, failure in TRANSIENT.items():
            with self.subTest(name):
                self.calls.clear()
                self.fail_with(failure)
                rows, gaps, notes = self.run_all()
                self.assertEqual((rows, gaps, len(self.calls)), ([], [], 2))
                self.assertIn('network cards not measured', notes[0])


if __name__ == '__main__':
    unittest.main()
