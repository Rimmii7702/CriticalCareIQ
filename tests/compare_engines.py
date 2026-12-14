"""CI parity check; PR-AUC and AP are intentionally not compared."""
import json
import sys
from pathlib import Path

def compare(a,b):
    assert a['quality']==b['quality'], 'Bronze/silver counts differ'
    for task in ('prolonged_icu','readmission'):
        assert a['models'][task]['split']==b['models'][task]['split'], f'{task} cohort/split mismatch'
        assert a['models'][task]['status']==b['models'][task]['status']=='trained'
    for key,group in [('unit_utilization','careunit'),('admission_summary','admission_type')]:
        x=sorted(a[key],key=lambda row:row[group]); y=sorted(b[key],key=lambda row:row[group]); assert len(x)==len(y)
        for r,s in zip(x,y):
            for k,v in r.items():
                if isinstance(v,float):assert abs(v-s[k])<.011,(k,v,s[k])
                else:assert v==s[k],(k,v,s[k])
if __name__=='__main__':
    compare(*(json.loads(Path(p).read_text()) for p in sys.argv[1:])); print('Engine cohort/aggregate parity passed')
