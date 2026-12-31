"""TEST_ONLY: shot-type vocabulary audit and evidence support, never score or modify inputs."""
import argparse,csv,io,json,sys,tempfile,zipfile
from pathlib import Path
from decimal import Decimal as D
from collections import Counter,defaultdict
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/('xg-v19' if (HERE.parent/'xg-v19').exists() else 'v19')))
from context_audit import game_rows,DIFF,NINE
from sidecar import history,unpack_new,seal,ORIGINAL,NEW
from compare import fresh
from audit41 import classify,match,nhl_events,dec
from residual import audit_residual
from detector import require,sha,temporal,mp_row,checked_bytes
from feature_audit import TYPES
V19='60b17563beaa332b5fdefedf85a2d013f08cee4c9b33fb4a033e10d1814879ce'
V14='56f50d2c35d033033cd0326f2447c9a59eab869b04010232312e3adfea69dd56'
SPECIAL={'bat','poke','between-legs'}
# Observed published candidate feature families from official public model
# description, not the actual trained model's complete feature vector.
STATIC=('arenaAdjustedShotDistance','arenaAdjustedXCord','arenaAdjustedYCord','arenaAdjustedXCordABS','arenaAdjustedYCordAbs','shotDistance','shotAngle','shotAngleAdjusted','xCordAdjusted','yCordAdjusted','shotType','lastEventCategory','lastEventTeam','lastEventxCord','lastEventyCord','lastEventxCord_adjusted','lastEventyCord_adjusted','timeSinceLastEvent','distanceFromLastEvent','speedFromLastEvent','lastEventShotDistance','lastEventShotAngle','shotRebound','shotAnglePlusRebound','shotAnglePlusReboundSpeed','shotAngleReboundRoyalRoad','shotRush','offWing','shooterLeftRight','homeSkatersOnIce','awaySkatersOnIce','homeEmptyNet','awayEmptyNet','shotOnEmptyNet','isHomeTeam','shooterTimeOnIce','shooterTimeOnIceSinceFaceoff','timeSinceFaceoff')
def exact_features(fields):
    return tuple(sorted(set(STATIC)|{k for k in fields if k.startswith(('shootingTeam','defendingTeam')) and 'TimeOnIce' in k}))

