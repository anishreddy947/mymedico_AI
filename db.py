import sqlite3
import json

DB_NAME = "mymedico.db"

def get_connection():
    # check_same_thread=False is needed for Streamlit
    conn = sqlite3.connect(DB_NAME, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_connection()
    c = conn.cursor()
    
    # Users table
    c.execute('''
        CREATE TABLE IF NOT EXISTS users (
            email TEXT PRIMARY KEY,
            role TEXT
        )
    ''')
    
    # Add state columns dynamically (will fail silently if they already exist)
    try:
        c.execute('ALTER TABLE users ADD COLUMN patient_info TEXT')
    except sqlite3.OperationalError:
        pass
    try:
        c.execute('ALTER TABLE users ADD COLUMN symptoms TEXT')
    except sqlite3.OperationalError:
        pass
    try:
        c.execute('ALTER TABLE users ADD COLUMN specialist TEXT')
    except sqlite3.OperationalError:
        pass
    try:
        c.execute('ALTER TABLE users ADD COLUMN last_page TEXT')
    except sqlite3.OperationalError:
        pass
    
    # Doctors schedule
    c.execute('''
        CREATE TABLE IF NOT EXISTS doctors (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            hospital TEXT,
            doctor TEXT,
            specialist TEXT,
            time TEXT
        )
    ''')
    
    try:
        c.execute('ALTER TABLE doctors ADD COLUMN hospital_email TEXT')
    except sqlite3.OperationalError:
        pass
    
    # Appointments
    c.execute('''
        CREATE TABLE IF NOT EXISTS appointments (
            id TEXT PRIMARY KEY,
            patient_name TEXT,
            patient_email TEXT,
            doctor TEXT,
            hospital TEXT,
            time TEXT,
            status TEXT
        )
    ''')
    
    try:
        c.execute('ALTER TABLE appointments ADD COLUMN hospital_email TEXT')
    except sqlite3.OperationalError:
        pass
        
    try:
        c.execute('ALTER TABLE appointments ADD COLUMN serial_number INTEGER')
    except sqlite3.OperationalError:
        pass
    
    # Notifications
    c.execute('''
        CREATE TABLE IF NOT EXISTS notifications (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            target_role TEXT,  -- 'Hospital' or specific email for patient
            message TEXT
        )
    ''')
    
    # Remove mock doctors if they exist
    c.execute("DELETE FROM doctors WHERE doctor IN ('Dr. Sarah Smith', 'Dr. John Doe', 'Dr. Alice Brown', 'Dr. Bob White')")
        
    conn.commit()
    conn.close()

# Users Operations
def get_user_roles(email):
    email = email.lower()
    conn = get_connection()
    c = conn.cursor()
    c.execute('SELECT role FROM users WHERE email=?', (email,))
    row = c.fetchone()
    conn.close()
    if row and row['role']:
        return [r.strip() for r in row['role'].split(',')]
    return []

def save_user(email, role):
    email = email.lower()
    conn = get_connection()
    c = conn.cursor()
    c.execute('SELECT role FROM users WHERE email=?', (email,))
    row = c.fetchone()
    if row:
        current_roles = [r.strip() for r in row['role'].split(',')] if row['role'] else []
        if role not in current_roles:
            current_roles.append(role)
            new_role = ','.join(current_roles)
            c.execute('UPDATE users SET role=? WHERE email=?', (new_role, email))
    else:
        c.execute('INSERT INTO users (email, role) VALUES (?, ?)', (email, role))
    conn.commit()
    conn.close()

def save_user_state(email, patient_info, symptoms, specialist, last_page):
    email = email.lower()
    # Ensure user row exists before updating (critical for legacy Firebase accounts)
    save_user(email, "Patient")
    
    conn = get_connection()
    c = conn.cursor()
    c.execute('''UPDATE users 
                 SET patient_info=?, symptoms=?, specialist=?, last_page=? 
                 WHERE email=?''',
              (json.dumps(patient_info), symptoms, specialist, last_page, email))
    conn.commit()
    conn.close()

def get_user_state(email):
    email = email.lower()
    conn = get_connection()
    c = conn.cursor()
    c.execute('SELECT patient_info, symptoms, specialist, last_page FROM users WHERE email=?', (email,))
    row = c.fetchone()
    conn.close()
    if row:
        return {
            "patient_info": json.loads(row["patient_info"]) if row["patient_info"] else None,
            "symptoms": row["symptoms"] or "",
            "specialist": row["specialist"] or "",
            "last_page": row["last_page"] or "Preliminary Info"
        }
    return None

# Doctors Operations
def get_all_doctors():
    conn = get_connection()
    c = conn.cursor()
    c.execute('SELECT * FROM doctors')
    rows = c.fetchall()
    conn.close()
    return [dict(row) for row in rows]

def get_hospital_doctors(hospital_email):
    conn = get_connection()
    c = conn.cursor()
    c.execute('SELECT * FROM doctors WHERE hospital_email=?', (hospital_email,))
    rows = c.fetchall()
    conn.close()
    return [dict(row) for row in rows]

def add_doctor(hospital, hospital_email, doctor, specialist, time):
    conn = get_connection()
    c = conn.cursor()
    c.execute('INSERT INTO doctors (hospital, hospital_email, doctor, specialist, time) VALUES (?, ?, ?, ?, ?)', 
              (hospital, hospital_email, doctor, specialist, time))
    conn.commit()
    conn.close()

def update_doctor(doc_id, hospital, doctor, specialist, time):
    conn = get_connection()
    c = conn.cursor()
    c.execute('UPDATE doctors SET hospital=?, doctor=?, specialist=?, time=? WHERE id=?', 
              (hospital, doctor, specialist, time, doc_id))
    conn.commit()
    conn.close()

def delete_doctor(doc_id):
    conn = get_connection()
    c = conn.cursor()
    c.execute('DELETE FROM doctors WHERE id=?', (doc_id,))
    conn.commit()
    conn.close()

# Appointments Operations
def get_next_serial_number(doctor, hospital_email):
    conn = get_connection()
    c = conn.cursor()
    c.execute('SELECT COUNT(*) FROM appointments WHERE doctor=? AND hospital_email=? AND status="Accepted"', (doctor, hospital_email))
    count = c.fetchone()[0]
    conn.close()
    return count + 1

def add_appointment(appt_id, patient_name, patient_email, doctor, hospital, hospital_email, time, status, serial_number=None):
    conn = get_connection()
    c = conn.cursor()
    c.execute('''INSERT INTO appointments 
                 (id, patient_name, patient_email, doctor, hospital, hospital_email, time, status, serial_number) 
                 VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)''', 
              (appt_id, patient_name, patient_email, doctor, hospital, hospital_email, time, status, serial_number))
    conn.commit()
    conn.close()

def get_all_appointments():
    conn = get_connection()
    c = conn.cursor()
    c.execute('SELECT * FROM appointments ORDER BY rowid DESC')
    rows = c.fetchall()
    conn.close()
    # Map back to dict with expected keys
    return [{"id": r["id"], "patient": r["patient_name"], "patient_email": r["patient_email"], 
             "doctor": r["doctor"], "hospital": r["hospital"], "hospital_email": dict(r).get("hospital_email"), "time": r["time"], "status": r["status"], "serial_number": dict(r).get("serial_number")} 
            for r in rows]

def get_hospital_appointments(hospital_email):
    conn = get_connection()
    c = conn.cursor()
    c.execute('SELECT * FROM appointments WHERE hospital_email=? ORDER BY rowid DESC', (hospital_email,))
    rows = c.fetchall()
    conn.close()
    return [{"id": r["id"], "patient": r["patient_name"], "patient_email": r["patient_email"], 
             "doctor": r["doctor"], "hospital": r["hospital"], "hospital_email": dict(r).get("hospital_email"), "time": r["time"], "status": r["status"], "serial_number": dict(r).get("serial_number")} 
            for r in rows]

def get_patient_appointments(email):
    conn = get_connection()
    c = conn.cursor()
    c.execute('SELECT * FROM appointments WHERE patient_email=? ORDER BY rowid DESC', (email,))
    rows = c.fetchall()
    conn.close()
    return [{"id": r["id"], "patient": r["patient_name"], "patient_email": r["patient_email"], 
             "doctor": r["doctor"], "hospital": r["hospital"], "hospital_email": dict(r).get("hospital_email"), "time": r["time"], "status": r["status"], "serial_number": dict(r).get("serial_number")} 
            for r in rows]

def update_appointment_status(appt_id, status):
    conn = get_connection()
    c = conn.cursor()
    c.execute('UPDATE appointments SET status=? WHERE id=?', (status, appt_id))
    conn.commit()
    conn.close()

def update_appointment_for_reschedule(appt_id, doctor, hospital, time, status):
    conn = get_connection()
    c = conn.cursor()
    c.execute('UPDATE appointments SET doctor=?, hospital=?, time=?, status=? WHERE id=?', 
              (doctor, hospital, time, status, appt_id))
    conn.commit()
    conn.close()

def accept_appointment(appt_id):
    conn = get_connection()
    c = conn.cursor()
    c.execute('SELECT doctor, hospital_email FROM appointments WHERE id=?', (appt_id,))
    row = c.fetchone()
    if not row:
        conn.close()
        return None
        
    doctor = row['doctor']
    hospital_email = row['hospital_email']
    
    c.execute('SELECT COUNT(*) FROM appointments WHERE doctor=? AND hospital_email=? AND status="Accepted"', (doctor, hospital_email))
    count = c.fetchone()[0]
    serial_num = count + 1
    
    c.execute('UPDATE appointments SET status="Accepted", serial_number=? WHERE id=?', (serial_num, appt_id))
    conn.commit()
    conn.close()
    return serial_num

# Notifications Operations
def add_notification(target_role_or_email, message):
    conn = get_connection()
    c = conn.cursor()
    c.execute('INSERT INTO notifications (target_role, message) VALUES (?, ?)', (target_role_or_email, message))
    conn.commit()
    conn.close()

def get_notifications(target_role_or_email):
    conn = get_connection()
    c = conn.cursor()
    c.execute('SELECT * FROM notifications WHERE target_role=? ORDER BY rowid ASC', (target_role_or_email,))
    rows = c.fetchall()
    conn.close()
    return [{"id": r["id"], "message": r["message"]} for r in rows]

def clear_notifications(target_role_or_email):
    conn = get_connection()
    c = conn.cursor()
    c.execute('DELETE FROM notifications WHERE target_role=?', (target_role_or_email,))
    conn.commit()
    conn.close()
