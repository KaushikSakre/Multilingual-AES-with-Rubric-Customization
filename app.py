from flask import Flask, render_template, request, redirect, url_for, session, jsonify
import os
import hmac
import bcrypt
import json
import re
import psycopg
from psycopg.rows import dict_row
from dotenv import load_dotenv

load_dotenv()

import limits
from structure_service import generate_essay_structure, edit_essay_structure
from evaluation_service import evaluate_essay
#from feedback_service import generate_feedback 

app = Flask(__name__, static_folder='public/static', static_url_path='/static')
app.secret_key = os.environ['SECRET_KEY']

DATABASE_URL = os.environ['DATABASE_URL']
# Admin accounts can only be registered with this code. Unset means no new admins.
ADMIN_SIGNUP_CODE = os.getenv('ADMIN_SIGNUP_CODE')

def get_db_connection():
    return psycopg.connect(DATABASE_URL, row_factory=dict_row)

def is_admin():
    return session.get('role') == 'admin'

# Home
@app.route('/')
def home():
    if session.get('role') == 'user':
        return redirect(url_for('user_dashboard'))
    if is_admin():
        return redirect(url_for('admin_dashboard'))
    return render_template('home.html')

# Login
@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        role = request.form['role']

        ip = limits.client_ip()
        user_key = f"login:{ip}:{username[:100]}"
        conn = get_db_connection()
        attempt = limits.take(conn, (user_key, limits.LOGIN_PER_USER), (f"login-ip:{ip}", limits.LOGIN_PER_IP))
        if not attempt:
            conn.close()
            return render_template('auth/login.html', error="Too many failed attempts. Please wait 15 minutes and try again.", username=username), 429

        cursor = conn.cursor()
        cursor.execute("SELECT * FROM users WHERE username = %s", (username,))
        user = cursor.fetchone()
        cursor.close()

        if user and bcrypt.checkpw(password.encode('utf-8'), user['password'].encode('utf-8')) and user['role'] == role:
            limits.forget(conn, user_key)
            limits.give_back(conn, attempt)
            conn.close()
            session['username'] = user['username']
            session['role'] = user['role']
            session['user_id'] = user['id']
            return redirect(url_for('user_dashboard') if role == "user" else url_for('admin_dashboard'))

        conn.close()
        return render_template('auth/login.html', error="Wrong username, password or role.", username=username), 401
    
    return render_template('auth/login.html')

# Register
@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form['username']
        raw_password = request.form['password']
        role = request.form.get('role')

        if role not in ('user', 'admin'):
            return render_template('auth/register.html', error="Choose a valid role.", username=username), 400
        if role == 'admin':
            code = request.form.get('admin_code', '')
            conn = get_db_connection()
            code_attempt = limits.take(conn, (f"admin-code:{limits.client_ip()}", limits.ADMIN_CODE_PER_IP))
            conn.close()
            if not code_attempt:
                return render_template('auth/register.html', error="Too many admin code attempts. Please try again in an hour.", username=username), 429
            if not ADMIN_SIGNUP_CODE or not hmac.compare_digest(code.encode('utf-8'), ADMIN_SIGNUP_CODE.encode('utf-8')):
                return render_template('auth/register.html', error="That admin code is not correct.", username=username), 403

        hashed_password = bcrypt.hashpw(raw_password.encode('utf-8'), bcrypt.gensalt())

        conn = get_db_connection()
        if role == 'admin':
            limits.give_back(conn, code_attempt)  # the code was right, so it does not count
        if not limits.take(conn, (f"register:{limits.client_ip()}", limits.REGISTER_PER_IP)):
            conn.close()
            return render_template('auth/register.html', error="Too many new accounts from your network. Please try again later.", username=username), 429
        cursor = conn.cursor()
        cursor.execute(
            "INSERT INTO users (username, password, role) VALUES (%s, %s, %s) "
            "ON CONFLICT (username) DO NOTHING RETURNING id",
            (username, hashed_password.decode('utf-8'), role)
        )
        new_user = cursor.fetchone()
        conn.commit()
        cursor.close()
        conn.close()

        if not new_user:
            return render_template('auth/register.html', error="That username is already taken.", username=username), 409
        user_id = new_user['id']

        session['username'] = username
        session['role'] = role
        session['user_id'] = user_id

        return redirect(url_for('user_dashboard') if role == "user" else url_for('admin_dashboard'))

    return render_template('auth/register.html')

# Logout
@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('login'))

@app.route('/dashboard', methods=['GET', 'POST'])
def user_dashboard():
    if 'username' not in session or session['role'] != 'user':
        return redirect(url_for('login'))

    language = request.form.get('language') or session.get('selected_language')
    if request.method == 'POST' and language:
        session['selected_language'] = language  # store for reuse

    if not language:
        return redirect(url_for('select_language'))

    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("""
        SELECT r.id, r.topic, r.difficulty_level, r.standard, r.language, r.structure, u.username AS created_by
        FROM rubrics r
        JOIN users u ON r.created_by = u.id
        WHERE r.language = %s
        ORDER BY r.created_at DESC
    """, (language,))
    topics = cursor.fetchall()

    cursor.close()
    conn.close()

    return render_template('user/dashboard.html', topics=topics, selected_language=language)




