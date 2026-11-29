import pandas as pd

import time
import pandas as pd
from nba_api.stats.endpoints import leaguedashplayerstats
from nba_api.stats.static import teams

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


#stats_df = build_player_stats()
#stats_df.to_csv("player_stats.csv", index=False)  # cache so you don't re-hit the API
stats_df = pd.read_csv("player_stats.csv")  # load cached data
print(stats_df.head())

salary_df = pd.read_csv("nba.csv")
print(salary_df.head())

joined_df = stats_df.merge(salary_df, left_on="PLAYER_NAME", right_on="Player", how="inner")
positions_df = pd.read_csv("nba_player_positions.csv")
joined_df = joined_df.merge(positions_df, left_on="PLAYER_NAME", right_on="full_name", how="left")

#The conference data was manually added to the csv
#teams = pd.DataFrame(teams.get_teams())
#teams.to_csv("teams.csv", index=False)

teams_df = pd.read_csv("teams.csv")
teams_sql_df = teams_df[["abbreviation", "conference", "full_name", "abbreviation"]]
teams_sql_df.columns = ["TeamID", "TConference", "TName", "TAbbreviation"]
print(teams_sql_df.head())

player_sql_df = joined_df[["PLAYER_ID", "PLAYER_NAME", "position","AGE", "TEAM_ABBREVIATION"]]
player_sql_df.columns = ["PlayerID", "PName", "PPosition", "PAge", "TeamID"]
print(player_sql_df.head())

joined_df["contract_season"] = "2026-27"
salary_cols = joined_df.filter(regex=r"^Salary_").columns
has_value = joined_df[salary_cols].notna()

joined_df["last_salary_field"] = (
    has_value.iloc[:, ::-1].idxmax(axis=1).where(has_value.any(axis=1)).str[7:]
)
contract_sql_df = joined_df[["player_id", "contract_season", "Salary_2026-27", "Guaranteed", "last_salary_field", "PLAYER_ID"]]
contract_sql_df.columns = ["ContractID", "CSeason", "CSalary", "CGuarAmount", "CContEnd", "PlayerID"]
print(contract_sql_df.head())

joined_df["stats_season"] = "2025-26"
player_stats_sql_df = joined_df[["PLAYER_ID", "stats_season", "GP", "MIN", "PTS", "REB", "AST", "STL", "BLK", "TOV", "TS_PCT", "PIE"]]
player_stats_sql_df.columns = ["PlayerID", "PSSeason", "PSGames", "PSMinutes", "PSP", "PSR", "PSA", "PSSteal", "PSBlock", "PSTOV", "PSSTS_PCT", "PSPIE"]
print(player_stats_sql_df.head())