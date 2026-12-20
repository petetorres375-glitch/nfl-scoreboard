import sys
import os
from unittest.mock import patch, MagicMock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from scraper_app.nfl_scraper import NFLScraper


def _team(team_id, short_name, color="013369"):
    return {
        "id": team_id,
        "shortDisplayName": short_name,
        "displayName": short_name,
        "logo": f"https://example.com/{short_name}.png",
        "color": color,
    }


def _event(status_state, away_id="1", home_id="2", possession=None,
           last_play_text="", last_play_type="", down_distance="1st & 10",
           is_redzone=False, away_score="0", home_score="0"):
    return {
        "status": {"type": {"state": status_state, "detail": "Q2 05:00", "shortDetail": "Q2 5:00"}},
        "headlines": [],
        "competitions": [{
            "situation": {
                "possession": possession,
                "lastPlay": {"text": last_play_text, "type": {"text": last_play_type}},
                "shortDownDistanceText": down_distance,
                "possessionText": "NE 35",
                "isRedZone": is_redzone,
                "homeTimeouts": 3,
                "awayTimeouts": 2,
            },
            "competitors": [
                {"team": _team(home_id, "Patriots"), "score": home_score, "linescores": [{"value": 7}]},
                {"team": _team(away_id, "Bills"), "score": away_score, "linescores": [{"value": 3}]},
            ],
        }],
    }


def _mock_json_response(payload):
    resp = MagicMock()
    resp.json.return_value = payload
    return resp


class TestFetchScores:
    @patch("scraper_app.nfl_scraper.requests.get")
    def test_possession_flag_set_for_team_with_ball(self, mock_get):
        scoreboard = {"events": [_event("in", away_id="1", home_id="2", possession="2")]}
        news = {"articles": []}
        mock_get.side_effect = [_mock_json_response(scoreboard), _mock_json_response(news)]

        scraper = NFLScraper()
        data = scraper.fetch_scores()

        game = data["games"][0]
        assert game["home_possession"] is True
        assert game["away_possession"] is False

    @patch("scraper_app.nfl_scraper.requests.get")
    def test_no_possession_flags_when_pregame(self, mock_get):
        scoreboard = {"events": [_event("pre", possession="2")]}
        news = {"articles": []}
        mock_get.side_effect = [_mock_json_response(scoreboard), _mock_json_response(news)]

        scraper = NFLScraper()
        data = scraper.fetch_scores()

        game = data["games"][0]
        assert game["home_possession"] is False
        assert game["away_possession"] is False
        assert game["current_play"] == "Pre-game"

    @patch("scraper_app.nfl_scraper.requests.get")
    def test_touchdown_detected_and_flagged(self, mock_get):
        scoreboard = {"events": [_event(
            "in", last_play_text="6-yard TD run", last_play_type="Touchdown"
        )]}
        news = {"articles": []}
        mock_get.side_effect = [_mock_json_response(scoreboard), _mock_json_response(news)]

        scraper = NFLScraper()
        data = scraper.fetch_scores()

        assert data["games"][0]["is_touchdown"] is True

    @patch("scraper_app.nfl_scraper.requests.get")
    def test_interception_flagged_as_turnover_not_touchdown(self, mock_get):
        scoreboard = {"events": [_event(
            "in", last_play_text="Pass intercepted by J. Doe", last_play_type="Interception"
        )]}
        news = {"articles": []}
        mock_get.side_effect = [_mock_json_response(scoreboard), _mock_json_response(news)]

        scraper = NFLScraper()
        data = scraper.fetch_scores()

        game = data["games"][0]
        assert game["is_turnover"] is True
        assert game["is_touchdown"] is False

    @patch("scraper_app.nfl_scraper.requests.get")
    def test_fumble_recovery_flagged_as_turnover(self, mock_get):
        scoreboard = {"events": [_event(
            "in", last_play_text="Fumble recovered by NE-J. Doe", last_play_type="Fumble Recovery (Opponent)"
        )]}
        news = {"articles": []}
        mock_get.side_effect = [_mock_json_response(scoreboard), _mock_json_response(news)]

        scraper = NFLScraper()
        data = scraper.fetch_scores()

        assert data["games"][0]["is_turnover"] is True

    @patch("scraper_app.nfl_scraper.requests.get")
    def test_pick_six_flagged_as_touchdown_not_turnover(self, mock_get):
        scoreboard = {"events": [_event(
            "in", last_play_text="39 Yd Interception Return for a Touchdown", last_play_type="Pick Six"
        )]}
        news = {"articles": []}
        mock_get.side_effect = [_mock_json_response(scoreboard), _mock_json_response(news)]

        scraper = NFLScraper()
        data = scraper.fetch_scores()

        game = data["games"][0]
        assert game["is_touchdown"] is True
        assert game["is_turnover"] is False

    @patch("scraper_app.nfl_scraper.requests.get")
    def test_non_touchdown_play_not_flagged(self, mock_get):
        scoreboard = {"events": [_event(
            "in", last_play_text="3-yard rush", last_play_type="Rush"
        )]}
        news = {"articles": []}
        mock_get.side_effect = [_mock_json_response(scoreboard), _mock_json_response(news)]

        scraper = NFLScraper()
        data = scraper.fetch_scores()

        assert data["games"][0]["is_touchdown"] is False

    @patch("scraper_app.nfl_scraper.requests.get")
    def test_down_distance_and_redzone_passthrough(self, mock_get):
        scoreboard = {"events": [_event("in", down_distance="3rd & 2", is_redzone=True)]}
        news = {"articles": []}
        mock_get.side_effect = [_mock_json_response(scoreboard), _mock_json_response(news)]

        scraper = NFLScraper()
        data = scraper.fetch_scores()

        game = data["games"][0]
        assert game["down_distance"] == "3rd & 2"
        assert game["is_redzone"] is True

    @patch("scraper_app.nfl_scraper.requests.get")
    def test_scraper_error_returns_previous_scores(self, mock_get):
        mock_get.side_effect = Exception("network down")

        scraper = NFLScraper()
        scraper.scores = {"games": ["stale"], "news": []}
        data = scraper.fetch_scores()

        assert data == {"games": ["stale"], "news": []}


