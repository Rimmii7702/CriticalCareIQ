"""ANSI-style SQL shared by SQLite reference and Spark SQL execution.
All timestamps are integer epoch seconds. No cross-patient calendar inference.
"""
from .contracts import VITALS, LABS, DAY, FEATURES

def valid_event_pred(mapping):
    parts=[]
    for item,units,lo,hi in mapping.values():
        unit_sql=','.join("'"+u.replace("'","''")+"'" for u in units)
        parts.append(f'(itemid={item} AND lower(trim(valueuom)) IN ({unit_sql}) AND valuenum BETWEEN {lo} AND {hi})')
    return 'charttime IS NOT NULL AND storetime IS NOT NULL AND storetime >= charttime AND ('+' OR '.join(parts)+')'

def silver_queries():
    return {
        'patients': '''SELECT subject_id,gender,anchor_age,anchor_year,dod FROM bronze_patients WHERE subject_id IS NOT NULL AND anchor_age BETWEEN 18 AND 100 AND anchor_year IS NOT NULL''',
        'admissions': '''SELECT a.* FROM bronze_admissions a JOIN patients p ON a.subject_id=p.subject_id WHERE hadm_id IS NOT NULL AND admittime IS NOT NULL AND dischtime > admittime AND hospital_expire_flag IN (0,1)''',
        'icustays': '''SELECT i.* FROM bronze_icustays i JOIN admissions a ON i.hadm_id=a.hadm_id AND i.subject_id=a.subject_id WHERE stay_id IS NOT NULL AND intime >= a.admittime AND outtime <= a.dischtime AND outtime > intime''',
        'chartevents': f'''SELECT c.* FROM bronze_chartevents c JOIN icustays i ON c.stay_id=i.stay_id AND c.hadm_id=i.hadm_id AND c.subject_id=i.subject_id WHERE {valid_event_pred(VITALS)} AND c.charttime >= i.intime AND c.charttime < i.outtime'''.replace('WHERE charttime','WHERE c.charttime'),
        'labevents': f'''SELECT l.* FROM bronze_labevents l JOIN admissions a ON l.hadm_id=a.hadm_id AND l.subject_id=a.subject_id WHERE {valid_event_pred(LABS)} AND l.charttime >= a.admittime AND l.charttime < a.dischtime'''.replace('WHERE charttime','WHERE l.charttime'),
    }

def aggregates(mapping, alias='e'):
    result=[]
    for name,(item,*_) in mapping.items():
        expr=f'CASE WHEN {alias}.itemid={item} THEN {alias}.valuenum END'
        for func,stat in [('AVG','mean'),('MIN','min'),('MAX','max'),('COUNT','n')]:
            result.append(f'{func}({expr}) AS {name}_{stat}')
    return ',\n'.join(result)

def feature_select(mapping, alias):
    return ', '.join(f'COALESCE({alias}.{name}_n,0) AS {name}_n' if stat=='n' else f'{alias}.{name}_{stat}' for name in mapping for stat in ['mean','min','max','n'])

