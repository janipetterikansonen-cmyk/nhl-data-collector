import io,json,unittest,zipfile,csv,tempfile
from pathlib import Path
from detector import *
from compare_cli import run
T0='2026-12-29T06:00:00+00:00';T1='2026-12-30T06:00:00+00:00'
URL='https://peter-tanner.com/moneypuck/downloads/shots_2026.zip'
GID=2026020445
def fixture(**kw):
    r=dict(game_id='20445',id='1',period='1',time='12',teamCode='MTL',shooterPlayerId='1',xCord='42',yCord='5',season='2026',homeTeamCode='MTL',awayTeamCode='TB',shotID='0',event='MISS',xGoal='.10',goal='0',shotType='WRIST')
    r.update(kw);return r
def blob(rows):
    names=sorted(REQ)+[f'field_{i}' for i in range(124-len(REQ))]
    f=io.StringIO();w=csv.DictWriter(f,fieldnames=names);w.writeheader();w.writerows(rows)
    b=io.BytesIO()
    with zipfile.ZipFile(b,'w') as z:z.writestr('shots_2026.csv',f.getvalue())
    return b.getvalue()
def receipt(b,t=T0,**kw):
    r=dict(sha256=sha(b),bytes=len(b),status=200,utc=t,url=URL);r.update(kw);return r
def version(rows,t=T0):
    b=blob(rows);return mp_version(b,receipt(b,t))
def delta(a,b):
    return mp_delta(version(a),version(b,T1))[GID]
def nhl(gid=GID,sog=(22,19),t=T0,kind='landing',**kw):
    p=dict(id=gid,gameType=2,gameState='OFF',periodDescriptor={'periodType':'REG'},homeTeam={'abbrev':'MTL','sog':sog[0]},awayTeam={'abbrev':'TBL','sog':sog[1]});p.update(kw);b=canonical(p)
    r=receipt(b,t,url=f'https://api-web.nhle.com/v1/gamecenter/{gid}/{kind}',game=gid,kind=kind)
    return b,r
