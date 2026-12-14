"""MIMIC-IV-compatible projection and feature contract (not a clinical standard)."""
from hashlib import sha256

SEED = 42
DAY = 86400
# table -> (module, projected column names and types). Times normalized to epoch seconds.
TABLES = {
    'patients': ('hosp', {'subject_id':'int','gender':'str','anchor_age':'int','anchor_year':'int','dod':'time'}),
    'admissions': ('hosp', {'subject_id':'int','hadm_id':'int','admittime':'time','dischtime':'time','hospital_expire_flag':'int','admission_type':'str'}),
    'icustays': ('icu', {'subject_id':'int','hadm_id':'int','stay_id':'int','first_careunit':'str','intime':'time','outtime':'time'}),
    'chartevents': ('icu', {'subject_id':'int','hadm_id':'int','stay_id':'int','itemid':'int','charttime':'time','storetime':'time','valuenum':'float','valueuom':'str'}),
    'labevents': ('hosp', {'subject_id':'int','hadm_id':'int','itemid':'int','charttime':'time','storetime':'time','valuenum':'float','valueuom':'str'}),
}
# itemid, accepted unit spellings (lowercased), broad plausibility bounds.
VITALS = {
    'hr': (220045, ('bpm', 'beats/min'), 20, 250),
    'sbp': (220179, ('mmhg',), 30, 300),
    'resp': (220210, ('insp/min','breaths/min','rpm'), 3, 100),
    'spo2': (220277, ('%',), 40, 100),
    'temp': (223762, ('deg. c','c','degc'), 25, 45),
}
LABS = {
    'creatinine': (50912, ('mg/dl',), 0.05, 30),
    'lactate': (50813, ('mmol/l',), 0.1, 35),
    'wbc': (51301, ('k/ul','k/\u00b5l','10^3/ul'), 0.1, 200),
    'glucose': (50931, ('mg/dl',), 10, 1500),
}
BASE_FEATURES = ['age'] + [f'{name}_{stat}' for name in VITALS | LABS for stat in ('mean','min','max','n')]
FEATURES = {
    'prolonged_icu': BASE_FEATURES,
    'readmission': BASE_FEATURES + ['hospital_days','icu_days','icu_stays','prior_admissions'],
}

def split_for(subject_id: int, seed: int = SEED) -> str:
    bucket = int(sha256(f'{seed}:{subject_id}'.encode()).hexdigest()[:12], 16) % 100
    return 'train' if bucket < 70 else 'validation' if bucket < 85 else 'test'
