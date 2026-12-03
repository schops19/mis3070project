import pandas as pd #Importing libraries

import time #to use sleep function to avoid rate limiting from API
import pandas as pd
import matplotlib.pyplot as plt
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


stats_df = pd.read_csv("player_stats.csv")  # load cached data
print(stats_df.head())

salary_df = pd.read_csv("nba.csv") #reads our csv file with the salary data and puts it into a dataframe
print(salary_df.head())

joined_df = stats_df.merge(salary_df, left_on="PLAYER_NAME", right_on="Player", how="inner") #joins the salary and statistics dataframe and merges it into one
positions_df = pd.read_csv("nba_player_positions.csv") #reads our csv file that has the player positions and puts it into a pandas dataframe
joined_df = joined_df.merge(positions_df, left_on="PLAYER_NAME", right_on="full_name", how="left") #merges the positions dataframe with our previously joined dataframe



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
try: 
    has_team_overrides = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'player_team_overrides'" #selects player_team_overrides if it exists in the database
    ).fetchone() #fetches the first row of the result
    if has_team_overrides: #Will only be true if program has been run before in the simulate trade function and the overrides have been created.
        saved_teams = pd.read_sql_query(
            "SELECT PlayerID, TeamID FROM player_team_overrides", conn
        ) 
        team_overrides = saved_teams.set_index("PlayerID")["TeamID"] #stores the player id and team id in a new series that will be used to override them
        player_sql_df["TeamID"] = player_sql_df["PlayerID"].map(
            team_overrides #maps the new team ids to the player ids in the sql table.
        ).fillna(player_sql_df["TeamID"]) #fills in the team ids for players that didn't have an override.
    teams_sql_df.to_sql("teams", conn, if_exists="replace", index=False) #drops and replaces the sql tables each time the program is run to make sure that the data is up to date with the csv
    player_sql_df.to_sql("players", conn, if_exists="replace", index=False)
    contract_sql_df.to_sql("contracts", conn, if_exists="replace", index=False)
    player_stats_sql_df.to_sql("player_stats", conn, if_exists="replace", index=False)
    rules_sql_df.to_sql("rules", conn, if_exists="replace", index=False)
finally:
    conn.close()

def ShowCapInfo(connection): #our function that prompts the user to select a team and then display all of their cap information (players, salary, guarenteed money, etc.)
    print("Select a team to view cap information:")
    team_abbreviations = connection.execute(
        "SELECT DISTINCT TAbbreviation FROM teams ORDER BY TAbbreviation"
    ).fetchall()
    available_teams = ", ".join(row[0] for row in team_abbreviations) # creates a string of the team abbreviations
    print("Available team abbreviations: " + available_teams)
    team_id = input("Enter the team abbreviation: ").strip().upper()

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
    print(" | ".join(columns)) #prints the column names
    for row in rows:
        print(" | ".join("" if value is None else str(value) for value in row))  # prints the values for each row, replaces None with an empty string so that there are no type errors

