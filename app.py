import streamlit as st
import os
import time
import smtplib
import random
import re
import requests
from email.message import EmailMessage
from dotenv import load_dotenv
import google.generativeai as genai
import db

# Initialize database
db.init_db()

# Load environment variables
env_path = os.path.join(os.path.dirname(__file__), '.env')
load_dotenv(env_path, override=True)

# Helper to get secrets for both local (.env) and deployment (st.secrets)
def get_secret(key, default=None):
    if key in os.environ:
        val = os.environ[key].strip()
        if val: return val
        
    # Manual fallback just in case python-dotenv fails
    try:
        env_path = os.path.join(os.path.dirname(__file__), '.env')
        if os.path.exists(env_path):
            with open(env_path, 'r') as f:
                for line in f:
                    line = line.strip()
                    if line.startswith(key + '='):
                        val = line.split('=', 1)[1].strip()
                        if val: return val
    except Exception:
        pass
        
    if hasattr(st, "secrets") and key in st.secrets:
        return st.secrets[key]
    return default

# Initialize Streamlit configuration
st.set_page_config(page_title="MyMedico Assistant", layout="wide", page_icon="⚕️")

def apply_custom_css():
    st.markdown("""
        <style>
        /* Modern Font */
        @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');
        
        html, body, [class*="css"] {
            font-family: 'Inter', sans-serif;
        }

        /* Premium Gradient buttons */
        div.stButton > button {
            background: linear-gradient(135deg, #0066cc 0%, #004c99 100%);
            color: white;
            border-radius: 8px;
            border: none;
            padding: 10px 24px;
            font-weight: 600;
            transition: all 0.3s ease;
            box-shadow: 0 4px 6px rgba(0, 0, 0, 0.1);
        }
        
        div.stButton > button:hover {
            transform: translateY(-2px);
            box-shadow: 0 6px 12px rgba(0, 0, 0, 0.15);
            background: linear-gradient(135deg, #005ce6 0%, #003d82 100%);
        }
        
        /* Outline variant for secondary buttons if needed */
        div.stButton > button:active {
            transform: translateY(0);
        }

        /* Tabs styling */
        button[data-baseweb="tab"] {
            font-size: 1.1rem;
            font-weight: 600;
        }
        
        /* Accent Metric Cards */
        div[data-testid="stMetricValue"] {
            color: #0066cc;
            font-weight: 700;
        }
        
        /* Inputs & text area soft borders */
        .stTextInput input, .stSelectbox select, .stNumberInput input, .stTextArea textarea {
            border-radius: 8px;
            border: 1px solid #ced4da;
            padding: 10px;
            transition: all 0.2s;
        }
        
        .stTextInput input:focus, .stSelectbox select:focus, .stNumberInput input:focus, .stTextArea textarea:focus {
            border-color: #0066cc;
            box-shadow: 0 0 0 2px rgba(0, 102, 204, 0.2);
        }

        /* Glassmorphism/Floating Cards for Containers */
        div[data-testid="stForm"] {
            background: #ffffff;
            padding: 2rem;
            border-radius: 12px;
            box-shadow: 0 8px 16px rgba(0,0,0,0.05);
            border: 1px solid #e2e8f0;
            margin-bottom: 1.5rem;
        }
        
        /* General Headers */
        h1, h2, h3 {
            color: #1a202c;
            font-weight: 700;
            letter-spacing: -0.02em;
        }
        
        /* Expander sleek styling */
        .streamlit-expanderHeader {
            background-color: #f8f9fc;
            border-radius: 8px;
            border: 1px solid #e2e8f0;
        }
        
        /* Subtle dividing lines */
        hr {
            margin: 2em 0;
            border-color: #e2e8f0;
        }
        </style>
    """, unsafe_allow_html=True)

# Apply the UI theme!
apply_custom_css()

# Configure APIs
FIREBASE_API_KEY = get_secret("FIREBASE_API_KEY")

API_KEY = get_secret("GEMINI_API_KEY")
if API_KEY:
    genai.configure(api_key=API_KEY)

# ===============================
# SESSION STATE INITIALIZATION
# ===============================
if 'logged_in_email' not in st.session_state:
    st.session_state.logged_in_email = None
if 'user_role' not in st.session_state:
    st.session_state.user_role = None

if 'patient_info' not in st.session_state:
    st.session_state.patient_info = {
        "Name": "", "Age": 0, "Gender": "Male", "Weight": 0.0, "Blood Group": "O+"
    }
if 'symptoms' not in st.session_state:
    st.session_state.symptoms = ""
if 'specialist_suggested' not in st.session_state:
    st.session_state.specialist_suggested = ""

if 'chat_history' not in st.session_state:
    st.session_state.chat_history = []

if 'auth_state' not in st.session_state:
    st.session_state.auth_state = {
        "login_step": 1,
        "login_email": "",
        "login_otp": "",
        "signup_step": 1,
        "signup_email": "",
        "signup_pwd": "",
        "signup_role": "",
        "signup_otp": ""
    }

