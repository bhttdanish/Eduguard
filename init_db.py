"""
Run ONCE to create eduguard.db and insert demo users.
"""
import sqlite3, os, hashlib
DB = 'eduguard.db'
def hash_p(pw): return hashlib.sha256(pw.encode()).hexdigest()

# remove old copy while developing
if os.path.exists(DB): os.remove(DB)

conn = sqlite3.connect(DB)
cur = conn.cursor()

# ---- users ----
cur.execute('''
CREATE TABLE users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT UNIQUE,
    password TEXT,
    role TEXT CHECK(role IN ('teacher','student'))
);
''')

# ---- subjects ----
cur.execute('''
CREATE TABLE subjects (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    teacher_id INTEGER,
    subject_name TEXT,
    qr_generated TEXT DEFAULT '',   -- date string
    FOREIGN KEY(teacher_id) REFERENCES users(id)
);
''')

# ---- attendance ----
cur.execute('''
CREATE TABLE attendance (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id INTEGER,
    subject_id INTEGER,
    date TEXT,
    time TEXT,
    FOREIGN KEY(student_id) REFERENCES users(id),
    FOREIGN KEY(subject_id) REFERENCES subjects(id)
);
''')

# ---- sample data ----
# teachers
cur.execute("INSERT INTO users (username,password,role) VALUES (?,?,?)",
            ('t1', hash_p('t1'), 'teacher'))
cur.execute("INSERT INTO users (username,password,role) VALUES (?,?,?)",
            ('t2', hash_p('t2'), 'teacher'))
# students
cur.execute("INSERT INTO users (username,password,role) VALUES (?,?,?)",
            ('s1', hash_p('s1'), 'student'))
cur.execute("INSERT INTO users (username,password,role) VALUES (?,?,?)",
            ('s2', hash_p('s2'), 'student'))

# subjects by teacher t1
cur.execute("INSERT INTO subjects (teacher_id, subject_name) VALUES (?,?)",
            (1, 'Mathematics'))
cur.execute("INSERT INTO subjects (teacher_id, subject_name) VALUES (?,?)",
            (1, 'Physics'))

conn.commit()
conn.close()
print('✅ Database created and populated successfully.')

