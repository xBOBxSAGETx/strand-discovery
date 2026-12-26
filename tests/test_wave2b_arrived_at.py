"""Issue #193: 'arrivedAt' in the feed = a real arrival day on the card's service, absent when unknown."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault('TMDB_API_KEY', 'unused-in-tests')
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'generator'))
import arrivals  # noqa: E402
import build  # noqa: E402

TODAY = '2026-12-17'


def signal(date, precision='day', status='confirmed'):
    return {'o': [[date, precision, 'vt', 0, 0, arrivals.PARSER_VERSION, 'u']], 'p': 1, 'k': 'title', 's': status}


def state(**extra):
    prov = {'baseline': '2026-12-01', 'last_run': TODAY, 'sliced': False,
            'items': {'m:1': ['2026-12-16', TODAY], 'm:2': ['baseline', TODAY], 't:3': ['2026-12-10', TODAY]}}
    return {'providers': {'netflix': {**prov, **extra}}}


class ArrivedAt(unittest.TestCase):
    def tmp_dir(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        return Path(t.name)

    def test_first_seen_new_arrivals_are_dated_and_baseline_is_not(self):
        assert arrivals.arrived_dates(state(), TODAY) == {'netflix': {'movie:1': '2026-12-16', 'series:3': '2026-12-10'}}

    def test_sliced_or_unflagged_catalogue_gives_no_first_seen_dates(self):
        assert arrivals.arrived_dates(state(sliced=True), TODAY) == {'netflix': {}}
        st = state()
        del st['providers']['netflix']['sliced']
        assert arrivals.arrived_dates(st, TODAY) == {'netflix': {}}

    def test_only_confirmed_day_precision_published_arrivals_count(self):
        sig = {'movie:10': signal('2026-11-20'), 'movie:11': signal('2026-11-20', status='announced'),
               'movie:12': signal('2026-11-01', precision='month'), 'movie:13': signal('2026-12-30'),
               'movie:1': signal('2026-11-20')}
        got = arrivals.arrived_dates(state(signals=sig), TODAY)['netflix']
        assert got['movie:10'] == '2026-11-20'
        assert not {'movie:11', 'movie:12', 'movie:13'} & set(got)
        assert got['movie:1'] == '2026-12-16'          # came back after the old schedule: the later day

    def test_logger_fallback_writes_the_arrival_file(self):
        tmp_path = self.tmp_dir()
        arrivals.write_candidates(state(), tmp_path, TODAY)
        assert json.loads((tmp_path / 'arrived.json').read_text(encoding='utf-8'))['netflix']['movie:1'] == '2026-12-16'

    def test_feed_meta_carries_arrived_at_only_when_known(self):
        tmp_path = self.tmp_dir()
        patcher = mock.patch.object(build, 'ARRIVED', {'netflix': {'movie:1': '2026-12-16'}})
        patcher.start()
        self.addCleanup(patcher.stop)
        cached = [{'id': 'tmdb:1', 'type': 'movie', 'name': 'New', 'releaseInfo': '1999',
                   'released': '1999-03-01T00:00:00.000Z', '_g': []},
                  {'id': 'tmdb:1', 'type': 'series', 'name': 'Same number, other kind', '_g': []},
                  {'id': 'tmdb:2', 'type': 'movie', 'name': 'Old', 'released': '2001-01-01T00:00:00.000Z', '_g': []}]
        before = json.loads(json.dumps(cached))
        build.write_catalog(tmp_path, 'movie', 'sd-x', build.stamp_arrived({'provider': 'netflix'}, cached), 100)
        new, other, old = json.loads((tmp_path / 'catalog/movie/sd-x.json').read_text(encoding='utf-8'))['metas']
        assert new == {**{k: v for k, v in before[0].items() if k != '_g'}, 'arrivedAt': '2026-12-16T00:00:00.000Z'}
        assert 'arrivedAt' not in other and 'arrivedAt' not in old
        assert cached == before
        assert build.stamp_arrived({'slug': 'no-service'}, cached) == before


if __name__ == '__main__':
    unittest.main()
