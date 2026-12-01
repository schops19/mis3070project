import pandas as pd #Importing libraries

import time
import pandas as pd
from nba_api.stats.endpoints import leaguedashplayerstats
from nba_api.stats.static import teams
import sqlite3

SEASON = "2025-26"  


def get_per_game_stats(season: str = SEASON) -> pd.DataFrame: #Importing the per game stats for every player in the league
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
        "GP", "MIN", "PTS", "REB", "AST", "STL", "BLK", "TOV", # returning necessary columns and statistics
        "FG_PCT", "FG3_PCT", "FT_PCT",
    ]]


def get_advanced_stats(season: str = SEASON) -> pd.DataFrame: # function which retrieves advanced statistics for every player in the league
    """Advanced stats (TS%, USG%, PIE, net rating, etc.)."""
    resp = leaguedashplayerstats.LeagueDashPlayerStats(
        season=season,
        per_mode_detailed="PerGame",
        measure_type_detailed_defense="Advanced",
        timeout=60,
    )
    df = resp.get_data_frames()[0]
    return df[[
        "PLAYER_ID", "OFF_RATING", "DEF_RATING", "NET_RATING", # list of the advanced statistics that we chose to include
        "TS_PCT", "USG_PCT", "PIE",
    ]]


def build_player_stats(season: str = SEASON) -> pd.DataFrame: # function that merges the per game and advanced stats into one dataframe
    base = get_per_game_stats(season)
    time.sleep(1)  
    adv = get_advanced_stats(season)
    return base.merge(adv, on="PLAYER_ID", how="left")


#stats_df = build_player_stats()
#stats_df.to_csv("player_stats.csv", index=False)  # cache so you don't re-hit the API
stats_df = pd.read_csv("player_stats.csv")  # load cached data
print(stats_df.head())

salary_df = pd.read_csv("nba.csv") #reads our csv file with the salary data and puts it into a dataframe
print(salary_df.head())

joined_df = stats_df.merge(salary_df, left_on="PLAYER_NAME", right_on="Player", how="inner") #joins the salary and statistics dataframe and merges it into one
positions_df = pd.read_csv("nba_player_positions.csv") #reads our csv file that has the player positions and puts it into a pandas dataframe
joined_df = joined_df.merge(positions_df, left_on="PLAYER_NAME", right_on="full_name", how="left") #merges the positions dataframe with our previously joined dataframe

#The conference data was manually added to the csv
#teams = pd.DataFrame(teams.get_teams())
#teams.to_csv("teams.csv", index=False)

teams_df = pd.read_csv("teams.csv") #reads our team csv which contains team names, abbreviations, and other data about the teams and puts it into a dataframe
teams_sql_df = teams_df[["abbreviation", "conference", "full_name", "abbreviation"]] #creates a sql table containing only the features that we want for our project
teams_sql_df.columns = ["TeamID", "TConference", "TName", "TAbbreviation"] #renames columns of the sql dataframe
print(teams_sql_df.head())

player_sql_df = joined_df[["PLAYER_ID", "PLAYER_NAME", "position","AGE", "TEAM_ABBREVIATION"]] #creates a sql table containing the features that we want for our project
player_sql_df.columns = ["PlayerID", "PName", "PPosition", "PAge", "TeamID"] #renames columns of the sql dataframe
print(player_sql_df.head())

joined_df["contract_season"] = "2026-27" #creates a new column in our joined dataframe that contains the contract season for each player
salary_cols = joined_df.filter(regex=r"^Salary_").columns #gets a list of columns that contain salary data
has_value = joined_df[salary_cols].notna() #indicates whether or not a player has a salary value in a given year

joined_df["last_salary_field"] = (
    has_value.iloc[:, ::-1].idxmax(axis=1).where(has_value.any(axis=1)).str[7:]
) #creates a new column that contains the last year that a player has a salary value
contract_sql_df = joined_df[["player_id", "contract_season", "Salary_2026-27", "Guaranteed", "last_salary_field", "PLAYER_ID"]] #creates another sql table that contains features that we want for our project
contract_sql_df.columns = ["ContractID", "CSeason", "CSalary", "CGuarAmount", "CContEnd", "PlayerID"] #names the columns of the sql table
print(contract_sql_df.head())