def gold_queries(observation_end=None):
    # Only stays still in ICU at the 24h landmark; label >72h total LOS.
    # Both charttime AND storetime must precede the landmark; separate aggregation avoids Cartesian fan-out.
    cutoff=f'i.intime+{DAY}'
    end=f'AND a.dischtime+{30*DAY} <= {int(observation_end)}' if observation_end is not None else ''
    return {
      'eligible_icu':f'''SELECT i.*,p.anchor_age AS age, CASE WHEN i.outtime-i.intime > {3*DAY} THEN 1 ELSE 0 END AS label FROM icustays i JOIN patients p ON i.subject_id=p.subject_id WHERE i.outtime > {cutoff}''',
      'vital_features': f'''SELECT i.stay_id,{aggregates(VITALS)} FROM eligible_icu i JOIN chartevents e ON i.stay_id=e.stay_id AND i.subject_id=e.subject_id AND i.hadm_id=e.hadm_id WHERE e.charttime >= i.intime AND e.charttime < {cutoff} AND e.storetime <= {cutoff} GROUP BY i.stay_id''',
      'lab_features': f'''SELECT i.stay_id,{aggregates(LABS)} FROM eligible_icu i JOIN labevents e ON i.hadm_id=e.hadm_id AND i.subject_id=e.subject_id WHERE e.charttime >= i.intime AND e.charttime < {cutoff} AND e.storetime <= {cutoff} GROUP BY i.stay_id''',
      'prolonged_icu':f'''SELECT i.subject_id,i.hadm_id,i.stay_id,i.label,i.age,{feature_select(VITALS,'v')},{feature_select(LABS,'l')} FROM eligible_icu i LEFT JOIN vital_features v ON i.stay_id=v.stay_id LEFT JOIN lab_features l ON i.stay_id=l.stay_id''',
      'admission_history':'''SELECT a.*, LEAD(admittime) OVER (PARTITION BY subject_id ORDER BY admittime,hadm_id) AS next_admit, ROW_NUMBER() OVER (PARTITION BY subject_id ORDER BY admittime,hadm_id)-1 AS prior_admissions FROM admissions a''',
      'icu_summary':'''SELECT subject_id,hadm_id,COUNT(*) AS icu_stays,SUM(CAST(outtime-intime AS DOUBLE)/86400.0) AS icu_days FROM icustays GROUP BY subject_id,hadm_id''',
      'first_eligible':'''SELECT f.*,ROW_NUMBER() OVER (PARTITION BY f.subject_id,f.hadm_id ORDER BY i.intime,f.stay_id) AS rn FROM prolonged_icu f JOIN eligible_icu i ON f.stay_id=i.stay_id''',
      # Exclude in-hospital death and recorded deaths within follow-up when no earlier return occurred.
      # Real-data mode cannot prove external follow-up: observed return, NOT a validated true risk label.
      'readmission': f'''SELECT a.subject_id,a.hadm_id,f.stay_id,CASE WHEN a.next_admit > a.dischtime AND a.next_admit <= a.dischtime+{30*DAY} THEN 1 ELSE 0 END AS label,{','.join('f.'+c for c in FEATURES['prolonged_icu'])},CAST(a.dischtime-a.admittime AS DOUBLE)/86400.0 AS hospital_days,s.icu_days,s.icu_stays,a.prior_admissions FROM admission_history a JOIN first_eligible f ON a.hadm_id=f.hadm_id AND a.subject_id=f.subject_id AND f.rn=1 JOIN icu_summary s ON a.hadm_id=s.hadm_id AND a.subject_id=s.subject_id JOIN patients p ON p.subject_id=a.subject_id WHERE a.hospital_expire_flag=0 AND (a.next_admit IS NULL OR a.next_admit>a.dischtime) {end} AND (p.dod IS NULL OR p.dod>a.dischtime+{30*DAY} OR (a.next_admit IS NOT NULL AND a.next_admit<p.dod AND a.next_admit<=a.dischtime+{30*DAY}))''',
      'unit_utilization':'''SELECT first_careunit AS careunit,COUNT(*) AS stays,COUNT(DISTINCT subject_id) AS patients,ROUND(SUM(CAST(outtime-intime AS DOUBLE)/86400.0),2) AS icu_bed_days,ROUND(AVG(CAST(outtime-intime AS DOUBLE)/86400.0),2) AS mean_icu_days,SUM(CASE WHEN outtime-intime>259200 THEN 1 ELSE 0 END) AS prolonged_stays FROM icustays GROUP BY first_careunit''',
      'admission_summary':'''SELECT admission_type,COUNT(*) AS admissions,ROUND(AVG(CAST(dischtime-admittime AS DOUBLE)/86400.0),2) AS mean_hospital_days,SUM(hospital_expire_flag) AS in_hospital_deaths FROM admissions GROUP BY admission_type''',
    }
