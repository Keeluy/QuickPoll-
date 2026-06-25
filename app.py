import sqlite3
from flask import Flask, render_template, request, redirect, url_for, jsonify, session, g

app = Flask(__name__)
app.secret_key = 'supersecretkey123'  # для сессий (фиксация голоса)
DATABASE = 'polls.db'

def get_db():
    if 'db' not in g:
        g.db = sqlite3.connect(DATABASE)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db

@app.teardown_appcontext
def close_db(exception):
    db = g.pop('db', None)
    if db is not None:
        db.close()

def init_db():
    with app.app_context():
        db = get_db()
        db.execute('''
            CREATE TABLE IF NOT EXISTS polls (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                created TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        db.execute('''
            CREATE TABLE IF NOT EXISTS options (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                poll_id INTEGER NOT NULL,
                text TEXT NOT NULL,
                FOREIGN KEY (poll_id) REFERENCES polls(id) ON DELETE CASCADE
            )
        ''')
        db.execute('''
            CREATE TABLE IF NOT EXISTS votes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                option_id INTEGER NOT NULL,
                voter_id TEXT NOT NULL,
                FOREIGN KEY (option_id) REFERENCES options(id) ON DELETE CASCADE
            )
        ''')

@app.route('/')
def index():
    return redirect(url_for('create'))

@app.route('/create', methods=['GET', 'POST'])
def create():
    if request.method == 'POST':
        title = request.form.get('title', '').strip()
        option_texts = request.form.getlist('option_text')
        if not title or not any(opt.strip() for opt in option_texts):
            return 'Название и хотя бы один вариант обязательны', 400
        db = get_db()
        db.execute('INSERT INTO polls (title) VALUES (?)', (title,))
        poll_id = db.execute('SELECT last_insert_rowid()').fetchone()[0]
        for opt in option_texts:
            opt = opt.strip()
            if opt:
                db.execute('INSERT INTO options (poll_id, text) VALUES (?, ?)', (poll_id, opt))
        db.commit()
        return redirect(url_for('poll', poll_id=poll_id))
    return render_template('create.html')

@app.route('/poll/<int:poll_id>', methods=['GET', 'POST'])
def poll(poll_id):
    db = get_db()
    poll = db.execute('SELECT * FROM polls WHERE id = ?', (poll_id,)).fetchone()
    if poll is None:
        return 'Опрос не найден', 404
    options = db.execute('SELECT * FROM options WHERE poll_id = ?', (poll_id,)).fetchall()

    if request.method == 'POST':
        option_id = request.form.get('option_id')
        # Проверяем, голосовал ли уже (по session voter_id)
        voter_id = session.get('voter_id')
        if not voter_id:
            import uuid
            voter_id = str(uuid.uuid4())
            session['voter_id'] = voter_id
        # Проверяем, есть ли голос этого voter_id в данном опросе
        existing_vote = db.execute('''
            SELECT v.id FROM votes v
            JOIN options o ON v.option_id = o.id
            WHERE o.poll_id = ? AND v.voter_id = ?
        ''', (poll_id, voter_id)).fetchone()
        if existing_vote:
            return 'Вы уже голосовали в этом опросе', 403
        if option_id:
            db.execute('INSERT INTO votes (option_id, voter_id) VALUES (?, ?)', (option_id, voter_id))
            db.commit()
            return redirect(url_for('poll', poll_id=poll_id))
        else:
            return 'Выберите вариант', 400

    # Подсчёт голосов
    results = []
    total_votes = 0
    for opt in options:
        count = db.execute('SELECT COUNT(*) as cnt FROM votes WHERE option_id = ?', (opt['id'],)).fetchone()['cnt']
        results.append({'text': opt['text'], 'count': count})
        total_votes += count
    return render_template('poll.html', poll=poll, options=options, results=results, total_votes=total_votes)

@app.route('/api/poll/<int:poll_id>')
def api_poll(poll_id):
    db = get_db()
    poll = db.execute('SELECT * FROM polls WHERE id = ?', (poll_id,)).fetchone()
    if poll is None:
        return jsonify({'error': 'Not found'}), 404
    options = db.execute('SELECT * FROM options WHERE poll_id = ?', (poll_id,)).fetchall()
    result = {
        'id': poll['id'],
        'title': poll['title'],
        'created': poll['created'],
        'options': []
    }
    for opt in options:
        count = db.execute('SELECT COUNT(*) as cnt FROM votes WHERE option_id = ?', (opt['id'],)).fetchone()['cnt']
        result['options'].append({'id': opt['id'], 'text': opt['text'], 'votes': count})
    return jsonify(result)

if __name__ == '__main__':
    init_db()
    app.run(debug=True)