joined_df["stats_season"] = "2025-26" #creates new column in our dataframe that has the season for the statistics that we are using
player_stats_sql_df = joined_df[["PLAYER_ID", "stats_season", "GP", "MIN", "PTS", "REB", "AST", "STL", "BLK", "TOV", "TS_PCT", "PIE"]] #Creates a sql table that contains the features that we want 
player_stats_sql_df.columns = ["PlayerID", "PSSeason", "PSGames", "PSMinutes", "PSP", "PSR", "PSA", "PSSteal", "PSBlock", "PSTOV", "PSSTS_PCT", "PSPIE"]#names the columns of the sql table
print(player_stats_sql_df.head())

rules_df = pd.read_csv("rules.csv", skipinitialspace = True) #reads the csv file that contains the different rulesfor salary cap, aprons, etc., puts it into a dataframe
rules_sql_df = rules_df[["RulesID", "CRSeason", "CRSalaryCap", "CRLuxTaxLine", "CRApronLineFirst", "CRApronLineSecond", "CRRosterLimit"]] #creates a sql table that contains the features that we want
print(rules_sql_df.head())

conn = sqlite3.connect("nba.db")
try: #creates sql tables for each of the dataframes and puts them into a sqlite database
    has_team_overrides = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'player_team_overrides'"
    ).fetchone()
    if has_team_overrides:
        saved_teams = pd.read_sql_query(
            "SELECT PlayerID, TeamID FROM player_team_overrides", conn
        )
        team_overrides = saved_teams.set_index("PlayerID")["TeamID"]
        player_sql_df["TeamID"] = player_sql_df["PlayerID"].map(
            team_overrides
        ).fillna(player_sql_df["TeamID"])
    teams_sql_df.to_sql("teams", conn, if_exists="replace", index=False) 
    player_sql_df.to_sql("players", conn, if_exists="replace", index=False)
    contract_sql_df.to_sql("contracts", conn, if_exists="replace", index=False)
    player_stats_sql_df.to_sql("player_stats", conn, if_exists="replace", index=False)
    rules_sql_df.to_sql("rules", conn, if_exists="replace", index=False)
finally:
    conn.close()

def ShowCapInfo(connection): #our function that prompts the user to select a team and then display all of their cap information (players, salary, guarenteed money, etc.)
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
        (team_id,), #selects the features that we want to display for the selected team 
    )
    rows = cursor.fetchall() #fetches all of the rows
    columns = [column[0] for column in cursor.description] #gets the name of each column in the sql table

    if not rows:
        print("No data found for the selected team.") # error message if there is no data for the selected team
        return

    print("\nTeam Cap Information:")
    print(" | ".join(columns))
    for row in rows:
        print(" | ".join("" if value is None else str(value) for value in row))

def EvaluateContractValue(rules_sql_df, teams_sql_df, player_sql_df, contract_sql_df, player_stats_sql_df):
    player_name = input("Enter the player name to evaluate contract value: ").strip()
    merged_df = (
        player_sql_df.merge(contract_sql_df, on="PlayerID", how="left")
        .merge(player_stats_sql_df, on="PlayerID", how="left")
    )
    player_df = merged_df[
        merged_df["PName"].str.casefold() == player_name.casefold()
    ]
    if player_df.empty:
        print("No data found for the selected player.")
        return
    if len(player_df) > 1:
        print("Multiple players found with that name. Please enter a unique player name.")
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
    selected_player = player_df.iloc[0]
    salary = league_df.loc[league_df["PlayerID"] == player_id, "Salary"].iloc[0]
    guaranteed_amount = pd.to_numeric(
        str(selected_player["CGuarAmount"]).replace("$", "").replace(",", ""),
        errors="coerce",
    )
    contract_end = selected_player["CContEnd"]
    guaranteed_display = (
        f"${guaranteed_amount:,.0f}" if pd.notna(guaranteed_amount) else "Not available"
    )
    contract_end_display = (
        contract_end if pd.notna(contract_end) else "Not available"
    )
    print(f"Salary: ${salary:,.0f}")
    print(f"Guaranteed amount: {guaranteed_display}")
    print(f"Contract ends: {contract_end_display}")
    print(f"Contract Strength for {player_name}: {contract_strength:,.2f}")
    print(f"League Average Contract Strength: {league_avg_contract_strength:,.2f}")
    if contract_strength > league_avg_contract_strength:
        print(
            f"{player_name}'s contract is above average by "
            f"{contract_strength - league_avg_contract_strength:,.2f}."
        )
    else:
        print(
            f"{player_name}'s contract is below average by "
            f"{league_avg_contract_strength - contract_strength:,.2f}."
        )
        print(f"{player_name}'s contract is below average by", 
              f"{league_avg_contract_strength - contract_strength:.2f}.")
