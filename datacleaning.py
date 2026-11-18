import re
import unicodedata
import pandas as pd

# ---- EDIT THESE THREE LINES to match your salary file ----
SALARY_CSV = "nba.csv"   # your Sports Reference CSV filename
NAME_COL = "Player"             # column holding the player name
SALARY_COL = "2026-27"         # column holding the current-season salary
# -----------------------------------------------------------

# Manual fixes: normalized salary-name -> normalized stats-name.
# Fill this in after you see the unmatched list below.
OVERRIDES = {
    # "nicolas claxton": "nic claxton",
}


def normalize_name(name):
    name = unicodedata.normalize("NFKD", str(name)).encode("ascii", "ignore").decode()
    name = re.sub(r"[.\']", "", name.lower())
    name = re.sub(r"\b(jr|sr|ii|iii|iv)\b", "", name)
    return re.sub(r"\s+", " ", name).strip()


def clean_money(value):
    """Turn '$45,000,000' into 45000000.0 (leaves numbers alone)."""
    if pd.isna(value):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    cleaned = re.sub(r"[^\d.]", "", str(value))
    return float(cleaned) if cleaned else None


salary_df = pd.read_csv(SALARY_CSV)
stats_df = pd.read_csv("player_stats.csv")

# Clean salary and build match keys
salary_df[SALARY_COL] = salary_df[SALARY_COL].apply(clean_money)
salary_df["name_key"] = salary_df[NAME_COL].apply(normalize_name).replace(OVERRIDES)
stats_df["name_key"] = stats_df["PLAYER_NAME"].apply(normalize_name)

# Check for duplicate keys (two players with the same normalized name)
for label, d in [("salary", salary_df), ("stats", stats_df)]:
    dupes = d[d["name_key"].duplicated(keep=False)]
    if not dupes.empty:
        print(f"WARNING: duplicate names in {label} data:")
        print(dupes["name_key"].unique())

# Merge with indicator so we can see what matched
merged = salary_df.merge(stats_df, on="name_key", how="outer", indicator=True)

matched = merged[merged["_merge"] == "both"]
no_stats = merged[merged["_merge"] == "left_only"]    # has salary, no stats
no_salary = merged[merged["_merge"] == "right_only"]  # has stats, no salary

print(f"\nMatched: {len(matched)}")
print(f"\nIn salary file but NOT in stats ({len(no_stats)}):")
print(no_stats[NAME_COL].tolist())
print(f"\nIn stats but NOT in salary file ({len(no_salary)}):")
print(no_salary["PLAYER_NAME"].tolist())

# Save the matched rows as the cleaned dataset
matched = matched.drop(columns=["_merge"])
matched.to_csv("merged_players.csv", index=False)
print(f"\nSaved {len(matched)} rows to merged_players.csv")