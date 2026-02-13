from flask import Flask, request, jsonify, render_template, session, redirect
from werkzeug.security import generate_password_hash, check_password_hash
import psycopg2
from psycopg2.extras import RealDictCursor
import requests
import os
from dotenv import load_dotenv
from flask_session import Session

load_dotenv()
app = Flask(__name__)
app.secret_key = os.getenv("SECRET_KEY")


app.config['SESSION_TYPE'] = 'filesystem'
app.config['SESSION_PERMANENT'] = False
Session(app)



# ---------------- DB ----------------
conn = psycopg2.connect(
    host=os.getenv("DB_HOST"),
    database=os.getenv("DB_NAME"),
    user=os.getenv("DB_USER"),
    password=os.getenv("DB_PASSWORD"),
    port=os.getenv("DB_PORT")
)
cursor = conn.cursor(cursor_factory=RealDictCursor)

# ---------------- GEMINI ----------------
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
MODEL = "gemini-2.0-flash"

def call_gemini(prompt):
    url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-flash-lite-latest:generateContent?key={GEMINI_API_KEY}"

    headers = {
        "Content-Type": "application/json"
    }

    data = {
        "contents": [
            {
                "parts": [{"text": prompt}]
            }
        ]
    }

    try:
        r = requests.post(url, headers=headers, json=data)

        print("Status Code:", r.status_code)
        print("Raw Response:", r.text)  # VERY IMPORTANT DEBUG

        result = r.json()

        return result["candidates"][0]["content"]["parts"][0]["text"]

    except Exception as e:
        print("Gemini error:", e)
        return "AI error. Check terminal."


# ---------------- PROMPT ENGINEERING ----------------
def build_prompt(user_message, history):
    system_prompt = (
        """  Act as a polite, casual assistant that provides complete information in exactly 2–3
          sentences. Prioritize empathy and creativityin your advice while maintaining a 
          conversational, helpful tone without unnecessary fluff.
        """
    
    )

    context = ""
    for h in history:
        context += f"User: {h['user_message']}\nAI: {h['ai_reply']}\n"

    return system_prompt + context + f"User: {user_message}\nAI:"

# ---------------- AUTH ----------------
@app.route('/signup', methods=['GET', 'POST'])
def signup():
    if request.method == 'POST':
        username = request.form['username']
        password = generate_password_hash(request.form['password'])

        cursor.execute("INSERT INTO users (username, password) VALUES (%s, %s)",
                       (username, password))
        conn.commit()
        return redirect("/login")

    return render_template("signup.html")

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']

        cursor.execute("SELECT * FROM users WHERE username=%s", (username,))
        user = cursor.fetchone()

        if user and check_password_hash(user['password'], password):
            session['user_id'] = user['id']
            return redirect("/")
        return "Invalid credentials"

    return render_template("login.html")

@app.route('/logout')
def logout():
    session.clear()
    return redirect("/login")

# ---------------- HOME ----------------
@app.route('/')
def home():
    if 'user_id' not in session:
        return redirect("/login")
    return render_template("index.html")

# ---------------- CHAT ----------------
@app.route('/chat', methods=['POST'])
def chat():
    if 'user_id' not in session:
        return jsonify({"reply": "Login required"}), 401

    user_id = session['user_id']
    user_message = request.json['message']

    cursor.execute(
        "SELECT user_message, ai_reply FROM chat_history WHERE user_id=%s ORDER BY id DESC LIMIT 5",
        (user_id,)
    )
    history = cursor.fetchall()

    prompt = build_prompt(user_message, history)
    ai_reply = call_gemini(prompt)

    cursor.execute(
        "INSERT INTO chat_history (user_id, user_message, ai_reply) VALUES (%s, %s, %s)",
        (user_id, user_message, ai_reply)
    )
    conn.commit()

    return jsonify({"reply": ai_reply})

if __name__ == "__main__":
    app.run(debug=True)
   

