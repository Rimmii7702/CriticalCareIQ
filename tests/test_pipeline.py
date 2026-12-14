import csv
import json
import sqlite3
from datetime import datetime
from pathlib import Path
import pytest
from criticalcareiq.contracts import split_for, FEATURES, TABLES, DAY
from criticalcareiq.reference import import_tables, transform, epoch, records, run_reference, convert
from criticalcareiq.synthetic import generate
from criticalcareiq.hbase import cells, b64
from criticalcareiq.model_reference import binary_metrics, choose_threshold
from criticalcareiq.queries import gold_queries

def write_table(root,name,rows):
    module,fields=TABLES[name]; p=root/module/f'{name}.csv'; p.parent.mkdir(exist_ok=True,parents=True)
    with p.open('w',newline='') as f:
        w=csv.writer(f);w.writerow(fields);w.writerows(rows)

@pytest.fixture
def cohort(tmp_path):
    # 1: prolonged and readmitted exactly 30 days after discharge. 2: short ICU excluded.
    # 3: prolonged, died during follow-up before next admission -> readmission excluded.
    # 4: prolonged, right censored by observation end. 5: 72h exact (negative).
    p=[[1,'F',50,2150,None],[2,'M',60,2150,None],[3,'F',70,2150,'2150-01-10 00:00:00'],[4,'M',40,2150,None],[5,'F',55,2150,None]]
    a=[[1,11,'2150-01-01 00:00:00','2150-01-06 00:00:00',0,'EMERGENCY'],[1,12,'2150-02-05 00:00:00','2150-02-07 00:00:00',0,'EMERGENCY'],[2,21,'2150-01-01 00:00:00','2150-01-02 00:00:00',0,'EMERGENCY'],[3,31,'2150-01-01 00:00:00','2150-01-06 00:00:00',0,'EMERGENCY'],[4,41,'2150-03-01 00:00:00','2150-03-06 00:00:00',0,'EMERGENCY'],[5,51,'2150-01-01 00:00:00','2150-01-05 00:00:00',0,'EMERGENCY']]
    i=[[1,11,111,'MICU','2150-01-01 01:00:00','2150-01-05 01:00:00'],[2,21,211,'MICU','2150-01-01 01:00:00','2150-01-01 20:00:00'],[3,31,311,'MICU','2150-01-01 01:00:00','2150-01-05 01:00:00'],[4,41,411,'SICU','2150-03-01 01:00:00','2150-03-05 01:00:00'],[5,51,511,'SICU','2150-01-01 01:00:00','2150-01-04 01:00:00']]
    c=[]
    for when,stored,val,unit in [('2150-01-01 02:00:00','2150-01-01 02:15:00',80,'bpm'),('2150-01-01 03:00:00','2150-01-01 03:15:00',100,'bpm'),('2150-01-01 04:00:00','2150-01-02 02:00:00',200,'bpm'),('2150-01-02 01:00:00','2150-01-02 01:00:00',210,'bpm'),('2150-01-01 06:00:00','2150-01-01 06:00:00',9999,'bpm'),('2150-01-01 07:00:00','2150-01-01 07:00:00',90,'wrong')]: c.append([1,11,111,220045,when,stored,val,unit])
    c.append([999,11,111,220045,'2150-01-01 02:00:00','2150-01-01 02:00:00',150,'bpm'])
    labs=[[1,11,50912,'2150-01-01 02:00:00','2150-01-01 02:15:00',1.0,'mg/dL'],[1,11,50912,'2150-01-01 04:00:00','2150-01-01 04:15:00',2.0,'mg/dL'],[1,11,50912,'2150-01-01 05:00:00','2150-01-02 03:00:00',20,'mg/dL']]
    for table,rows in [('patients',p),('admissions',a),('icustays',i),('chartevents',c),('labevents',labs)]:write_table(tmp_path,table,rows)
    con=sqlite3.connect(':memory:');import_tables(con,tmp_path);quality=transform(con,epoch('2150-03-20 00:00:00'));yield con,quality;con.close()

