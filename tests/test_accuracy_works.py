"""Issue #94: Movie series accuracy (generator/accuracy_works.py), truth = Wikidata. Stubbed Wikidata and TMDB
(no network). The truth mapping (Wikidata rows -> 'movie:id' keys, released-only, shorts-free ids only) and the gap labels
are checked with seeded controls: a clean card scores 100 / 100; a film cut by the vote floor is a 'deliberate rule', a film
TMDB credits to no collection is a 'source limit', a title on the card that breaks its own floor is a 'code bug', a
card at its depth is a 'cap'.

    python -m unittest tests.test_accuracy_works
"""
import json, os, sys, unittest
from pathlib import Path

os.environ.setdefault('TMDB_API_KEY', 'unused-in-tests')
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'generator'))
import accuracy_works as aw  # noqa: E402

TODAY = '2026-10-15'
SPEC = {'defaults': {'depth': {'popular': 3, 'release_asc': 3}, 'without_keywords': '111', 'deny': []}, 'catalogs': []}
def row(tid, title, date='2015-01-01', links=10, kind=None):
    r = {'f': {'value': f'http://www.wikidata.org/entity/Q{tid}'}, 'title': {'value': title}, 'tmdbids': {'value': str(tid)},
         'sitelinks': {'value': str(links)}}
    if date:
        r['released'] = {'value': date + 'T00:00:00Z'}
    if kind:
        r['kind'] = {'value': kind}
    return r


def det(tid, votes=500, date='2015-01-01', companies=(7,), types=(4,), name=None):
    return {'id': tid, 'title': name or f'F{tid}', 'vote_count': votes, 'runtime': 100, 'release_date': date, 'genres': [],
            'keywords': {'keywords': []}, 'production_companies': [{'id': c} for c in companies],
            'release_dates': {'results': [{'release_dates': [{'type': t} for t in types]}]}}


class TruthMapping(unittest.TestCase):
    def test_rows_become_keys_released_only(self):
        rows = [row(1, 'A', links=5), row(2, 'Future', date='2027-01-01'), {**row(3, 'NoId'), 'tmdbids': {'value': 'abc'}},
                row(1, 'A again', links=9), row(4, 'NoDate', date=None), row(5, 'Show', kind='series')]
        t = aw.parse_truth(rows, TODAY)
        self.assertEqual(sorted(t), ['movie:1', 'movie:4', 'series:5'])      # future + non-numeric id dropped
        self.assertEqual(t['movie:1']['name'], 'A again')                    # the most-linked row of a repeated id wins
        self.assertEqual(t['movie:1']['qid'], 'Q1')
        self.assertEqual(aw.top_k(t, 2), ['movie:4', 'series:5'])           # most linked first, ties by key

    def test_lookup_parse(self):
        rows = [{'id': {'value': '9'}, 'f': {'value': 'http://x/Q99'}, 'v0': {'value': 'Acme; Beta'}},
                {'id': {'value': '8'}, 'f': {'value': 'http://x/Q88'}}]
        got = aw.parse_lookup(rows, ('P272', 'P750'))
        self.assertEqual((got[9]['qid'], got[9]['statements'], got[9]['by']['P272']), ('Q99', 'Acme; Beta', ('Acme; Beta', set())))
        self.assertEqual((got[8]['qid'], got[8]['statements']), ('Q88', ''))

    def test_series_truth_query_is_one_medium_and_direct_members_count(self):   # critic break: Iron Man, Infinity War, Shazam! dropped
        for media, prop, other in (('movie', 'P4947', 'P4983'), ('series', 'P4983', 'P4947')):
            q = aw.series_truth_query(['Q642878'], media)
            self.assertIn(prop, q)
            self.assertNotIn(other, q)                                   # the combined movie-or-TV branch made WDQS drop members
            self.assertIn('{ ?f wdt:P179 ?root }', q)                    # a film directly part of the root series
            self.assertIn('wdt:P179/wdt:P179+ ?root', q)                 # or through a sub-series

    def test_unknown_value_date_is_not_a_future_date(self):
        r = row(7, 'Armor Wars', date=None)
        r['released'] = {'value': 'http://www.wikidata.org/.well-known/genid/abc'}
        self.assertIn('movie:7', aw.parse_truth([r], TODAY))

    def test_unconfirmed_titles_are_unjudged_not_wrong(self):
        truth = aw.parse_truth([row(1, 'A')], TODAY)
        r, gaps = run(['movie:1', 'movie:10'], truth, {10: det(10)})     # 10: on the card, Wikidata has no item for it
        self.assertEqual((r['sample'], r['ok'], r['unjudged'], r['precision'], gaps), (1, 1, 1, 100.0, []))

    def test_lookup_item_ids_sit_outside_the_label_filter(self):
        q = aw.lookup_query('movie', [1], ('P272',))
        self.assertIn('OPTIONAL { ?f wdt:P272 ?o0 . OPTIONAL {', q)       # a company with only a "mul" label is still a statement
        got = aw.parse_lookup([{'id': {'value': '1'}, 'f': {'value': 'http://x/Q1'}, 'i0': {'value': 'http://x/Q55'}}], ('P272',))
        self.assertEqual((got[1]['statements'], got[1]['by']['P272'][1]), ('Q55', {'Q55'}))

    def test_every_card_has_a_wikidata_item(self):
        spec = json.loads((Path(aw.HERE) / 'spec.json').read_text(encoding='utf-8'))
        ser = aw.pick_series_cards(spec)
        self.assertEqual(len(ser), 13)
        self.assertEqual(ser, aw.pick_series_cards(spec))                     # seeded: stable
        for c in ser:
            self.assertIn(c['slug'], aw.SERIES)
        self.assertEqual(sum(1 for c in ser if c['kind'] == 'discover'), 3)  # the three universe cards are always in