def coarse_key(r):
    # Explicitly lossy density check; not a model or estimator. No current
    # shot outcome, goal, player identity, goalie identity, or xGoal used.
    home=r['team']=='HOME'
    if r['team'] not in ('HOME','AWAY'):raise ValueError('relative team')
    s,d=('home','away') if home else ('away','home')
    prev='SAME' if r['lastEventTeam']==r['team'] else 'OPP' if r['lastEventTeam'] in ('HOME','AWAY') else 'UNKNOWN'
    def binv(v,h):return int(abs(D(v))//D(h))
    return (binv(r['arenaAdjustedShotDistance'],10),binv(r['shotAngle'],15),r[s+'SkatersOnIce'],r[d+'SkatersOnIce'],r['shotOnEmptyNet'],r['offWing'],
            r['shotType'],r['lastEventCategory'],prev,binv(r['timeSinceLastEvent'],3),binv(r['distanceFromLastEvent'],20),r['shotRebound'])

def type_entry(counter,typ,mp,scope):
    counter[(scope,typ if typ is not None else '<missing>',mp if mp else '<blank>')]+=1
def counts_matrix(counter,scope):
    result=defaultdict(dict)
    for (s,n,m),v in sorted(counter.items()):
        if s==scope:result[n][m]=v
    return dict(result)
def donor_index(root,receipt,co,targets):
    raw=checked_bytes((root/'shots_2026.zip').read_bytes(),receipt)
    vocab=Counter();reg_vocab=Counter();vocab_games=defaultdict(set);blank_prob=[];donors=0;donor_games=set();support={}
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        with z.open(z.namelist()[0]) as f:
            reader=csv.DictReader(io.TextIOWrapper(f,encoding='utf-8-sig'));fields=exact_features(reader.fieldnames)
            require(set(fields)<=set(reader.fieldnames),'FEATURE_SCHEMA')
            for t in targets:
                r=t['raw'];hyp=dict(r,lastEventCategory=t['candidate_previous_category'])
                support[t['key']]=dict(before_exact=tuple(r[k] for k in fields),after_exact=tuple(hyp[k] for k in fields),before_coarse=coarse_key(r),after_coarse=coarse_key(hyp),counts=Counter(),games=defaultdict(set))
            for r in reader:
                g=int(r['game_id']);g=g+int(r['season'])*1000000 if g<1000000 else g
                typ=r['shotType'];vocab[typ]+=1;vocab_games[typ].add(g)
                if typ=='':blank_prob.append(D(r['xGoal']))
                if int(r['period'])>3:continue
                reg_vocab[typ]+=1
                if g in co:continue
                donors+=1;donor_games.add(g);exact=tuple(r[k] for k in fields);coarse=coarse_key(r)
                for t in support.values():
                    for k,v in (('before_exact',exact),('after_exact',exact),('before_coarse',coarse),('after_coarse',coarse)):
                        if t[k]==v:t['counts'][k]+=1;t['games'][k].add(g)
    require(len(fields)>40 and all(v.is_finite() and 0<=v<=1 for v in blank_prob),'VOCAB_XG_DOMAIN')
    return dict(all_season_shot_type_counts=dict(vocab),all_season_reg_shot_type_counts=dict(reg_vocab),all_season_games_with_type={k:len(v) for k,v in vocab_games.items()},
                all_blank_rows_with_published_valid_xg=len(blank_prob),all_blank_published_xg_sum=dec(sum(blank_prob,D(0))),donor_reg_rows_excluding_all_41=donors,donor_distinct_games=len(donor_games),
                observed_exact_candidate_fields=list(fields),support={k:{n:dict(rows=v['counts'][n],distinct_games=len(v['games'][n])) for n in ('before_exact','after_exact','before_coarse','after_coarse')} for k,v in support.items()})

def run(old,artifact,new,sidecar,v19):
    sb=sidecar.read_bytes();vb=v19.read_bytes();require(sha(sb)==V14 and sha(vb)==V19,'PRIOR_PIN')
    prior={r['game']:r for r in json.loads(sb)['items']};previous={r['game']:r for r in json.loads(vb)['items']};co,refs=history(old,artifact)
    require(set(prior)==set(previous)==set(co),'COHORT')
    cross=Counter();items=[];targets=[];special_examples=[]
    with tempfile.TemporaryDirectory(prefix='mp-v20-readonly-') as td:
        root=Path(td);unpack_new(new,root);version,raw,src=fresh(root,co)
        require(set(raw)==set(co) and set(src)=={(g,k) for g in co for k in ('landing','play-by-play')},'SOURCE_SCOPE')
        for g,c in sorted(co.items()):
            l,p=src[g,'landing'],src[g,'play-by-play']
            for r in (version['receipt'],l['receipt'],p['receipt']):temporal(refs[g]['archived_fetched_at_utc'],r['utc'])
            mp=version['games'][g];d=classify(raw[g],mp,l,p);nhl,_=nhl_events(p);m=match(mp,nhl);res,blocks=audit_residual(mp,nhl,m,p['payload']['plays'])
            verified=seal(g,c,refs[g],d,m,res,blocks,version['receipt'],(l,p));require(verified==prior[g] and verified['diagnostic_sha256']==previous[g]['diagnostic_sha256'],'V14_V19_BIND')
            by={e['eventId']:e for e in p['payload']['plays']};game_types=Counter()
            for pair in m['pairs']:
                if pair['mode']!='EXACT_UNIQUE_PHYSICAL' or pair['right_class']=='BLOCK':continue
                r=raw[g][pair['left']];n=by[pair['right']]['details'].get('shotType');mt=r['shotType'];period=pair['period']
                if period<=3:
                    type_entry(cross,n,mt,'REG_41');type_entry(cross,n,mt,'REG_'+c)
                    if g in NINE:type_entry(cross,n,mt,'REG_NINE')
                else:type_entry(cross,n,mt,'OT_41')
                if period<=3 and (not mt or n in SPECIAL):
                    game_types[(n or '<missing>',mt or '<blank>')]+=1
                    special_examples.append(dict(game=g,mp_id=pair['left'],nhl_id=pair['right'],nhl_type=n,mp_type=mt,team=pair['team'],published_xg=dec(mp[pair['left']]['xg']),cohort=c))
            if g in NINE:
                rows,nonexact=game_rows(g,raw[g],mp,m,d,p);require(nonexact==0,'NINE_EXACT_COVERAGE')
                relevant=[r for r in rows if r['shot_type_state']!='AGREE' or r['context_state']==DIFF or 'unresolved_immediate_evidence' in r or r['observed_outcome_class_difference']]
                prevrows={r['mp_id']:r for r in previous[g]['flagged_or_context_hypothesis_rows']}
                require({r['mp_id']:r for r in relevant}==prevrows,'V19_REPLAY')
                out=[]
                for r in relevant:
                    i=r['mp_id'];rawrow=raw[g][i]
                    if r['context_state']==DIFF:
                        k=f'{g}:{i}';targets.append(dict(key=k,raw=rawrow,candidate_previous_category=r['official_previous_class']))
                        action='PREDECESSOR_CATEGORY_CANDIDATE_ONLY';candidate=dict(field='lastEventCategory',published=rawrow['lastEventCategory'],nhl=r['official_previous_class'])
                    elif r['shot_type_state']!='AGREE':
                        action='UNSUPPORTED_NHL_TYPE_IN_OBSERVED_MP_VOCABULARY';candidate=dict(field='shotType',published=rawrow['shotType'],nhl=r['nhl_shot_type'],mp_encoding=None)
                    elif 'unresolved_immediate_evidence' in r:action='PREDECESSOR_IDENTITY_UNVERIFIED';candidate=None
                    else:action='OUTCOME_LABEL_ONLY_IN_REVIEWED_FIELDS';candidate=None
                    out.append(dict(mp_id=i,nhl_id=r['nhl_id'],team=r['team'],published_xg=r['published_xg'],technical_route=action,candidate_field_evidence=candidate,corrected_xg=None,eligible_for_production=False))
                items.append(dict(game=g,diagnostic_sha256=verified['diagnostic_sha256'],rows=out,corrected_xg=None,eligible_for_production=False))
        v=donor_index(root,version['receipt'],co,targets)
    matrices={s:counts_matrix(cross,s) for s in ('REG_41','REG_original_rejected','REG_recent_verified_control','REG_NINE','OT_41')}
    special={k:matrices['REG_41'].get(k,{}) for k in sorted(SPECIAL)}
    require(len(items)==9 and len(targets)==2,'NINE_SCOPE')
    route_counts=Counter(r['technical_route'] for i in items for r in i['rows'])
    return dict(schema='NHL-MP-TYPE-ENCODING-AND-REPAIR-FEASIBILITY-TEST-ONLY-v1',scope='TEST_ONLY',v14_sha256=V14,v19_sha256=V19,source_fresh_archive_sha256=NEW,
                source_original_artifact_sha256=ORIGINAL,v14_replay_count=41,official_documentation=dict(method_url='https://www.moneypuck.com/about.htm',data_url='https://moneypuck.com/data.htm',model_rebuilt_for='2026-2027',model_type='gradient boosting',shot_type_and_preceding_event_documented=True,exact_trained_model_and_preprocessing_available_in_reviewed_sources=False,data_dictionary_accessible_in_review=False),
                observed_vocabulary=v,exact_shot_type_cross_tab=matrices,observed_special_type_41_reg=special,blank_or_special_event_examples=special_examples,nine_route_counts=dict(route_counts),nine=items,corrected_xg=None,new_accepted=0,production_approved=False,new_primary_shot_data_requests=0,public_documentation_lookup=True,odds_papi_credits=0)

if __name__=='__main__':
    p=argparse.ArgumentParser()
    for arg in ('old','artifact','new','sidecar','v19','out'):p.add_argument('--'+arg,type=Path,required=True)
    a=p.parse_args();require(a.out.name.endswith('_TEST_ONLY.json') and not {'data','.github'}&set(a.out.resolve().parts),'OUTPUT_NOT_TEST_ONLY')
    r=run(a.old,a.artifact,a.new,a.sidecar,a.v19)
    with a.out.open('x') as f:json.dump(r,f,indent=2,allow_nan=False);f.write('\n')
    print(json.dumps({k:r[k] for k in ('observed_vocabulary','observed_special_type_41_reg','exact_shot_type_cross_tab','nine_route_counts')},indent=2))
