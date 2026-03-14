import os
import sqlite3
import pandas as pd
import anthropic
import httpx
from flask import Flask, render_template, request, jsonify, session
from dotenv import load_dotenv

load_dotenv()
from werkzeug.utils import secure_filename

app = Flask(__name__)
app.secret_key = os.environ.get('SECRET_KEY', 'excel-query-bot-secret-dev')
app.config['UPLOAD_FOLDER'] = 'uploads'
os.makedirs('uploads', exist_ok=True)
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 16 MB

DB_PATH = os.path.join(app.config['UPLOAD_FOLDER'], 'products.db')
TABLE_NAME = 'prodotti'
ALLOWED_EXTENSIONS = {'xlsx', 'xls'}
MAX_HISTORY = 10  # ultimi N scambi mantenuti in memoria


def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS


def load_excel_to_db(excel_path):
    df = pd.read_excel(excel_path)
    df.columns = [
        col.strip().lower()
           .replace(' ', '_').replace('à', 'a').replace('è', 'e')
           .replace('(', '').replace(')', '').replace('/', '_')
           .replace('-', '_').replace('.', '').strip('_')
        for col in df.columns
    ]
    conn = sqlite3.connect(DB_PATH)
    df.to_sql(TABLE_NAME, conn, if_exists='replace', index=False)
    conn.close()
    return df.columns.tolist(), len(df)


def get_schema():
    if not os.path.exists(DB_PATH):
        return None
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute(f"PRAGMA table_info({TABLE_NAME})")
    cols = cursor.fetchall()
    conn.close()
    return cols


def execute_sql(sql):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute(sql)
    rows = cursor.fetchall()
    col_names = [d[0] for d in cursor.description]
    conn.close()
    return col_names, [list(r) for r in rows]


def nl_to_sql(user_message, schema_cols, history):
    schema_str = "\n".join([f"  - {col[1]} ({col[2] or 'TEXT'})" for col in schema_cols])

    system_prompt = f"""Sei un assistente esperto di SQL che traduce domande in linguaggio naturale in query SQLite.

La tabella si chiama '{TABLE_NAME}' e ha le seguenti colonne:
{schema_str}

Regole:
- Rispondi SOLO con la query SQL, niente altro.
- Nessun markdown, nessun backtick, nessuna spiegazione.
- La query deve essere valida per SQLite.
- Se la domanda è ambigua, usa LIKE per le ricerche testuali.
- Per confronti numerici usa i tipi corretti.
- Usa LOWER() per ricerche case-insensitive su testo.
- Tieni conto della conversazione precedente per risolvere domande di follow-up o riferimenti impliciti."""

    # Costruisce la cronologia messaggi per Claude
    messages = []
    for turn in history[-MAX_HISTORY:]:
        messages.append({"role": "user", "content": turn["user"]})
        messages.append({"role": "assistant", "content": turn["assistant"]})
    messages.append({"role": "user", "content": user_message})

    client = anthropic.Anthropic(
        http_client=httpx.Client(verify=False)
    )
    response = client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=512,
        system=system_prompt,
        messages=messages
    )
    return response.content[0].text.strip()


# ── Routes ────────────────────────────────────────────────────────────────────

@app.route('/')
def index():
    schema = get_schema()
    has_data = schema is not None and len(schema) > 0
    columns = [col[1] for col in schema] if has_data else []
    session['history'] = []
    return render_template('index.html', has_data=has_data, columns=columns)


@app.route('/upload', methods=['POST'])
def upload():
    if 'file' not in request.files:
        return jsonify({'success': False, 'error': 'Nessun file ricevuto'}), 400

    file = request.files['file']
    if file.filename == '':
        return jsonify({'success': False, 'error': 'Nome file vuoto'}), 400

    if not allowed_file(file.filename):
        return jsonify({'success': False, 'error': 'Formato non supportato. Usa .xlsx o .xls'}), 400

    filename = secure_filename(file.filename)
    save_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
    file.save(save_path)

    try:
        columns, row_count = load_excel_to_db(save_path)
        session['history'] = []  # reset cronologia al cambio file
        return jsonify({
            'success': True,
            'columns': columns,
            'row_count': row_count,
            'filename': filename
        })
    except Exception as e:
        return jsonify({'success': False, 'error': f'Errore lettura Excel: {str(e)}'}), 500


@app.route('/query', methods=['POST'])
def query():
    data = request.get_json()
    user_message = (data.get('message') or '').strip()

    if not user_message:
        return jsonify({'success': False, 'error': 'Messaggio vuoto'}), 400

    schema = get_schema()
    if not schema:
        return jsonify({'success': False, 'error': 'Nessun file Excel caricato. Carica prima un file.'}), 400

    history = session.get('history', [])

    try:
        sql = nl_to_sql(user_message, schema, history)
    except Exception as e:
        return jsonify({'success': False, 'error': f'Errore Claude API: {str(e)}'}), 500

    try:
        columns, rows = execute_sql(sql)

        # Salva turno in cronologia
        history.append({"user": user_message, "assistant": sql})
        session['history'] = history

        return jsonify({
            'success': True,
            'sql': sql,
            'columns': columns,
            'rows': rows,
            'count': len(rows)
        })
    except Exception as e:
        return jsonify({
            'success': False,
            'sql': sql,
            'error': f'Errore SQL: {str(e)}'
        }), 400


@app.route('/reset', methods=['POST'])
def reset():
    session['history'] = []
    return jsonify({'success': True})


@app.route('/schema')
def schema():
    cols = get_schema()
    if not cols:
        return jsonify({'columns': []})
    return jsonify({'columns': [{'name': c[1], 'type': c[2]} for c in cols]})


if __name__ == '__main__':
    os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
    port = int(os.environ.get('PORT', 5050))
    print(f"ExcelQueryBot avviato su http://localhost:{port}")
    app.run(debug=False, host='0.0.0.0', port=port)
