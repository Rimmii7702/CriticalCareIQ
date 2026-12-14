"""Distributed model fitting/evaluation. No collection of patient-level predictions."""
from .contracts import FEATURES
from .model_reference import THRESHOLDS

def train(df,task,warehouse,seed):
    from pyspark.sql import functions as F
    from pyspark.ml import Pipeline
    from pyspark.ml.feature import VectorAssembler, StandardScaler
    from pyspark.ml.classification import LogisticRegression, RandomForestClassifier
    from pyspark.ml.evaluation import BinaryClassificationEvaluator
    from pyspark.ml.functions import vector_to_array
    cols=FEATURES[task]
    # The first 12 hex characters are 48 bits, within BIGINT range.
    bucket=F.pmod(F.conv(F.substring(F.sha2(F.concat(F.lit(str(seed)+':'),F.col('subject_id').cast('string')),256),1,12),16,10).cast('long'),F.lit(100))
    data=df.withColumn('split',F.when(bucket<70,'train').when(bucket<85,'validation').otherwise('test')).withColumn('label',F.col('label').cast('double')).cache()
    summary={k:{'rows':0,'patients':0,'positives':0} for k in ('train','validation','test')}
    for r in data.groupBy('split').agg(F.count('*').alias('rows'),F.countDistinct('subject_id').alias('patients'),F.sum('label').alias('positives')).collect():
        summary[r.split]={'rows':int(r.rows),'patients':int(r.patients),'positives':int(r.positives)}
    result={'split':summary,'features':cols}
    if any(r['positives']==0 or r['positives']==r['rows'] for r in summary.values()):
        data.unpersist(); return result|{'status':'skipped','reason':'All three patient splits must contain both classes.'}
    tr=data.where("split='train'"); va=data.where("split='validation'"); te=data.where("split='test'")
    # Approximate training medians only; explicit zero fallback for wholly missing measurements.
    quantiles=tr.approxQuantile(cols,[.5],.001)
    fill={c:float(q[0]) if q else 0.0 for c,q in zip(cols,quantiles)}
    tr,va,te=[x.select('label',*[F.coalesce(F.col(c).cast('double'),F.lit(fill[c])).alias(c) for c in cols]).cache() for x in (tr,va,te)]
    # Spark's areaUnderPR is a curve area, not sklearn's average precision. Label separately.
    def score_frame(model,frame):
        return model.transform(frame).select('label',vector_to_array('probability')[1].alias('score')).cache()
    def metrics(pred,threshold):
        row=pred.agg(F.count('*').alias('n'),F.avg('label').alias('prevalence'),F.sum(F.when((F.col('label')==1)&(F.col('score')>=threshold),1).otherwise(0)).alias('tp'),F.sum(F.when((F.col('label')==0)&(F.col('score')>=threshold),1).otherwise(0)).alias('fp'),F.sum(F.when((F.col('label')==1)&(F.col('score')<threshold),1).otherwise(0)).alias('fn'),F.sum(F.when((F.col('label')==0)&(F.col('score')<threshold),1).otherwise(0)).alias('tn'),F.avg(F.pow(F.col('score')-F.col('label'),2)).alias('brier')).first()
        tp,fp,fn,tn=[int(row[k]) for k in ('tp','fp','fn','tn')]
        evaluator=BinaryClassificationEvaluator(rawPredictionCol='score',labelCol='label')
        return {'n':int(row.n),'prevalence':float(row.prevalence),'threshold':threshold,'pr_auc':float(evaluator.setMetricName('areaUnderPR').evaluate(pred)),'roc_auc':float(evaluator.setMetricName('areaUnderROC').evaluate(pred)),'f1':2*tp/max(1,2*tp+fp+fn),'precision':tp/max(1,tp+fp),'recall':tp/max(1,tp+fn),'brier':float(row.brier),'confusion':{'tn':tn,'fp':fp,'fn':fn,'tp':tp}}
    def threshold_for(pred):
        # All threshold confusion counts in a single distributed aggregation.
        terms=[]
        for i,t in enumerate(THRESHOLDS):
            p=F.col('score')>=t; y=F.col('label')==1
            for key,cond in [('tp',p&y),('fp',p&~y),('fn',~p&y)]:
                terms.append(F.sum(F.when(cond,1).otherwise(0)).alias(f'{key}{i}'))
        r=pred.agg(*terms).first()
        def rank(i):
            tp,fp,fn=[r[f'{k}{i}'] for k in ('tp','fp','fn')]
            return 2*tp/max(1,2*tp+fp+fn),-abs(THRESHOLDS[i]-.5)
        return THRESHOLDS[max(range(len(THRESHOLDS)),key=rank)]
    assembler=VectorAssembler(inputCols=cols,outputCol='assembled')
    models={'logistic_regression':Pipeline(stages=[assembler,StandardScaler(inputCol='assembled',outputCol='features',withMean=True,withStd=True),LogisticRegression(maxIter=50,regParam=.01)]),'random_forest':Pipeline(stages=[assembler,RandomForestClassifier(featuresCol='assembled',numTrees=60,maxDepth=7,minInstancesPerNode=5,seed=seed)])}
    validation={}; fitted={}
    for name,pipeline in models.items():
        fitted[name]=pipeline.fit(tr)
        pred=score_frame(fitted[name],va)
        validation[name]=metrics(pred,threshold_for(pred)); pred.unpersist()
    best=max(validation,key=lambda k:validation[k]['pr_auc']); threshold=validation[best]['threshold']
    fitted[best].write().overwrite().save(f'{warehouse}/models/{task}')
    pred=score_frame(fitted[best],te); test=metrics(pred,threshold); pred.unpersist()
    baseline=metrics(te.select('label',F.lit(summary['train']['positives']/summary['train']['rows']).alias('score')),.5)
    for frame in (tr,va,te,data): frame.unpersist()
    return result|{'status':'trained','selected':best,'validation':validation,'test':test,'prevalence_baseline':baseline,'imputation_medians':fill,'selection_metric':'pr_auc'}