# ===============================
# HELPER FUNCTIONS
# ===============================
def firebase_login(email, password):
    if not FIREBASE_API_KEY:
        return False, "FIREBASE_API_KEY not found in .env"
    url = f"https://identitytoolkit.googleapis.com/v1/accounts:signInWithPassword?key={FIREBASE_API_KEY}"
    payload = {"email": email, "password": password, "returnSecureToken": True}
    response = requests.post(url, json=payload)
    if response.status_code == 200:
        return True, response.json()
    else:
        return False, response.json().get("error", {}).get("message", "Login failed")

def firebase_signup(email, password):
    if not FIREBASE_API_KEY:
        return False, "FIREBASE_API_KEY not found in .env"
    url = f"https://identitytoolkit.googleapis.com/v1/accounts:signUp?key={FIREBASE_API_KEY}"
    payload = {"email": email, "password": password, "returnSecureToken": True}
    response = requests.post(url, json=payload)
    if response.status_code == 200:
        return True, response.json()
    else:
        return False, response.json().get("error", {}).get("message", "Signup failed")

def firebase_reset_password(email):
    if not FIREBASE_API_KEY:
        return False, "FIREBASE_API_KEY not found in .env"
    url = f"https://identitytoolkit.googleapis.com/v1/accounts:sendOobCode?key={FIREBASE_API_KEY}"
    payload = {"requestType": "PASSWORD_RESET", "email": email}
    response = requests.post(url, json=payload)
    if response.status_code == 200:
        return True, "Password reset email sent."
    else:
        return False, response.json().get("error", {}).get("message", "Failed to send reset email.")

def is_valid_email(email):
    pattern = r"^[\w\.-]+@[\w\.-]+\.\w+$"
    return re.match(pattern, email) is not None

def send_otp_email(receiver_email, otp, purpose="Login"):
    sender_email = get_secret("SMTP_EMAIL")
    sender_password = get_secret("SMTP_PASSWORD")
    
    if not sender_email or not sender_password:
        return False, "SMTP_EMAIL or SMTP_PASSWORD not found in .env"
        
    msg = EmailMessage()
    msg.set_content(f"Your {purpose} OTP code for MyMedico Assistant is: {otp}")
    msg['Subject'] = f"{purpose} OTP Verification - MyMedico"
    msg['From'] = f"MyMedico <{sender_email}>"
    msg['To'] = receiver_email
    
    try:
        # Using Gmail SMTP by default, can be customized
        server = smtplib.SMTP('smtp.gmail.com', 587)
        server.starttls()
        server.login(sender_email, sender_password)
        server.send_message(msg)
        server.quit()
        print(f"DEBUG: Successfully sent OTP {otp} to {receiver_email}")
        return True, "Email sent successfully"
    except Exception as e:
        print(f"DEBUG Error sending email: {e}")
        return False, str(e)

def send_appointment_email(receiver_email, patient_name, doctor, time_slot, token):
    sender_email = get_secret("SMTP_EMAIL")
    sender_password = get_secret("SMTP_PASSWORD")
    
    if not sender_email or not sender_password:
        return False, "SMTP_EMAIL or SMTP_PASSWORD not found in .env"
        
    msg = EmailMessage()
    msg.set_content(f"Dear {patient_name},\n\nHospital authorities have reviewed your request, and your appointment with {doctor} for the time slot {time_slot} has been successfully ACCEPTED.\n\nYour Queue Token Number is: #{token}\n\nPlease ensure you arrive on schedule.\n\nWarm regards,\nMyMedico Assistant Team")
    msg['Subject'] = "Appointment Confirmation Details - MyMedico"
    msg['From'] = f"MyMedico <{sender_email}>"
    msg['To'] = receiver_email
    
    try:
        server = smtplib.SMTP('smtp.gmail.com', 587)
        server.starttls()
        server.login(sender_email, sender_password)
        server.send_message(msg)
        server.quit()
        return True, "Email sent successfully"
    except Exception as e:
        print(f"DEBUG Error sending confirmation email: {e}")
        return False, str(e)

def send_schedule_change_email(receiver_email, patient_name, doctor, hospital, change_type, new_time=None):
    sender_email = get_secret("SMTP_EMAIL")
    sender_password = get_secret("SMTP_PASSWORD")
    
    if not sender_email or not sender_password:
        return False, "SMTP_EMAIL or SMTP_PASSWORD not found in .env"
        
    msg = EmailMessage()
    if change_type == "update":
        msg.set_content(f"Dear {patient_name},\n\nPlease be advised that the schedule for {doctor} at {hospital} has been updated.\nThe new available time is: {new_time}.\n\nYour appointment has been placed in a 'Rescheduled' state. Please log in to your patient dashboard to either ACCEPT the new time or CANCEL the appointment.\n\nWarm regards,\nMyMedico Assistant Team")
        msg['Subject'] = f"Action Required: Schedule Update for {doctor} - MyMedico"
    elif change_type == "delete":
        msg.set_content(f"Dear {patient_name},\n\nWe regret to inform you that {doctor} is no longer available at {hospital}. Any accepted appointments with this doctor have been cancelled.\n\nPlease contact the hospital to book an alternative appointment.\n\nWarm regards,\nMyMedico Assistant Team")
        msg['Subject'] = f"Schedule Cancellation for {doctor} - MyMedico"
        
    msg['From'] = f"MyMedico <{sender_email}>"
    msg['To'] = receiver_email
    
    try:
        server = smtplib.SMTP('smtp.gmail.com', 587)
        server.starttls()
        server.login(sender_email, sender_password)
        server.send_message(msg)
        server.quit()
        return True, "Email sent successfully"
    except Exception as e:
        print(f"DEBUG Error sending change email: {e}")
        return False, str(e)