def SimulateTrade(rules_sql_df, teams_sql_df, player_sql_df, contract_sql_df, player_stats_sql_df):
    team_id = input("Enter the team abbreviation for your team:").strip().upper()
    print(f"Selected team abbreviation: {team_id}")
    merged_df = teams_sql_df.merge(player_sql_df, on="TeamID", how="left")
    merged_df = merged_df.merge(contract_sql_df, on="PlayerID", how="left")
    merged_df = merged_df.merge(player_stats_sql_df, on="PlayerID", how="left")
    merged_df = merged_df[merged_df["TAbbreviation"] == team_id]
    print("\nPlayers in the selected team:")
    print(merged_df[["PName"]])
    trade_players = [
        name.strip()
        for name in input("\nEnter player names to send away (comma-separated): ").split(",")
        if name.strip()
    ]

    candidate_df = teams_sql_df.merge(player_sql_df, on="TeamID", how="left")
    candidate_df = candidate_df.merge(contract_sql_df, on="PlayerID", how="left")
    candidate_df = candidate_df.merge(player_stats_sql_df, on="PlayerID", how="left")
    other_teams = (
        teams_sql_df.loc[teams_sql_df["TAbbreviation"] != team_id, "TAbbreviation"]
        .dropna()
        .drop_duplicates()
        .tolist()
    )
    while True:
        print("\nOther teams: " + ", ".join(other_teams))
        trade_team_id = input("Enter the other team abbreviation: ").strip().upper()
        if trade_team_id not in other_teams:
            print("Enter one of the listed team abbreviations.")
            continue

        candidates_df = candidate_df[candidate_df["TAbbreviation"] == trade_team_id]
        print(f"\nPlayers on {trade_team_id}:")
        print(candidates_df[["PName", "PPosition", "CSalary", "PSP", "PSSTS_PCT"]])
        selected_names = input(
            "Enter candidate names to receive, or 'b' to choose another team: "
        ).strip()
        if selected_names.lower() == "b":
            continue
        traded_players = [
            name.strip() for name in selected_names.split(",") if name.strip()
        ]
        if traded_players:
            break
        print("Enter at least one player name.")

    print(f"Selected candidates for trade: {traded_players}")

    if input("Confirm trade? (y/n): ").strip().lower() != "y":
        print("Trade cancelled.")
        return

    outgoing_names = {name.lower() for name in trade_players}
    incoming_names = {name.lower() for name in traded_players}
    outgoing_mask = (
        player_sql_df["PName"].str.lower().isin(outgoing_names)
        & (player_sql_df["TeamID"] == team_id)
    )
    incoming_mask = (
        player_sql_df["PName"].str.lower().isin(incoming_names)
        & (player_sql_df["TeamID"] == trade_team_id)
    )

    if not outgoing_mask.any():
        print("Trade cancelled: none of the outgoing player names were found.")
        return
    if not incoming_mask.any():
        print("Trade cancelled: none of the incoming player names were found.")
        return

    outgoing_stats = player_sql_df.loc[outgoing_mask, ["PlayerID"]].merge(
        player_stats_sql_df, on="PlayerID", how="inner"
    )
    incoming_stats = player_sql_df.loc[incoming_mask, ["PlayerID"]].merge(
        player_stats_sql_df, on="PlayerID", how="inner"
    )
    outgoing_averages = outgoing_stats[["PSP", "PSR", "PSA"]].mean()
    incoming_averages = incoming_stats[["PSP", "PSR", "PSA"]].mean()

    print("\nAverage per-game stats:")
    print(
        f"Points:   incoming {incoming_averages['PSP']:.2f}, "
        f"outgoing {outgoing_averages['PSP']:.2f}"
    )
    print(
        f"Rebounds: incoming {incoming_averages['PSR']:.2f}, "
        f"outgoing {outgoing_averages['PSR']:.2f}"
    )
    print(
        f"Assists:  incoming {incoming_averages['PSA']:.2f}, "
        f"outgoing {outgoing_averages['PSA']:.2f}"
    )

    salaries = player_sql_df[["PlayerID", "TeamID"]].merge(
        contract_sql_df[["PlayerID", "CSalary"]],
        on="PlayerID",
        how="left",
    )
    salaries["Salary"] = pd.to_numeric(
        salaries["CSalary"].astype(str).str.replace(r"[$,]", "", regex=True),
        errors="coerce",
    )
    outgoing_ids = player_sql_df.loc[
        outgoing_mask, "PlayerID"
    ].tolist()
    incoming_ids = player_sql_df.loc[
        incoming_mask, "PlayerID"
    ].tolist()
        outgoing_mask & (player_sql_df["TeamID"] == team_id), "PlayerID"
    ]
    incoming_ids = player_sql_df.loc[
        incoming_mask & (player_sql_df["TeamID"] == trade_team_id), "PlayerID"
    ]
    missing_salary = (
        salaries.loc[salaries["TeamID"] == team_id, "Salary"].isna().any()
        or salaries.loc[salaries["PlayerID"].isin(incoming_ids), "Salary"].isna().any()
    )
    if missing_salary:
        print("Cannot check payroll: salary data is missing for this team or an incoming player.")
    else:
        outgoing_salary = salaries.loc[salaries["PlayerID"].isin(outgoing_ids), "Salary"].sum()
        incoming_salary = salaries.loc[salaries["PlayerID"].isin(incoming_ids), "Salary"].sum()
        current_salary = salaries.loc[salaries["TeamID"] == team_id, "Salary"].sum()
        projected_salary = current_salary - outgoing_salary + incoming_salary
        print(f"\nCombined outgoing salary: ${outgoing_salary:,.2f}")
        print(f"Combined incoming salary: ${incoming_salary:,.2f}")
        print(f"Projected {team_id} payroll: ${projected_salary:,.2f}")

        rule = rules_sql_df.iloc[0]
        limits = [
            ("salary cap", rule["CRSalaryCap"]),
            ("first apron", rule["CRApronLineFirst"]),
            ("second apron", rule["CRApronLineSecond"]),
        ]
        over_limit = False
        for limit_name, limit in limits:
            if projected_salary > float(limit):
                print(f"NOTE: Projected payroll is over the {limit_name} (${float(limit):,.2f}).")
                over_limit = True
        if not over_limit:
            print("Projected payroll adheres to the salary cap and apron thresholds.")

    projected_players = player_sql_df.loc[
        outgoing_mask | incoming_mask, ["PlayerID", "PName", "TeamID"]
    ].copy()
    projected_players.loc[
        projected_players["PlayerID"].isin(outgoing_ids), "TeamID"
    ] = trade_team_id
    projected_players.loc[
        projected_players["PlayerID"].isin(incoming_ids), "TeamID"
    ] = team_id
    print("\nProjected trade results:")
    print(projected_players[["PName", "TeamID"]])

    while True:
        trade_action = input(
            "\nEnter 's' to simulate only or 'p' to permanently apply this trade: "
        ).strip().lower()
        if trade_action in {"s", "p"}:
            break
        print("Enter 's' to simulate only or 'p' to permanently apply.")

    if trade_action == "s":
        print("Trade simulated. No changes were saved.")
        return
    if input("Confirm permanent trade? (y/n): ").strip().lower() != "y":
        print("Trade cancelled. No changes were saved.")
        return
    player_sql_df.loc[outgoing_mask, "TeamID"] = trade_team_id
    player_sql_df.loc[incoming_mask, "TeamID"] = team_id

    db_connection = sqlite3.connect("nba.db")
    try:
        db_connection.execute(
            """
            CREATE TABLE IF NOT EXISTS player_team_overrides (
                PlayerID INTEGER PRIMARY KEY,
                TeamID TEXT NOT NULL
            )
            """
        )
        db_connection.execute(
            "UPDATE players SET TeamID = ? WHERE PlayerID IN ({})".format(
                ",".join("?" for _ in outgoing_ids)
            ),
            [trade_team_id, *outgoing_ids],
        )
        db_connection.execute(
            "UPDATE players SET TeamID = ? WHERE PlayerID IN ({})".format(
                ",".join("?" for _ in incoming_ids)
            ),
            [team_id, *incoming_ids],
        )
        db_connection.executemany(
            "INSERT OR REPLACE INTO player_team_overrides (PlayerID, TeamID) VALUES (?, ?)",
            [(player_id, trade_team_id) for player_id in outgoing_ids]
            + [(player_id, team_id) for player_id in incoming_ids],
            "UPDATE players SET TeamID = ? WHERE lower(PName) IN ({})".format(
                ",".join("?" for _ in outgoing_names)
            ),
            [trade_team_id, *outgoing_names],
        )
        db_connection.execute(
            "UPDATE players SET TeamID = ? WHERE lower(PName) IN ({})".format(
                ",".join("?" for _ in incoming_names)
            ),
            [team_id, *incoming_names],
        )
        db_connection.commit()
    finally:
        db_connection.close()

    player_sql_df.loc[
        player_sql_df["PlayerID"].isin(outgoing_ids), "TeamID"
    ] = trade_team_id
    player_sql_df.loc[
        player_sql_df["PlayerID"].isin(incoming_ids), "TeamID"
    ] = team_id
    print("Trade saved permanently!")
    print(projected_players[["PName", "TeamID"]])
    print("Trade confirmed!")
    print(player_sql_df[
        player_sql_df["PName"].str.lower().isin(outgoing_names | incoming_names)
    ][["PName", "TeamID"]])

