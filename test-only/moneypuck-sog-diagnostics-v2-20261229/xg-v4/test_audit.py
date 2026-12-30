import json, pathlib, unittest
from copy import deepcopy
from audit import previous_matches, predecessor, exposed, D, IDS
P=pathlib.Path(__file__).parent
class Tests(unittest.TestCase):
    def setUp(self):
        self.p=dict(shotID='p',period='1',id='25',time='189',playerNumThatDidEvent='48',team='HOME',event='SHOT',xCord='-77',yCord='18')
        self.c=dict(shotID='c',period='1',id='26',time='225',timeSinceLastEvent='36',playerNumThatDidLastEvent='48',lastEventTeam='HOME',lastEventCategory='SHOT',lastEventxCord='-77',lastEventyCord='18')
        self.links={'p':{'uid':102},'c':{'uid':106}}
        self.report=json.loads((P/'report.json').read_text())
    def match(self):return predecessor(self.c,[self.p],self.links,{106:102})
    def test_exact(self):self.assertEqual(self.match(),'p')
    def test_wrong_period(self):self.p['period']='2';self.assertIsNone(self.match())
    def test_wrong_time(self):self.p['time']='190';self.assertIsNone(self.match())
    def test_wrong_player(self):self.p['playerNumThatDidEvent']='49';self.assertIsNone(self.match())
    def test_wrong_team(self):self.p['team']='AWAY';self.assertIsNone(self.match())
    def test_wrong_event(self):self.p['event']='MISS';self.assertIsNone(self.match())
    def test_wrong_x(self):self.p['xCord']='-78';self.assertIsNone(self.match())
    def test_wrong_y(self):self.p['yCord']='17';self.assertIsNone(self.match())
    def test_wrong_order(self):self.p['id']='26';self.assertIsNone(self.match())
    def test_nhl_intervening_event(self):self.assertIsNone(predecessor(self.c,[self.p],self.links,{106:103}))
    def test_ambiguous(self):self.assertIsNone(predecessor(self.c,[self.p,{**self.p,'shotID':'q'}],self.links,{106:102}))
    def test_unmatched(self):self.assertIsNone(predecessor(self.c,[self.p],{'c':self.links['c']},{106:102}))
    def test_missing_field(self):del self.p['xCord'];self.assertIsNone(self.match())
    def test_no_mutation(self):before=deepcopy((self.p,self.c,self.links));self.match();self.assertEqual(before,(self.p,self.c,self.links))
    def test_exposure_union(self):
        self.assertEqual(exposed([({'uid':'a','xg':D('.5')},{}),({'uid':'b','xg':D('.1')},{})],{'a'}|{'a'}),'0.5')
    def test_real_cohort(self):
        r=self.report;self.assertEqual({g['game'] for g in r['games']},IDS);self.assertEqual(r['reg_exact_pairs'],742)
        self.assertEqual(r['class_counts'],{'SHOT->MISS':3,'MISS->SHOT':10});self.assertEqual(r['successors'],2);self.assertEqual(r['type_gaps'],8)
        self.assertEqual(r['exposed_unique_rows'],23);self.assertEqual(r['totals']['exposed_original_xg'],'1.75654')
    def test_ot_separation(self):
        g=[g for g in self.report['games'] if g['overtime']['nhl_only']]
        self.assertEqual([(x['game'],x['overtime']['nhl_only'][0]['uid']) for x in g],[(2026020447,1431),(2026020542,259)])
        self.assertTrue(all(not x['overtime']['included_in_regulation_xg'] for x in self.report['games']))
    def test_hold(self):
        r=self.report;self.assertEqual(r['full_sog_target_matches'],7);self.assertEqual(r['new_accepted'],0);self.assertEqual(r['odds_papi_credits'],0)
        self.assertTrue(all(g['status']=='HOLD' and g['candidate_correction_xg'] is None and not g['production_approved'] and g['relabel_only_xg_delta']=='0' for g in r['games']))
    def test_baseline(self):
        self.assertEqual(self.report['baseline_195_equal'],195);self.assertEqual(self.report['actual_archived_xg_exact'],160)
if __name__=='__main__':unittest.main(verbosity=2)