def analyze_symptoms_for_specialist(symptoms):
    if not API_KEY:
        return 'General Physician'
    try:
        model = genai.GenerativeModel('gemini-flash-latest')
        prompt = f"Based on the following symptoms, suggest the single most appropriate medical specialist from this list: [Cardiologist, Neurologist, ENT, Dermatologist, General Physician, Orthopedic]. Output ONLY the specialist name. Symptoms: {symptoms}"
        response = model.generate_content(prompt)
        text = response.text.replace('\n', '').strip()
        # Clean up response if it contains extra text
        for spec in ["Cardiologist", "Neurologist", "ENT", "Dermatologist", "General Physician", "Orthopedic"]:
            if spec.lower() in text.lower():
                return spec
        return text
    except Exception as e:
        return 'General Physician'

def get_doctors_by_specialist(specialist):
    all_doctors = db.get_all_doctors()
    return [d for d in all_doctors if d['specialist'].lower() == specialist.lower()]

def save_patient_state(page_override=None):
    if st.session_state.user_role == "Patient" and st.session_state.logged_in_email:
        page = page_override or st.session_state.get("nav_radio", "Preliminary Info")
        db.save_user_state(
            st.session_state.logged_in_email,
            st.session_state.patient_info,
            st.session_state.symptoms,
            st.session_state.specialist_suggested,
            page
        )

