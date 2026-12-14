"""Spark/Hadoop implementation of the shared SQL data contract."""
from pathlib import Path
from .contracts import TABLES, FEATURES
from .queries import silver_queries, gold_queries
from .report import save_report

def run_spark(root, warehouse, out, observation_end, source, seed=42, master='local[2]', hive=False, partitions=8):
    from pyspark.sql import SparkSession, functions as F
    from pyspark import StorageLevel
    from .model_spark import train
    builder=(SparkSession.builder.appName('CriticalCareIQ').master(master).config('spark.sql.session.timeZone','UTC').config('spark.sql.adaptive.enabled','true').config('spark.sql.shuffle.partitions',str(partitions)).config('spark.sql.warehouse.dir',warehouse.rstrip('/')+'/catalog'))
    spark=(builder.enableHiveSupport() if hive else builder).getOrCreate()
    spark.sparkContext.setLogLevel('WARN')
    warehouse=warehouse.rstrip('/')
    def exists(uri):
        path=spark._jvm.org.apache.hadoop.fs.Path(uri)
        return path.getFileSystem(spark._jsc.hadoopConfiguration()).exists(path)
    def persist_table(df,layer,name,view=None):
        path=f'{warehouse}/{layer}/{name}'
        df.write.mode('overwrite').parquet(path)
        result=spark.read.parquet(path)
        result.createOrReplaceTempView(view or name)
        if hive and layer in ('silver','gold'):
            spark.sql('CREATE DATABASE IF NOT EXISTS criticalcareiq')
            table=f'criticalcareiq.{layer}_{name}'
            spark.sql(f'DROP TABLE IF EXISTS {table}')
            escaped=path.replace("'","''")
            spark.sql(f"CREATE TABLE {table} USING PARQUET LOCATION '{escaped}'")
        return result
    try:
        quality={}
        for name,(module,fields) in TABLES.items():
            base=f'{root.rstrip("/")}/{module}/{name}'
            paths=[base+'.csv',base+'.csv.gz',base]  # optional directory of CSV shards
            uri=next((p for p in paths if exists(p)),None)
            if uri is None: raise FileNotFoundError(f'No CSV for {name}: {paths}')
            raw=spark.read.option('header',True).option('mode','FAILFAST').csv(uri)
            missing=set(fields)-set(raw.columns)
            if missing: raise ValueError(f'{name} missing required columns: {sorted(missing)}')
            expressions=[]
            for col,kind in fields.items():
                if kind=='time': expr=F.expr(f'try_cast(`{col}` AS TIMESTAMP)').cast('long')
                elif kind=='str': expr=F.col(col)
                else: expr=F.expr(f'try_cast(`{col}` AS {"BIGINT" if kind=="int" else "DOUBLE"})')
                if kind=='float': expr=F.when(~F.isnan(expr) & (F.abs(expr)!=float('inf')),expr)
                expressions.append(expr.alias(col))
            bronze=persist_table(raw.select(*expressions),'bronze',name,'bronze_'+name)
            key={'patients':'subject_id','admissions':'hadm_id','icustays':'stay_id'}.get(name)
            if key and bronze.where(F.col(key).isNotNull()).groupBy(key).count().where('count > 1').limit(1).count():
                raise ValueError(f'Duplicate primary key in {name}')
            quality[name]={'bronze':bronze.count()}
        for name,query in silver_queries().items():
            silver=persist_table(spark.sql(query),'silver',name)
            n=silver.count(); quality[name].update(silver=n,excluded=quality[name]['bronze']-n)
        for name,query in gold_queries(observation_end).items():
            # Materialize intermediate tables as well to avoid re-executing long joins.
            persist_table(spark.sql(query),'gold',name)
        report={'engine':'pyspark/mllib','source':source,'seed':seed,'quality':quality,'unit_utilization':[r.asDict() for r in spark.table('unit_utilization').orderBy('careunit').collect()],'admission_summary':[r.asDict() for r in spark.table('admission_summary').orderBy('admission_type').collect()],'models':{}}
        for task in FEATURES:
            report['models'][task]=train(spark.table(task),task,warehouse,seed)
        save_report(report,Path(out))
        return report
    finally:
        spark.stop()