def EvaluateContractValue(rules_sql_df, teams_sql_df, player_sql_df, contract_sql_df, player_stats_sql_df):
    player_name = input("Enter the player name to evaluate contract value: ").strip()
    merged_df = (
        player_sql_df.merge(contract_sql_df, on="PlayerID", how="left")
        .merge(player_stats_sql_df, on="PlayerID", how="left") #merges player, contract and player stats sql tables into one dataframe
        #left merge takes all rows from the left dataframe (player_sql_df) and matches them with rows from the right df
    )
    player_df = merged_df[
        merged_df["PName"].str.casefold() == player_name.casefold()  #matches the player name that they input with the player name in sql table, casefold makes it case insensitive
    ]
    if player_df.empty: #error handling if the player isnt found in the sql table
        print("No data found for the selected player.")
        return
    if len(player_df) > 1: 
        print("Multiple players found with that name. Please enter a unique player name.")
        return
    player_id = player_df["PlayerID"].iloc[0] #iloc gets the first row of the player id column, which is the unique identifier for the player
    league_df = (
        player_sql_df.merge(contract_sql_df, on="PlayerID", how="inner") #merges the player and contract sql tables into one df, inner merge takes only the rows that match both tables, so that we get players with contract and statistics
        .merge(player_stats_sql_df, on="PlayerID", how="inner")
    )
    league_df["Salary"] = pd.to_numeric( #converts salary to a numeric type, as we'll need it for our weighted equation
        league_df["CSalary"].astype(str).str.replace(r"[$,]", "", regex=True), #removes the dollar sign and comma from salary
        errors="raise", #raises error if conversion fails
    )
    league_df["PlayerValue"] = (( #equation that weighs different statistics, advanced statistics to create a weighted score. 
        league_df["PSP"] * 0.5
        + league_df["PSR"] * 0.3 
        + league_df["PSA"] * 0.2
        + league_df["PSSteal"] * 0.1
        + league_df["PSBlock"] * 0.1
        - league_df["PSTOV"] * 0.1 #turnovers are a negative statistic, so they get subtracted from a player's score
        + league_df["PSSTS_PCT"] * 0.4
        + league_df["PSPIE"] * 0.3
        
    ))
    league_df = league_df.loc[league_df["PlayerValue"] != 0].copy() #removes player values with a player value of 0, as that means that they had no statistics to go off of
    if player_id not in league_df["PlayerID"].values:
        print("Cannot evaluate contract value because the selected player's value is zero or missing.")
        return
    league_df["ContractStrength"] = (100 - (league_df["Salary"] / league_df["PlayerValue"]) / 100000).round(2) # a lower score would be better, so to make it more intuitive, we did 100 - the score so a higher score is better.
    contract_strength = league_df.loc[ #we also divided the salary by 100,000 to make the score more readable, and rounded it to 2 decimals.
        league_df["PlayerID"] == player_id, "ContractStrength" #filters the df to include only the row for selected player and gets the contract strength
    ].iloc[0] 
    league_avg_contract_strength = league_df["ContractStrength"].mean().round(2) #gets the average contract strength so we can compare it against individual contract strengths
    selected_player = player_df.iloc[0]
    salary = league_df.loc[league_df["PlayerID"] == player_id, "Salary"].iloc[0] 
    guaranteed_amount = pd.to_numeric(
        str(selected_player["CGuarAmount"]).replace("$", "").replace(",", ""), #gets the guarenteed amount and removes dollar signs and commas so it can be used in calculations
        errors="coerce", #set any values that can't be converted to NaN
    )
    contract_end = selected_player["CContEnd"]
    guaranteed_display = (
        f"${guaranteed_amount:,.0f}" if pd.notna(guaranteed_amount) else "Not available" #shows the guarenteed amount
    )
    contract_end_display = (
        contract_end if pd.notna(contract_end) else "Not available" #shows the end of the contract
    )
    print(f"Salary: ${salary:,.0f}") #prints the salary. below lines print contract information
    print(f"Guaranteed amount: {guaranteed_display}") 
    print(f"Contract ends: {contract_end_display}")
    print(f"Contract Strength for {player_name}: {contract_strength:,.2f}") #prints the value found in the weighted equation
    print(f"League Average Contract Strength: {league_avg_contract_strength:,.2f}") # prints league average contract strength
    if contract_strength > league_avg_contract_strength:
        print(
            f"{player_name}'s contract is above average by " #analyzes the contract against the league average
            f"{contract_strength - league_avg_contract_strength:,.2f}."
        )
    else:
        print(
            f"{player_name}'s contract is below average by " #analyzes contract if it is below the league average
            f"{league_avg_contract_strength - contract_strength:,.2f}."
        )
    fig, ax = plt.subplots(figsize=(7, 7))
    ax.scatter( # creates a scatter plot comparing the contract strength of selected player against league average
        league_avg_contract_strength,
        league_avg_contract_strength,
        color= "blue", # blue color for the league average dot
        s=100,#easy to visualize 1-100
        label=f"League average: {league_avg_contract_strength:.2f}",
        zorder=3,
    )
    ax.scatter(
        contract_strength, # plotted both of them on contract strength for both x and y axis for better visualization
        contract_strength,
        color = "red", # red color for the selected player dot
        s=100, #easy to visualize 1-100
        label=f"{player_name}: {contract_strength:.2f}",
        zorder=3, #makes sure dots are on top of grid lines
    )
    ax.annotate(
        f"League average ({league_avg_contract_strength:.2f})", #adds text to the league average dot for easier reference
        (league_avg_contract_strength, league_avg_contract_strength), # positions the annotation at the league average dot
        xytext=(-8, -18), #puts the annotation a little upper left of the dot so that it doesn't overlap
        textcoords="offset points", #coordinate system for the annotation
        ha="right", #horizontal alignment of the annotation
        color="blue", #fun color for the annotation
    )
    ax.annotate( #same as above but for the selected player dot
        f"{player_name} ({contract_strength:.2f})",
        (contract_strength, contract_strength),
        xytext=(8, 10),
        textcoords="offset points",
        color="red", 
    )
    ax.set_xlim(1, 100) #setting limits of the axis for easy visualization
    ax.set_ylim(1, 100)
    ax.set_xticks([1, 25, 50, 75, 100]) #creating even ticks on the axis
    ax.set_yticks([1, 25, 50, 75, 100])
    
    ax.set_xlabel("Contract score (1-100)") #sets the axis label titles
    ax.set_ylabel("Contract score (1-100)")
    ax.set_title("Player Contract Score vs. League Average")
    ax.grid(linestyle="--", alpha=0.3) #adds a grid line for better visualization
    ax.legend(frameon=False) #adds a legend without a distracting frame
    
    plt.show()