def EditPlayerStats(player_sql_df, player_stats_sql_df):
    player_name = input("Enter the player name to edit stats: ").strip()
    player_mask = player_sql_df["PName"].str.lower() == player_name.lower()
    if not player_mask.any():
        print("Player not found.")
        return
    player_id = player_sql_df.loc[player_mask, "PlayerID"].iloc[0]
    stats_mask = player_stats_sql_df["PlayerID"] == player_id
    if not stats_mask.any():
        print("Stats for the selected player not found.")
        return

    print("Current stats:")
    print(player_stats_sql_df.loc[stats_mask])

    stat_to_edit = input("Enter the stat to edit (e.g., PSP, PSR, PSA): ").strip()
    if stat_to_edit not in player_stats_sql_df.columns:
        print("Invalid stat name.")
        return

    new_value = input(f"Enter the new value for {stat_to_edit}: ").strip()
    try:
        new_value = float(new_value)
    except ValueError:
        print("Invalid value. Must be a number.")
        return

    player_stats_sql_df.loc[stats_mask, stat_to_edit] = new_value
    print(f"{stat_to_edit} updated to {new_value} for {player_name}.")

def LeagueLeaders(player_sql_df, player_stats_sql_df):
    stat_to_lead = input("Enter the stat to find league leaders (e.g., PSP, PSR, PSA): ").strip()
    if stat_to_lead not in player_stats_sql_df.columns:
        print("Invalid stat name.")
        return

    top_n = input("Enter the number of top players to display: ").strip()
    try:
        top_n = int(top_n)
    except ValueError:
        print("Invalid number. Must be an integer.")
        return

    leaders_df = player_stats_sql_df.nlargest(top_n, stat_to_lead).merge(
        player_sql_df[["PlayerID", "PName"]],
        on="PlayerID",
        how="left",
    )
    print(f"Top {top_n} players in {stat_to_lead}:")
    print(leaders_df[["PName", stat_to_lead]])

