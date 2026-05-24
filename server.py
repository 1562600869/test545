#!/usr/bin/env python3
import http.server
import sqlite3
import json
import os
from datetime import datetime, timedelta
from urllib.parse import urlparse, parse_qs

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'workout.db')
PORT = 8080

def init_db():
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS records (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            type TEXT NOT NULL,
            duration INTEGER NOT NULL,
            calories INTEGER,
            note TEXT,
            created_at TEXT NOT NULL
        )
    ''')
    conn.commit()
    conn.close()

def get_db_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def calculate_streak(cursor):
    cursor.execute('SELECT DISTINCT date(created_at) FROM records ORDER BY date(created_at) DESC LIMIT 60')
    rows = cursor.fetchall()
    active_dates = set(row[0] for row in rows)
    today = datetime.now().date()
    streak = 0
    current = today
    while True:
        date_str = current.isoformat()
        if date_str in active_dates:
            streak += 1
            current -= timedelta(days=1)
        else:
            break
        if streak > 60:
            break
    return streak

def get_week_summary(records):
    today = datetime.now().date()
    week_start = today - timedelta(days=today.weekday())
    week_end = week_start + timedelta(days=6)
    count = 0
    total_duration = 0
    for r in records:
        dt = datetime.fromisoformat(r['created_at']).date()
        if week_start <= dt <= week_end:
            count += 1
            total_duration += r['duration']
    return {'count': count, 'total_duration': total_duration}

class WorkoutHandler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=os.path.dirname(os.path.abspath(__file__)), **kwargs)

    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path == '/api/records':
            self.handle_get_records()
        elif parsed.path == '/api/summary':
            self.handle_get_summary()
        else:
            super().do_GET()

    def do_POST(self):
        parsed = urlparse(self.path)
        if parsed.path == '/api/records':
            self.handle_add_record()
        else:
            self.send_error(404)

    def handle_get_records(self):
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute('SELECT * FROM records ORDER BY created_at DESC LIMIT 10')
        rows = cursor.fetchall()
        records = [dict(row) for row in rows]
        conn.close()
        self.send_json_response(200, records)

    def handle_get_summary(self):
        conn = get_db_connection()
        cursor = conn.cursor()
        streak = calculate_streak(cursor)
        cursor.execute('SELECT * FROM records ORDER BY created_at DESC')
        rows = cursor.fetchall()
        records = [dict(row) for row in rows]
        conn.close()
        week_summary = get_week_summary(records)
        self.send_json_response(200, {
            'streak': streak,
            'week_summary': week_summary,
            'recent_records': records[:10]
        })

    def handle_add_record(self):
        content_length = int(self.headers.get('Content-Length', 0))
        body = self.rfile.read(content_length)
        try:
            data = json.loads(body)
        except json.JSONDecodeError:
            self.send_error(400, 'Invalid JSON')
            return
        required = ['type', 'duration']
        for field in required:
            if field not in data:
                self.send_error(400, f'Missing field: {field}')
                return
        try:
            duration = int(data['duration'])
            if duration <= 0:
                raise ValueError()
        except (ValueError, TypeError):
            self.send_error(400, 'Duration must be a positive integer')
            return
        calories_value = data.get('calories')
        calories = int(calories_value) if calories_value and str(calories_value).strip() else None
        if calories is not None and calories < 0:
            self.send_error(400, 'Calories must be a non-negative integer')
            return
        workout_type = data['type']
        valid_types = ['跑步', '游泳', '骑行', '力量训练', '其他']
        if workout_type not in valid_types:
            self.send_error(400, f'Invalid type. Must be one of: {valid_types}')
            return
        note = data.get('note', '')
        created_at = datetime.now().isoformat()
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute('''
            INSERT INTO records (type, duration, calories, note, created_at)
            VALUES (?, ?, ?, ?, ?)
        ''', (workout_type, duration, calories, note, created_at))
        conn.commit()
        record_id = cursor.lastrowid
        conn.close()
        self.send_json_response(201, {'id': record_id, 'message': 'Record added successfully'})

    def send_json_response(self, status_code, data):
        self.send_response(status_code)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Access-Control-Allow-Origin', '*')
        self.end_headers()
        self.wfile.write(json.dumps(data, ensure_ascii=False).encode('utf-8'))

    def end_headers(self):
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type')
        super().end_headers()

    def do_OPTIONS(self):
        self.send_response(200)
        self.end_headers()

def main():
    init_db()
    server_address = ('localhost', PORT)
    httpd = http.server.HTTPServer(server_address, WorkoutHandler)
    print(f'Server running at http://localhost:{PORT}')
    print('Press Ctrl+C to stop')
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print('\nServer stopped')
        httpd.server_close()

if __name__ == '__main__':
    main()
