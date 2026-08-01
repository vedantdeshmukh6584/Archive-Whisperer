import os
import sqlite3
import hashlib
from flask import Flask, render_template, request, jsonify, session, redirect, url_for
from werkzeug.utils import secure_filename
import PyPDF2
import docx
import pandas as pd

app = Flask(__name__)
app.secret_key = 'smart_secure_vault_secret_key_2026'

# Configurations
UPLOAD_FOLDER = 'uploads'
DATABASE = 'database.db'
ALLOWED_EXTENSIONS = {'pdf', 'txt', 'docx', 'xlsx', 'xls'}
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER

if not os.path.exists(UPLOAD_FOLDER):
    os.makedirs(UPLOAD_FOLDER)

def init_db():
    conn = sqlite3.connect(DATABASE)
    cursor = conn.cursor()
    # Users Table for Auth
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE,
            email TEXT UNIQUE,
            password TEXT
        )
    ''')
    # Document Table with User Isolation Mapping
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS document_chunks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            filename TEXT,
            content TEXT
        )
    ''')
    
    # Check if user_id column is missing in document_chunks (for backwards compatibility/migration)
    cursor.execute("PRAGMA table_info(document_chunks)")
    columns = [col[1] for col in cursor.fetchall()]
    if 'user_id' not in columns:
        print("Migrating document_chunks table to add user_id column...")
        cursor.execute("DROP TABLE IF EXISTS document_chunks")
        cursor.execute('''
            CREATE TABLE document_chunks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                filename TEXT,
                content TEXT
            )
        ''')
    conn.commit()
    conn.close()

init_db()

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

def extract_text(filepath, ext):
    text = ""
    try:
        if ext == 'txt':
            with open(filepath, 'r', encoding='utf-8', errors='ignore') as f:
                text = f.read()
        elif ext == 'pdf':
            with open(filepath, 'rb') as f:
                reader = PyPDF2.PdfReader(f)
                for page in reader.pages:
                    if page.extract_text():
                        text += page.extract_text() + "\n"
        elif ext == 'docx':
            doc = docx.Document(filepath)
            text = "\n".join([p.text for p in doc.paragraphs])
        elif ext in ['xlsx', 'xls']:
            df = pd.read_excel(filepath)
            text = df.to_string()
    except Exception as e:
        print(f"Extraction error: {e}")
    return text

def chunk_and_store(text, filename, user_id, clear_existing=True):
    conn = sqlite3.connect(DATABASE)
    cursor = conn.cursor()
    # Only clean the database chunks belonging to the current logged-in user
    if clear_existing:
        cursor.execute("DELETE FROM document_chunks WHERE user_id = ?", (user_id,))
    
    paragraphs = text.split('\n')
    current_chunk = ""
    
    for p in paragraphs:
        if len(current_chunk) + len(p) < 600:
            current_chunk += p + "\n"
        else:
            if current_chunk.strip():
                cursor.execute("INSERT INTO document_chunks (user_id, filename, content) VALUES (?, ?, ?)", 
                               (user_id, filename, current_chunk.strip()))
            current_chunk = p + "\n"
            
    if current_chunk.strip():
        cursor.execute("INSERT INTO document_chunks (user_id, filename, content) VALUES (?, ?, ?)", 
                       (user_id, filename, current_chunk.strip()))
        
    conn.commit()
    conn.close()

# --- Auth APIs ---

@app.route('/signup', methods=['POST'])
def signup():
    data = request.get_json()
    username = data.get('username', '').strip()
    email = data.get('email', '').strip()
    password = data.get('password', '')

    if not username or not email or not password:
        return jsonify({'error': 'All fields are mandatory!'}), 400

    hashed_pw = hashlib.sha256(password.encode()).hexdigest()

    try:
        conn = sqlite3.connect(DATABASE)
        cursor = conn.cursor()
        cursor.execute("INSERT INTO users (username, email, password) VALUES (?, ?, ?)", (username, email, hashed_pw))
        conn.commit()
        conn.close()
        return jsonify({'message': 'Registration successful! You can now log in.'})
    except sqlite3.IntegrityError:
        return jsonify({'error': 'Username or Email is already registered!'}), 400

