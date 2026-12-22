"""Teammate comparison: who beat whom in qualifying and races, in similar cars."""
import altair as alt
import pandas as pd
import streamlit as st

from f1_data import SOURCES, load_results, load_teammates

ACCENT, MUTED = "#D5281E", "#8A8A8A"
MEASURES = {"Qualifying": "QualiAhead", "Races": "RaceAhead"}
MIN_COMPARED = 50

st.set_page_config(page_title="F1 teammates", layout="wide")


def season_bars(pair, column, names):
    """How often each of the two drivers was ahead, season by season."""
    seasons = pair.groupby("Year")[column].agg(["sum", "count"]).reset_index()
    counts = pd.concat([
        pd.DataFrame({"Season": seasons["Year"], "Driver": names[0], "Ahead": seasons["sum"]}),
        pd.DataFrame({"Season": seasons["Year"], "Driver": names[1], "Ahead": seasons["count"] - seasons["sum"]}),
    ])
    base = alt.Chart(counts).encode(
        x=alt.X("Season:O", title="Season", axis=alt.Axis(labelAngle=0)),
        xOffset=alt.XOffset("Driver:N", sort=names),
        y=alt.Y("Ahead:Q", title="Times ahead", axis=alt.Axis(tickCount=5, format="d")),
        tooltip=["Season:O", "Driver:N", alt.Tooltip("Ahead:Q", title="Times ahead", format="d")],
    )
    columns = base.mark_bar(cornerRadiusEnd=4, stroke="transparent", strokeWidth=2).encode(
        color=alt.Color("Driver:N", title=None, scale=alt.Scale(domain=names, range=[ACCENT, MUTED]),
                        legend=alt.Legend(orient="top", labelLimit=250)))
    labels = base.mark_text(dy=-8, color="gray", fontSize=11).encode(text=alt.Text("Ahead:Q", format="d"))
    return (columns + labels).properties(height=300)


def season_margins(season, column):
    """Every pair of teammates in a season, most one-sided first, named with the leader in front."""
    scores = season.groupby(["Team", "Driver", "Teammate"])[column].agg(["sum", "count"]).reset_index()
    scores["Behind"] = scores["count"] - scores["sum"]
    level = scores["sum"] == scores["Behind"]
    leads = (scores["sum"] > scores["Behind"]) | (level & (scores["Driver"] < scores["Teammate"]))
    scores = scores[leads & (scores["count"] > 0)].copy()
    scores["Margin"] = scores["sum"] - scores["Behind"]
    scores["Score"] = scores["sum"].astype(int).astype(str) + "–" + scores["Behind"].astype(int).astype(str)
    scores["Pair"] = scores["Driver"] + " v " + scores["Teammate"]
    scores = scores.sort_values(["Margin", "count"], ascending=False)
    base = alt.Chart(scores).encode(
        x=alt.X("Margin:Q", title="Ahead by", axis=alt.Axis(tickCount=5, format="d"),
                scale=alt.Scale(domain=[0, max(scores["Margin"].max() * 1.15, 1)])),
        y=alt.Y("Pair:N", title=None, sort=scores["Pair"].tolist(), axis=alt.Axis(labelLimit=300)),
        tooltip=["Team:N", "Pair:N", "Score:N"],
    )
    bars = base.mark_bar(size=14, cornerRadiusEnd=4, color=ACCENT)
    labels = base.mark_text(align="left", dx=5, color="gray").encode(text="Score:N")
    return (bars + labels).properties(height=alt.Step(26))


def career_shares(pairs, column):
    """Share of comparisons each driver won, beside the share of all their starts that were wins."""
    shares = pairs.groupby("Driver")[column].agg(Share="mean", Compared="count")
    results = load_results()
    starts = results[results["IsStart"] == 1].groupby("DriverID")["IsWin"].agg(["mean", "sum"])
    names = pairs.drop_duplicates("Driver").set_index("Driver")["DriverID"]
    shares["WinRate"] = names.map(starts["mean"])
    shares["Wins"] = names.map(starts["sum"])
    return shares[shares["Compared"] >= MIN_COMPARED].sort_values("Share", ascending=False).reset_index()


pairs = load_teammates()

st.title("🤝 Teammates")
st.write(
    "Teammates drive similar cars, so comparing them says more about the driver than win rate does. "
    f"This covers every Grand Prix from {pairs['Year'].min()} to {pairs['Year'].max()}."
)

pair_tab, season_tab, career_tab = st.tabs(["Two teammates", "One season", "All drivers"])

with pair_tab:
    left, right = st.columns(2)
    drivers = sorted(pairs["Driver"].unique())
    start = drivers.index("Lewis Hamilton") if "Lewis Hamilton" in drivers else 0
    driver = left.selectbox("Driver", drivers, index=start)
    mine = pairs[pairs["Driver"] == driver]
    # Most races together first, so the default is the driver's longest partnership.
    teammate = right.selectbox("Teammate", mine["Teammate"].value_counts().index.tolist())
    pair = mine[mine["Teammate"] == teammate]
    teams = ", ".join(pair["Team"].unique())
    years = f"{pair['Year'].min()} to {pair['Year'].max()}" if pair["Year"].nunique() > 1 else pair["Year"].iloc[0]
    st.write(f"Teammates at {len(pair)} Grands Prix: {teams}, {years}.")
    for place, (label, column) in zip(st.columns(2, gap="large"), MEASURES.items()):
        with place:
            compared = int(pair[column].count())
            ahead = int(pair[column].sum())
            st.subheader(label)
            if not compared:
                st.info("There is nothing to compare: they never both had a result.")
                continue
            tiles = st.columns(2)
            tiles[0].metric(f"{driver} ahead", ahead)
            tiles[1].metric(f"{teammate} ahead", compared - ahead)
            st.altair_chart(season_bars(pair, column, [driver, teammate]), width="stretch")
    with st.expander("Every Grand Prix"):
        st.dataframe(
            pair[["Year", "Grand Prix", "Team", "Qualifying", "TeammateQualifying", "Finish", "TeammateFinish"]],
            hide_index=True, width="stretch",
            column_config={
                "Year": st.column_config.NumberColumn("Season", format="%d"),
                "Qualifying": f"{driver} qualified", "TeammateQualifying": f"{teammate} qualified",
                "Finish": f"{driver} finished", "TeammateFinish": f"{teammate} finished",
            },
        )

