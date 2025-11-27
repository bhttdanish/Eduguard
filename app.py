"""
EduGuard – Flask back-end
One single file = whole application
Comments everywhere so beginners can follow
"""
import os
import sqlite3
import hashlib
import secrets
from datetime import date, datetime
from flask import (Flask, render_template, request, redirect,
                   url_for, session, flash, send_from_directory, abort)

app = Flask(__name__)
app.secret_key = 'replace-me-in-production'          # needed for sessions
QR_FOLDER = os.path.join('static', 'qr_codes')
os.makedirs(QR_FOLDER, exist_ok=True)

# -------------------- DATABASE HELPERS --------------------
def get_db():
    conn = sqlite3.connect('eduguard.db')
    conn.row_factory = sqlite3.Row      # so we can use .keys()
    return conn

# -------------------- AUTHENTICATION --------------------
def hash_pwd(pw: str) -> str:
    """very simple hash for demo – use bcrypt in real life"""
    return hashlib.sha256(pw.encode()).hexdigest()

@app.route('/')
def index():
    return redirect(url_for('login'))
@app.route("/scan/<subject>")
def scan_subject(subject):
    return f"✅ Attendance marked for {subject}"

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username'].strip()
        password = request.form['password'].strip()
        hashed = hash_pwd(password)
        conn = get_db()
        cur = conn.execute('SELECT * FROM users WHERE username=? AND password=?',
                           (username, hashed))
        user = cur.fetchone()
        conn.close()
        if not user:
            flash('Invalid username or password', 'danger')
            return redirect(url_for('login'))
        # create session
        session['user_id']   = user['id']
        session['username'] = user['username']
        session['role']     = user['role']
        if user['role'] == 'teacher':
            return redirect(url_for('teacher_dashboard'))
        else:
            return redirect(url_for('student_dashboard'))
    return render_template('login.html')

@app.route('/logout')
def logout():
    session.clear()
    flash('Logged out successfully', 'info')
    return redirect(url_for('login'))

# -------------------- DECORATORS FOR ACCESS CONTROL --------------------
from functools import wraps
def require_role(role: str):
    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            if session.get('role') != role:
                abort(403)
            return fn(*args, **kwargs)
        return wrapper
    return decorator

# -------------------- TEACHER AREA --------------------
@app.route("/teacher")
def teacher_dashboard():
    conn = sqlite3.connect("eduguard.db")
    cursor = conn.cursor()

    cursor.execute("SELECT id, subject_name FROM subjects")
    subjects = cursor.fetchall()

    conn.close()

    qr_subject = request.args.get("qr")

    return render_template(
        "teacher_dashboard.html",
        subjects=subjects,
        qr_subject=qr_subject
)
# AJAX endpoint called by "Generate QR" button
@app.route("/generate_teacher_qr/<subject>")
def generate_teacher_qr(subject):
    import qrcode
    import os

    qr_data = f"http://192.168.43.25:5000/scan/{subject}"

    folder = os.path.join("static", "qr_codes")
    os.makedirs(folder, exist_ok=True)

    file_path = os.path.join(folder, f"{subject}.png")

    img = qrcode.make(qr_data)
    img.save(file_path)

    # ✅ Redirect back to teacher page with QR filename
    return redirect(url_for("teacher_dashboard",qr=subject))
    # make secure token
    token = secrets.token_urlsafe(16)
    qr_data = f'{subject_id},{today},{token}'
    import qrcode
    img = qrcode.make(qr_data)
    file_name = f'{subject_id}_{today}.png'
    img.save(os.path.join(QR_FOLDER, file_name))
    # mark generated
    conn.execute('UPDATE subjects SET qr_generated=? WHERE id=?',
                 (today, subject_id))
    conn.commit()
    conn.close()
    flash('QR created successfully', 'success')
    return redirect(url_for('teacher_dashboard'))

# Download attendance CSV
@app.route('/download/<int:subject_id>')
@require_role('teacher')
def download_report(subject_id):
    conn = get_db()
    rows = conn.execute(
        'SELECT users.username, attendance.date, attendance.time '
        'FROM attendance '
        'JOIN users ON users.id = attendance.student_id '
        'WHERE attendance.subject_id=? '
        'ORDER BY attendance.date DESC',
        (subject_id,)
    ).fetchall()
    conn.close()
    import csv, io, datetime
    proxy = io.StringIO()
    w = csv.writer(proxy)
    w.writerow(['Student', 'Date', 'Time'])
    for r in rows:
        w.writerow([r['username'], r['date'], r['time']])
    mem = io.BytesIO()
    mem.write(proxy.getvalue().encode())
    mem.seek(0)
    fname = f'attendance_{subject_id}_{datetime.datetime.now().strftime("%Y%m%d")}.csv'
    return mem, 200, {'Content-Type': 'text/csv',
                      'Content-Disposition': f'attachment; filename={fname}'}

# -------------------- STUDENT AREA --------------------
@app.route('/student')
@require_role('student')
def student_dashboard():
    conn = get_db()
    # subjects this student has already marked today
    today = date.today().isoformat()
    done = conn.execute(
        'SELECT subject_id FROM attendance WHERE student_id=? AND date=?',
        (session['user_id'], today)
    ).fetchall()
    done_ids = [d['subject_id'] for d in done]
    # all subjects
    subs = conn.execute('SELECT * FROM subjects').fetchall()
    conn.close()
    return render_template('student_dashboard.html',
                           subjects=subs, done_ids=done_ids)

# Mark attendance page
@app.route('/mark', methods=['GET', 'POST'])
@require_role('student')
def mark_attendance():
    if request.method == 'POST':
        code = request.form['qr_text'].strip()
        parts = code.split(',')
        if len(parts) != 3:
            flash('Invalid QR format', 'danger')
            return redirect(url_for('student_dashboard'))
        try:
            subj_id = int(parts[0])
            qr_date = parts[1]
            token   = parts[2]
        except Exception:
            flash('QR parse error', 'danger')
            return redirect(url_for('student_dashboard'))
        today = date.today().isoformat()
        # expiry check
        if qr_date != today:
            flash('QR expired (wrong date)', 'danger')
            return redirect(url_for('student_dashboard'))
        conn = get_db()
        # already marked?
        existing = conn.execute(
            'SELECT id FROM attendance WHERE student_id=? AND subject_id=? AND date=?',
            (session['user_id'], subj_id, today)
        ).fetchone()
        if existing:
            flash('Already marked present for this subject today', 'info')
            conn.close()
            return redirect(url_for('student_dashboard'))
        # save
        conn.execute(
            'INSERT INTO attendance (student_id, subject_id, date, time) VALUES (?,?,?,?)',
            (session['user_id'], subj_id, today, datetime.now().strftime('%H:%M:%S'))
        )
        conn.commit()
        conn.close()
        flash('Attendance recorded successfully ✅', 'success')
        return redirect(url_for('student_dashboard'))
    # GET – show manual entry page
    return render_template('attendance.html')

# -------------------- STATIC FILES --------------------
@app.route('/qr/<path:filename>')
def serve_qr(filename):
    return send_from_directory(QR_FOLDER, filename)

# -------------------- START SERVER --------------------
if __name__ == '__main__':
    app.run(host="0.0.0.0", port=5000, debug=True)

