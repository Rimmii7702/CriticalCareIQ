"""Optional HBase REST aggregate sink. Never exports individual patient records."""
import argparse
import base64
import json
import re
from urllib.parse import quote, urlparse
from urllib.request import Request, urlopen
from pathlib import Path

def b64(value):
    return base64.b64encode(str(value).encode('utf-8')).decode('ascii')

def cells(report, run_id):
    if report.get('source')!='synthetic':
        raise ValueError('Only synthetic aggregate reports may be exported by this public demo sink.')
    if not re.fullmatch(r'[A-Za-z0-9_-]{1,64}',run_id): raise ValueError('Unsafe run ID')
    rows=[]
    for item in report['unit_utilization']:
        key=f'{run_id}|{item["careunit"]}'
        row={'key':b64(key),'Cell':[{'column':b64('m:'+name),'$':b64(item[name])} for name in ('stays','patients','icu_bed_days','mean_icu_days','prolonged_stays')]}
        rows.append((key,{'Row':[row]}))
    return rows

def publish(report,base,table,run_id):
    if not re.fullmatch(r'[A-Za-z0-9_-]+',table):raise ValueError('Invalid table name')
    u=urlparse(base)
    if u.scheme not in ('http','https') or not u.netloc:raise ValueError('Expected HTTP(S) HBase REST endpoint')
    for key,payload in cells(report,run_id):
        path=f'{base.rstrip("/")}/{quote(table,safe="")}/{quote(key,safe="")}'
        req=Request(path,data=json.dumps(payload).encode(),method='PUT',headers={'Content-Type':'application/json','Accept':'application/json'})
        with urlopen(req,timeout=15) as resp:
            if not 200<=resp.status<300: raise RuntimeError(f'HBase returned {resp.status}')
    return len(cells(report,run_id))

def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('--metrics',required=True); p.add_argument('--endpoint',required=True); p.add_argument('--table',default='criticalcareiq_units'); p.add_argument('--run-id',required=True); args=p.parse_args()
    report=json.loads(Path(args.metrics).read_text()); print(f'Upserted {publish(report,args.endpoint,args.table,args.run_id)} unit aggregates')
if __name__=='__main__':main()
