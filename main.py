import sqlite3
import uuid
from datetime import datetime, date
from typing import Literal
from fastapi import FastAPI, Header, HTTPException, Body

app = FastAPI(
    title="Hospital EHR API",
    description="Access to patient records (Synthea FHIR R4 data). "
                "The role is sent in the X-Role header (clinician, patient or data_manager). "
                "A patient also sends their identifier in the X-Patient-Id header. "
                "To add data (POST), the user sends their name in the X-User header. "
                "No route modifies or deletes clinical data.",
)

Role = Literal["clinician", "patient", "data_manager"]

ERROR_403 = {403: {"description": "Access forbidden for this role"}}
ERROR_403_404 = {403: {"description": "Access forbidden for this role"},
                 404: {"description": "Patient not found"}}


def query(sql, params=()):
    con = sqlite3.connect("ehr.db")
    con.row_factory = sqlite3.Row
    rows = []
    for row in con.execute(sql, params):
        rows.append(dict(row))
    con.close()
    return rows


def execute(sql, params):
    con = sqlite3.connect("ehr.db")
    cursor = con.execute(sql, params)
    con.commit()
    con.close()
    return cursor.lastrowid


def check_access(patient_id, role, x_patient_id):
    if role == "patient" and x_patient_id != patient_id:
        raise HTTPException(403, "A patient can only access their own record")
    if not query("SELECT id FROM patient WHERE id = ?", (patient_id,)):
        raise HTTPException(404, "Patient not found")


@app.get("/patients", responses=ERROR_403)
def list_patients(x_role: Role = Header()):
    """List of all patients. Forbidden for the patient role."""
    if x_role == "patient":
        raise HTTPException(403, "A patient cannot access the list of patients")
    return query("SELECT * FROM patient")


@app.get("/patients/{patient_id}", responses=ERROR_403_404)
def patient_summary(patient_id: str, x_role: Role = Header(), x_patient_id: str = Header(None)):
    """Patient summary: identity and diagnoses (SNOMED CT)."""
    check_access(patient_id, x_role, x_patient_id)
    patient = query("SELECT * FROM patient WHERE id = ?", (patient_id,))[0]
    patient["conditions"] = query("SELECT code, system, label, onset_date FROM condition WHERE patient_id = ?", (patient_id,))
    return patient


@app.get("/patients/{patient_id}/encounters", responses=ERROR_403_404)
def patient_encounters(patient_id: str, x_role: Role = Header(), x_patient_id: str = Header(None)):
    """Visits and stays of the patient."""
    check_access(patient_id, x_role, x_patient_id)
    return query("SELECT * FROM encounter WHERE patient_id = ?", (patient_id,))


@app.get("/patients/{patient_id}/observations", responses=ERROR_403_404)
def patient_observations(patient_id: str, code: str = None, x_role: Role = Header(), x_patient_id: str = Header(None)):
    """Observations of the patient (LOINC codes). Optional filter by code, e.g. 29463-7 for body weight."""
    check_access(patient_id, x_role, x_patient_id)
    if code:
        return query("SELECT * FROM observation WHERE patient_id = ? AND code = ?", (patient_id, code))
    return query("SELECT * FROM observation WHERE patient_id = ?", (patient_id,))


@app.get("/patients/{patient_id}/comments", responses=ERROR_403_404)
def patient_comments(patient_id: str, x_role: Role = Header(), x_patient_id: str = Header(None)):
    """Comments added to the patient's record."""
    check_access(patient_id, x_role, x_patient_id)
    return query("SELECT * FROM comment WHERE patient_id = ?", (patient_id,))


@app.post("/patients/{patient_id}/comments", status_code=201, responses=ERROR_403_404)
def add_comment(patient_id: str,
                text: str = Body(),
                target_type: Literal["patient", "encounter", "observation", "condition"] = Body("patient"),
                target_id: str = Body(None),
                x_role: Role = Header(), x_user: str = Header()):
    """Adds a comment to a patient's record (append-only). Only for the clinician role.
    The author (X-User), their role and the date are saved automatically."""
    if x_role != "clinician":
        raise HTTPException(403, "Only a clinician can add a comment")
    check_access(patient_id, x_role, None)
    new_id = execute("INSERT INTO comment (patient_id, target_type, target_id, text, author, role, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                     (patient_id, target_type, target_id, text, x_user, x_role, datetime.now().isoformat()))
    return query("SELECT * FROM comment WHERE id = ?", (new_id,))[0]


@app.post("/patients", status_code=201, responses=ERROR_403)
def add_patient(given: str = Body(),
                family: str = Body(),
                gender: Literal["male", "female", "other", "unknown"] = Body(),
                birth_date: date = Body(),
                city: str = Body(None),
                x_role: Role = Header(), x_user: str = Header()):
    """Registers a new patient. Only for the data_manager role.
    The server generates the id; the author (X-User), their role and the date are saved automatically."""
    if x_role != "data_manager":
        raise HTTPException(403, "Only a data manager can register a patient")
    new_id = str(uuid.uuid4())
    execute("INSERT INTO patient VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (new_id, given, family, gender, str(birth_date), city, x_user, x_role, datetime.now().isoformat()))
    return query("SELECT * FROM patient WHERE id = ?", (new_id,))[0]
