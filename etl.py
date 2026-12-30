import json
import glob
import sqlite3

con = sqlite3.connect("ehr.db")

con.executescript("""
CREATE TABLE IF NOT EXISTS patient (
    id TEXT PRIMARY KEY, given TEXT, family TEXT, gender TEXT, birth_date TEXT, city TEXT,
    created_by TEXT, created_role TEXT, created_at TEXT);

CREATE TABLE IF NOT EXISTS encounter (
    id TEXT PRIMARY KEY, patient_id TEXT, start_date TEXT, end_date TEXT,
    class TEXT, type_code TEXT, type_label TEXT);

CREATE TABLE IF NOT EXISTS observation (
    id TEXT PRIMARY KEY, patient_id TEXT, encounter_id TEXT,
    code TEXT, system TEXT, label TEXT, value REAL, unit TEXT, value_text TEXT, date TEXT);

CREATE TABLE IF NOT EXISTS condition (
    id TEXT PRIMARY KEY, patient_id TEXT, encounter_id TEXT,
    code TEXT, system TEXT, label TEXT, onset_date TEXT);

CREATE TABLE IF NOT EXISTS comment (
    id INTEGER PRIMARY KEY AUTOINCREMENT, patient_id TEXT, target_type TEXT, target_id TEXT,
    text TEXT, author TEXT, role TEXT, created_at TEXT);
""")

for file in glob.glob("data/*.json"):
    bundle = json.load(open(file, encoding="utf-8"))

    for entry in bundle["entry"]:
        r = entry["resource"]

        if r["resourceType"] == "Patient":
            name = r["name"][0]
            con.execute("INSERT OR IGNORE INTO patient (id, given, family, gender, birth_date, city) VALUES (?, ?, ?, ?, ?, ?)",
                        (r["id"], name["given"][0], name["family"], r["gender"], r["birthDate"], r["address"][0]["city"]))

        elif r["resourceType"] == "Encounter":
            patient_id = r["subject"]["reference"].replace("urn:uuid:", "")
            visit_type = r["type"][0]["coding"][0]
            con.execute("INSERT OR IGNORE INTO encounter VALUES (?, ?, ?, ?, ?, ?, ?)",
                        (r["id"], patient_id, r["period"]["start"], r["period"]["end"],
                         r["class"]["code"], visit_type["code"], visit_type["display"]))

        elif r["resourceType"] == "Observation":
            patient_id = r["subject"]["reference"].replace("urn:uuid:", "")
            encounter_id = r["encounter"]["reference"].replace("urn:uuid:", "")

            if "component" in r:
                measures = r["component"]
            else:
                measures = [r]

            for m in measures:
                code = m["code"]["coding"][0]
                obs_id = r["id"]
                value = None
                unit = None
                value_text = None
                if "component" in r:
                    obs_id = r["id"] + "-" + code["code"]
                if "valueQuantity" in m:
                    value = m["valueQuantity"]["value"]
                    unit = m["valueQuantity"]["unit"]
                if "valueCodeableConcept" in m:
                    value_text = m["valueCodeableConcept"]["coding"][0]["display"]
                con.execute("INSERT OR IGNORE INTO observation VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                            (obs_id, patient_id, encounter_id, code["code"], code["system"], code["display"],
                             value, unit, value_text, r["effectiveDateTime"]))

        elif r["resourceType"] == "Condition":
            patient_id = r["subject"]["reference"].replace("urn:uuid:", "")
            encounter_id = r["encounter"]["reference"].replace("urn:uuid:", "")
            code = r["code"]["coding"][0]
            con.execute("INSERT OR IGNORE INTO condition VALUES (?, ?, ?, ?, ?, ?, ?)",
                        (r["id"], patient_id, encounter_id, code["code"], code["system"], code["display"],
                         r["onsetDateTime"]))

    print("OK:", file)

con.commit()

for table in ["patient", "encounter", "observation", "condition", "comment"]:
    count = con.execute("SELECT COUNT(*) FROM " + table).fetchone()[0]
    print(table, ":", count)

con.close()