@app.route('/login', methods=['POST'])
def login():
    data = request.get_json()
    email = data.get('email', '').strip()
    password = data.get('password', '')

    hashed_pw = hashlib.sha256(password.encode()).hexdigest()

    conn = sqlite3.connect(DATABASE)
    cursor = conn.cursor()
    cursor.execute("SELECT id, username, email FROM users WHERE email = ? AND password = ?", (email, hashed_pw))
    user = cursor.fetchone()
    conn.close()

    if user:
        session['user_id'] = user[0]
        session['username'] = user[1]
        session['email'] = user[2]
        return jsonify({
            'message': 'Login successful!',
            'user': {'username': user[1], 'email': user[2]}
        })
    else:
        return jsonify({'error': 'Invalid Email or Password!'}), 401

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('index'))

@app.route('/get_profile')
def get_profile():
    if 'user_id' in session:
        return jsonify({
            'logged_in': True,
            'user': {'username': session['username'], 'email': session['email']}
        })
    return jsonify({'logged_in': False})

# --- Main Workspace Core Routing ---

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/upload', methods=['POST'])
def upload_file():
    if 'user_id' not in session:
        return jsonify({'error': 'Authentication required. Please Login.'}), 401
        
    if 'file' not in request.files:
        return jsonify({'error': 'No file part'}), 400
        
    files = request.files.getlist('file')
    if not files or files[0].filename == '':
        return jsonify({'error': 'No selected file'}), 400
        
    # Clear the database for this user once before uploading all the files
    conn = sqlite3.connect(DATABASE)
    cursor = conn.cursor()
    cursor.execute("DELETE FROM document_chunks WHERE user_id = ?", (session['user_id'],))
    conn.commit()
    conn.close()

    processed_filenames = []
    failed_filenames = []

    for file in files:
        if file and allowed_file(file.filename):
            filename = secure_filename(file.filename)
            filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
            file.save(filepath)
            
            ext = filename.rsplit('.', 1)[1].lower()
            extracted_text = extract_text(filepath, ext)
            
            if extracted_text.strip():
                # We already cleared existing, so clear_existing=False
                chunk_and_store(extracted_text, filename, session['user_id'], clear_existing=False)
                processed_filenames.append(filename)
            else:
                failed_filenames.append(filename)
        else:
            if file.filename:
                failed_filenames.append(file.filename)

    if not processed_filenames:
        return jsonify({'error': 'No valid files could be processed.'}), 400

    msg = f'Successfully processed {len(processed_filenames)} file(s): {", ".join(processed_filenames)}.'
    if failed_filenames:
        msg += f' Failed files: {", ".join(failed_filenames)}.'

    return jsonify({'message': msg})

@app.route('/ask', methods=['POST'])
def ask_question():
    if 'user_id' not in session:
        return jsonify({'error': 'Session expired. Please re-login.'}), 401

    data = request.get_json()
    question = data.get('question', '').lower().strip()
    
    if not question:
        return jsonify({'error': 'Question cannot be empty.'}), 400
        
    conn = sqlite3.connect(DATABASE)
    cursor = conn.cursor()
    # Retrieve content only from the current logged-in user's documents
    cursor.execute("SELECT content FROM document_chunks WHERE user_id = ?", (session['user_id'],))
    chunks = cursor.fetchall()
    conn.close()
    
    if not chunks:
        return jsonify({'answer': 'Please upload a document first!'})

    matched_responses = []
    words = [w for w in question.split() if len(w) > 3]
    
    for row in chunks:
        chunk_text = row[0]
        if any(word in chunk_text.lower() for word in words):
            matched_responses.append(chunk_text)
            if len(matched_responses) >= 3:
                break

    if matched_responses:
        answer = "📄 **Document Internal Scan:**\n\n" + "\n\n".join(matched_responses)
    else:
        answer = "⚠️ Exact keyword match was not found in any context block. Base layout readouts:\n\n" + chunks[0][0]

    return jsonify({'answer': answer})

if __name__ == '__main__':
    app.run(debug=True, port=4444)