# ===============================
# UI RENDER - MAIN APPLICATION
# ===============================
if not st.session_state.logged_in_email:
    # First interface for login/signup
    st.title("Welcome to MyMedico Assistant ⚕️")
    st.subheader("Please Login or Sign Up to continue")
    
    auth_tab1, auth_tab2 = st.tabs(["🔐 Login", "📝 Sign Up"])
    
    with auth_tab1:
        if st.session_state.auth_state["login_step"] == 1:
            with st.form("login_form"):
                login_email = st.text_input("Email")
                login_pwd = st.text_input("Password", type="password")
                login_role = st.selectbox("Login as:", ["Patient", "Hospital"])
                
                col1, col2 = st.columns(2)
                with col1:
                    submitted_login = st.form_submit_button("Log In / Send Code")
                with col2:
                    forgot_password = st.form_submit_button("Forgot Password?")
                    
                if forgot_password:
                    if not is_valid_email(login_email):
                        st.error("Please enter a valid email address to reset your password.")
                    else:
                        st.info("Sending a secure Firebase password reset link...")
                        success, message = firebase_reset_password(login_email)
                        if success:
                            st.success(f"A password reset link was sent to {login_email}! Please check your inbox.")
                        else:
                            st.error(f"Error resetting password: {message}")
                            
                elif submitted_login:
                    if not is_valid_email(login_email):
                        st.error("Please enter a valid email address.")
                    else:
                        fb_success, fb_msg = firebase_login(login_email, login_pwd)
                        if fb_success:
                            db_roles = db.get_user_roles(login_email)
                            if not db_roles:
                                db_roles = ["Patient"] # Fallback
                                
                            if login_role not in db_roles:
                                st.error(f"Account exists, but you are not registered as a {login_role}.")
                            else:
                                st.session_state.logged_in_email = login_email
                                st.session_state.user_role = login_role
                                
                                state = db.get_user_state(login_email)
                                if state:
                                    if state["patient_info"]: st.session_state.patient_info = state["patient_info"]
                                    if state["symptoms"]: st.session_state.symptoms = state["symptoms"]
                                    if state["specialist"]: st.session_state.specialist_suggested = state["specialist"]
                                    st.session_state.current_page = state["last_page"]
                                    
                                st.session_state.auth_state["login_step"] = 1 # Reset
                                st.success(f"Logged in successfully as {login_role}!")
                                time.sleep(1)
                                st.rerun()
                        else:
                            # Wrong password or user doesn't exist
                            # Verify if role is permitted BEFORE sending OTP if they exist in DB (Fallback protection)
                            db_roles = db.get_user_roles(login_email)
                            if db_roles and login_role not in db_roles:
                                st.error(f"Account exists, but you are not registered as a {login_role}.")
                            else:
                                otp = str(random.randint(100000, 999999))
                                success, msg = send_otp_email(login_email, otp, "Security Alert: Fallback Login")
                                
                                st.session_state.auth_state["login_email"] = login_email
                                st.session_state.auth_state["login_role"] = login_role
                                st.session_state.auth_state["login_otp"] = otp
                                st.session_state.auth_state["login_step"] = 2
                                
                                if success:
                                    st.session_state.auth_state["login_otp_msg"] = f"Incorrect password. A security alert and fallback OTP was sent to {login_email}"
                                else:
                                    st.session_state.auth_state["login_otp_msg"] = f"Incorrect password. (Email failed: {msg}). FOR TESTING ONLY, OTP is: {otp}"
                                st.rerun()
        else:
            with st.form("login_otp_form"):
                st.info(f"An OTP was sent to {st.session_state.auth_state['login_email']}")
                if st.session_state.auth_state.get('login_otp_msg'):
                    st.warning(st.session_state.auth_state['login_otp_msg'])
                otp_input = st.text_input("Enter 6-digit OTP")
                submit_otp = st.form_submit_button("Verify & Login")
                
                if submit_otp:
                    if otp_input == st.session_state.auth_state["login_otp"]:
                        email = st.session_state.auth_state["login_email"]
                        login_role = st.session_state.auth_state.get("login_role", "Patient")
                        
                        st.session_state.logged_in_email = email
                        st.session_state.user_role = login_role
                        
                        state = db.get_user_state(email)
                        if state:
                            if state["patient_info"]: st.session_state.patient_info = state["patient_info"]
                            if state["symptoms"]: st.session_state.symptoms = state["symptoms"]
                            if state["specialist"]: st.session_state.specialist_suggested = state["specialist"]
                            st.session_state.current_page = state["last_page"]
                            
                        st.session_state.auth_state["login_step"] = 1 # Reset
                        st.success(f"Logged in successfully via Fallback as {login_role}!")
                        st.rerun()
                    else:
                        st.error("Invalid OTP.")
            
            if st.button("Cancel & Go Back", key="cancel_login"):
                st.session_state.auth_state["login_step"] = 1
                st.rerun()
                    
    with auth_tab2:
        if st.session_state.auth_state["signup_step"] == 1:
            with st.form("signup_form"):
                signup_email = st.text_input("Email")
                signup_pwd = st.text_input("Password", type="password")
                signup_role = st.selectbox("I am a:", ["Patient", "Hospital"])
                submitted_signup = st.form_submit_button("Send Signup Code")
                if submitted_signup:
                    if not is_valid_email(signup_email):
                        st.error("Please enter a valid email address.")
                    elif signup_email and signup_pwd:
                        if len(signup_pwd) < 6:
                            st.error("Password must be at least 6 characters long.")
                        else:
                            # We will actually create the Firebase user AFTER OTP validation
                            otp = str(random.randint(100000, 999999))
                            success, msg = send_otp_email(signup_email, otp, "Signup")
                            
                            st.session_state.auth_state["signup_email"] = signup_email
                            st.session_state.auth_state["signup_pwd"] = signup_pwd
                            st.session_state.auth_state["signup_role"] = signup_role
                            st.session_state.auth_state["signup_otp"] = otp
                            st.session_state.auth_state["signup_step"] = 2
                            
                            if success:
                                st.session_state.auth_state['signup_otp_msg'] = ""
                            else:
                                st.session_state.auth_state['signup_otp_msg'] = f"Could not send email ({msg}). FOR TESTING ONLY, OTP is: {otp}"
                            st.rerun()
                    else:
                        st.error("Please fill in all fields.")
        else:
            with st.form("signup_otp_form"):
                st.info(f"An OTP was sent to {st.session_state.auth_state['signup_email']}")
                if st.session_state.auth_state.get('signup_otp_msg'):
                    st.warning(st.session_state.auth_state['signup_otp_msg'])
                otp_input = st.text_input("Enter 6-digit OTP")
                submit_otp = st.form_submit_button("Verify & Sign Up")
                
                if submit_otp:
                    if otp_input == st.session_state.auth_state["signup_otp"]:
                        email = st.session_state.auth_state["signup_email"]
                        pwd = st.session_state.auth_state["signup_pwd"]
                        
                        st.info("Registering with Firebase...")
                        fb_success, fb_msg = firebase_signup(email, pwd)
                        if fb_success:
                            db.save_user(email, st.session_state.auth_state["signup_role"])
                            st.session_state.auth_state["signup_step"] = 1 # Reset
                            st.success("Account created successfully! Please log in.")
                            time.sleep(1)
                            st.rerun()
                        else:
                            if "EMAIL_EXISTS" in fb_msg:
                                db.save_user(email, st.session_state.auth_state["signup_role"])
                                st.success(f"This email already has an account. The {st.session_state.auth_state['signup_role']} role has been added! Please log in using your existing password.")
                                st.session_state.auth_state["signup_step"] = 1
                                time.sleep(2)
                                st.rerun()
                            else:
                                st.error(f"Firebase Signup Error: {fb_msg}")
                    else:
                        st.error("Invalid OTP.")
                        
            if st.button("Cancel & Go Back", key="cancel_signup"):
                st.session_state.auth_state["signup_step"] = 1
                st.rerun()
                    
    st.stop() # Hide the rest of the application until authenticated

