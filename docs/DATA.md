# Dataset acquisition and governance

## Synthetic data (default development path)

`python -m criticalcareiq generate --output data/synthetic --patients 2500 --vital-intervals 48 --seed 42` writes five MIMIC-compatible CSVs and `manifest.json`. The generator creates fictional encounters, a deliberately simulated severity signal, ICU measurements, labs, repeat admissions, recorded deaths and invalid readings. A known artificial observation end is used to exclude right-censored 30-day labels. It is not a faithful epidemiological simulator and should not be used to estimate real patient risks.

## MIMIC-IV v3.1 (credentialed)

Access: https://physionet.org/content/mimiciv/3.1/ . Complete the PhysioNet credentialing process, the specified CITI training and the applicable data use agreement. Follow the platform's instructions to download only the files needed. Do not share your credentials or upload the data to GitHub. The software does not include or download credentialed data automatically.

Required source layout (each file can be `.csv` or `.csv.gz`; Spark also accepts a directory of header-bearing CSV shards named after the table):

```
data/mimic/
  hosp/patients.csv.gz
  hosp/admissions.csv.gz
  hosp/labevents.csv.gz
  icu/icustays.csv.gz
  icu/chartevents.csv.gz
```

These files include event, patient and encounter identifiers. Treat even deidentified records, feature tables, model artifacts and reports as governed data; consult the applicable DUA before distribution. `data/`, `runs/`, common data/model extensions and local warehouse artifacts are ignored by Git. The ignore file is only a guardrail; do not bypass it or commit external warehouse files.

## Public demo

PhysioNet also hosts a public 100-patient MIMIC-IV Clinical Database Demo: https://physionet.org/content/mimic-iv-demo/2.2/ . Use it for compatibility checks. Do not report its results as clinical evidence or combine demo records with full MIMIC without accounting for overlap.

## Measurement mapping

| Concept | MIMIC itemid | Unit used |
|---|---:|---|
| Heart rate | 220045 | bpm |
| Non-invasive systolic BP | 220179 | mmHg |
| Respiratory rate | 220210 | insp/min |
| SpO2 | 220277 | % |
| Temperature Celsius | 223762 | deg. C |
| Creatinine | 50912 | mg/dL |
| Lactate | 50813 | mmol/L |
| White blood cells | 51301 | K/uL |
| Glucose | 50931 | mg/dL |

The contract uses explicit accepted unit aliases, broad plausibility bounds and no implicit conversion. Confirm item/units against `d_items` and `d_labitems` for the chosen release; adjust the mapping after auditing dropped data. Fahrenheit temperature and alternative blood pressure/lab item IDs are not combined automatically. Missing measurements are retained as null with count zero. Both `charttime` and `storetime` are required, which trades coverage for a conservative availability cutoff. Age is MIMIC anchor age rather than exact age at the encounter. Adult inclusion therefore uses anchor age as a proxy.

## Scale and temporal scope

Spark accepts HDFS paths through configured Hadoop filesystem clients. Full MIMIC event tables can be hundreds of millions of rows. The code has not been run at that scale; provision a cluster, stage splittable data and benchmark it before making any scale claim. The original dataset's calendar dates are shifted separately per patient. Within-patient relative durations are meaningful; calendar alignment across patients is not. The utilization report is total bed-days attributed to the first care unit of a stay, not real-time unit occupancy or staffing demand.
