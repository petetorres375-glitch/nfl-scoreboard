import requests
import time


class NFLScraper:
    def __init__(self):
        self.SCOREBOARD_URL = "https://site.api.espn.com/apis/site/v2/sports/football/nfl/scoreboard"
        self.NEWS_URL = "https://site.api.espn.com/apis/site/v2/sports/football/nfl/news"
        self.STANDINGS_URL = "https://site.api.espn.com/apis/v2/sports/football/nfl/standings?level=3"
        self.SUMMARY_URL = "https://site.api.espn.com/apis/site/v2/sports/football/nfl/summary?event={}"
        self.scores = {"games": [], "news": []}
        self.td_state = {}  # game_key -> {'play': str, 'expires': float}
        self.turnover_state = {}  # game_key -> {'play': str, 'expires': float}
        self.drive_direction = {}  # game_key -> 1 or -1 (which way the offense is driving on the 0-100 yardLine scale)
        self.last_success = time.time()  # when fetch_scores last pulled fresh data (watchdog uses this)

    def fetch_scores(self):
        try:
            score_res = requests.get(self.SCOREBOARD_URL, timeout=10).json()
            news_res = requests.get(self.NEWS_URL, timeout=10).json()
            headlines = [a.get('headline') for a in news_res.get('articles', [])[:10]]

            all_games = []
            for event in score_res.get('events', []):
                status = event['status']['type']['state']
                comp = event['competitions'][0]
                sit = comp.get('situation', {})

                last_play = sit.get('lastPlay', {})
                last_play_text = last_play.get('text', "")
                last_play_type = last_play.get('type', {}).get('text', "")
                if status == 'pre':
                    pbp = "Pre-game"
                elif status == 'post':
                    headline_desc = (event.get('headlines') or [{}])[0].get('description', '')
                    pbp = headline_desc or "Final"
                else:
                    pbp = last_play_text or "Waiting for play..."

                away_name = comp['competitors'][1]['team']['shortDisplayName']
                home_name = comp['competitors'][0]['team']['shortDisplayName']
                game_key = f"{away_name}_{home_name}"
                now = time.time()

                combined_play = (last_play_text + ' ' + last_play_type).lower()
                is_td_play = any(k in combined_play for k in ('touchdown', 'pick six', 'pick-six'))
                is_turnover_play = any(k in combined_play for k in ('intercept', 'fumble recovery', 'recovered by'))

                if status == 'in' and is_td_play:
                    existing = self.td_state.get(game_key)
                    if not existing or existing['play'] != last_play_text:
                        self.td_state[game_key] = {'play': last_play_text, 'expires': now + 90}

                if status == 'in' and is_turnover_play and not is_td_play:
                    existing = self.turnover_state.get(game_key)
                    if not existing or existing['play'] != last_play_text:
                        self.turnover_state[game_key] = {'play': last_play_text, 'expires': now + 90}

                is_touchdown = game_key in self.td_state and now < self.td_state[game_key]['expires']
                if game_key in self.td_state and now >= self.td_state[game_key]['expires']:
                    del self.td_state[game_key]

                is_turnover = game_key in self.turnover_state and now < self.turnover_state[game_key]['expires']
                if game_key in self.turnover_state and now >= self.turnover_state[game_key]['expires']:
                    del self.turnover_state[game_key]

                possession_id = sit.get('possession')
                away_id = comp['competitors'][1]['team']['id']
                home_id = comp['competitors'][0]['team']['id']

                down = sit.get('down')
                distance = sit.get('distance')
                yard_line = sit.get('yardLine')
                ball_position = yard_line if (status == 'in' and yard_line is not None) else None

                if status != 'in':
                    self.drive_direction.pop(game_key, None)
                elif ball_position is not None:
                    drive_start = last_play.get('drive', {}).get('start', {}).get('yardLine')
                    if drive_start is not None and ball_position != drive_start:
                        self.drive_direction[game_key] = -1 if ball_position < drive_start else 1

                direction = self.drive_direction.get(game_key, 1)
                first_down_position = None
                if ball_position is not None and distance is not None and down:
                    first_down_position = max(0, min(100, ball_position + direction * distance))

                game_info = {
                    "away_team": away_name,
                    "home_team": home_name,
                    "away_logo": comp['competitors'][1]['team']['logo'],
                    "home_logo": comp['competitors'][0]['team']['logo'],
                    "away_color": comp['competitors'][1]['team'].get('color', '80878E'),
                    "home_color": comp['competitors'][0]['team'].get('color', '80878E'),
                    "away_score": comp['competitors'][1]['score'],
                    "home_score": comp['competitors'][0]['score'],
                    "is_live": status == 'in',
                    "is_final": status == 'post',
                    "away_possession": (status == 'in' and possession_id == away_id),
                    "home_possession": (status == 'in' and possession_id == home_id),
                    "detail": event['status']['type']['detail'],
                    "current_play": pbp,
                    "down_distance": sit.get('shortDownDistanceText', ''),
                    "field_position": sit.get('possessionText', ''),
                    "ball_position": ball_position,
                    "first_down_position": first_down_position,
                    "is_redzone": sit.get('isRedZone', False),
                    "home_timeouts": sit.get('homeTimeouts', 3),
                    "away_timeouts": sit.get('awayTimeouts', 3),
                    "is_touchdown": is_touchdown,
                    "is_turnover": is_turnover,
                    "away_line": [i.get('value', 0) for i in comp['competitors'][1].get('linescores', [])],
                    "home_line": [i.get('value', 0) for i in comp['competitors'][0].get('linescores', [])],
                }
                all_games.append(game_info)

            self.scores = {"games": all_games, "news": headlines}
            self.last_success = time.time()
            print(f"Scraped {len(all_games)} games, {len(headlines)} headlines")
            return self.scores
        except Exception as e:
            print(f"Scraper Error: {e}")
            return self.scores

    def fetch_leaders(self):
        from concurrent.futures import ThreadPoolExecutor
        try:
            score_res = requests.get(self.SCOREBOARD_URL, timeout=10).json()
            games = []
            for event in score_res.get('events', []):
                comp = event['competitions'][0]
                games.append({
                    'id': event['id'],
                    'away_team': comp['competitors'][1]['team']['displayName'],
                    'home_team': comp['competitors'][0]['team']['displayName'],
                    'away_id': comp['competitors'][1]['team']['id'],
                    'home_id': comp['competitors'][0]['team']['id'],
                    'away_logo': comp['competitors'][1]['team']['logo'],
                    'home_logo': comp['competitors'][0]['team']['logo'],
                    'status': event['status']['type']['state'],
                    'detail': event['status']['type']['detail'],
                    'away_leaders': [],
                    'home_leaders': [],
                })

            WANTED = ('passingYards', 'rushingYards', 'receivingYards')

            def fetch_summary(game):
                result = {'away': [], 'home': []}
                try:
                    data = requests.get(self.SUMMARY_URL.format(game['id']), timeout=5).json()
                    for team_leaders in data.get('leaders', []):
                        tid = str(team_leaders.get('team', {}).get('id', ''))
                        side = 'away' if tid == str(game['away_id']) else 'home'
                        picks = []
                        for cat in team_leaders.get('leaders', []):
                            if cat.get('name') not in WANTED:
                                continue
                            top = (cat.get('leaders') or [{}])[0]
                            picks.append({
                                'category': cat.get('displayName', ''),
                                'name': top.get('athlete', {}).get('shortName', ''),
                                'value': top.get('displayValue', ''),
                            })
                        result[side] = picks
                except Exception:
                    pass
                return result

            with ThreadPoolExecutor(max_workers=10) as executor:
                leaders = list(executor.map(fetch_summary, games))

            for game, lead in zip(games, leaders):
                game['away_leaders'] = lead['away']
                game['home_leaders'] = lead['home']

            return games
        except Exception as e:
            print(f"Leaders Error: {e}")
            return []

    def fetch_standings(self):
        try:
            res = requests.get(self.STANDINGS_URL, timeout=10).json()
            standings_data = []
            for conference in res.get('children', []):
                for division in conference.get('children', []):
                    div_name = division.get('name', '')
                    entries = division.get('standings', {}).get('entries', [])
                    teams = []
                    for entry in entries:
                        t = entry.get('team', {})
                        s = entry.get('stats', [])
                        find_stat = lambda n, s=s: next((x['displayValue'] for x in s if x['name'] == n), '0')
                        logo_list = t.get('logos', [])
                        logo = logo_list[0].get('href', '') if logo_list else ''
                        teams.append({
                            "name": t.get('displayName', t.get('name', 'Unknown')),
                            "logo": logo,
                            "w": find_stat('wins'),
                            "l": find_stat('losses'),
                            "t": find_stat('ties'),
                            "pct": find_stat('winPercent'),
                        })
                    standings_data.append({"division": div_name, "teams": teams})
            return standings_data
        except Exception as e:
            print(f"Standings Error: {e}")
            return []
