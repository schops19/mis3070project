import pandas as pd

import time
import pandas as pd
from nba_api.stats.endpoints import leaguedashplayerstats
from nba_api.stats.static import teams
import sqlite3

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

rules_df = pd.read_csv("rules.csv", skipinitialspace = True)
rules_sql_df = rules_df[["RulesID", "CRSeason", "CRSalaryCap", "CRLuxTaxLine", "CRApronLineFirst", "CRApronLineSecond", "CRRosterLimit"]]
print(rules_sql_df.head())

conn = sqlite3.connect("nba.db")
try:
    teams_sql_df.to_sql("teams", conn, if_exists="replace", index=False)
    player_sql_df.to_sql("players", conn, if_exists="replace", index=False)
    contract_sql_df.to_sql("contracts", conn, if_exists="replace", index=False)
    player_stats_sql_df.to_sql("player_stats", conn, if_exists="replace", index=False)
    rules_sql_df.to_sql("rules", conn, if_exists="replace", index=False)
finally:
    conn.close()

def ShowCapInfo(connection):
    print("Select a team to view cap information:")
    team_id = input("Enter the team abbreviation: ")

    cursor = connection.execute(
        """
        SELECT p.PName, p.PPosition, p.PAge, c.CSalary, c.CGuarAmount, c.CContEnd
        FROM teams AS t
        LEFT JOIN players AS p ON p.TeamID = t.TeamID
        LEFT JOIN contracts AS c ON c.PlayerID = p.PlayerID
        LEFT JOIN rules AS r ON r.CRSeason = c.CSeason
        WHERE t.TAbbreviation = ?
        """,
        (team_id,),
    )
    rows = cursor.fetchall()
    columns = [column[0] for column in cursor.description]

    if not rows:
        print("No data found for the selected team.")
        return

    print("\nTeam Cap Information:")
    print(" | ".join(columns))
    for row in rows:
        print(" | ".join("" if value is None else str(value) for value in row))

def EvaluateContractValue(rules_sql_df, teams_sql_df, player_sql_df, contract_sql_df, player_stats_sql_df):
    
    
    team_id = input("Enter the team abbreviation from the options: ")
    print(f"Selected team abbreviation: {team_id}")
    merged_df = teams_sql_df.merge(player_sql_df, on="TeamID", how="left")
    merged_df = merged_df.merge(contract_sql_df, on="PlayerID", how="left")
    merged_df = merged_df.merge(player_stats_sql_df, on="PlayerID", how="left")
    merged_df = merged_df[merged_df["TAbbreviation"] == team_id]
    print("\nPlayers in the selected team:")
    print(merged_df[["PName"]])

    if merged_df.empty:
        print("No data found for the selected team.")
        return
    player_name = input("Enter the player name to evaluate contract value: ")
    player_df = merged_df[merged_df["PName"].str.lower() == player_name.lower()]
    if player_df.empty:
        print("No data found for the selected player.")
        return
    player_id = player_df["PlayerID"].iloc[0]
    league_df = (
        player_sql_df.merge(contract_sql_df, on="PlayerID", how="inner")
        .merge(player_stats_sql_df, on="PlayerID", how="inner")
    )
    league_df["Salary"] = pd.to_numeric(
        league_df["CSalary"].astype(str).str.replace(r"[$,]", "", regex=True),
        errors="raise",
    )
    league_df["PlayerValue"] = ((
        league_df["PSP"] * 0.5
        + league_df["PSR"] * 0.3
        + league_df["PSA"] * 0.2
        + league_df["PSSteal"] * 0.1
        + league_df["PSBlock"] * 0.1
        - league_df["PSTOV"] * 0.1
        + league_df["PSSTS_PCT"] * 0.4
        + league_df["PSPIE"] * 0.3
        
    ))
    league_df = league_df.loc[league_df["PlayerValue"] != 0].copy()
    if player_id not in league_df["PlayerID"].values:
        print("Cannot evaluate contract value because the selected player's value is zero or missing.")
        return
    league_df["ContractStrength"] = (100 - (league_df["Salary"] / league_df["PlayerValue"]) / 100000).round(2)
    contract_strength = league_df.loc[
        league_df["PlayerID"] == player_id, "ContractStrength"
    ].iloc[0]
    league_avg_contract_strength = league_df["ContractStrength"].mean().round(2)
    print(f"Contract Strength for {player_name}: {contract_strength}")
    print(f"League Average Contract Strength: {league_avg_contract_strength}")
    if contract_strength > league_avg_contract_strength:
        print(f"{player_name}'s contract is above average by", 
              f"{contract_strength - league_avg_contract_strength:.2f}.")
    else:
        print(f"{player_name}'s contract is below average by", 
              f"{league_avg_contract_strength - contract_strength:.2f}.")

        
db_connection = sqlite3.connect("nba.db")
try:
    choice = None
    while choice != "q":
        print("\nSelect an option:")
        print("1. View Team Cap Information")
        print("2. Evaluate Contract Value")
        print("q. Quit")
        choice = input("Enter your choice: ")
        if choice == "1":
            ShowCapInfo(db_connection)
        elif choice == "2":
            EvaluateContractValue(
                rules_sql_df,
                teams_sql_df,
                player_sql_df,
                contract_sql_df,
                player_stats_sql_df,
            )
finally:
    db_connection.close()
        
