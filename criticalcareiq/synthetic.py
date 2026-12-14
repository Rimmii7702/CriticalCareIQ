"""Deterministic, fictional clinical records with deliberate signal and data defects."""
import csv
import json
import math
import random
from contextlib import ExitStack
from datetime import datetime, timedelta
from pathlib import Path
from .contracts import TABLES, VITALS, LABS, SEED

START = datetime(2150, 1, 1)
END = datetime(2152, 1, 1)

def generate(root, patients=1200, seed=SEED, vital_intervals=24):
    if patients < 1 or vital_intervals < 1:
        raise ValueError('patients and vital_intervals must be positive')
    root = Path(root)
    rng = random.Random(seed)
    counts = dict.fromkeys(TABLES, 0)
    aid, sid = 100000, 300000
    units = ['Medical ICU', 'Surgical ICU', 'Cardiac ICU']
    def sigmoid(x): return 1 / (1 + math.exp(-x))
    with ExitStack() as stack:
        writers = {}
        for table,(module,columns) in TABLES.items():
            path = root / module / f'{table}.csv'
            path.parent.mkdir(parents=True, exist_ok=True)
            writer = csv.writer(stack.enter_context(path.open('w', newline='', encoding='utf-8')))
            writer.writerow(columns)
            writers[table] = writer
        def row(table, *values):
            writers[table].writerow([v.strftime('%Y-%m-%d %H:%M:%S') if isinstance(v,datetime) else v for v in values])
            counts[table] += 1
        for subject in range(1, patients+1):
            age = rng.randint(18, 90)
            chronic = rng.gauss(0, 1) + (age-50)/65
            gender = rng.choice(['F','M'])
            t = START + timedelta(days=rng.randint(0,540),hours=rng.randint(0,23))
            death = None
            for visit in range(3):
                aid += 1
                severity = 0.65*chronic + rng.gauss(0,0.9)
                has_icu = visit == 0 or rng.random() < 0.45
                long_stay = rng.random() < sigmoid(-0.45+1.35*severity)
                hours = rng.uniform(76,170) if long_stay else rng.uniform(12,71)
                icu_in = t+timedelta(hours=2)
                icu_out = icu_in+timedelta(hours=hours)
                discharge = (icu_out if has_icu else t+timedelta(hours=12))+timedelta(hours=rng.uniform(8,48))
                died = rng.random() < sigmoid(-4+0.9*severity)
                if died: death = discharge
                row('admissions',subject,aid,t,discharge,int(died),'EW EMER.' if rng.random()<.8 else 'ELECTIVE')
                if has_icu:
                    sid += 1
                    row('icustays',subject,aid,sid,rng.choice(units),icu_in,icu_out)
                    for i in range(vital_intervals):
                        # Cover first 24 h, or until discharge if earlier.
                        at = icu_in+timedelta(hours=min(hours-0.01,23.9)*(i/vital_intervals))
                        values = {'hr':85+13*severity+rng.gauss(0,7),'sbp':122-12*severity+rng.gauss(0,8),'resp':18+4*severity+rng.gauss(0,3),'spo2':min(100,97-2*severity+rng.gauss(0,1.5)), 'temp':36.9+0.35*severity+rng.gauss(0,.25)}
                        for key,(item,accepted,lo,hi) in VITALS.items():
                            if rng.random()<.035: continue
                            val = round(max(lo,min(hi,values[key])),2)
                            unit = accepted[0]
                            if rng.random()<.002: val = 9999
                            if rng.random()<.002: unit='invalid'
                            stored = at+timedelta(minutes=rng.randint(0,45))
                            row('chartevents',subject,aid,sid,item,at,stored,val,unit)
                    for hour in (3,12,22):
                        if hour >= hours: continue
                        at=icu_in+timedelta(hours=hour)
                        values={'creatinine':max(.1,1.1+.37*severity+rng.gauss(0,.25)), 'lactate':max(.2,1.6+.7*severity+rng.gauss(0,.3)), 'wbc':max(.2,8+2.3*severity+rng.gauss(0,1.4)), 'glucose':max(40,105+13*severity+rng.gauss(0,9))}
                        for key,(item,accepted,lo,hi) in LABS.items():
                            if rng.random()<.12: continue
                            row('labevents',subject,aid,item,at,at+timedelta(minutes=rng.randint(10,75)),round(values[key],2),accepted[0])
                if died or visit == 2: break
                # Return probability depends on latent chronic disease and stay severity.
                if rng.random()<sigmoid(-.85+.85*chronic+.35*severity):
                    gap=rng.randint(1,30)
                elif rng.random()<.45:
                    gap=rng.randint(31,100)
                else: break
                t=discharge+timedelta(days=gap)
                if t>=END-timedelta(days=10): break
            row('patients',subject,gender,age,2150,death)
    manifest={'source':'synthetic','seed':seed,'patients':patients,'vital_intervals':vital_intervals,'observation_end':END.strftime('%Y-%m-%d %H:%M:%S'),'rows':counts,'warning':'Fictional data with deliberately simulated associations; not evidence of clinical performance.'}
    (root/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    return manifest
