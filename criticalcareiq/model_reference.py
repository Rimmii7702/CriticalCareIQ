"""Reference implementation: patient-group split, train-only medians, validation-only model selection."""
from pathlib import Path
from .contracts import FEATURES, split_for

THRESHOLDS=(.15,.25,.35,.45,.5,.55,.65,.75,.85)

def binary_metrics(labels, scores, threshold):
    from sklearn.metrics import average_precision_score, roc_auc_score, precision_score, recall_score, f1_score, confusion_matrix, brier_score_loss
    import numpy as np
    y=np.asarray(labels,dtype=int); p=np.asarray(scores,dtype=float); pred=p>=threshold
    tn,fp,fn,tp=confusion_matrix(y,pred,labels=[0,1]).ravel()
    return {'n':int(len(y)),'prevalence':float(y.mean()),'threshold':float(threshold),'average_precision':float(average_precision_score(y,p)) if len(set(y))==2 else None,'roc_auc':float(roc_auc_score(y,p)) if len(set(y))==2 else None,'f1':float(f1_score(y,pred,zero_division=0)),'precision':float(precision_score(y,pred,zero_division=0)),'recall':float(recall_score(y,pred,zero_division=0)),'brier':float(brier_score_loss(y,p)),'confusion':{'tn':int(tn),'fp':int(fp),'fn':int(fn),'tp':int(tp)}}

def choose_threshold(labels,scores):
    from sklearn.metrics import f1_score
    import numpy as np
    return max(THRESHOLDS,key=lambda t:(f1_score(labels,np.asarray(scores)>=t,zero_division=0),-abs(t-.5)))

def train(rows, task, out, seed):
    import numpy as np
    import joblib
    from sklearn.impute import SimpleImputer
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    from sklearn.linear_model import LogisticRegression
    from sklearn.ensemble import RandomForestClassifier
    groups={key:[] for key in ('train','validation','test')}
    for row in rows: groups[split_for(row['subject_id'],seed)].append(row)
    summary={key:{'rows':len(rs),'patients':len({r['subject_id'] for r in rs}),'positives':sum(r['label'] for r in rs)} for key,rs in groups.items()}
    result={'split':summary,'features':FEATURES[task]}
    if any(len({r['label'] for r in rs})<2 for rs in groups.values()):
        return result|{'status':'skipped','reason':'All three patient splits must contain both classes.'}
    def arrays(rs):
        return np.asarray([[r[c] if r[c] is not None else np.nan for c in FEATURES[task]] for r in rs],dtype=float), np.asarray([r['label'] for r in rs])
    x,y=arrays(groups['train']); xv,yv=arrays(groups['validation']); xt,yt=arrays(groups['test'])
    candidates={'logistic_regression':make_pipeline(SimpleImputer(strategy='median',keep_empty_features=True),StandardScaler(),LogisticRegression(max_iter=500,random_state=seed)), 'random_forest':make_pipeline(SimpleImputer(strategy='median',keep_empty_features=True),RandomForestClassifier(n_estimators=100,max_depth=8,min_samples_leaf=5,n_jobs=2,random_state=seed))}
    validation={}
    for name,model in candidates.items():
        model.fit(x,y); p=model.predict_proba(xv)[:,1]; t=choose_threshold(yv,p)
        validation[name]=binary_metrics(yv,p,t)
    best=max(candidates,key=lambda name:validation[name]['average_precision'])
    threshold=validation[best]['threshold']; model=candidates[best]
    target=Path(out)/'models'; target.mkdir(exist_ok=True)
    joblib.dump({'pipeline':model,'features':FEATURES[task],'threshold':threshold},target/f'{task}.joblib')
    return result|{'status':'trained','selected':best,'validation':validation,'test':binary_metrics(yt,model.predict_proba(xt)[:,1],threshold),'prevalence_baseline':binary_metrics(yt,np.full(len(yt),y.mean()),.5)}