# Admin Dashboard
@app.route('/admin_dashboard')
def admin_dashboard():
    if 'username' not in session or session['role'] != 'admin':
        return redirect(url_for('login'))
    return render_template('admin/dashboard.html')

# Generate Structure
@app.route('/generate_structure', methods=['POST'])
def generate_structure():
    if not is_admin():
        return jsonify({"error": "Admin login required"}), 403

    data = request.get_json()
    topic = data.get('topic')
    difficulty_level = data.get('difficulty')
    standard = data.get('standard')
    language = data.get('language')  # typo fixed: was langauge

    raw_response = generate_essay_structure(topic, difficulty_level, standard, language)

    # Step 1: Ensure it's a string
    if isinstance(raw_response, dict):
        # Already parsed JSON
        structure = raw_response.get("rubric")
        if not structure:
            return jsonify({"error": "No rubric found in response."}), 400
        return jsonify({"structure": structure})
    elif isinstance(raw_response, str):
        raw = raw_response.strip()
    else:
        raw = str(raw_response).strip()

    # Step 2: Extract JSON if wrapped in markdown
    match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", raw, re.DOTALL)
    json_text = match.group(1) if match else raw

    try:
        parsed = json.loads(json_text)
        structure = parsed.get("rubric") or parsed.get("structure") or parsed
        return jsonify({"structure": structure})
    except Exception as e:
        return jsonify({"error": "Failed to parse JSON", "details": str(e), "raw": raw}), 500


