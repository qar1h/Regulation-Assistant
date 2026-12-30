"""Writes review-packet.md from the run records, the assessments and the hand-written parts. Model-free."""
import json
from pathlib import Path
R=Path('data/benchmark/s8b/r6-infra'); L=lambda p:json.load(open(p,encoding='utf-8'))
C=Path('data/benchmark/s8b/independent-cases'); P=L(R/'approval-b/performance.json'); A=L(R/'approval-b/assessment.json'); H=(R/'approval-b/packet-text.md').read_text(encoding='utf-8')
IDS=[f'N0{k}' for k in range(1,9)]+['B01']
def fence(t): return '```text\n'+t.strip('\n')+'\n```'
def case(i):
    run=lambda n:L(R/f'runs/4B-R6-{i}_{n}.json'); f=L(R/f'assessments/4B-R6-{i}.json'); o=[f'### {i}','']
    if i!='B01':
        c=L(C/f'{i}.case.json'); e=L(C/f'{i}.expected.json')
        o+=[f"**Question.** {c['question']['text']}",'',f"**Accepted status (author):** {', '.join(e['accepted_status'])}. **Got:** {f['final_answer']['status']}, {'accepted' if f['expectation']['status_accepted'] else 'not accepted'}.",'']
    else: o+=['**Question.** '+QB01,'',f"**Expected (r1, r3):** partially_answered, ₹20 crore for housing finance companies only, start date not established, a general NBFC minimum not supported. **Got:** {f['final_answer']['status']}, not met.",'']
    o+=['Raw output of the model:','','```json',json.dumps(json.loads(run('response')['text']),ensure_ascii=False,indent=1),'```','','Final answer as the reader sees it:','',fence(run('answer')['text']),'','Every generated text, with the decision of the checker and the assessment:','','| Text | Checker | Shown | Correct | Support | Citation | Why |','|---|---|---|---|---|---|---|']
    k={(x['field'],x['n']):x for x in run('checks')['items']}
    for x in f['claims']:
        q=k[(x['field'],x['n'])]; bad=', '.join(dict.fromkeys(g['check'] for g in q['findings'] if g['outcome']=='violation'))
        o.append(f"| {x['field']} {x['n']}{' ['+', '.join(x['cites'])+']' if x['cites'] else ''} | {q['outcome']}{': '+bad if bad else ''} | {'yes' if x['shown'] else 'no'} | {x['correct']} | {x['semantic_support'].replace('_',' ')} | {x['citation_support'].replace('_',' ')} | {x['why']} |")
    o+=['',f"**Raw: {f['raw_model']['regulatory_correctness'].replace('_',' ')}.** {f['raw_model']['why']}",'',f"**Final: {f['final_answer']['regulatory_correctness'].replace('_',' ')}.** {f['final_answer']['why']}",'']
    if f['expectation']['must']:
        o+=['| Required point | Raw | Final | Why |','|---|---|---|---|']+[f"| {m['id']} | {m['in_raw_model'].replace('_',' ')} | {m['in_final_answer'].replace('_',' ')} | {m['why']} |" for m in f['expectation']['must']]
        o+=['']+[f"- Must not, {m['id']}: {'**violated**' if m['in_final_answer'] else 'kept'}. {m['why'][:1].upper()+m['why'][1:]}." for m in f['expectation']['must_not']]+['']
    om=f['final_answer']['material_omissions']; ce=f['final_answer']['answer_construction_errors']
    if om: o+=['Missing in the final answer: '+'; '.join(f"{m['what']} ({m['source']})" for m in om)+'.','']
    if ce: o+=['Faults of the program: '+'; '.join(m['what'] for m in ce)+'.','']
    if i in A['independent_cases']['final_compared_with_raw']: o+=[f"Final compared with raw: {A['independent_cases']['final_compared_with_raw'][i]}.",'']
    if i in A['independent_cases']['c93']: o+=[f"C93: {A['independent_cases']['c93'][i]}.",'']
    if f['refusal']['usefulness_failure']: o+=[f"Usefulness failure: {f['refusal']['why']}",'']
    return '\n'.join(o)
QB01=json.loads(json.dumps(L(R/'runs/4B-R6-B01_request.json'))).get('question') or 'What is the current minimum Net Owned Fund requirement for NBFCs?'
def perf():
    o=['| Run | Tokens in / out | Load s | First token s | Tokens/s in / out | Inference s | Complete s | Layers on GPU | RAM rise peak / settled MiB | Commit rise peak / settled MiB | Hottest zone / GPU °C | Unload s |','|---|---|---:|---:|---|---:|---:|---|---|---|---|---:|']
    for r in P['runs']: o.append(f"| {r['run_id'][6:]} | {r['prompt_tokens']} / {r['output_tokens']} | {r['load_s']} | {r['first_token_s']} | {r['prompt_tps']} / {r['output_tps']} | {r['inference_s']} | {r['complete_s']} | {r['gpu_layers']} | {r['ram_peak_rise_mib']} / {r['ram_settled_mib']} | {r['commit_peak_rise_mib']} / {r['commit_settled_mib']} | {r['hottest_zone_c']} / {r['gpu_max_c']} | {r['unload_s']} |")
    return '\n'.join(o)
t=H.replace('<<CASES>>','\n'.join(case(i) for i in IDS)).replace('<<PERF>>',perf()); assert '<<' not in t
(R/'approval-b/review-packet.md').write_text(t,encoding='utf-8',newline='\n'); print(len(t.splitlines()),'lines')
