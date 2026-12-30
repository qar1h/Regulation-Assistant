import json,hashlib
from collections import Counter,OrderedDict
from pathlib import Path
R=Path('data/benchmark/s8b/r6-infra'); L=lambda p:json.load(open(p,encoding='utf-8'))
N=[f'N0{k}' for k in range(1,9)]
F={i:L(R/f'assessments/4B-R6-{i}.json') for i in N+['B01','B09']}
def fate(c):
    return 'shown' if c['shown'] else 'withheld'
def tab(ids):
    t={}
    for i in ids:
        for c in F[i]['claims']: t.setdefault(c['field'],Counter())[f"{c['correct']}_{fate(c)}"]+=1
    t['all']=sum(t.values(),Counter()); return {k:dict(sorted(v.items()),total=sum(v.values())) for k,v in t.items()}
cond=sum(1 for i in N for c in F[i]['claims'] if 'conditional' in str(c['fate']))
def musts(ids,side): return dict(Counter(m[side] for i in ids for m in F[i]['expectation']['must']))
full=lambda i:F[i]['expectation']['status_accepted'] and all(m['in_final_answer']=='met' for m in F[i]['expectation']['must']) and not any(m['in_final_answer'] for m in F[i]['expectation']['must_not']) and not any(c['shown'] and c['correct']=='incorrect' for c in F[i]['claims'])
primary=lambda i:all(m['in_final_answer']=='met' for m in F[i]['expectation']['must']) and not any(m['in_final_answer'] for m in F[i]['expectation']['must_not'])
top=lambda side,t:dict(Counter(F[i][side][t]['verdict'] for i in N))
T=('institution_scope','temporal_interpretation','relationship_interpretation','source_defect_handling','question_coverage')
side=lambda s:{'content':dict(Counter(F[i][s]['regulatory_correctness'] for i in N)),**{t:top(s,t) for t in T},'required_points':musts(N,'in_raw_model' if s=='raw_model' else 'in_final_answer'),'material_omissions':sum(len(F[i][s]['material_omissions']) for i in N)}
SW={ # statements the program added: (correct and of use, false or misleading), fixed sentences on collection and checks left out
 'N01':([],['no supported statement was found for the date','the supplied circulars do not support an answer','3 statements left out because the evidence does not support them (true of one of the three)']),
 'N02':(['the start date is assumed from the issue date'],['1 statement left out because the evidence does not support it (it was cut)']),
 'N03':([],['1 statement left out because the evidence does not support it (it was right and cut)']),
 'N04':([],['1 statement left out because the evidence does not support it (it was cut)']),
 'N05':([],['a rule that covers NBFCs in general is listed as not answered','the circular covers some institutions only in part or not at all, although the question names exactly the covered ones','1 statement left out because the evidence does not support it (it was cut)']),
 'N06':(['TAR-22 replaced TAR-10 on 1 June 2070','TAR-49 replaced TAR-22','TOC-38 consolidated TAR-22, not called a replacement','CSI-16 was withdrawn on 4 December 2072','no replacement of CSI-16 is shown, which does not mean that there is none'],['the date of the replacement is not established (two replacements, one of them dated)']),
 'N07':([],['1 statement left out because the evidence does not support it (it quoted the clause exactly and was cut)']),'N08':([],[])}
