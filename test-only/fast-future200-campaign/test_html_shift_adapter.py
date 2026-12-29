import os,sys,pathlib,unittest,re,json,copy,tempfile,shutil
try:
 import html_shift_adapter as a
except ImportError:
 import adapter as a
P=pathlib.Path
ROOT=P(os.environ.get('ADAPTER_ROOT','fast_future200_stage12/local2'))
G=2026020152
class Tests(unittest.TestCase):
 def setUp(self):
  self.dir=ROOT/'source'/str(G);self.raw=(self.dir/'home.raw').read_bytes();self.p=json.loads((ROOT/str(G)/'pbp.json').read_bytes())
 def runparse(self,raw=None,p=None,side='home',g=G):
  return a.parse(self.raw if raw is None else raw,self.p if p is None else p,side,g,aliases=True)
 def test_control(self):self.assertEqual(len(self.runparse()[0]),336)
 def test_game(self):self.assertRaises(ValueError,self.runparse,g=2026020153)
 def test_side(self):self.assertRaises(ValueError,self.runparse,side='away')
 def test_date(self):self.assertRaises(ValueError,self.runparse,self.raw.replace(b'October 21, 2026',b'October 20, 2026'))
 def test_unknown_player(self):
  p=copy.deepcopy(self.p);p['rosterSpots']=[x for x in p['rosterSpots'] if x['playerId']!=8475722];self.assertRaises(ValueError,self.runparse,p=p)
 def test_number(self):
  self.assertRaises(ValueError,self.runparse,self.raw.replace(b'17 ZUCKER, JASON',b'99 ZUCKER, JASON'))
 def shift_row(self):
  rows=re.findall(rb'<tr[^>]*>.*?</tr>',self.raw,re.S|re.I)
  return next(r for r in rows if b'4:57 / 15:03' in r and b'5:36 / 14:24' in r)
 def test_missing_shift(self):self.assertRaises(ValueError,self.runparse,self.raw.replace(self.shift_row(),b'',1))
 def test_duplicate_shift(self):
  r=self.shift_row();self.assertRaises(ValueError,self.runparse,self.raw.replace(r,r+r,1))
 def test_clock(self):self.assertRaises(ValueError,self.runparse,self.raw.replace(b'4:57 / 15:03',b'4:58 / 15:03',1))
 def test_bad_period(self):
  r=self.shift_row();bad=re.sub(rb'(>)(1)(</td>)',rb'\g<1>4\3',r,count=1);self.assertNotEqual(bad,r);self.assertRaises(ValueError,self.runparse,self.raw.replace(r,bad,1))
 def test_extra_shifts(self):
  p=copy.deepcopy(self.p);p['plays'].append({'periodDescriptor':{'number':4}});self.assertRaises(ValueError,self.runparse,p=p)
 def test_receipt_corruption(self):
  with tempfile.TemporaryDirectory() as d:
   p=P(d);shutil.copytree(self.dir,p/'src');s=p/'src';(s/'home.raw').write_bytes(b'wrong')
   self.assertRaises(ValueError,a.verify,s,'home',a.urls(G,'control')['home'])
 def test_age(self):
  with tempfile.TemporaryDirectory() as d:
   p=P(d);shutil.copytree(self.dir,p/'src');s=p/'src';f=s/'home.receipt.json';r=json.loads(f.read_bytes());r['http_age']='901';f.write_text(json.dumps(r))
   self.assertIn('age/duplicate header',a.verify(s,'home',a.urls(G,'control')['home'])[2])
 def test_server_date(self):
  with tempfile.TemporaryDirectory() as d:
   p=P(d);shutil.copytree(self.dir,p/'src');s=p/'src';f=s/'home.receipt.json';r=json.loads(f.read_bytes());r['http_date']='Mon, 01 Jan 2001 00:00:00 GMT';f.write_text(json.dumps(r))
   self.assertIn('date/clock',a.verify(s,'home',a.urls(G,'control')['home'])[2])
 def test_wrong_alias(self):
  g=2026020154;dr=ROOT/'source'/str(g);raw=(dr/'home.raw').read_bytes();p=json.loads((ROOT/str(g)/'pbp.json').read_bytes())
  self.assertRaises(ValueError,a.parse,raw,p,'home',g,False)
  self.assertEqual(len(a.parse(raw,p,'home',g,True)[0]),371)
  p=copy.deepcopy(p);next(x for x in p['rosterSpots'] if x['playerId']==8478840)['playerId']=9999999
  self.assertRaises(ValueError,a.parse,raw,p,'home',g,True)
if __name__=='__main__':unittest.main(verbosity=2)
