import json,sys
C={}
for n in ('chunks.jsonl','live_chunks.jsonl'):
    for l in open('data/parsed/'+n,encoding='utf-8'):
        c=json.loads(l); C[c['chunk_id']]=c
for a in sys.argv[1:]:
    k,_,r=a.partition('@'); c=C[k]; s,e=(map(int,r.split('-')) if r else (0,99999))
    print('\n=====',k,c['clause_ref'],'part',c.get('part_index'),'/',c.get('n_parts'),'ov',c.get('overlap_chars'),c['effective_from'],c['effective_from_status'],'len',len(c['text']),'\n',' '.join(c['text'][s:e].split()))