def test_icu_landmark(cohort):
    c,_=cohort; assert dict(c.execute('SELECT stay_id,label FROM prolonged_icu'))=={111:1,311:1,411:1,511:0}

def test_no_late_events_no_join_fanout(cohort):
    c,_=cohort; assert c.execute('SELECT hr_mean,hr_n,creatinine_mean,creatinine_n FROM prolonged_icu WHERE stay_id=111').fetchone()==(90,2,1.5,2)

def test_missing_features(cohort):
    c,_=cohort; assert c.execute('SELECT hr_mean,hr_n FROM prolonged_icu WHERE stay_id=311').fetchone()==(None,0)

def test_readmission_death_censoring_and_non_icu_return(cohort):
    c,_=cohort; assert dict(c.execute('SELECT hadm_id,label FROM readmission'))=={11:1,51:0}

def test_exclusions(cohort):
    _,q=cohort; assert q['chartevents']=={'bronze':7,'silver':4,'excluded':3}

def test_utilization(cohort):
    c,_=cohort; assert c.execute('SELECT SUM(stays) FROM unit_utilization').fetchone()[0]==5

def test_splits():
    assert all(split_for(i)==split_for(i) for i in range(1000));assert set(split_for(i) for i in range(1000))=={'train','validation','test'}
    assert 650<sum(split_for(i)=='train' for i in range(1000))<750

def test_feature_contract():
    forbidden={'label','outtime','next_admit','hospital_expire_flag','dod','subject_id','stay_id','hadm_id','icu_days','hospital_days'}
    assert not forbidden.intersection(FEATURES['prolonged_icu']);assert not {'label','next_admit','dod','subject_id','stay_id','hadm_id'}.intersection(FEATURES['readmission'])

@pytest.mark.parametrize('value,kind,expected',[('NaN','float',None),('inf','float',None),('bad','time',None),('','int',None),('12','int',12),('2.5','float',2.5)])
def test_conversion(value,kind,expected):assert convert(value,kind)==expected

def test_generator_determinism(tmp_path):
    a,b=tmp_path/'a',tmp_path/'b'; assert generate(a,25,42,3)==generate(b,25,42,3)
    for n,(m,_) in TABLES.items():assert (a/m/f'{n}.csv').read_bytes()==(b/m/f'{n}.csv').read_bytes()

def test_duplicate_key_rejected(tmp_path):
    generate(tmp_path,3,42,1); p=tmp_path/'hosp'/'patients.csv';lines=p.read_text().splitlines();p.write_text('\n'.join(lines+[lines[1]])+'\n')
    with sqlite3.connect(':memory:') as c,pytest.raises(ValueError,match='Duplicate primary key'):import_tables(c,tmp_path)

def test_metrics():
    assert choose_threshold([0,0,1,1],[.1,.2,.8,.9])==.5
    assert binary_metrics([0,0,1,1],[.1,.2,.8,.9],.5)['confusion']=={'tn':2,'fp':0,'fn':0,'tp':2}

def test_hbase():
    r={'source':'synthetic','unit_utilization':[{'careunit':'MICU','stays':2,'patients':2,'icu_bed_days':3,'mean_icu_days':1.5,'prolonged_stays':0}]}
    key,payload=cells(r,'run-1')[0];assert key=='run-1|MICU';assert payload['Row'][0]['key']==b64(key);assert len(payload['Row'][0]['Cell'])==5
    with pytest.raises(ValueError):cells(r|{'source':'mimic'},'run-1')

def test_reference_end_to_end(tmp_path):
    data=tmp_path/'data'; out=tmp_path/'run'; manifest=generate(data,350,42,5)
    report=run_reference(data,out,epoch(manifest['observation_end']),'synthetic')
    assert all(m['status']=='trained' for m in report['models'].values())
    assert sum(q['bronze'] for q in report['quality'].values())==sum(manifest['rows'].values())
    assert (out/'dashboard.html').exists() and (out/'metrics.json').exists()
    for m in report['models'].values():assert m['test']['n']==m['split']['test']['rows']
