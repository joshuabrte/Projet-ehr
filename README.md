# Hospital EHR Data Service

Joshua Breteau, M2 Data Management in Biosciences

This project loads patient records (FHIR R4 JSON files) into a SQLite database and gives access to them with a REST API made with FastAPI. The patients are synthetic, they come from Synthea.

## Files

- `data/`: the JSON files, one per patient
- `etl.py`: reads the JSON files and fills the database
- `main.py`: the API
- `ehr.db`: the database, created by `etl.py`

## How to run it

1. Download the [Synthea dataset](https://synthetichealth.github.io/synthea-sample-data/downloads/synthea_sample_data_fhir_r4_sep2019.zip) and put the patient files in `data/`. Do not include the `hospitalInformation` and `practitionerInformation` files.
2. Run these commands in the project folder:

```bash
pip install fastapi uvicorn
python etl.py
python -m uvicorn main:app --reload
```

3. Open http://127.0.0.1:8000/docs to test the API.

To start again with a clean database, delete `ehr.db` and run `etl.py` again.

## Database

| Table | Content | Main columns |
|---|---|---|
| patient | identity | id, given, family, gender, birth_date, city, created_by, created_role, created_at |
| encounter | visits and stays | id, patient_id, start_date, end_date, class, type_code, type_label |
| observation | measurements (LOINC) | id, patient_id, encounter_id, code, system, label, value, unit, value_text, date |
| condition | diagnoses (SNOMED CT) | id, patient_id, encounter_id, code, system, label, onset_date |
| comment | comments added with the API | id, patient_id, target_type, target_id, text, author, role, created_at |

All tables are linked to `patient` with `patient_id`. Observations and conditions are also linked to a visit with `encounter_id`.

I chose observations and conditions as clinical facts because together they show what was measured and what was diagnosed.

Two cases needed special attention:

- **Blood pressure.** In FHIR it is one observation with two values. I store it as two rows, systolic and diastolic. The LOINC code is added to the id so that it stays unique.
- **Smoking status.** The result is a text, not a number. It goes in `value_text`.

## Why ETL and not ELT

I transform the data in Python before loading it.

- FHIR files are very nested. It is easier to read lists and dictionaries in Python than in SQL.
- The files also contain data that I don't use, like claims and insurance. With ETL they never enter the database.
- The API only reads clean tables, so the SQL queries stay short.

The drawback is that the raw JSON is not in the database. If I need a new field, I have to change `etl.py` and load the files again. This is fine here because the files are kept in `data/` and the dataset is small.

## Roles

There is no login, because authentication is out of scope. The user gives their role in the request headers:

- `X-Role`: clinician, patient or data_manager
- `X-Patient-Id`: the id of the patient, only for the patient role
- `X-User`: the name of the user, only to add data

| Route | clinician | patient | data_manager |
|---|---|---|---|
| GET /patients | yes | no | yes |
| GET /patients/{id} | yes | own only | yes |
| GET /patients/{id}/encounters | yes | own only | yes |
| GET /patients/{id}/observations?code= | yes | own only | yes |
| GET /patients/{id}/comments | yes | own only | yes |
| POST /patients/{id}/comments | yes | no | no |
| POST /patients | no | no | yes |

## Status codes

| Code | When |
|---|---|
| 200 | the data was read |
| 201 | a comment or a patient was created |
| 403 | the role is not allowed to do this |
| 404 | the patient does not exist |
| 405 | the method does not exist, for example DELETE |
| 422 | a field is missing or not valid |

The 403 check is done before the 404 check. This way, a patient cannot find out if another patient id exists.

## Traceability

No route can modify or delete data. To correct something, a clinician adds a comment.

Each comment is saved with its author, role, date and what it refers to. New patients are saved with `created_by`, `created_role` and `created_at`. These columns are empty for the patients loaded from the FHIR files. The date and the id are always given by the server.

`etl.py` uses `INSERT OR IGNORE`, so running it twice does not overwrite anything.

## Limits

- The API trusts the headers. A real hospital would need a login.
- `GET /patients` returns all the patients at once, there are no pages.
- When a comment refers to an observation or a visit, the API does not check that its id exists.
- Only four FHIR resource types are loaded: Patient, Encounter, Observation and Condition.
