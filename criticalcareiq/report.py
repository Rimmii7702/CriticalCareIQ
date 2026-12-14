"""Offline static aggregate-only report. No external scripts or patient-level predictions."""
import html
import json
from pathlib import Path

def save_report(report,out):
    out=Path(out); out.mkdir(parents=True,exist_ok=True)
    (out/'metrics.json').write_text(json.dumps(report,indent=2,allow_nan=False)+'\n')
    esc=lambda x:html.escape(str(x))
    def table(rows):
        if not rows:return '<p>No records.</p>'
        keys=list(rows[0]); return '<div class="scroll"><table><thead><tr>'+''.join('<th>'+esc(k.replace('_',' ').title())+'</th>' for k in keys)+'</tr></thead><tbody>'+''.join('<tr>'+''.join('<td>'+esc(round(r[k],4) if isinstance(r[k],float) else r[k])+'</td>' for k in keys)+'</tr>' for r in rows)+'</tbody></table></div>'
    q=[{'table':k,**v} for k,v in report['quality'].items()]
    total=sum(r['bronze'] for r in q); stays=sum(r['stays'] for r in report['unit_utilization']); beddays=sum(r['icu_bed_days'] for r in report['unit_utilization'])
    sections=[]
    for task,m in report['models'].items():
        status=m['status']; body=table([{'split':s,**r} for s,r in m['split'].items()])
        if status=='trained':
            tests=[]
            for name,metric in [('Selected model',m['test']),('Prevalence baseline',m['prevalence_baseline'])]:
                tests.append({'model':name,**{k:v for k,v in metric.items() if k not in ('confusion',)}})
            body+=f'<p>Selected using validation precision-recall metric: <b>{esc(m["selected"])}</b></p>'+table(tests)+table([m['test']['confusion']])
            body+='<h3>Validation comparison</h3>'+table([{'model':n,**{k:v for k,v in r.items() if k!='confusion'}} for n,r in m['validation'].items()])
        else:body+='<p>'+esc(m['reason'])+'</p>'
        sections.append('<section><h2>'+esc(task.replace('_',' ').title())+'</h2>'+body+'</section>')
    bars=''.join(f'<div class="barlabel">{esc(r["careunit"])} <span>{esc(r["icu_bed_days"])} bed-days</span></div><div class="bar"><i style="width:{100*r["icu_bed_days"]/max(1,max(x["icu_bed_days"] for x in report["unit_utilization"])):.2f}%"></i></div>' for r in report['unit_utilization'])
    warning='Synthetic clinical data; performance reflects simulated associations only.' if report['source']=='synthetic' else 'Retrospective research only; recorded returns are not complete 30-day follow-up. Do not use for clinical decisions or publish restricted outputs.'
    content=f'''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>CriticalCareIQ | Run report</title><style>
    *{{box-sizing:border-box}}body{{margin:0;font:15px/1.6 system-ui,sans-serif;background:#eef3f7;color:#172e3d}}header{{background:#123445;color:white;padding:38px max(24px,calc((100vw - 1120px)/2))}}header h1{{font-size:36px;line-height:1.1;margin:0}}header p{{color:#c2dce3;margin:12px 0 0}}main{{max-width:1160px;margin:auto;padding:24px}}.notice{{background:#fff8dc;border-left:4px solid #b58724;padding:14px}}.stats{{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:12px;margin:20px 0}}.stat,section{{background:white;border:1px solid #d8e3eb;border-radius:12px;padding:20px;margin-bottom:16px}}.stat b{{display:block;font-size:29px;color:#176a75}}.stat small{{color:#536775}}h2{{margin:0 0 14px;font-size:21px}}h3{{font-size:16px}}.scroll{{overflow:auto}}table{{border-collapse:collapse;width:100%;font-size:13px}}td,th{{padding:9px 12px;text-align:left;border-bottom:1px solid #dce6ec;white-space:nowrap}}th{{background:#eaf2f5}}.barlabel{{display:flex;justify-content:space-between;margin-top:12px}}.bar{{height:12px;background:#e4ecee;border-radius:6px;overflow:hidden;margin-bottom:10px}}.bar i{{display:block;height:100%;background:#16828c}}footer{{padding:10px 0;color:#526873}} </style></head><body><header><h1>CriticalCareIQ</h1><p>Clinical data engineering &amp; retrospective analytics | {esc(report['engine'])} | {esc(report['source'])}</p></header><main><div class="notice">{esc(warning)}</div><div class="stats"><div class="stat"><small>Projected source rows</small><b>{total:,}</b></div><div class="stat"><small>Validated ICU stays</small><b>{stays:,}</b></div><div class="stat"><small>ICU bed-days</small><b>{beddays:,.1f}</b></div></div><section><h2>Data quality &amp; cohort filtering</h2>{table(q)}<p>Exclusions include deliberate projection to selected measurements, unsupported units, invalid values and cohort constraints.</p></section><section><h2>ICU resource utilization</h2>{bars}{table(report['unit_utilization'])}<p>Bed-days attributed to first care unit; not occupancy or unit capacity.</p></section><section><h2>Hospital admission patterns</h2>{table(report['admission_summary'])}</section>{''.join(sections)}<footer>Reproducible run | seed {esc(report['seed'])} | educational prototype, not a medical device.</footer></main></body></html>'''
    (out/'dashboard.html').write_text(content,encoding='utf-8')