def SimulateTrade(rules_sql_df, teams_sql_df, player_sql_df, contract_sql_df, player_stats_sql_df):
    team_id = input("Enter the team abbreviation for your team:").strip().upper()
    print(f"Selected team abbreviation: {team_id}")
    merged_df = teams_sql_df.merge(player_sql_df, on="TeamID", how="left") #merges the teams and players sql tables into one dataframe, it leaves out any players that don't have a team id
    merged_df = merged_df.merge(contract_sql_df, on="PlayerID", how="left") #merges the teams and contracts sql tables, leavs out players that don't have a contract
    merged_df = merged_df.merge(player_stats_sql_df, on="PlayerID", how="left") 
    merged_df = merged_df[merged_df["TAbbreviation"] == team_id] #filters merged df to only include players from the selected team
    print("\nPlayers in the selected team:")
    print(merged_df[["PName"]]) #prints names of players in the selected team
    trade_players = [
        name.strip()
        for name in input("\nEnter player names to send away (comma-separated): ").split(",")
        if name.strip()
    ] #collects names of players and splits them into a list, removes whitespace and empty strings

    candidate_df = teams_sql_df.merge(player_sql_df, on="TeamID", how="left") #does the same as above but for the other team
    candidate_df = candidate_df.merge(contract_sql_df, on="PlayerID", how="left")
    candidate_df = candidate_df.merge(player_stats_sql_df, on="PlayerID", how="left")
    other_teams = (
        teams_sql_df.loc[teams_sql_df["TAbbreviation"] != team_id, "TAbbreviation"]
        .dropna()
        .drop_duplicates() 
        .tolist()
    ) #gets a list of all other teams that are not the selected team, drops null values, drops duplicates, converts to a list
    while True: 
        print("\nOther teams: " + ", ".join(other_teams)) #prints the list of the abbreviations of the other teams
        trade_team_id = input("Enter the other team abbreviation: ").strip().upper() #user enters the abbraviation of their desired trade team
        if trade_team_id not in other_teams:
            print("Enter one of the listed team abbreviations.")
            continue

        candidates_df = candidate_df[candidate_df["TAbbreviation"] == trade_team_id] #filters the df to include players from the selected team, prints their names, positions, salaries, and statistics
        print(f"\nPlayers on {trade_team_id}:")
        print(candidates_df[["PName", "PPosition", "CSalary", "PSP", "PSSTS_PCT"]]) #prints the characteristics of the players on the other team
        selected_names = input(
            "Enter candidate names to receive, or 'b' to choose another team: "
        ).strip()
        if selected_names.lower() == "b":
            continue #returns to the beginning of the loop to re-select a team if the user didn't like the players on their selected team
        traded_players = [
            name.strip() for name in selected_names.split(",") if name.strip()
        ] #collects names and splits them into a list, removes whitespaces and empty strings
        if traded_players: 
            break #exits the loop if at least one player is selected
        print("Enter at least one player name.")

    print(f"Selected candidates for trade: {traded_players}") #confirms the selected players

    outgoing_names = {name.lower() for name in trade_players} #converts outgoing players to lowercase for case insensitivity
    incoming_names = {name.lower() for name in traded_players} #same as above but for incoming players
    outgoing_mask = ( 
        player_sql_df["PName"].str.lower().isin(outgoing_names)
        & (player_sql_df["TeamID"] == team_id) #boolean variable makes sure the outgoing players are on the selected team
    )
    incoming_mask = (
        player_sql_df["PName"].str.lower().isin(incoming_names) #boolean variable that makes sure incoming players are on the right team
        & (player_sql_df["TeamID"] == trade_team_id)
    )

    if not outgoing_mask.any(): #if false is returned for all players, then none of them were found
        print("Trade cancelled: none of the outgoing player names were found.")
        return
    if not incoming_mask.any():
        print("Trade cancelled: none of the incoming player names were found.")
        return

    outgoing_stats = player_sql_df.loc[outgoing_mask, ["PlayerID"]].merge(
        player_stats_sql_df, on="PlayerID", how="inner" 
    ) #merges the outgoing players with their statistics
    incoming_stats = player_sql_df.loc[incoming_mask, ["PlayerID"]].merge(
        player_stats_sql_df, on="PlayerID", how="inner"
    ) #merges the incoming players with their statistics
    outgoing_averages = outgoing_stats[["PSP", "PSR", "PSA"]].mean() #aggregates the statistics of the outgoing players
    incoming_averages = incoming_stats[["PSP", "PSR", "PSA"]].mean() #aggregates the statistics of the incoming players

    print("\nAverage per-game stats:")
    print(
        f"Points:   incoming {incoming_averages['PSP']:.2f}, " #prints the average points of incoming and outgoing players
        f"outgoing {outgoing_averages['PSP']:.2f}" #.2f means that it will round to two decimal places, ":" means "formatting starts here"
    )
    print(
        f"Rebounds: incoming {incoming_averages['PSR']:.2f}, " #same as above but for rebounds
        f"outgoing {outgoing_averages['PSR']:.2f}"
    )
    print(
        f"Assists:  incoming {incoming_averages['PSA']:.2f}, " #same as above but for assists
        f"outgoing {outgoing_averages['PSA']:.2f}"
    )

    salaries = player_sql_df[["PlayerID", "TeamID"]].merge( #merges player sql table with salary
        contract_sql_df[["PlayerID", "CSalary"]],
        on="PlayerID",
        how="left",
    )
    salaries["Salary"] = pd.to_numeric( 
        salaries["CSalary"].astype(str).str.replace(r"[$,]", "", regex=True), #formats the salary by elimating the dollar sign and commas, converts to numeric type
        errors="coerce", #ignore conversion errors, converts to NaN instead of raising an error
    )
    outgoing_ids = player_sql_df.loc[
        outgoing_mask, "PlayerID"
    ].tolist() #gets the player ids of outgoing players and puts them in a list
    incoming_ids = player_sql_df.loc[
        incoming_mask, "PlayerID"
    ].tolist()
    missing_salary = (
        salaries.loc[salaries["TeamID"] == team_id, "Salary"].isna().any() #first part builds a true/false list if the salary matches the team id, second part keeps true rows and pulls the salary column and checks if any of the salaries are NaN
        or salaries.loc[salaries["PlayerID"].isin(incoming_ids), "Salary"].isna().any()
    ) #selects the numeric salary column and checks if any salaries are NaN
    if missing_salary:
        print("Cannot check payroll: salary data is missing for this team or an incoming player.")
    else:
        outgoing_salary = salaries.loc[salaries["PlayerID"].isin(outgoing_ids), "Salary"].sum() #gets salaries of outgoing players and sums them
        incoming_salary = salaries.loc[salaries["PlayerID"].isin(incoming_ids), "Salary"].sum() #sums incoming salaries
        current_salary = salaries.loc[salaries["TeamID"] == team_id, "Salary"].sum() #gets current salary of the team by summing all salaries of players on that team
        projected_salary = current_salary - outgoing_salary + incoming_salary #calculates the projected salary of the team by taking current, subtracting outgoing and adding incoming
        print(f"\nCombined outgoing salary: ${outgoing_salary:,.2f}") #prints outgoing salary
        print(f"Combined incoming salary: ${incoming_salary:,.2f}") #prints incoming salary
        print(f"Projected {team_id} payroll: ${projected_salary:,.2f}") #prints the projected total salary that we calculated before

        rule = rules_sql_df.iloc[0] #gets the first row of the rules sql table
        limits = [
            ("salary cap", rule["CRSalaryCap"]), #creates a list of tuples that have the name fo the constraints and values according to the rule data
            ("first apron", rule["CRApronLineFirst"]),
            ("second apron", rule["CRApronLineSecond"]),
        ]
        over_limit = False #initializes a boolean variable to check if the projected salary goes over the limits
        for limit_name, limit in limits:
            if projected_salary > float(limit): #checks if the projected salary is greater than the limit that is being tested in the for loop
                print(f"NOTE: Projected payroll is over the {limit_name} (${float(limit):,.2f}).") #prints which limit it is over and the value of the limit.
                over_limit = True #switches the boolean variable to true if it goes over the limit
        if not over_limit: #if the projected salary survives the for loop without going over any limits, it prints a success message
            print("Projected payroll adheres to the salary cap and apron thresholds.") 

    projected_players = player_sql_df.loc[ 
        outgoing_mask | incoming_mask, ["PlayerID", "PName", "TeamID"]
    ].copy() #selects the player id, name, and team of the players that are being traded
    projected_players.loc[
        projected_players["PlayerID"].isin(outgoing_ids), "TeamID"
    ] = trade_team_id #updates the team id of the outgoing players to the team that they are being traded to 
    projected_players.loc[
        projected_players["PlayerID"].isin(incoming_ids), "TeamID"
    ] = team_id #updates the team id of players who are being traded to the selected team
    print("\nProjected trade results:")
    print(projected_players[["PName", "TeamID"]]) #prints the temporary results of the trade, showing the players and their new teams

    while True:
        trade_action = input(
            "\nEnter 's' to simulate only or 'p' to permanently apply this trade: " #prompts user if they want to go through with permanently changing the data by letting the trade through
        ).strip().lower()
        if trade_action in {"s", "p"}:
            break
        print("Enter 's' to simulate only or 'p' to permanently apply.")

    if trade_action == "s":
        print("Trade simulated. No changes were saved.")
        return
    if input("Confirm permanent trade? (y/n): ").strip().lower() != "y": #asks user to confirm permanent trade.
        print("Trade cancelled. No changes were saved.")
        return

    db_connection = sqlite3.connect("nba.db") #opens connection to nba.db to make permanent changes
    try:
        db_connection.execute(
            """
            CREATE TABLE IF NOT EXISTS player_team_overrides ( 
                PlayerID INTEGER PRIMARY KEY,
                TeamID TEXT NOT NULL
            )
            """
        ) #the above sql creates a new table in the database if it doesn't exist. It creates a column for player id that is an integer and stores it as the primary key.
        #also creates a column called TeamID that stores team abbreviation text
        db_connection.execute(
            "UPDATE players SET TeamID = ? WHERE PlayerID IN ({})".format( 
                ",".join("?" for _ in outgoing_ids) 
            ),
            [trade_team_id, *outgoing_ids],
        ) #the above sql updates players team id to the team that they are being traded to. The braces are a placeholder and the join function creates a string of "?" for each player in the outgoing id list
        #the second argument is a list that contains the new team id and the player ids of the outgoing players.
        #the * operator unpacks the list of outgoing ids so that they are passed as separate arguments to execute the function.
        db_connection.execute(
            "UPDATE players SET TeamID = ? WHERE PlayerID IN ({})".format(
                ",".join("?" for _ in incoming_ids) 
            ),
            [team_id, *incoming_ids],
        )#same as above but for the incoming players, updates their team id to the selected team
        db_connection.executemany(
            "INSERT OR REPLACE INTO player_team_overrides (PlayerID, TeamID) VALUES (?, ?)", 
            [(player_id, trade_team_id) for player_id in outgoing_ids]
            + [(player_id, team_id) for player_id in incoming_ids], 
        ) #permanently saves the trade by inserting or replacing the player id and team id into the player_team_overrides table. The first part of the list comprehension creates a list of tuples for the outgoing players, and the second part creates a list of tuples for the incoming players. The + operator concatenates the two lists together.
        db_connection.commit()
    finally:
        db_connection.close()

    player_sql_df.loc[
        player_sql_df["PlayerID"].isin(outgoing_ids), "TeamID"
    ] = trade_team_id #updates the team id of the outgoing players in the player sql table to the team that they are being traded to
    player_sql_df.loc[
        player_sql_df["PlayerID"].isin(incoming_ids), "TeamID"
    ] = team_id #same for the incoming players, updates their team id to the selected team
    print("Trade saved permanently!")
    print(projected_players[["PName", "TeamID"]]) #prints the final results of the trade, showing the players and their new teams

