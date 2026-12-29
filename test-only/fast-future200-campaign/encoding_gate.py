"""Non-mutating, research-only reversible encoding comparison. Not an acceptance rule."""
import pathlib as pl,json,collections,sys
P=pl.Path
DISPLAY={'players_on','players_off','description'}
def require(ok,msg):
    if not ok: raise ValueError(msg)
def read(p):return json.loads(p.read_bytes())
def name_map(pbp,shift):
    roster={}
    for x in pbp['rosterSpots']:
        i=x['playerId'];require(i not in roster,'duplicate roster ID')
        roster[i]=(x['teamId'],x['firstName']['default']+' '+x['lastName']['default'])
    source=collections.defaultdict(set)
    for x in shift['data']:
        if x['typeCode']!=517:continue
        i=x['playerId'];require(i in roster and x['teamId']==roster[i][0],'shift player/team identity')
        source[i].add(x['firstName']+' '+x['lastName'])
    require(all(len(s)==1 for s in source.values()),'ambiguous source names')
    return roster,{i:next(iter(v)) for i,v in source.items()}
def reversible(left,right):
    if left==right:return None
    enc=[]
    for codec in ('latin-1','cp1252'):
        try:
            if left.encode(codec).decode('utf-8')==right and right.encode('utf-8').decode(codec)==left:enc.append(codec)
        except (UnicodeDecodeError,UnicodeEncodeError):pass
    return enc if enc else None
def tokens(s,ids):
    require(isinstance(s,str) and isinstance(ids,str),'non-text display or ID list')
    if s=='None':
        require(ids=='0','empty name/ID mismatch');return [],[]
    a=s.split(', ');b=ids.split(', ')
    require(len(a)==len(b) and all(t.isdigit() and int(t)>0 for t in b) and len(b)==len(set(b)),'name/ID cardinality or duplicate')
    return a,list(map(int,b))
def encoding_compare(left,right,pbp,shift):
    out={'scope':'TEST_ONLY_ENCODING_CANDIDATE','strict_raw_exact':left==right,'status':'HOLD','changed_rows':0,'changed_fields':{},'aliases':[],'violations':[]}
    try:
        roster,source=name_map(pbp,shift)
        require(len(left)==len(right),'row count')
        changed=collections.Counter();accepted={};violations=[]
        for idx,(a,b) in enumerate(zip(left,right)):
            if a==b:continue
            out['changed_rows']+=1
            require(set(a)==set(b),'raw schema mismatch')
            different={k for k in a if a[k]!=b[k]}
            changed.update(different)
            if not (a['event_type']==b['event_type']=='CHANGE' and different<=DISPLAY):
                violations.append({'row':idx,'reason':'non-display field or non-CHANGE','fields':sorted(different)});continue
            try:
                # The description is independently reconstructed from the two ordered lists, not globally replaced.
                for row in (a,b):
                    require(row['description']==f"ON: {row['players_on']}; OFF: {row['players_off']}",'description not exact reconstruction')
                for side in ('on','off'):
                    k='players_'+side;idk='ids_'+side
                    l,li=tokens(a[k],a[idk]);r,ri=tokens(b[k],b[idk]);require(li==ri,'changed player IDs')
                    for x,y,i in zip(l,r,li):
                        if x==y:continue
                        require(i in roster and i in source and source[i]==x and roster[i][1]==y,'display name not bound to exact source and roster ID')
                        codecs=reversible(x,y)
                        if not codecs:
                            violations.append({'row':idx,'field':k,'playerId':i,'left':x,'right':y,'reason':'not reversible UTF-8 misdecoding'})
                        else:accepted[i]={'playerId':i,'archived':x,'roster':y,'roundtrip_codecs':codecs}
            except Exception as e:violations.append({'row':idx,'reason':str(e)})
        out['changed_fields']=dict(changed);out['aliases']=[accepted[i] for i in sorted(accepted)];out['violations']=violations;out['status']='CONTROL_DISPLAY_ENCODING_EXPLAINED' if not violations else 'HOLD'
        if out['strict_raw_exact']:out['status']='CONTROL_RAW_EXACT'
    except Exception as e:out['violations'].append({'reason':str(e)})
    return out
def one(root,g):
    d=root/str(g);a=root/'replay'/f'{g}-archived-json';b=root/'replay'/f'{g}-html-derived'
    ar,br,old=map(read,[a/'fast-raw.json',b/'fast-raw.json',d/'fast-raw.json'])
    at,bt,tr=map(read,[a/'direct-lineage.json',b/'direct-lineage.json',d/'direct-lineage.json'])
    ae,be,er=map(read,[a/'fast-events.json',b/'fast-events.json',d/'fast-events.json'])
    af,bf=map(read,[a/'features.json',b/'features.json'])
    # Snapshot-verification and all original replay evidence retained. Exact structural and numeric equality, not tolerance.
    out=encoding_compare(ar,br,read(d/'pbp.json'),read(d/'fast-shift-source.json'))
    out.update(id=g,baseline_raw_exact=ar==old,baseline_lineage_exact=at==tr,baseline_events_exact=ae==er,html_lineage_exact=at==bt,html_features_exact=af==bf,html_events_exact=ae==be,events=len(ae),change_rows=sum(r['event_type']=='CHANGE' for r in ar),max_abs_xg_error=max(abs(x['xg_recalculated']-y['xg_recalculated']) for x,y in zip(ae,be)) if len(ae)==len(be) and len(ae)>0 else None)
    if not all(out[k] for k in ('baseline_raw_exact','baseline_lineage_exact','baseline_events_exact','html_lineage_exact','html_features_exact','html_events_exact')):out['status']='HOLD'
    out['original_raw_gate']='PASS' if out['strict_raw_exact'] and out['status']=='CONTROL_RAW_EXACT' else 'HOLD'
    return out
if __name__=='__main__':
    root=P(sys.argv[1]);out={'scope':'TEST_ONLY_ENCODING_CANDIDATE','production_approved':False,'original_gate_unchanged':True,'accepted_new_snapshots':0,'games':[]}
    for v in sys.argv[2:]:
        g=int(v)
        try:out['games'].append(one(root,g))
        except Exception as e:out['games'].append({'id':g,'status':'HOLD','error':str(e)})
    print(json.dumps(out,ensure_ascii=False,indent=2,sort_keys=True))