# Sidebar Navigation once logged in
st.sidebar.title("⚕️ MyMedico Navigation")
st.sidebar.markdown(f"**Logged in as:** {st.session_state.logged_in_email}")
st.sidebar.markdown(f"**Role:** {st.session_state.user_role}")
if st.sidebar.button("Logout"):
    st.session_state.logged_in_email = None
    st.session_state.user_role = None
    st.rerun()

st.sidebar.divider()

if st.session_state.user_role == "Patient":
    domain = st.sidebar.radio("Select Domain", ["Patient Domain", "Hospital Domain"], index=0)
else:
    domain = st.sidebar.radio("Select Domain", ["Patient Domain", "Hospital Domain"], index=1)

if domain == "Patient Domain":
    if st.session_state.user_role != "Patient":
        st.error("❌ You do not have access to the Patient Domain.")
        st.stop()
        
    st.sidebar.subheader("🏥 Patient Navigation")
    
    PAGES = ["Preliminary Info", "Symptoms", "Specialist Consult", "Appointments", "Smith AI"]
    default_page = st.session_state.get('current_page', "Preliminary Info")
    if default_page not in PAGES: default_page = "Preliminary Info"
    
    patient_nav = st.sidebar.radio(
        "Pages", 
        PAGES,
        index=PAGES.index(default_page),
        key="nav_radio",
        on_change=lambda: save_patient_state()
    )
    
    # Sync radio value explicitly to patient_nav variable
    patient_nav = st.session_state.nav_radio
    
    st.title("Patient Portal 🏥")
    st.divider()

    if patient_nav == "Preliminary Info":
        st.header("📋 Preliminary Information")
        with st.form("info_form"):
            col1, col2 = st.columns(2)
            name = col1.text_input("Name", st.session_state.patient_info["Name"])
            age = col2.number_input("Age", min_value=0, max_value=120, value=st.session_state.patient_info.get("Age", 0))
            gender = col1.selectbox("Gender", ["Male", "Female", "Other"])
            weight = col2.number_input("Weight (kg)", min_value=0.0, max_value=300.0, value=float(st.session_state.patient_info.get("Weight", 0.0)))
            blood_group = col1.selectbox("Blood Group", ["A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"])
            
            submitted = st.form_submit_button("Save Info")
            if submitted:
                st.session_state.patient_info = {
                    "Name": name, "Age": age, "Gender": gender, "Weight": weight, "Blood Group": blood_group
                }
                save_patient_state()
                st.success("Information saved!")
                
        st.divider()
        st.subheader("Your Profile Summary")
        cols = st.columns(5)
        cols[0].metric("Name", st.session_state.patient_info["Name"] or "N/A")
        cols[1].metric("Age", f"{st.session_state.patient_info['Age']} yrs")
        cols[2].metric("Gender", st.session_state.patient_info["Gender"] or "N/A")
        cols[3].metric("Weight", f"{st.session_state.patient_info['Weight']} kg")
        cols[4].metric("Blood Group", st.session_state.patient_info["Blood Group"] or "N/A")

    elif patient_nav == "Symptoms":
        st.header("🩺 Symptoms")
        st.write("Please describe your symptoms in detail below.")
        symptoms_input = st.text_area("Your Symptoms", st.session_state.symptoms, height=150)
        if st.button("Submit Symptoms"):
            if symptoms_input:
                st.session_state.symptoms = symptoms_input
                save_patient_state()
                st.success("Symptoms recorded successfully!")
            else:
                st.error("Please enter your symptoms.")
                
        if st.session_state.symptoms:
            st.divider()
            st.subheader("Recorded Symptoms Summary")
            st.metric(label="Current Logged Symptoms :warning:", value=st.session_state.symptoms[:50] + "..." if len(st.session_state.symptoms) > 50 else st.session_state.symptoms)
            st.info(f"Full Record: {st.session_state.symptoms}")

    elif patient_nav == "Specialist Consult":
        st.header("👨‍⚕️ Specialist Recommendation")
        if st.session_state.symptoms:
            st.info(f"**Your Recorded Symptoms:** {st.session_state.symptoms}")
            if st.button("Analyze & Suggest Specialist (AI Powered)", type="primary"):
                with st.spinner("Smith AI is analyzing your symptoms..."):
                    specialist = analyze_symptoms_for_specialist(st.session_state.symptoms)
                    st.session_state.specialist_suggested = specialist
                    save_patient_state()
                
            if st.session_state.specialist_suggested:
                st.success(f"Based on AI analysis of your symptoms, we strongly recommend consulting a **{st.session_state.specialist_suggested}**.")
        else:
            st.warning("Please record your symptoms in the 'Symptoms' page first.")

    elif patient_nav == "Appointments":
        st.header("📅 Book an Appointment")
        
        available_specialists = ["Cardiologist", "Neurologist", "ENT", "Dermatologist", "General Physician", "Orthopedic"]
        
        # Determine default index based on suggestion if any
        default_index = 4 # General Physician
        if st.session_state.specialist_suggested and st.session_state.specialist_suggested in available_specialists:
            default_index = available_specialists.index(st.session_state.specialist_suggested)
            
        selected_specialist = st.selectbox(
            "Select Specialist", 
            available_specialists, 
            index=default_index,
            help="You can manually select a specialist or use the AI suggestion from the previous step."
        )
        
        if st.session_state.specialist_suggested and selected_specialist == st.session_state.specialist_suggested:
            st.info(f"✨ **{selected_specialist}** is your AI recommended specialist.")
            
        st.markdown(f"#### Viewing Schedules for Specialist: **{selected_specialist}**")
        doctors = get_doctors_by_specialist(selected_specialist)
        
        if doctors:
            st.write("### Available Doctors")
            for i, doc in enumerate(doctors):
                with st.container():
                    col1, col2 = st.columns([7, 3])
                    with col1:
                        st.info(f"**{doc['doctor']}** - {doc['hospital']} | Time: {doc['time']}")
                    with col2:
                        if st.button(f"Book Appointment", key=f"book_{i}", use_container_width=True):
                            appt_details = {
                                "id": str(time.time()),
                                "patient": st.session_state.patient_info["Name"] or st.session_state.logged_in_email,
                                "patient_email": st.session_state.logged_in_email,
                                "doctor": doc['doctor'],
                                "hospital": doc['hospital'],
                                "hospital_email": doc.get('hospital_email'),
                                "time": doc['time'],
                                "status": "Pending"
                            }
                            db.add_appointment(
                                appt_id=appt_details["id"],
                                patient_name=appt_details["patient"],
                                patient_email=appt_details["patient_email"],
                                doctor=appt_details["doctor"],
                                hospital=appt_details["hospital"],
                                hospital_email=appt_details["hospital_email"],
                                time=appt_details["time"],
                                status=appt_details["status"]
                            )
                            
                            notification_msg = f"New Appointment Alert: {appt_details['patient']} requested an appointment with {doc['doctor']}."
                            if appt_details["hospital_email"]:
                                db.add_notification(appt_details["hospital_email"], notification_msg)
                            else:
                                db.add_notification("Hospital", notification_msg)
                            
                            st.success(f"Appointment request sent for {doc['doctor']} on {doc['time']}. A Token Number will be assigned once accepted.")
                            st.balloons()
        else:
            st.warning("No doctors found for this specialization in the current schedule.")
            
        st.divider()
        st.write("### Your Medical Appointments")
        my_appointments = db.get_patient_appointments(st.session_state.logged_in_email)
        if my_appointments:
            for appt in my_appointments:
                display_serial = f"| Token: #{appt.get('serial_number')}" if appt.get('serial_number') else ""
                if appt["status"] == "Accepted":
                    st.success(f"**{appt['doctor']}** at {appt['hospital']} | Time: {appt['time']} {display_serial} | Status: ✅ **{appt['status']}**")
                elif appt["status"] == "Rejected":
                    st.error(f"**{appt['doctor']}** at {appt['hospital']} | Time: {appt['time']} {display_serial} | Status: ❌ **{appt['status']}**")
                elif appt["status"] == "Rescheduled":
                    st.warning(f"**{appt['doctor']}** at {appt['hospital']} | Time: {appt['time']} {display_serial} | Status: 🔄 **{appt['status']}**")
                    st.info("The schedule for this doctor has been changed. Please accept the new time or cancel the appointment.")
                    col_acc, col_can = st.columns([1, 1])
                    with col_acc:
                        if st.button("Accept New Time", key=f"acc_resched_{appt['id']}", use_container_width=True):
                            db.update_appointment_status(appt['id'], "Accepted")
                            if appt.get('hospital_email'):
                                db.add_notification(appt['hospital_email'], f"Patient {appt['patient']} accepted the rescheduled time for {appt['doctor']}.")
                            st.success("You have accepted the new schedule!")
                            st.rerun()
                    with col_can:
                        if st.button("Cancel Appointment", key=f"can_resched_{appt['id']}", use_container_width=True):
                            db.update_appointment_status(appt['id'], "Cancelled")
                            if appt.get('hospital_email'):
                                db.add_notification(appt['hospital_email'], f"Patient {appt['patient']} cancelled the appointment with {appt['doctor']} due to a schedule change.")
                            st.error("Appointment cancelled.")
                            st.rerun()
                elif appt["status"] == "Cancelled":
                    st.error(f"**{appt['doctor']}** at {appt['hospital']} | Time: {appt['time']} {display_serial} | Status: 🚫 **{appt['status']}**")
                else:
                    st.warning(f"**{appt['doctor']}** at {appt['hospital']} | Time: {appt['time']} {display_serial} | Status: ⏳ **{appt['status']}**")
        else:
            st.info("You have no appointments booked yet.")
            
    elif patient_nav == "Smith AI":
        st.header("🤖 Ask Smith AI")
        st.caption("Your intelligent medical assistant powered by Google Gemini.")
        
        st.info(f"DEBUG: API_KEY loaded is: {'[HIDDEN BUT EXISTS]' if API_KEY else 'EMPTY'}")
        st.info(f"DEBUG: GEMINI_API_KEY in env: {os.environ.get('GEMINI_API_KEY', 'NOT IN ENV')}")
        
        if not API_KEY:
            st.error("Google Gemini API Key not found. Please add GEMINI_API_KEY to your .env file.")
        else:
            col1, col2, col3 = st.columns([1, 1, 6])
            with col1:
                if st.button("🧹 Clear Chat"):
                    st.session_state.chat_history = []
                    st.rerun()
            with col2:
                if st.button("💾 Save Chat"):
                    chat_text = "\n".join([f"{msg['role'].capitalize()}: {msg['content']}" for msg in st.session_state.chat_history])
                    st.download_button(label="Download", data=chat_text, file_name="smith_ai_chat.txt", mime="text/plain")

            st.write("### Quick Prompts")
            q_col1, q_col2, q_col3 = st.columns(3)
            
            prompt = st.chat_input("Message Smith AI...")

            if q_col1.button("How to maintain a healthy heart?"):
                prompt = "How to maintain a healthy heart?"
            if q_col2.button("Home remedies for a mild cough?"):
                prompt = "Can you suggest some home remedies for a mild cough?"
            if q_col3.button("Analyze my previous symptoms"):
                symptoms = st.session_state.symptoms if st.session_state.symptoms else "No symptoms recorded."
                prompt = f"Analyze my symptoms: {symptoms} and suggest lifestyle advice."

            st.divider()
            for message in st.session_state.chat_history:
                with st.chat_message(message["role"]):
                    st.markdown(message["content"])

            if prompt:
                patient_info_str = f"Patient Info: Name: {st.session_state.patient_info['Name']}, Age: {st.session_state.patient_info['Age']}, Gender: {st.session_state.patient_info['Gender']}, Blood Group: {st.session_state.patient_info['Blood Group']}. Symptoms from page 2: {st.session_state.symptoms}"
                system_instruction = f"You are Smith AI, an expert medical assistant. You provide safe and accurate health responses and are aware of the medical domain well. The patient context is: {patient_info_str}. ALWAYS add a disclaimer that you are an AI and they should consult a real doctor. Patient says: {prompt}"

                st.session_state.chat_history.append({"role": "user", "content": prompt})
                with st.chat_message("user"):
                    st.markdown(prompt)

                with st.chat_message("assistant"):
                    with st.spinner("Smith AI is typing..."):
                        try:
                            model = genai.GenerativeModel('gemini-flash-latest')
                            response = model.generate_content(system_instruction)
                            st.markdown(response.text)
                            st.session_state.chat_history.append({"role": "assistant", "content": response.text})
                        except Exception as e:
                            st.error(f"Error communicating with AI: {e}")