# Finalize Structure
@app.route('/finalize_structure', methods=['POST'])
def finalize_structure():
    if not is_admin():
        return jsonify({"status": "fail", "error": "Admin login required"}), 403

    data = request.get_json()
    topic = data.get('topic')
    difficulty_level = data.get('difficulty')
    structure = data.get('structure')
    standard = data.get('standard') 
    language = data.get('language')
    created_by = session.get('user_id')

    if not all([topic, difficulty_level, structure, created_by, standard, language]):
        return jsonify({"status": "fail", "error": "Missing required data"}), 400

    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO rubrics (topic, difficulty_level, structure, created_by, standard, language)
            VALUES (%s, %s, %s, %s, %s, %s)
        """, (
            topic,
            difficulty_level,
            json.dumps(structure),
            created_by,  # goes to INT created_by
            standard,
            language     # goes to VARCHAR language
        ))

        conn.commit()
        cursor.close()
        conn.close()
        return jsonify({"status": "success"})
    except Exception as e:
        return jsonify({"status": "fail", "error": str(e)}), 500

# Make Edit
@app.route('/api/make_edit', methods=['POST'])
def make_edit():
    if not is_admin():
        return jsonify({"success": False, "error": "Admin login required"}), 403

    data = request.json
    original_structure = data.get('original_structure')
    current_structure = data.get('current_structure')
    suggested_edit = data.get('suggested_edit')

    try:
        raw_response = edit_essay_structure(
            original_structure=json.dumps(original_structure, indent=2),
            current_structure=json.dumps(current_structure, indent=2),
            user_edits=suggested_edit
        )

        print("=== RAW LLM EDIT RESPONSE ===")
        print(raw_response)

        match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", raw_response, re.DOTALL)
        if not match:
            return jsonify({"success": False, "error": "Edited structure not found in LLM output", "raw": raw_response})

        json_text = match.group(1)
        parsed = json.loads(json_text)

        if "updated_structure" not in parsed:
            return jsonify({"success": False, "error": "No 'updated_structure' key in LLM response.", "parsed": parsed})

        updated_dict = parsed["updated_structure"]

        # ✅ Convert dict format to array format for frontend
        updated_array = []
        for section_name, values in updated_dict.items():
            updated_array.append({
                "section": section_name,
                "percentage": values.get("weight", 0),
                "description": ", ".join(values.get("details", []))
            })

        return jsonify({
            "success": True,
            "updated_structure": updated_array,
            "modifications": parsed.get("modifications", [])
        })

    except Exception as e:
        return jsonify({'success': False, 'error': str(e)})

    
@app.route('/admin_previous_work')
def admin_previous_work():
    if 'username' not in session or session['role'] != 'admin':
        return redirect(url_for('login'))

    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM rubrics ORDER BY created_at DESC")
    rubrics = cursor.fetchall()
    cursor.close()
    conn.close()

    # ✅ Parse the structure JSON for each rubric
    for rubric in rubrics:
        try:
            rubric['parsed_structure'] = json.loads(rubric['structure'])
        except Exception as e:
            rubric['parsed_structure'] = {}

    return render_template("admin/admin_previous_work.html", rubrics=rubrics)


@app.route('/history')
def essay_history():
    if 'username' not in session or session['role'] != 'user':
        return redirect(url_for('login'))

    user_id = session['user_id']
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("""
        SELECT s.id AS submission_id, s.content AS essay, s.submitted_at, 
               r.topic, r.difficulty_level,
               f.content_score, f.grammar_score, f.structure_score, f.conclusion_score, 
               f.final_score, f.feedback_text
        FROM submissions s
        JOIN rubrics r ON s.rubric_id = r.id
        LEFT JOIN feedback f ON s.id = f.submission_id
        WHERE s.user_id = %s
        ORDER BY s.submitted_at DESC
    """, (user_id,))
    submissions = cursor.fetchall()

    # Parse feedback JSON if present
    for sub in submissions:
        if sub['feedback_text']:
            try:
                feedback = json.loads(sub['feedback_text'])
                # Feedback is saved as a plain string; the template expects a dict
                sub['feedback'] = feedback if isinstance(feedback, dict) else {"overall_feedback": feedback}
            except:
                sub['feedback'] = {"error": "Invalid feedback format"}
        else:
            sub['feedback'] = {"note": "No feedback generated."}

    cursor.close()
    conn.close()

    return render_template('user/essay_history.html', submissions=submissions)

@app.route('/submit_essay/<int:rubric_id>', methods=['GET', 'POST'])
def submit_essay(rubric_id):
    if 'username' not in session or session['role'] != 'user':
        return redirect(url_for('login'))

    user_id = session['user_id']  # ✅ moved here to avoid UnboundLocalError

    conn = get_db_connection()
    cursor = conn.cursor()

    # Get rubric info
    cursor.execute("SELECT * FROM rubrics WHERE id = %s", (rubric_id,))
    rubric = cursor.fetchone()

    if not rubric:
        cursor.close()
        conn.close()
        return "Rubric not found"

    # Convert JSON from DB to dict
    rubric_structure = json.loads(rubric['structure'])  # ✅ this must be a dict

    if request.method == 'POST':
        essay_text = request.form['essay'].replace('\r\n', '\n')

        def refuse(message, status):
            return render_template('user/submitessay.html', rubric=rubric, structure=rubric_structure,
                                   essay_text=essay_text, error=message), status

        if len(essay_text) > limits.MAX_ESSAY_CHARS:
            cursor.close()
            conn.close()
            return refuse(f"Your essay is too long. The limit is {limits.MAX_ESSAY_CHARS} characters.", 413)

        allowed = limits.take(conn,
                              (f"essay-burst:{user_id}", limits.ESSAY_BURST),
                              (f"essay-day:{user_id}", limits.ESSAY_DAILY),
                              ("essay-site", limits.ESSAY_SITE_DAILY))
        if not allowed:
            cursor.close()
            conn.close()
            return refuse("The essay limit has been reached. Your text is still here. "
                          "Please try again later: you can send 5 essays in 10 minutes and 20 in a day.", 429)

        # Release the connection while the model works
        cursor.close()
        conn.close()

        try:
            scores = evaluate_essay(essay_text, rubric_structure, rubric['language'])
            score_report = scores.get("score_report", [])
        except Exception:
            app.logger.exception("Essay evaluation failed")
            return render_template('user/submitessay.html', rubric=rubric, structure=rubric_structure,
                                   essay_text=essay_text,
                                   error="We could not grade your essay just now. Your text is still here, so please try again."), 502

        def extract_score(report, keywords):
            for section in report:
                if any(keyword.lower() in section["section"].lower() for keyword in keywords):
                    return section.get("percentage_awarded", 0)
            return 0

        content_score = extract_score(score_report, ["Main Body", "Body", "मुद्दे", "Arguments"])
        grammar_score = extract_score(score_report, ["Grammar", "व्याकरण"])
        structure_score = extract_score(score_report, ["Coherence", "Organization", "सुसंगती"])
        conclusion_score = extract_score(score_report, ["Conclusion", "निष्कर्ष"])
        final_score = scores.get("percentage_awarded", 0)
        feedback = {"overall_feedback": scores.get("overall_feedback", ""), "score_report": score_report}

        # Essay and feedback are saved together, so a failed grading leaves no half record
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO submissions (user_id, rubric_id, content)
            VALUES (%s, %s, %s)
            RETURNING id
        """, (user_id, rubric_id, essay_text))
        submission_id = cursor.fetchone()['id']
        cursor.execute("""
            INSERT INTO feedback (
                submission_id, content_score, grammar_score, structure_score,
                conclusion_score, final_score, feedback_text
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s)
        """, (submission_id, content_score, grammar_score, structure_score,
              conclusion_score, final_score, json.dumps(feedback, ensure_ascii=False)))
        conn.commit()
        cursor.close()
        conn.close()

        return render_template('user/submitessay.html', rubric=rubric, structure=rubric_structure,
                               essay_text=essay_text, feedback={"scores": scores})

    # GET request
    cursor.close()
    conn.close()
    return render_template('user/submitessay.html', rubric=rubric, structure=rubric_structure)


@app.route('/select_language')
def select_language():
    if 'username' not in session or session['role'] != 'user':
        return redirect(url_for('login'))
    return render_template('user/select_language.html')




if __name__ == '__main__':
    app.run(debug=True)
