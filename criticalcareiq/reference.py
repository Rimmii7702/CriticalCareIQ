"""Portable, tested SQLite execution of the same SQL used by Spark."""
import csv
import gzip
import json
import math
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from .contracts import TABLES
from .queries import silver_queries, gold_queries

def epoch(value):
    return int(datetime.fromisoformat(value).replace(tzinfo=timezone.utc).timestamp())

def convert(value, kind):
    if value is None or not value.strip(): return None
    try:
        if kind=='time': return epoch(value)
        if kind=='int': return int(value)
        if kind=='float':
            n=float(value)
            return n if math.isfinite(n) else None
        return value
    except (ValueError, OverflowError): return None

def source_file(root, module, name):
    for suffix in ('.csv','.csv.gz'):
        p=Path(root)/module/(name+suffix)
        if p.is_file(): return p
    raise FileNotFoundError(f'Missing {module}/{name}.csv[.gz] under {root}')

def import_tables(conn, root):
    for name,(module,fields) in TABLES.items():
        p=source_file(root,module,name)
        opener=gzip.open if p.suffix=='.gz' else open
        schema=', '.join(f'{col} '+{'int':'INTEGER','time':'INTEGER','float':'REAL','str':'TEXT'}[kind] for col,kind in fields.items())
        conn.execute(f'CREATE TABLE bronze_{name} ({schema})')
        with opener(p,'rt',encoding='utf-8',newline='') as fh:
            reader=csv.DictReader(fh)
            missing=set(fields)-set(reader.fieldnames or [])
            if missing: raise ValueError(f'{name} missing required columns: {sorted(missing)}')
            conn.executemany(f'INSERT INTO bronze_{name} VALUES ({",".join("?" for _ in fields)})', (tuple(convert(row[col],kind) for col,kind in fields.items()) for row in reader))
        key={'patients':'subject_id','admissions':'hadm_id','icustays':'stay_id'}.get(name)
        if key and conn.execute(f'SELECT 1 FROM bronze_{name} WHERE {key} IS NOT NULL GROUP BY {key} HAVING COUNT(*)>1 LIMIT 1').fetchone():
            raise ValueError(f'Duplicate primary key in {name}')
    conn.commit()

def transform(conn, observation_end=None):
    quality={}
    for name,query in silver_queries().items():
        conn.execute(f'CREATE TABLE {name} AS {query}')
        for col in {'patients':['subject_id'],'admissions':['hadm_id','subject_id'],'icustays':['stay_id','hadm_id'],'chartevents':['stay_id'],'labevents':['hadm_id']}[name]:
            conn.execute(f'CREATE INDEX idx_{name}_{col} ON {name}({col})')
        bronze=conn.execute(f'SELECT COUNT(*) FROM bronze_{name}').fetchone()[0]
        silver=conn.execute(f'SELECT COUNT(*) FROM {name}').fetchone()[0]
        quality[name]={'bronze':bronze,'silver':silver,'excluded':bronze-silver}
    for name,query in gold_queries(observation_end).items():
        conn.execute(f'CREATE TABLE {name} AS {query}')
    conn.commit()
    return quality

def records(conn, query):
    cur=conn.execute(query)
    cols=[d[0] for d in cur.description]
    return [dict(zip(cols,row)) for row in cur.fetchall()]

def run_reference(root, out, observation_end, source, seed=42):
    from .model_reference import train
    from .report import save_report
    out=Path(out); out.mkdir(parents=True,exist_ok=True)
    # Use a new file; never silently append to an earlier run.
    db=out/'warehouse.sqlite'
    if db.exists(): db.unlink()
    with sqlite3.connect(db) as conn:
        import_tables(conn,root)
        quality=transform(conn,observation_end)
        report={'engine':'sqlite/sklearn','source':source,'seed':seed,'quality':quality,'unit_utilization':records(conn,'SELECT * FROM unit_utilization ORDER BY careunit'),'admission_summary':records(conn,'SELECT * FROM admission_summary ORDER BY admission_type'),'models':{}}
        for task in ('prolonged_icu','readmission'):
            report['models'][task]=train(records(conn,f'SELECT * FROM {task} ORDER BY subject_id,hadm_id,stay_id'),task,out,seed)
    save_report(report,out)
    return report