def EditPlayerStats(player_sql_df, player_stats_sql_df):
    player_name = input("Enter the player name to edit stats: ").strip()
    player_mask = player_sql_df["PName"].str.lower() == player_name.lower() #matches the player name that they input with the player name in the sql table after converting to lowercase for case insensitivity
    if not player_mask.any():
        print("Player not found.")
        return
    player_id = player_sql_df.loc[player_mask, "PlayerID"].iloc[0] #returns the player id of the selected player, which is the unique identifier
    stats_mask = player_stats_sql_df["PlayerID"] == player_id #creates a bollean mask that matches the player id of the selected player
    if not stats_mask.any(): #if it returns false for all rows, then the player doesn't have stats
        print("Stats for the selected player not found.")
        return

    print("Current stats:")
    print(player_stats_sql_df.loc[stats_mask]) #keeps the rows that are true and match the player id of the selected player and prints their statistics

    stat_to_edit = input("Enter the stat to edit (e.g., PSP, PSR, PSA): ").strip()
    if stat_to_edit not in player_stats_sql_df.columns:
        print("Invalid stat name.") # makes sure that they entered a valid stat
        return

    new_value = input(f"Enter the new value for {stat_to_edit}: ").strip()
    try:
        new_value = float(new_value) #converts the input into a float
    except ValueError:
        print("Invalid value. Must be a number.")
        return

    player_stats_sql_df.loc[stats_mask, stat_to_edit] = new_value #filters by the true rows and update the stat to edit to the new value
    print(f"{stat_to_edit} updated to {new_value} for {player_name}.")

