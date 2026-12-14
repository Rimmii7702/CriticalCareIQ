"""CLI for the local and distributed pipelines."""
import argparse
import json
import time
from pathlib import Path
from .synthetic import generate
from .reference import epoch

def main(argv=None):
    p=argparse.ArgumentParser(prog='criticalcareiq',description='Research-only ICU analytics and clinical data engineering.')
    sub=p.add_subparsers(dest='command',required=True)
    g=sub.add_parser('generate'); g.add_argument('--output',default='data/synthetic'); g.add_argument('--patients',type=int,default=1200); g.add_argument('--seed',type=int,default=42); g.add_argument('--vital-intervals',type=int,default=24)
    r=sub.add_parser('run'); r.add_argument('--input',required=True); r.add_argument('--source',choices=['synthetic','mimic'],required=True); r.add_argument('--engine',choices=['reference','spark'],default='spark'); r.add_argument('--output',default='runs/local'); r.add_argument('--warehouse'); r.add_argument('--master',default='local[2]'); r.add_argument('--partitions',type=int,default=8); r.add_argument('--hive',action='store_true'); r.add_argument('--seed',type=int,default=42); r.add_argument('--observation-end',help='Required for remote synthetic sources; YYYY-MM-DD HH:MM:SS')
    args=p.parse_args(argv)
    if args.command=='generate': print(json.dumps(generate(args.output,args.patients,args.seed,args.vital_intervals),indent=2)); return
    end=None
    if args.source=='synthetic':
        end=args.observation_end
        if not end:
            manifest=Path(args.input)/'manifest.json'
            if not manifest.is_file(): p.error('Synthetic run requires its manifest or --observation-end')
            end=json.loads(manifest.read_text())['observation_end']
        end=epoch(end)
    elif args.observation_end: p.error('MIMIC dates are patient-shifted; do not specify a global observation end.')
    start=time.perf_counter()
    if args.engine=='reference':
        from .reference import run_reference
        report=run_reference(args.input,args.output,end,args.source,args.seed)
    else:
        from .spark_engine import run_spark
        warehouse=args.warehouse or str(Path(args.output,'warehouse').resolve())
        if '://' not in warehouse: warehouse=str(Path(warehouse).resolve())
        report=run_spark(args.input,warehouse,args.output,end,args.source,args.seed,args.master,args.hive,args.partitions)
    print(json.dumps({'engine':report['engine'],'source':report['source'],'rows':sum(v['bronze'] for v in report['quality'].values()),'models':{k:v['status'] for k,v in report['models'].items()},'elapsed_seconds':round(time.perf_counter()-start,2),'output':args.output},indent=2))

if __name__=='__main__': main()
