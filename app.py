import eventlet
eventlet.monkey_patch()

import os
import time

from flask import Flask, render_template
from flask_socketio import SocketIO, emit
from scraper_app.nfl_scraper import NFLScraper

app = Flask(__name__)
app.config['SECRET_KEY'] = 'nfl_secret_key'
socketio = SocketIO(app, cors_allowed_origins="*")
scraper = NFLScraper()


def background_scraper():
    while True:
        try:
            print("Updating NFL Command Center data...")
            data = scraper.fetch_scores()
            socketio.emit('update_scores', data)
        except Exception as e:
            print(f"Background Error: {e}")
        socketio.sleep(15)


STALE_LIMIT = 600  # seconds without a successful ESPN fetch before we restart


def watchdog():
    # If the process gets wedged and can't reach ESPN anymore, exit so Railway
    # restarts the container with a fresh process instead of serving stale data forever.
    while True:
        socketio.sleep(60)
        stale_for = time.time() - scraper.last_success
        if stale_for > STALE_LIMIT:
            print(f"Watchdog: no fresh data for {int(stale_for)}s, exiting so Railway restarts us")
            os._exit(1)


@socketio.on('connect')
def handle_connect():
    emit('update_scores', scraper.scores)


@app.route('/ping')
def ping():
    return 'OK', 200


@app.route('/')
def index():
    return render_template('index.html')


@app.route('/standings')
def standings():
    div_data = scraper.fetch_standings()
    return render_template('standings.html', standings=div_data)


@app.route('/leaders')
def leaders():
    leader_data = scraper.fetch_leaders()
    return render_template('leaders.html', games=leader_data)


@app.before_request
def start_background_task():
    if not hasattr(app, 'background_started'):
        app.background_started = True
        socketio.start_background_task(background_scraper)
        socketio.start_background_task(watchdog)


if __name__ == '__main__':
    socketio.run(app, host='0.0.0.0', port=5001, debug=True, use_reloader=False)