def LeagueLeaders(player_sql_df, player_stats_sql_df):
    stat_to_lead = input("Enter the stat to find league leaders (e.g., PSP, PSR, PSA): ").strip() #prompts the user to give the statistic that they want to see
    if stat_to_lead not in player_stats_sql_df.columns:
        print("Invalid stat name.")
        return

    top_n = input("Enter the number of top players to display: ").strip() #prompts the user to give the number of how many players will be listed 
    try:
        top_n = int(top_n)
    except ValueError:
        print("Invalid number. Must be an integer.")
        return

    leaders_df = player_stats_sql_df.nlargest(top_n, stat_to_lead).merge( #nlargest needs n as the first argument and the column to sort as the second
        player_sql_df[["PlayerID", "PName"]], #merges the top n players with their names from the player sql table
        on="PlayerID",
        how="left",
    )
    print(f"Top {top_n} players in {stat_to_lead}:") #prints the top n players in the desired stat
    print(leaders_df[["PName", stat_to_lead]]) 

def findPlayerStats(player_sql_df, player_stats_sql_df):
    player_name = input("Enter the player name to find stats: ").strip()
    player_mask = player_sql_df["PName"].str.lower() == player_name.lower()
    if not player_mask.any():
        print("Player not found.")
        return
    player_id = player_sql_df.loc[player_mask, "PlayerID"].iloc[0] #returns the player id of the selected player, which is the unique identifier
    stats_mask = player_stats_sql_df["PlayerID"] == player_id #adds a boolean mask to ensure that the player has statistics in the sql table
    if not stats_mask.any(): #if it returns false, then the player doesn't have statistics
        print("Stats for the selected player not found.")
        return

    print(f"Stats for {player_name}:")
    print(player_stats_sql_df.loc[stats_mask]) #keeps the rows that are true and match the player id of the selected player

db_connection = sqlite3.connect("nba.db") #opens a connection to the nba.db database
try:
    choice = None
    while choice != "q": #menu that prompts the user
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
        