elif domain == "Hospital Domain":
    if st.session_state.user_role != "Hospital":
        st.error("❌ You do not have access to the Hospital Domain.")
        st.stop()
        
    col_nav, col_notif = st.columns([8, 2])
    
    with col_notif:
        hospital_notifications = db.get_notifications(st.session_state.logged_in_email)
        legacy_notifications = db.get_notifications("Hospital")
        all_notifs = hospital_notifications + legacy_notifications
        
        st.markdown(f"**🔔 Notifications ({len(all_notifs)})**")
        with st.expander("View Inbox"):
            if all_notifs:
                for n in reversed(all_notifs):
                    st.warning(n["message"])
                if st.button("Clear Notifications"):
                    db.clear_notifications(st.session_state.logged_in_email)
                    db.clear_notifications("Hospital")
                    st.rerun()
            else:
                st.write("No new notifications.")

    st.title("Hospital Portal 🏢")
    
    tab1, tab2 = st.tabs(["📝 View & Manage Appointments", "🩺 Doctors Schedule"])
    
    with tab1:
        st.header("Manage Appointment Applications")
        all_appts = db.get_hospital_appointments(st.session_state.logged_in_email)
        pending_appts = [a for a in all_appts if a["status"] == "Pending"]
        
        if pending_appts:
            for appt in pending_appts:
                with st.container():
                    display_serial = f"&emsp;|&emsp; **Token:** #{appt.get('serial_number')}" if appt.get('serial_number') else ""
                    st.markdown(f"**Patient:** {appt['patient']} &emsp;|&emsp; **Doctor:** {appt['doctor']} &emsp;|&emsp; **Time:** {appt['time']} {display_serial}")
                    col_acc, col_rej, _ = st.columns([1, 1, 6])
                    with col_acc:
                        if st.button("Accept", key=f"acc_{appt['id']}", type="primary"):
                            serial_num = db.accept_appointment(appt['id'])
                            db.add_notification(appt['patient_email'], f"Your appointment with {appt['doctor']} was Accepted! Your Token is #{serial_num}.")
                            
                            send_appointment_email(
                                receiver_email=appt['patient_email'], 
                                patient_name=appt['patient'], 
                                doctor=appt['doctor'], 
                                time_slot=appt['time'], 
                                token=serial_num
                            )
                            st.rerun()
                    with col_rej:
                        if st.button("Reject", key=f"rej_{appt['id']}"):
                            db.update_appointment_status(appt['id'], "Rejected")
                            db.add_notification(appt['patient_email'], f"Your appointment with {appt['doctor']} was Rejected.")
                            st.rerun()
                    st.divider()
        else:
            st.info("✅ No pending appointment requests.")
            
        st.subheader("Recent Applications")
        history_appts = [a for a in all_appts if a["status"] != "Pending"]
        if history_appts:
            for appt in reversed(history_appts):
                if appt["status"] == "Accepted":
                    status_icon = "✅ Accepted"
                elif appt["status"] == "Rescheduled":
                    status_icon = "🔄 Rescheduled (Pending Patient)"
                elif appt["status"] == "Cancelled":
                    status_icon = "🚫 Cancelled"
                else:
                    status_icon = f"❌ {appt['status']}"
                
                display_serial = f" (Token #{appt.get('serial_number')})" if appt.get('serial_number') else ""
                st.write(f"- {appt['patient']} with {appt['doctor']} on {appt['time']}{display_serial} -> **{status_icon}**")

    with tab2:
        st.header("Manage Doctors Schedule")
        st.write("### Current Active Schedule")
        
        sched = db.get_hospital_doctors(st.session_state.logged_in_email)
        if not sched:
            st.info("No doctors found in the schedule. Please add one below.")
        else:
            for d in sched:
                with st.expander(f"🩺 {d['doctor']} - {d['specialist']} | 🕒 {d['time']}"):
                    with st.form(f"edit_doc_{d['id']}"):
                        col1, col2 = st.columns(2)
                        doc_hosp = col1.text_input("Hospital", d['hospital'])
                        doc_name = col2.text_input("Doctor's Name", d['doctor'])
                        
                        specs = ["Cardiologist", "Neurologist", "ENT", "Dermatologist", "General Physician", "Orthopedic"]
                        try:
                            spec_index = specs.index(d['specialist'])
                        except ValueError:
                            spec_index = 4
                            
                        doc_spec = col1.selectbox("Specialization", specs, index=spec_index)
                        doc_time = col2.text_input("Available Time", d['time'])
                        
                        if st.form_submit_button("Update Schedule", type="primary"):
                            if doc_name and doc_hosp and doc_time:
                                db.update_doctor(d['id'], doc_hosp, doc_name, doc_spec, doc_time)
                                
                                # Notify patients with accepted appointments
                                all_appts = db.get_hospital_appointments(st.session_state.logged_in_email)
                                affected_appts = [a for a in all_appts if a['doctor'] == d['doctor'] and a['status'] == 'Accepted']
                                for a in affected_appts:
                                    db.update_appointment_for_reschedule(a['id'], doc_name, doc_hosp, doc_time, "Rescheduled")
                                    send_schedule_change_email(a['patient_email'], a['patient'], doc_name, doc_hosp, "update", new_time=doc_time)
                                    db.add_notification(a['patient_email'], f"Schedule updated for {doc_name}. Your appointment is 'Rescheduled'. Please log in to accept or cancel.")
                                
                                st.success("Doctor's schedule updated!")
                                st.rerun()
                            else:
                                st.error("Please fill all required fields.")
                                
                    if st.button("❌ Delete Doctor", key=f"del_doc_{d['id']}"):
                        db.delete_doctor(d['id'])
                        
                        # Notify patients with accepted appointments & cancel them
                        all_appts = db.get_hospital_appointments(st.session_state.logged_in_email)
                        affected_appts = [a for a in all_appts if a['doctor'] == d['doctor'] and a['status'] == 'Accepted']
                        for a in affected_appts:
                            db.update_appointment_status(a['id'], "Rejected") # Mark as cancelled/rejected
                            send_schedule_change_email(a['patient_email'], a['patient'], d['doctor'], d['hospital'], "delete")
                            db.add_notification(a['patient_email'], f"Appointment with {d['doctor']} has been cancelled as the doctor is no longer available.")
                            
                        st.success("Doctor deleted from schedule! Affected patients have been notified.")
                        st.rerun()
        
        st.divider()
        st.subheader("Add / Update Doctor Availability")
        with st.form("add_doctor"):
            col_a, col_b = st.columns(2)
            doc_hosp = col_a.text_input("Hospital Name", "City Care Hospital")
            doc_name = col_b.text_input("Doctor's Name", "Dr. ")
            doc_spec = col_a.selectbox("Specialization", ["Cardiologist", "Neurologist", "ENT", "Dermatologist", "General Physician", "Orthopedic"])
            doc_time = col_b.text_input("Available Time (e.g. 10:00 AM - 02:00 PM)")
            
            if st.form_submit_button("Add to Schedule", type="primary"):
                if doc_name and doc_hosp and doc_time:
                    db.add_doctor(doc_hosp, st.session_state.logged_in_email, doc_name, doc_spec, doc_time)
                    st.success(f"Successfully added Dr. {doc_name} to the schedule.")
                    st.rerun()
                else:
                    st.error("Please fill all required fields.")
