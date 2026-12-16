"""Issue #95: Theme accuracy against Wikidata (generator/accuracy_genres.py). Stubbed TMDB and Wikidata, no network.
The truth-source mapping (card -> Wikidata genre classes, Wikidata rows -> TMDB keys, P4947 movie / P4983 TV) is the unit
under test; the card rules the labels use are the ones of the build, not copies.
Nothing here pins build.TODAY or any other module global (the date is passed in).

    python -m unittest tests.test_accuracy_genres
"""
import json, os, sys, tempfile, unittest
from pathlib import Path

_tmp = tempfile.mkdtemp(prefix='sd-tests-')
os.environ.setdefault('TMDB_API_KEY', 'unused-in-tests')
os.environ['SD_CACHE'] = str(Path(_tmp) / 'sd_cache')
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'generator'))
import build  # noqa: E402
import accuracy_genres as ag  # noqa: E402

TODAY = '2026-10-15'
SPEC = json.loads((Path(__file__).resolve().parents[1] / 'generator' / 'spec.json').read_text(encoding='utf-8'))
CARDS = {c['slug']: c for c in SPEC['catalogs']}
class Mapping(unittest.TestCase):
    def test_every_card_has_a_mapping_or_is_listed_as_no_truth(self):
        themes = ag.pick_cards(SPEC, 'theme', 0, 's')
        self.assertEqual(sorted(c['slug'] for c in themes), sorted(ag.THEMES))
        self.assertEqual(sorted(s for s, q in ag.THEMES.items() if not q), ['theme-aliens', 'theme-myths-and-legends', 'theme-robots-and-ai'])

    def test_theme_card_tag_is_its_keyword(self):
        self.assertEqual(ag.card_tag(CARDS['theme-creature-features'], 'movie')[0], 'with_keywords')

    def test_wikidata_rows_become_tmdb_keys(self):
        rows = [{'id': '603', 'sl': '120', 'd': '1999-03-31T00:00:00Z'}, {'id': '9', 'sl': '50'},     # no date: kept
                {'id': '7', 'sl': '40', 'd': '2030-01-01T00:00:00Z'}]                                  # unreleased: dropped
        self.assertEqual(ag.parse_truth(rows, 'movie', TODAY), [('movie:603', 120, '1999-03-31'), ('movie:9', 50, '')])
        j = [{'id': '603', 'hit': '1', 'n': '9'}, {'id': '10', 'hit': '0', 'n': '3'}, {'id': '11', 'hit': '0', 'n': '0'}]
        self.assertEqual(ag.parse_judge(j, 'series'), {'series:603': (9, True), 'series:10': (3, False), 'series:11': (0, False)})
        q = ag.truth_query('series', ['Q343782', 'Q188473'], since='2026-04-18')
        self.assertIn('wdt:P4983', q)
        self.assertIn('VALUES ?G { wd:Q343782 wd:Q188473 }', q)
        self.assertIn('2026-04-18', q)
        self.assertIn('wdt:P4947', ag.judge_query('movie', ['Q188473'], ['1', '2']))
        self.assertIn('VALUES ?id { "1" "2" }', ag.judge_query('movie', ['Q188473'], ['1', '2']))


def det(i, name, genres, votes=900, date='2000-01-01', runtime=120, kw=()):
    return {'id': i, 'title': name, 'genres': [{'id': g} for g in genres], 'vote_count': votes, 'vote_average': 8.2,
            'release_date': date, 'first_air_date': date, 'runtime': runtime, 'keywords': {'keywords': [{'id': k} for k in kw]},
            'release_dates': {'results': [{'release_dates': [{'type': 4}]}]}}


class Labels(unittest.TestCase):
    def setUp(self):
        self.card = CARDS['theme-heist']
        self.r = ag.af.card_rules('theme', self.card, 'movie', SPEC)

    def label(self, d):
        return ag.classify_missing(ag.title_facts(d, 'movie'), 'movie', self.card, self.r, TODAY, 100)[0]

    def test_missing_title_labels(self):
        self.assertEqual(self.label(det(1, 'Not tagged', [80])), 'source limit')                        # TMDB has no heist keyword
        self.assertEqual(self.label(det(2, 'Few votes', [80], votes=3, kw=[10051])), 'deliberate rule')   # under the 10-vote floor
        self.assertEqual(self.label(det(4, 'Fine', [80], kw=[10051])), 'source limit')                  # passes everything, under the cap
        full = ag.classify_missing(ag.title_facts(det(4, 'Fine', [80], kw=[10051]), 'movie'), 'movie', self.card, self.r, TODAY, 1000)
        self.assertEqual(full[0], 'cap')

    def test_sampled_title_that_breaks_its_own_rule_is_a_code_bug(self):
        top = {**self.card, 'sort': 'top', 'min_votes': {'movie': 300, 'series': 150}, 'min_age_days': 180}   # Top Rated: 40-minute floor
        r = ag.af.card_rules('theme', top, 'movie', SPEC)
        short = ag.title_facts(det(6, 'Short', [80], runtime=10, kw=[10051]), 'movie')
        self.assertEqual(ag.classify_extra(short, 'movie', top, r, TODAY)[0], 'code bug')
        long = ag.title_facts(det(7, 'Long', [80], runtime=100, date='2020-01-01', kw=[10051]), 'movie')
        self.assertIsNone(ag.classify_extra(long, 'movie', top, r, TODAY))