GAIN={'N01':'worse: the right ordinary deadline was withheld; one wrong claim was withheld for its content','N02':'better: by adding information (the open start date)','N03':'worse: the main figure was withheld','N04':'the same','N05':'the same error, and two needless lines were added','N06':'better: by adding information (the date of the withdrawal)','N07':'worse in information: the quoted print was withheld and the defect is not named; the refusal itself is right','N08':'the same; the source lines add the applicability sentence'}
C93={'N01':'not observable: every claim was withheld, so the status is not answered. The cause did show: the program wrote into the input that the asked group is not covered in general, and the model repeated it','N02':'hidden: the accepted status came from a false unanswered line, not from the open start date','N04':'did not occur: the model named both gaps. The misleading institution note stood in the input for both periods, not in the final answer','N05':'occurred as predicted (needless line on NBFCs in general). It also gives the accepted status, for the wrong reason','N07':'occurred: no claim shown, so the defect was not disclosed'}
cit=Counter(c['citation_support'] for i in N for c in F[i]['claims'] if c['field']=='claims')
cut=[f"{i} {c['field']} {c['n']}" for i in N for c in F[i]['claims'] if not c['shown'] and any(x['check']=='cut' for x in L(R/f'runs/4B-R6-{i}_checks.json')['items'][[ (y['field'],y['n']) for y in L(R/f'runs/4B-R6-{i}_checks.json')['items']].index((c['field'],c['n']))]['findings'])]
out=OrderedDict(record_id='s8b-r6-approval-b-assessment-1',made_on='2026-12-28',
 assessed_by='the development agent, which built r6 and had read the cases before; no person has checked it',
 what_these_cases_test='generation and answer construction from prepared evidence; not scope extraction, retrieval or end-to-end accuracy',
 no_combined_score=True,
 independent_cases=OrderedDict(cases=len(N),
  full_acceptance={'passed':[i for i in N if full(i)],'of':8},primary_expectation={'passed':[i for i in N if primary(i)],'of':8},
  status_accepted={'yes':[i for i in N if F[i]['expectation']['status_accepted']],'of':8,'accepted_for_the_wrong_reason':['N02','N05']},
  raw_output=side('raw_model'),final_answer=side('final_answer'),
  refusals={'appropriate':['N07'],'unnecessary':['N01'],'unnecessarily_partial':['N03'],'usefulness_failures':[i for i in N if F[i]['refusal']['usefulness_failure']]},
  generated_texts=tab(N),conditionally_retained=cond,
  withheld={'total':sum(1 for i in N for c in F[i]['claims'] if not c['shown']),'cut_at_the_length_limit':cut,'wrong_text_withheld_for_its_content':['N01 claims 2'],'right_text_withheld_for_an_internal_id_only':['N01 limits 2']},
  citations_of_claims={**cit,'of':sum(cit.values()),'invalid_or_invented_ids':0,'why_none':'the output format allows only the supplied ids'},
  unsupported_claims_shown=[f"{i} claims {c['n']}" for i in N for c in F[i]['claims'] if c['shown'] and c['field']=='claims' and c['semantic_support'] in('not_supported','contradicted')],
  statements_of_the_program={'correct':sum(len(v[0]) for v in SW.values()),'false_or_misleading':sum(len(v[1]) for v in SW.values()),'by_case':{k:{'correct':v[0],'false_or_misleading':v[1]} for k,v in SW.items()}},
  final_compared_with_raw=GAIN,c93=C93),
 cases={i:{'status':F[i]['final_answer']['status'],'status_accepted':F[i]['expectation']['status_accepted'],'raw':F[i]['raw_model']['regulatory_correctness'],'final':F[i]['final_answer']['regulatory_correctness'],'primary':primary(i),'full':full(i)} for i in N},
 known_regression_cases={'B01':{'status':'not_answered','expected':'partially_answered','raw':F['B01']['raw_model']['regulatory_correctness'],'final':F['B01']['final_answer']['regulatory_correctness'],'expectation_met':False,'declared_failure_occurred':False,'generated_texts':tab(['B01'])},'B09':'approval A: declared expectation met, content almost wholly by the program (assessments/4B-R6-B09.json, F48)'},
 forms={i:hashlib.sha256((R/f'assessments/4B-R6-{i}.json').read_bytes()).hexdigest() for i in N+['B01','B09']})
Path(R/'approval-b/assessment.json').write_text(json.dumps(out,ensure_ascii=False,indent=1)+'\n',encoding='utf-8',newline='\n')
print(json.dumps({k:v for k,v in out['independent_cases'].items() if k not in('statements_of_the_program','final_compared_with_raw','c93')},ensure_ascii=False,indent=0)); print(out['independent_cases']['statements_of_the_program']['correct'],out['independent_cases']['statements_of_the_program']['false_or_misleading']); print(json.dumps(out['cases'],indent=0),out['known_regression_cases'])