with season_tab:
    year = st.selectbox("Season", sorted(pairs["Year"].unique(), reverse=True))
    st.write("Each bar shows how far the first driver named is ahead of the second. Most one-sided pairs come first.")
    for place, (label, column) in zip(st.columns(2, gap="large"), MEASURES.items()):
        with place:
            st.subheader(label)
            st.altair_chart(season_margins(pairs[pairs["Year"] == year], column), width="stretch")

with career_tab:
    measure = st.radio("Compare in", list(MEASURES), horizontal=True)
    what = {"Qualifying": "qualifying sessions", "Races": "races"}[measure]
    careers = career_shares(pairs, MEASURES[measure])
    left, right = st.columns(2, gap="large")
    with left:
        st.subheader(f"{careers['Driver'].iloc[0]} beat teammates most often")
        st.write(f"Share of {what} finished ahead of a teammate, for the top 15 drivers with at least "
                 f"{MIN_COMPARED} compared.")
        top = careers.head(15)
        base = alt.Chart(top).encode(
            x=alt.X("Share:Q", title="Ahead of teammate", scale=alt.Scale(domain=[0, 1]),
                    axis=alt.Axis(format=".0%", tickCount=5)),
            y=alt.Y("Driver:N", title=None, sort=top["Driver"].tolist(), axis=alt.Axis(labelLimit=200)),
            tooltip=["Driver:N", alt.Tooltip("Share:Q", title="Ahead of teammate", format=".0%"),
                     alt.Tooltip("Compared:Q", title="Compared")],
        )
        bars = base.mark_bar(size=14, cornerRadiusEnd=4, color=ACCENT)
        labels = base.mark_text(align="left", dx=5, color="gray").encode(text=alt.Text("Share:Q", format=".0%"))
        st.altair_chart((bars + labels).properties(height=alt.Step(26)), width="stretch")
    with right:
        winless = careers[careers["Wins"] == 0]
        st.subheader("Win rate misses drivers without a winning car")
        if len(winless):
            best = winless.iloc[0]
            st.write(f"{best['Driver']} never won a race, but was ahead of teammates in {best['Share']:.0%} of {what}.")
        scale = alt.Scale(domain=[0, 1])
        base = alt.Chart(careers).encode(
            x=alt.X("WinRate:Q", title="Share of starts won, whole career", axis=alt.Axis(format=".0%", tickCount=5)),
            y=alt.Y("Share:Q", title="Ahead of teammate", scale=scale, axis=alt.Axis(format=".0%", tickCount=5)),
        )
        dots = base.mark_circle(size=80, color=ACCENT, opacity=0.6).encode(
            tooltip=["Driver:N", alt.Tooltip("WinRate:Q", title="Starts won", format=".1%"),
                     alt.Tooltip("Share:Q", title="Ahead of teammate", format=".0%"),
                     alt.Tooltip("Compared:Q", title="Compared")],
        )
        half = alt.Chart(pd.DataFrame({"Share": [0.5]})).mark_rule(color=MUTED, strokeWidth=1).encode(y="Share:Q")
        # Only two names fit without overlapping: the leader and the best driver who never won. The rest are tooltips.
        leader = alt.Chart(careers.head(1)).mark_text(dx=-8, align="right", color="gray")
        without = alt.Chart(winless.head(1)).mark_text(dx=-4, dy=-13, align="left", color="gray")
        labels = alt.layer(*(text.encode(x="WinRate:Q", y="Share:Q", text="Driver:N") for text in (leader, without)))
        st.altair_chart((half + dots + labels).properties(height=390), width="stretch")
    with st.expander(f"All {len(careers)} drivers"):
        table = careers.assign(Share=careers["Share"] * 100, WinRate=careers["WinRate"] * 100)
        st.dataframe(table, hide_index=True, width="stretch", column_config={
            "Share": st.column_config.NumberColumn("Ahead of teammate", format="%.0f%%"),
            "Compared": f"{what.capitalize()} compared",
            "WinRate": st.column_config.NumberColumn("Starts won", format="%.1f%%"),
        })

with st.expander("How the comparison works"):
    st.markdown(
        """
- **Qualifying** compares qualifying positions, before any grid penalties. It leaves out sessions where either driver has no position.
- **Races** compares finishing positions, and only when both drivers were classified. A retirement can be the car's fault, so it counts for neither driver.
- **Before 1981** is left out. Teams often ran three or more cars, and other teams entered the same make of car. Drivers who started earlier are compared only from 1981.
- **A strong teammate makes a driver look worse.** The share on the "All drivers" tab depends on who they were paired with, so it is not a ranking of the best drivers.
- Teammates can still have different upgrades, strategies or team orders.
"""
    )

st.markdown("---")
st.caption(SOURCES)
