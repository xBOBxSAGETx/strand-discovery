"""Issue #129: a Wikidata item that carries several TMDB ids (one stale) counts as found when ANY of its ids is on the card.
The old queries kept ONE id per item (MIN in accuracy_works' truth queries), so the stale
id was flagged as a missing title. Stubbed Wikidata and TMDB (no network).

    python -m unittest tests.test_accuracy_ids
"""
import os, sys, tempfile, unittest
from pathlib import Path

_tmp = tempfile.mkdtemp(prefix='sd-tests-')
os.environ.setdefault('TMDB_API_KEY', 'unused-in-tests')
os.environ['SD_CACHE'] = str(Path(_tmp) / 'sd_cache')
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'generator'))
import accuracy_works as aw  # noqa: E402

TODAY = '2026-10-15'


class WorksTwoIds(unittest.TestCase):
    @staticmethod
    def row(ids, title='A', links=5):
        return {'f': {'value': 'http://www.wikidata.org/entity/Q5'}, 'title': {'value': title}, 'tmdbids': {'value': ' '.join(map(str, ids))},
                'sitelinks': {'value': str(links)}, 'released': {'value': '2015-01-01T00:00:00Z'}}

    def test_queries_return_every_id_not_the_min(self):
        for q in (aw.series_truth_query(['Q1']), aw.series_truth_query(['Q1'], 'series')):
            self.assertNotIn('MIN(?tmdb)', q)
            self.assertNotIn('MIN(?id)', q)
            self.assertIn('GROUP_CONCAT(DISTINCT', q)

    def test_item_is_found_when_any_id_is_on_the_card(self):
        truth = aw.parse_truth([self.row([10, 20])], TODAY)
        self.assertEqual(list(truth), ['movie:10'])
        self.assertEqual(truth['movie:10']['alts'], ['movie:20'])
        res = aw.resolve_alts(truth, {'movie:20'})
        self.assertEqual(list(res), ['movie:20'])                                  # found under the id on the card
        self.assertEqual(aw.af.score(list(res), {'movie:20'})[:2], (1, 1))

    def test_control_neither_id_on_the_card_is_one_missing_item(self):
        res = aw.resolve_alts(aw.parse_truth([self.row([10, 20])], TODAY), {'movie:99'})
        self.assertEqual(aw.af.score(list(res), {'movie:99'})[:2], (0, 1))



if __name__ == '__main__':
    unittest.main()
