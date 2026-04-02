
import sqlite3
import datetime
import json

DATABASE_NAME = 'topexpert.db'

def init_db():
    with sqlite3.connect(DATABASE_NAME) as conn:
        cursor = conn.cursor()
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS admins (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                telegram_id INTEGER UNIQUE NOT NULL,
                name TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS candidates (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                telegram_id INTEGER UNIQUE NOT NULL,
                name TEXT,
                phone TEXT,
                target_score TEXT,
                access_granted_by INTEGER,
                access_granted_at TIMESTAMP,
                test_started_at TIMESTAMP,
                test_completed_at TIMESTAMP,
                status TEXT DEFAULT 'pending' -- pending | in_progress | completed | blocked
            )
        ''')
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS sessions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                candidate_id INTEGER NOT NULL,
                current_step TEXT,
                step_data TEXT, -- JSON string
                started_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                last_activity TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (candidate_id) REFERENCES candidates(id)
            )
        ''')
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS answers (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                candidate_id INTEGER NOT NULL,
                question_id TEXT NOT NULL,
                question_type TEXT NOT NULL, -- mcq | writing | speaking
                answer_text TEXT,
                audio_file_id TEXT,
                is_correct INTEGER, -- 0 for false, 1 for true, NULL for writing/speaking
                time_spent_seconds INTEGER,
                answered_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (candidate_id) REFERENCES candidates(id)
            )
        ''')
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS results (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                candidate_id INTEGER UNIQUE NOT NULL,
                overall_band REAL,
                grammar_score REAL,
                writing_score REAL,
                speaking_score REAL,
                writing_errors TEXT, -- JSON string
                speaking_feedback TEXT, -- JSON string
                ai_feedback TEXT,
                authenticity_flag TEXT,
                suspicious_speed INTEGER DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (candidate_id) REFERENCES candidates(id)
            )
        ''')
        conn.commit()

def add_admin(telegram_id, name=None):
    with sqlite3.connect(DATABASE_NAME) as conn:
        cursor = conn.cursor()
        try:
            cursor.execute("INSERT INTO admins (telegram_id, name) VALUES (?, ?)", (telegram_id, name))
            conn.commit()
            return True
        except sqlite3.IntegrityError:
            return False # Admin already exists

def remove_admin(telegram_id):
    with sqlite3.connect(DATABASE_NAME) as conn:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM admins WHERE telegram_id = ?", (telegram_id,))
        conn.commit()
        return cursor.rowcount > 0

def is_admin(telegram_id):
    with sqlite3.connect(DATABASE_NAME) as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT 1 FROM admins WHERE telegram_id = ?", (telegram_id,))
        return cursor.fetchone() is not None

def add_candidate(telegram_id, name, phone, target_score, access_granted_by):
    with sqlite3.connect(DATABASE_NAME) as conn:
        cursor = conn.cursor()
        try:
            cursor.execute("INSERT INTO candidates (telegram_id, name, phone, target_score, access_granted_by, access_granted_at, status) VALUES (?, ?, ?, ?, ?, ?, 'pending')",
                           (telegram_id, name, phone, target_score, access_granted_by, datetime.datetime.now()))
            conn.commit()
            return cursor.lastrowid
        except sqlite3.IntegrityError:
            # Candidate exists: reset their progress to allow retaking the test
            cursor.execute("SELECT id FROM candidates WHERE telegram_id = ?", (telegram_id,))
            candidate_id = cursor.fetchone()[0]
            
            cursor.execute("DELETE FROM answers WHERE candidate_id = ?", (candidate_id,))
            cursor.execute("DELETE FROM sessions WHERE candidate_id = ?", (candidate_id,))
            cursor.execute("DELETE FROM results WHERE candidate_id = ?", (candidate_id,))
            
            cursor.execute("UPDATE candidates SET name = ?, access_granted_by = ?, access_granted_at = ?, status = 'pending' WHERE id = ?", 
                           (name, access_granted_by, datetime.datetime.now(), candidate_id))
            conn.commit()
            return candidate_id

def get_candidate_by_telegram_id(telegram_id, username=None):
    with sqlite3.connect(DATABASE_NAME) as conn:
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        if username:
            un = username.lower().replace('@', '')
            un_with_at = '@' + un
            cursor.execute("SELECT * FROM candidates WHERE telegram_id = ? OR LOWER(telegram_id) = ? OR LOWER(telegram_id) = ?", 
                           (str(telegram_id), un, un_with_at))
        else:
            cursor.execute("SELECT * FROM candidates WHERE telegram_id = ?", (str(telegram_id),))
            
        row = cursor.fetchone()
        
        if row and str(row['telegram_id']) != str(telegram_id):
            cursor.execute("UPDATE candidates SET telegram_id = ? WHERE id = ?", (str(telegram_id), row['id']))
            conn.commit()
            
        return dict(row) if row else None

def update_candidate_status(candidate_id, status):
    with sqlite3.connect(DATABASE_NAME) as conn:
        cursor = conn.cursor()
        cursor.execute("UPDATE candidates SET status = ? WHERE id = ?", (status, candidate_id))
        conn.commit()

