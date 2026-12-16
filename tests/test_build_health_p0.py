"""#170: shared caches under a lock (never across a fetch), previous_summary() fails closed, the state-loss alert fires,
and only a successful deploy closes the health issue. No network.

    python -m unittest tests.test_build_health_p0
"""
import io, json, os, subprocess, sys, tempfile, threading, unittest, urllib.error
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest import mock

import yaml

ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault('GITHUB_REPOSITORY', 'owner/repo')
os.environ.setdefault('TMDB_API_KEY', 'unused-in-tests')
os.environ.setdefault('SD_CACHE', str(Path(tempfile.mkdtemp(prefix='sd-tests-')) / 'sd_cache'))
sys.path.insert(0, str(ROOT / 'generator'))
import build  # noqa: E402
import health  # noqa: E402


class LockChecked(dict):
    """A shared cache that records every write made without _cache_lock held."""
    unlocked = 0

    def __setitem__(self, k, v):
        self.unlocked += not build._cache_lock.locked()
        super().__setitem__(k, v)

    def setdefault(self, k, v=None):
        self.unlocked += not build._cache_lock.locked()
        return super().setdefault(k, v)


class SharedCaches(unittest.TestCase):
    def test_writes_hold_the_lock_and_fetches_do_not(self):
        caches = {n: LockChecked() for n in ('_stable', '_names', '_keys')}
        fetching = threading.Barrier(2, timeout=10)          # both workers must be inside a fetch at the same time
        calls = []

        def fake_tmdb(path, **params):
            fetching.wait()                                  # a lock held across a fetch breaks the barrier
            calls.append(path)
            tid = int(path.rsplit('/', 1)[1])
            return {'id': tid, 'title': f't{tid}', 'name': f'n{tid}', 'release_date': '2000-01-01'}

        with mock.patch.multiple(build, tmdb=fake_tmdb, **caches), ThreadPoolExecutor(2) as pool:
            for work in (lambda i: build.details_preview('movie', i), lambda i: build.named(f'/person/{i}'),
                         lambda i: build.stable(f'runtime:{i}', lambda: fake_tmdb(f'/movie/{i}')['id'])):
                self.assertTrue(all(pool.map(work, (1, 2))))
        self.assertEqual({n: c.unlocked for n, c in caches.items()}, {'_stable': 0, '_names': 0, '_keys': 0})
        self.assertEqual(len(calls), 6)


class PreviousSummary(unittest.TestCase):
    def call(self, result):
        def urlopen(*a, **k):
            if isinstance(result, Exception):
                raise result
            return io.BytesIO(result)
        with mock.patch.dict(os.environ, PREV_SUMMARY_URL='https://example.invalid/summary.json'), \
                mock.patch.object(build.urllib.request, 'urlopen', urlopen), mock.patch.object(build.time, 'sleep'):
            return build.previous_summary()

    def http(self, code):
        return urllib.error.HTTPError('u', code, 'x', {}, None)

    def test_first_run_404_and_unset_url_skip_the_guards(self):
        self.assertIsNone(self.call(self.http(404)))
        with mock.patch.dict(os.environ, PREV_SUMMARY_URL=''):
            self.assertIsNone(build.previous_summary())

    def test_unreadable_or_empty_summary_stops_the_build(self):
        for bad in (self.http(500), self.http(429), urllib.error.URLError('down'), TimeoutError(), b'<html>', b'',
                    b'{}', b'null', b'[]', b'{"catalogs": {}, "total_items": 5}', b'{"catalogs": {"a": 5}}'):
            with self.subTest(bad=bad), self.assertRaises(SystemExit) as cm:
                self.call(bad)
            self.assertIn('GUARD:', str(cm.exception.code))

    def test_good_summary_is_returned(self):
        good = {'catalogs': {'a': 5}, 'total_items': 5}
        self.assertEqual(self.call(json.dumps(good).encode()), good)


class StateLoss(unittest.TestCase):
    def found(self, source):
        d = Path(tempfile.mkdtemp(prefix='sd-health-'))
        fs = {'state_source': source, 'providers': {'netflix': {'history_days': 0}}}
        (d / 'fs_summary.json').write_text(json.dumps(fs), encoding='utf-8')
        (d / 'summary.json').write_text(json.dumps({'first_seen': fs}), encoding='utf-8')
        return [p for p in health.problems(d, 'success', 'success')[0] if 'not restored' in p]

    def test_fresh_baseline_after_a_lost_state_is_reported(self):
        self.assertTrue(self.found('none (fresh baseline)'))
        self.assertTrue(self.found('none (artifact 1 undecryptable, fresh baseline)'))
        self.assertFalse(self.found('cache:sd-state-1'))


class DeployAndTheOpenIssue(unittest.TestCase):
    def run_health(self, deploy):
        d = Path(tempfile.mkdtemp(prefix='sd-health-'))
        (d / 'summary.json').write_text('{}', encoding='utf-8')
        (d / 'issues.json').write_text(json.dumps({'health': [{'number': 38, 'body': 'failed', 'comments': []}]}),
                                       encoding='utf-8')
        env = dict(os.environ, HEALTH_DRY_RUN='1', HEALTH_MOCK_ISSUES=str(d / 'issues.json'), GITHUB_REPOSITORY='o/r',
                   GITHUB_STEP_SUMMARY='', PYTHONIOENCODING='utf-8')
        r = subprocess.run([sys.executable, str(ROOT / 'generator' / 'health.py'), str(d), 'success', 'failure',
                            'success', 'false', deploy], env=env, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout

    def test_skipped_or_cancelled_deploy_leaves_the_issue_alone(self):
        for deploy in ('skipped', 'cancelled'):
            with self.subTest(deploy=deploy):
                self.assertNotIn('WOULD RUN', self.run_health(deploy))

    def test_successful_deploy_closes_it(self):
        self.assertIn('WOULD RUN: gh issue close 38', self.run_health('success'))

    def test_failed_deploy_of_a_partial_rebuild_still_reaches_the_alert_job(self):
        wf = yaml.safe_load((ROOT / '.github' / 'workflows' / 'build.yml').read_text(encoding='utf-8'))
        self.assertIn("needs.deploy.result != 'failure'", wf['jobs']['alert']['if'])


if __name__ == '__main__':
    unittest.main()
