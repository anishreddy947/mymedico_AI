import os
import google.generativeai as genai
from dotenv import load_dotenv

env_path = os.path.join(os.path.dirname(__file__), '.env')
load_dotenv(env_path, override=True)
API_KEY = os.getenv("GEMINI_API_KEY")

genai.configure(api_key=API_KEY)

models_to_test = [
    'gemini-1.5-flash',
    'gemini-1.5-pro',
    'gemini-2.0-flash',
    'gemini-2.0-flash-lite',
    'gemini-flash-latest',
    'gemini-pro-latest'
]

for m in models_to_test:
    print(f"Testing {m}...")
    try:
        model = genai.GenerativeModel(m)
        response = model.generate_content("reply with ok")
        print(f"SUCCESS {m}: {response.text.strip()}")
    except Exception as e:
        print(f"FAILED {m}: {str(e)}")