class Measure(unittest.TestCase):
    def test_title_unknown_to_tmdb_is_a_gap_not_a_crash(self):
        card = {**CARDS['theme-heist'], 'media': ['movie']}   # the first run crashed on a Wikidata id TMDB answers 404 for

        def tmdb(path, **kw):
            raise RuntimeError('TMDB HTTPError 404 on ' + path)

        def sparql(q):
            return [{'id': '3', 'sl': '80'}] if 'SELECT ?id (MAX(?sl0)' in q else []
        row, gaps = ag.measure_cards('theme', [card], SPEC, lambda s: ['movie:1'], tmdb, sparql, TODAY, 20, 's')
        self.assertEqual([(g['side'], g['label']) for g in gaps if g['side'] != 'must_have'], [('recall', 'source limit')])
        self.assertEqual(row['unjudged'], 1)

    def test_wikidata_timeout_on_one_card_is_a_note_not_a_crash(self):
        card = CARDS['theme-heist']                        # the widened parent classes made the first widened run hit HTTP 504

        def sparql(q):
            raise RuntimeError('Wikidata HTTP 504')
        row, gaps = ag.measure_cards('theme', [card], SPEC, lambda s: ['movie:1'], lambda p, **k: det(1, 'x', [80], kw=[10051]), sparql, TODAY, 5, 's')
        self.assertEqual([g for g in gaps if g['side'] != 'must_have'], [])
        self.assertEqual(len(row['wd_failed']), 3)         # the movie truth, the series truth and the movie judge query

    def test_theme_has_no_precision_truth(self):
        card = CARDS['theme-heist']
        details = {1: det(1, 'Heist', [80], kw=[10051]), 2: det(2, 'No keyword', [80])}

        def tmdb(path, **kw):
            i = int(path.rsplit('/', 1)[1])
            return details.get(i) or det(i, f'Must-have {i}', [80])        # the real must-have ids of the card: released, absent

        def sparql(q):
            if 'SELECT ?id (MAX(?sl0)' in q:
                return [{'id': '1', 'sl': '90'}]
            return [{'id': '1', 'hit': '1', 'n': '2'}, {'id': '2', 'hit': '0', 'n': '2'}]
        row, gaps = ag.measure_cards('theme', [card], SPEC, lambda s: ['movie:1', 'movie:2'], tmdb, sparql, TODAY, 20, 's')
        self.assertIsNone(row['precision'])
        self.assertEqual((row['confirmed'], row['not_confirmed'], row['own_rule']), (1, 1, {'ok': 1, 'n': 2}))
        self.assertEqual([g['label'] for g in gaps if g['side'] == 'precision'], ['code bug'])     # movie 2 lacks the keyword
        n = len([e for e in build.load_hand_list('theme_must_haves')['theme-heist']])
        self.assertEqual((row['must_have']['found'], row['must_have']['total']), (0, n))           # none of them on the stub card
        self.assertTrue(all(g['label'] == 'code bug' for g in gaps if g['side'] == 'must_have'))

    def test_theme_recall_shows_what_our_list_filled(self):
        card = CARDS['theme-heist']                       # #117: recall is shown with and without our own lists
        corr = build.corrections(card, 'movie')[0]
        details = {corr: det(corr, 'Corrected', [80]), 1: det(1, 'Heist', [80], kw=[10051])}

        def tmdb(path, **kw):
            i = int(path.rsplit('/', 1)[1])
            return details.get(i) or det(i, f'Must-have {i}', [80])

        def sparql(q):
            return [{'id': '1', 'sl': '90'}, {'id': str(corr), 'sl': '80'}] if 'SELECT ?id (MAX(?sl0)' in q and 'P4947' in q else []
        row, gaps = ag.measure_cards('theme', [card], SPEC, lambda s: ['movie:1', f'movie:{corr}'], tmdb, sparql, TODAY, 20, 's')
        self.assertEqual((row['found'], row['truth'], row['recall']), (2, 2, 100.0))      # with our lists
        self.assertEqual((row['filled'], row['tmdb_found'], row['tmdb_recall']), (1, 1, 50.0))   # TMDB alone: only the keyworded one
        self.assertEqual(row['own_rule'], {'ok': 2, 'n': 2})                               # the corrected title is excused from the keyword rule
        self.assertEqual(row['corrections']['found'], 1)


if __name__ == '__main__':
    unittest.main()