class TestFetchStandings:
    @patch("scraper_app.nfl_scraper.requests.get")
    def test_groups_teams_by_division_across_conferences(self, mock_get):
        standings_payload = {
            "children": [
                {
                    "children": [
                        {
                            "name": "AFC East",
                            "standings": {"entries": [
                                {
                                    "team": {"displayName": "Buffalo Bills", "logos": [{"href": "logo.png"}]},
                                    "stats": [
                                        {"name": "wins", "displayValue": "10"},
                                        {"name": "losses", "displayValue": "5"},
                                        {"name": "ties", "displayValue": "0"},
                                        {"name": "winPercent", "displayValue": ".667"},
                                    ],
                                }
                            ]},
                        }
                    ]
                },
                {
                    "children": [
                        {
                            "name": "NFC West",
                            "standings": {"entries": []},
                        }
                    ]
                },
            ]
        }
        mock_get.return_value = _mock_json_response(standings_payload)

        scraper = NFLScraper()
        result = scraper.fetch_standings()

        assert [s["division"] for s in result] == ["AFC East", "NFC West"]
        bills = result[0]["teams"][0]
        assert bills["w"] == "10" and bills["l"] == "5" and bills["pct"] == ".667"

    @patch("scraper_app.nfl_scraper.requests.get")
    def test_standings_error_returns_empty_list(self, mock_get):
        mock_get.side_effect = Exception("timeout")

        scraper = NFLScraper()
        result = scraper.fetch_standings()

        assert result == []


class TestFetchLeaders:
    @patch("scraper_app.nfl_scraper.requests.get")
    def test_only_wanted_categories_kept_and_assigned_to_correct_side(self, mock_get):
        scoreboard = {"events": [{
            "id": "999",
            "competitions": [{
                "competitors": [
                    {"team": _team("2", "Patriots")},
                    {"team": _team("1", "Bills")},
                ]
            }],
            "status": {"type": {"state": "in", "detail": "Q2 5:00"}},
        }]}
        summary = {
            "leaders": [
                {
                    "team": {"id": "1"},
                    "leaders": [
                        {"name": "passingYards", "displayName": "Passing Yards",
                         "leaders": [{"athlete": {"shortName": "J. Allen"}, "displayValue": "250 YDS"}]},
                        {"name": "sacks", "displayName": "Sacks",
                         "leaders": [{"athlete": {"shortName": "X. Y"}, "displayValue": "2"}]},
                    ],
                },
                {
                    "team": {"id": "2"},
                    "leaders": [
                        {"name": "rushingYards", "displayName": "Rushing Yards",
                         "leaders": [{"athlete": {"shortName": "R. Stevenson"}, "displayValue": "80 YDS"}]},
                    ],
                },
            ]
        }
        mock_get.side_effect = [_mock_json_response(scoreboard), _mock_json_response(summary)]

        scraper = NFLScraper()
        games = scraper.fetch_leaders()

        game = games[0]
        away_categories = [l["category"] for l in game["away_leaders"]]
        home_categories = [l["category"] for l in game["home_leaders"]]
        assert away_categories == ["Passing Yards"]
        assert "Sacks" not in away_categories
        assert home_categories == ["Rushing Yards"]

    @patch("scraper_app.nfl_scraper.requests.get")
    def test_leaders_error_returns_empty_list(self, mock_get):
        mock_get.side_effect = Exception("boom")

        scraper = NFLScraper()
        result = scraper.fetch_leaders()

        assert result == []


def test_last_success_updates_only_on_good_fetch(monkeypatch):
    import requests as _requests
    from scraper_app.nfl_scraper import NFLScraper
    s = NFLScraper()
    s.last_success = 0

    def boom(*a, **k):
        raise _requests.exceptions.ConnectionError("down")
    monkeypatch.setattr(_requests, "get", boom)
    s.fetch_scores()
    assert s.last_success == 0

    class R:
        def json(self):
            return {"events": [], "articles": []}
    monkeypatch.setattr(_requests, "get", lambda *a, **k: R())
    s.fetch_scores()
    assert s.last_success > 0