class Tests(unittest.TestCase):
 def test_equal(self):self.assertEqual(delta([fixture()],[fixture()])['labels'],['NO_OBSERVED_MP_ROW_CHANGE'])
 def test_renumber(self):self.assertEqual(delta([fixture()],[fixture(shotID='99')])['counts'],{'shotid_only':1})
 def test_repeated_shot_id(self):self.assertEqual(version([fixture(),fixture(id='2')])['global_shot_id_repeats'],1)
 def test_ambiguous(self):
    with self.assertRaises(ValueError):version([fixture(),fixture(shotID='99')])
 def test_coordinate_conflict(self):self.assertEqual(delta([fixture()],[fixture(xCord='43',xGoal='.3')])['counts'],{'identity_conflict':1})
 def test_xg(self):
    d=delta([fixture()],[fixture(xGoal='.2')]);self.assertIn('REGULATION_PROVIDER_XG_VALUE_CHANGED',d['labels']);self.assertIsNone(d['corrected_xg'])
 def test_offsets(self):
    d=delta([fixture(),fixture(id='2',xGoal='.2')],[fixture(xGoal='.2'),fixture(id='2',xGoal='.1')])
    self.assertEqual(d['regulation_counts']['xg_value_changed'],2);self.assertEqual(d['before']['regulation_xg'],d['after']['regulation_xg'])
 def test_class(self):self.assertIn('PROVIDER_EVENT_CLASS_CHANGED',delta([fixture()],[fixture(event='SHOT')])['labels'])
 def test_ot(self):
    d=delta([fixture(period='4')],[fixture(period='4',xGoal='.2',event='SHOT')]);self.assertIn('OT_PROVIDER_XG_VALUE_CHANGED',d['labels']);self.assertNotIn('REGULATION_PROVIDER_XG_VALUE_CHANGED',d['labels']);self.assertEqual(d['after']['regulation_xg'],['0','0'])
 def test_missing_game(self):
    d=mp_delta(version([fixture()]),version([fixture(game_id='20447')],T1))[GID];self.assertIn('SOURCE_GAME_MISSING_ON_ONE_SIDE',d['labels']);self.assertIsNone(d['after'])
 def test_missing_identity(self):
    with self.assertRaises(ValueError):version([fixture(xCord='')])
 def test_invalid_xg(self):
    for x in ('NaN','1.1','-.1','Infinity'):
     with self.subTest(x=x),self.assertRaises(ValueError):version([fixture(xGoal=x)])
 def test_goal_class(self):
    with self.assertRaises(ValueError):version([fixture(goal='1')])
 def test_shootout_rejected(self):
    with self.assertRaises(ValueError):version([fixture(period='5')])
 def test_sha(self):
    b=blob([fixture()])
    with self.assertRaises(ValueError):mp_version(b,receipt(b,sha256='0'*64))
 def test_size(self):
    b=blob([fixture()])
    with self.assertRaises(ValueError):mp_version(b,receipt(b,bytes=0))
 def test_http(self):
    b=blob([fixture()])
    with self.assertRaises(ValueError):mp_version(b,receipt(b,status=403))
 def test_time(self):
    with self.assertRaises(ValueError):mp_delta(version([fixture()],T1),version([fixture()],T0))
 def test_same_time(self):
    with self.assertRaises(ValueError):mp_delta(version([fixture()]),version([fixture()]))
 def test_nhl_sog_change(self):
    u,r=nhl(sog=(23,19));v,s=nhl(t=T1);self.assertTrue(official_delta(nhl_payload(u,r),nhl_payload(v,s))['sog_changed'])
 def test_nhl_only_metadata(self):
    u,r=nhl();v,s=nhl(t=T1,metadata='changed');d=official_delta(nhl_payload(u,r),nhl_payload(v,s));self.assertTrue(d['semantic_payload_changed']);self.assertFalse(d['sog_changed'])
 def test_nhl_wrong_game(self):
    u,r=nhl();v,s=nhl(gid=2026020447,t=T1)
    with self.assertRaises(ValueError):official_delta(nhl_payload(u,r),nhl_payload(v,s))
 def test_nhl_wrong_state(self):
    u,r=nhl(gameState='LIVE')
    with self.assertRaises(ValueError):nhl_payload(u,r)
 def test_missing_evidence(self):
    d=decision(None,None);self.assertIn('RAW_MP_REVISION_UNAVAILABLE',d['labels']);self.assertIn('NHL_REVISION_UNAVAILABLE',d['labels']);self.assertFalse(d['production_approved'])
 def test_history_no_raw(self):
    d=decision(None,True,True,True);self.assertIn('HISTORICAL_AGGREGATE_EVIDENCE_NOT_RAW_ROW_PROOF',d['labels']);self.assertIsNone(d['corrected_xg'])
 def test_cli_mixed_sources(self):
    with tempfile.TemporaryDirectory() as t:
        p=Path(t);a=blob([fixture()]);b=blob([fixture(xGoal='.2')])
        for name,value,stamp in [('a',a,T0),('b',b,T1)]:
            (p/(name+'.zip')).write_bytes(value);(p/(name+'.json')).write_text(json.dumps(receipt(value,stamp)))
            q=p/name;q.mkdir();rs=[]
            for kind in ('landing','play-by-play'):
                bb,rr=nhl(t=stamp,kind=kind,sog=(23,19) if name=='a' or kind=='play-by-play' else (22,19));(q/f'{GID}-{kind}.json').write_bytes(bb);rs.append(rr)
            (q/'receipts.json').write_text(json.dumps(rs))
        r=run(p/'a.zip',p/'b.zip',p/'a.json',p/'b.json',p/'a',p/'b');g=r['games'][0]
        self.assertIn('REGULATION_PROVIDER_XG_VALUE_CHANGED',g['labels']);self.assertIn('OFFICIAL_ENDPOINT_DISAGREEMENT',g['labels']);self.assertEqual(r['new_accepted'],0)
 def test_real_regression(self):
    r=json.loads((Path(__file__).parent/'report.json').read_text())
    self.assertEqual(r['season_row_categories'],{'unchanged':51564,'shotid_only':506,'added':515});self.assertEqual((r['historical_comparisons'],r['historical_official_revision_games'],r['historical_official_revision_transitions'],r['historical_prior_gate_games']),(393,8,9,6))
    self.assertEqual((r['target_34_mp_unchanged'],r['control_7_mp_unchanged'],r['nine_latest_unchanged']),(34,7,9));self.assertEqual(r['new_accepted'],0);self.assertFalse(r['production_approved'])
if __name__=='__main__':unittest.main(verbosity=2)