def start_test_session(candidate_id):
    with sqlite3.connect(DATABASE_NAME) as conn:
        cursor = conn.cursor()
        cursor.execute("INSERT INTO sessions (candidate_id, started_at, last_activity) VALUES (?, ?, ?)",
                       (candidate_id, datetime.datetime.now(), datetime.datetime.now()))
        conn.commit()
        return cursor.lastrowid

def update_session_state(session_id, current_step, step_data):
    with sqlite3.connect(DATABASE_NAME) as conn:
        cursor = conn.cursor()
        cursor.execute("UPDATE sessions SET current_step = ?, step_data = ?, last_activity = ? WHERE id = ?",
                       (current_step, json.dumps(step_data), datetime.datetime.now(), session_id))
        conn.commit()

def get_session_by_candidate_id(candidate_id):
    with sqlite3.connect(DATABASE_NAME) as conn:
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM sessions WHERE candidate_id = ? ORDER BY started_at DESC LIMIT 1", (candidate_id,))
        session = cursor.fetchone()
        if session and session['step_data']:
            session = dict(session)
            session['step_data'] = json.loads(session['step_data'])
        return session

def save_answer(candidate_id, question_id, question_type, answer_text=None, audio_file_id=None, is_correct=None, time_spent_seconds=None):
    with sqlite3.connect(DATABASE_NAME) as conn:
        cursor = conn.cursor()
        cursor.execute("INSERT INTO answers (candidate_id, question_id, question_type, answer_text, audio_file_id, is_correct, time_spent_seconds) VALUES (?, ?, ?, ?, ?, ?, ?)",
                       (candidate_id, question_id, question_type, answer_text, audio_file_id, is_correct, time_spent_seconds))
        conn.commit()

def save_results(candidate_id, overall_band, grammar_score, writing_score, speaking_score, writing_errors, speaking_feedback, ai_feedback, authenticity_flag, suspicious_speed):
    with sqlite3.connect(DATABASE_NAME) as conn:
        cursor = conn.cursor()
        cursor.execute("INSERT INTO results (candidate_id, overall_band, grammar_score, writing_score, speaking_score, writing_errors, speaking_feedback, ai_feedback, authenticity_flag, suspicious_speed) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                       (candidate_id, overall_band, grammar_score, writing_score, speaking_score, json.dumps(writing_errors), json.dumps(speaking_feedback), ai_feedback, authenticity_flag, suspicious_speed))
        conn.commit()

def get_all_candidates():
    with sqlite3.connect(DATABASE_NAME) as conn:
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM candidates")
        return cursor.fetchall()

def get_all_results():
    with sqlite3.connect(DATABASE_NAME) as conn:
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        cursor.execute("SELECT c.name, r.overall_band, r.grammar_score, r.writing_score, r.speaking_score, r.created_at FROM results r JOIN candidates c ON r.candidate_id = c.id ORDER BY r.created_at DESC")
        return cursor.fetchall()

def get_candidate_answers(candidate_id):
    with sqlite3.connect(DATABASE_NAME) as conn:
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM answers WHERE candidate_id = ?", (candidate_id,))
        return cursor.fetchall()

def get_candidate_results(candidate_id):
    with sqlite3.connect(DATABASE_NAME) as conn:
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM results WHERE candidate_id = ?", (candidate_id,))
        result = cursor.fetchone()
        if result:
            result = dict(result)
            if result['writing_errors']:
                result['writing_errors'] = json.loads(result['writing_errors'])
            if result['speaking_feedback']:
                result['speaking_feedback'] = json.loads(result['speaking_feedback'])
        return result

if __name__ == '__main__':
    init_db()
    print("Database initialized and tables created.")
    # Example usage:
    # add_admin(12345, "John Doe")
    # candidate_id = add_candidate(67890, "Jane Smith", "123-456-7890", "7.0", 12345)
    # if candidate_id:
    #     print(f"Candidate added with ID: {candidate_id}")
    #     update_candidate_status(candidate_id, 'in_progress')
    #     session_id = start_test_session(candidate_id)
    #     print(f"Session started with ID: {session_id}")
    #     update_session_state(session_id, 'grammar_q1', {'score': 0})
    #     save_answer(candidate_id, 'g001', 'mcq', 'goes', is_correct=1, time_spent_seconds=10)
    #     save_results(candidate_id, 6.5, 7.0, 6.0, 6.5, [], [], "Good job!", "natural", 0)
    #     print("Candidate status updated, session updated, answer saved, results saved.")
    # else:
    #     print("Candidate already exists or error adding.")

    # print("Admins:", is_admin(12345))
    # print("Candidate:", get_candidate_by_telegram_id(67890))
    # print("All candidates:", get_all_candidates())
    # print("All results:", get_all_results())
    # print("Candidate answers:", get_candidate_answers(candidate_id))
    # print("Candidate results:", get_candidate_results(candidate_id))