SERIES_CARD = {'slug': 'series-x', 'kind': 'franchise', 'folders': ['franchises'], 'media': ['movie'], 'collection_ids': [55],
               'ids': [], 'min_votes': 10, 'movie': {}}


class Stub:
    def __init__(self, details):
        self.details = details

    def tmdb(self, path, **params):
        return self.details[int(path.rsplit('/', 1)[1])]


def run(order, truth, details, wd=None, card=None, kind='series', n=20):
    s = Stub(details)
    return aw.measure(kind, [card or SERIES_CARD], SPEC, lambda slug: order, s.tmdb, TODAY, n, 'seed',
                      truth_for=lambda c: truth, lookup=lambda media, ids: {i: (wd or {})[i] for i in ids if i in (wd or {})})


class SeriesLabels(unittest.TestCase):
    def test_dead_tmdb_id_is_a_source_limit_not_a_crash(self):
        truth = aw.parse_truth([row(1, 'A'), row(2, 'Dead')], TODAY)

        def tmdb(path, **p):
            if path.endswith('/2'):
                raise RuntimeError('TMDB HTTPError 404 on /movie/2')
            return det(1)
        orig, aw.time.sleep = aw.time.sleep, lambda s: None
        try:
            r, gaps = aw.measure('series', [SERIES_CARD], SPEC, lambda slug: ['movie:1'], tmdb, TODAY, 20, 'seed',
                                 truth_for=lambda c: truth, lookup=lambda m, ids: {})
        finally:
            aw.time.sleep = orig
        self.assertEqual([(g['key'], g['label']) for g in gaps], [('movie:2', 'source limit')])

    FR = {'slug': 'series-x', 'kind': 'franchise', 'folders': ['series'], 'media': ['movie'], 'collection_ids': [55], 'ids': []}

    def test_collection_card(self):
        truth = aw.parse_truth([row(1, 'One'), row(2, 'InCollection'), row(3, 'Spinoff'), row(4, 'Recent', date='2026-01-01')], TODAY)
        d2 = {**det(2), 'belongs_to_collection': {'id': 55}}
        d3 = {**det(3), 'belongs_to_collection': None}
        d4 = det(4, date='2026-01-01')
        r, gaps = run(['movie:1'], truth, {2: d2, 3: d3, 4: d4}, card=self.FR, kind='series')
        by = {g['key']: g['label'] for g in gaps}
        self.assertEqual(by, {'movie:2': 'code bug', 'movie:3': 'source limit', 'movie:4': 'source limit'})
        self.assertEqual((r['found'], r['truth']), (1, 4))


if __name__ == '__main__':
    unittest.main()