def findPlayerStats(player_sql_df, player_stats_sql_df):
    player_name = input("Enter the player name to find stats: ").strip()
    player_mask = player_sql_df["PName"].str.lower() == player_name.lower()
    if not player_mask.any():
        print("Player not found.")
        return
    player_id = player_sql_df.loc[player_mask, "PlayerID"].iloc[0]
    stats_mask = player_stats_sql_df["PlayerID"] == player_id
    if not stats_mask.any():
        print("Stats for the selected player not found.")
        return

    print(f"Stats for {player_name}:")
    print(player_stats_sql_df.loc[stats_mask])

db_connection = sqlite3.connect("nba.db")
try:
    choice = None
    while choice != "q":
        print("\nSelect an option:")
        print("1. View Team Cap Information")
        print("2. Evaluate Contract Value")
        print("3. Simulate trade")
        print("4. Edit Player Stats")
        print("5. Find league leaders")
        print("6. Specific player stat")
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
        elif choice == "3":
            SimulateTrade(
                rules_sql_df,
                teams_sql_df,
                player_sql_df,
                contract_sql_df,
                player_stats_sql_df,
            )
        elif choice == "4":
            EditPlayerStats(
                player_sql_df,
                player_stats_sql_df,
            )
        elif choice == "5":
            LeagueLeaders(player_sql_df, player_stats_sql_df)
        elif choice == "6":
            findPlayerStats(player_sql_df, player_stats_sql_df)

finally:
    db_connection.close()
        
