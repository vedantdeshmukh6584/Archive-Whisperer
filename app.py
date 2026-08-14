import os
import sqlite3
import hashlib
import math
import re
from flask import Flask, render_template, request, jsonify, session, redirect, url_for
from werkzeug.utils import secure_filename
import PyPDF2
import docx
import pandas as pd
from dotenv import load_dotenv
from google import genai

load_dotenv()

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

def rank_chunks(query, chunks, top_n=15):
    # Tokenize a string into lowercase words
    def tokenize(text):
        return re.findall(r'\w+', text.lower())
    
    query_words = set(tokenize(query))
    if not query_words:
        return chunks[:top_n]
        
    scored_chunks = []
    # Count document frequencies (DF) for query words across all chunks
    df = {}
    for word in query_words:
        df[word] = sum(1 for chunk in chunks if word in tokenize(chunk[0]))
        
    num_docs = len(chunks)
    
    for chunk in chunks:
        content = chunk[0]
        # Calculate simple TF-IDF score
        words_in_chunk = tokenize(content)
        score = 0.0
        for word in query_words:
            if df[word] > 0:
                tf = words_in_chunk.count(word)
                idf = math.log((1 + num_docs) / (1 + df[word])) + 1
                score += tf * idf
        scored_chunks.append((chunk, score))
        
    # Sort by score descending
    scored_chunks.sort(key=lambda x: x[1], reverse=True)
    return [item[0] for item in scored_chunks[:top_n]]

def get_keyword_match_answer(question, chunks):
    matched_responses = []
    words = [w for w in question.lower().split() if len(w) > 3]
    
    for row in chunks:
        chunk_text = row[0]
        filename = row[1] if len(row) > 1 else "Unknown"
        if any(word in chunk_text.lower() for word in words):
            matched_responses.append(f"📄 **From {filename}:**\n{chunk_text}")
            if len(matched_responses) >= 3:
                break

    if matched_responses:
        answer = "📄 **Document Internal Scan (Keyword Fallback):**\n\n" + "\n\n".join(matched_responses)
    else:
        answer = "⚠️ Exact keyword match was not found in any context block. Base layout readout from first chunk:\n\n" + chunks[0][0]
    return answer

@app.route('/ask', methods=['POST'])
def ask_question():
    if 'user_id' not in session:
        return jsonify({'error': 'Session expired. Please re-login.'}), 401

    data = request.get_json()
    question = data.get('question', '').strip()
    use_ai = data.get('use_ai', True)
    client_api_key = data.get('api_key', '').strip()
    model = data.get('model', 'gemini-3.5-flash').strip()
    
    if not question:
        return jsonify({'error': 'Question cannot be empty.'}), 400
        
    conn = sqlite3.connect(DATABASE)
    cursor = conn.cursor()
    # Retrieve content and filename from the current logged-in user's documents
    cursor.execute("SELECT content, filename FROM document_chunks WHERE user_id = ?", (session['user_id'],))
    chunks = cursor.fetchall()
    conn.close()
    
    if not chunks:
        return jsonify({'answer': 'Please upload a document first!'})

    if use_ai:
        api_key = client_api_key or os.environ.get('GEMINI_API_KEY')
        if not api_key:
            return jsonify({
                'answer': (
                    "⚠️ **AI is enabled but no API Key was found.**\n\n"
                    "To use AI features, please do one of the following:\n"
                    "1. Enter your Gemini API Key in the **AI Configuration** panel in the sidebar.\n"
                    "2. Set the `GEMINI_API_KEY` environment variable in a `.env` file on the server.\n\n"
                    "*Falling back to local keyword search below:*\n\n"
                    + get_keyword_match_answer(question, chunks)
                )
            })

        top_chunks = rank_chunks(question, chunks, top_n=15)
        context_str = ""
        for i, chunk in enumerate(top_chunks, 1):
            content, filename = chunk[0], chunk[1]
            context_str += f"[{i}] File: {filename}\nContent:\n{content}\n-----------------\n"
            
        prompt = (
            "You are Archive Whisperer, an advanced AI document assistant.\n"
            "Your task is to answer the user's question using the provided document chunks as context.\n"
            "Try to answer the question as accurately as possible based on the context.\n"
            "Cite the sources (filenames and chunk numbers, e.g. [1]) where appropriate in your response.\n"
            "If the information is not present in the context chunks at all, state that clearly, but try to answer as best as you can if there's related info.\n"
            "Respond using rich markdown format (with clean bullet points, bold text, code snippets, or tables where appropriate).\n\n"
            f"Context Chunks:\n{context_str}\n"
            f"User Question: {question}\n\n"
            "Answer:"
        )
        
        try:
            client = genai.Client(api_key=api_key)
            response = client.models.generate_content(
                model=model,
                contents=prompt
            )
            return jsonify({'answer': response.text})
        except Exception as e:
            return jsonify({
                'answer': (
                    f"❌ **Error calling Google Gemini API:**\n\n"
                    f"`{str(e)}`\n\n"
                    "Please verify your API key and network connection. "
                    "Make sure the selected model is correct.\n\n"
                    "*Falling back to local keyword search below:*\n\n"
                    + get_keyword_match_answer(question, chunks)
                )
            })
    else:
        return jsonify({'answer': get_keyword_match_answer(question, chunks)})

if __name__ == '__main__':
    app.run(debug=True, port=4444)