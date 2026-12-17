"""#189: deploying runs never overlap, a single catalog losing >70% alerts, and summary.json names the deployed commit.

    python -m unittest tests.test_build_safety
"""
import json, os, subprocess, sys, tempfile, unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
WF = yaml.safe_load((ROOT / '.github' / 'workflows' / 'build.yml').read_text(encoding='utf-8'))
DROP = "WARNING: catalogs that lost >70% of their items: ['sd-genre-horror 100->12']\n"


class Workflow(unittest.TestCase):
    def test_deploying_runs_share_one_non_cancelling_lock(self):
        c = WF['concurrency']
        self.assertIs(c['cancel-in-progress'], False)
        # the workflow-level group uses the deploy job's own condition; only other runs are split by branch
        self.assertIn(WF['jobs']['deploy']['if'], c['group'])
        self.assertIn("&& 'build-and-deploy' || format('build-{0}', github.ref)", c['group'])

    def test_stamp_step_adds_commit_before_anything_saves_the_site(self):
        steps = WF['jobs']['build']['steps']
        names = [s.get('name') or s.get('uses', '') for s in steps]
        i = names.index('Stamp the commit into summary.json')
        self.assertGreater(i, names.index('Generate catalogs'))
        for later in ('Save the site for the next partial rebuild', 'Run report (always, also on guard failure)'):
            self.assertLess(i, names.index(later))
        d = Path(tempfile.mkdtemp(prefix='sd-stamp-'))
        (d / 'out').mkdir()
        (d / 'out' / 'summary.json').write_text(json.dumps({'total_items': 5}), encoding='utf-8')
        subprocess.run([sys.executable, '-c', steps[i]['run']], cwd=d, check=True,
                       env=dict(os.environ, GITHUB_SHA='abc123'))
        s = json.loads((d / 'out' / 'summary.json').read_text(encoding='utf-8'))
        self.assertEqual((s['total_items'], s['git_sha']), (5, 'abc123'))
        self.assertTrue(s['built_at_utc'].endswith('+00:00'))


class SingleCatalogDrop(unittest.TestCase):
    def run_health(self, log=DROP, deploy='success', issues=()):
        d = Path(tempfile.mkdtemp(prefix='sd-drop-'))
        (d / 'report').mkdir()
        (d / 'report' / 'build.log').write_text(log, encoding='utf-8')
        (d / 'report' / 'summary.json').write_text('{}', encoding='utf-8')
        mock = d / 'issues.json'
        mock.write_text(json.dumps({'health': list(issues)}), encoding='utf-8')
        env = dict(os.environ, HEALTH_DRY_RUN='1', HEALTH_MOCK_ISSUES=str(mock), GITHUB_REPOSITORY='o/r',
                   PYTHONIOENCODING='utf-8')
        env.pop('GITHUB_STEP_SUMMARY', None)
        r = subprocess.run([sys.executable, str(ROOT / 'generator' / 'health.py'), str(d / 'report'), 'success',
                            'success', 'success', 'false', deploy], env=env, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout

    def test_one_dropped_catalog_opens_an_issue(self):
        out = self.run_health()
        self.assertIn('WOULD RUN: gh issue create', out)
        self.assertIn('sd-genre-horror 100->12', out)

    def test_open_issue_gets_a_comment_and_stays_open(self):
        out = self.run_health(issues=[{'number': 38, 'body': '', 'comments': []}])
        self.assertIn('WOULD RUN: gh issue comment 38', out)
        self.assertNotIn('gh issue close', out)

    def test_practice_build_does_not_alert(self):
        self.assertNotIn('WOULD RUN', self.run_health(deploy='skipped'))

    def test_no_drop_no_alert(self):
        self.assertNotIn('WOULD RUN', self.run_health(log='built ok\n'))


if __name__ == '__main__':
    unittest.main()
