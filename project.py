import pandas as pd

df = pd.read_csv("nba.csv")
print(df.head())

import time
import pandas as pd
from nba_api.stats.endpoints import leaguedashplayerstats, playerestimatedmetrics

SEASON = "2025-26"  


def get_per_game_stats(season: str = SEASON) -> pd.DataFrame:
    """Per-game basic stats for every player in the league."""
    resp = leaguedashplayerstats.LeagueDashPlayerStats(
        season=season,
        per_mode_detailed="PerGame",
        measure_type_detailed_defense="Base",
        timeout=60,
    )
    df = resp.get_data_frames()[0]
    return df[[
        "PLAYER_ID", "PLAYER_NAME", "TEAM_ABBREVIATION", "AGE",
        "GP", "MIN", "PTS", "REB", "AST", "STL", "BLK", "TOV",
        "FG_PCT", "FG3_PCT", "FT_PCT",
    ]]


def get_advanced_stats(season: str = SEASON) -> pd.DataFrame:
    """Advanced stats (TS%, USG%, PIE, net rating, etc.)."""
    resp = leaguedashplayerstats.LeagueDashPlayerStats(
        season=season,
        per_mode_detailed="PerGame",
        measure_type_detailed_defense="Advanced",
        timeout=60,
    )
    df = resp.get_data_frames()[0]
    return df[[
        "PLAYER_ID", "OFF_RATING", "DEF_RATING", "NET_RATING",
        "TS_PCT", "USG_PCT", "PIE",
    ]]


def build_player_stats(season: str = SEASON) -> pd.DataFrame:
    base = get_per_game_stats(season)
    time.sleep(1)  
    adv = get_advanced_stats(season)
    return base.merge(adv, on="PLAYER_ID", how="left")


stats_df = build_player_stats()
stats_df.to_csv("player_stats.csv", index=False)  # cache so you don't re-hit the API
print(stats_df.head())



