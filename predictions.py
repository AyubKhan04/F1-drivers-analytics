"""Podium predictions: chances for a race, checked against seasons the model had not seen."""
import altair as alt
import pandas as pd
import streamlit as st

import podium_model
from f1_data import SOURCES, load_starters

ACCENT, MUTED = "#D5281E", "#8A8A8A"
PODIUM, OTHER = "On the podium", "Not on the podium"

st.set_page_config(page_title="F1 podium predictions", layout="wide")


@st.cache_data(show_spinner="Testing the model on past seasons")
def past_predictions(starters):
    return podium_model.backtest(podium_model.add_features(starters))


@st.cache_data
def next_predictions(starters, line_up):
    return podium_model.predict_next(starters, line_up)


def chance_bars(race, colour):
    """One bar per driver, most likely first."""
    race = race.sort_values("Chance", ascending=False)
    race = race.assign(Label=race["Chance"].map(lambda chance: "<1%" if chance < 0.005 else f"{chance:.0%}"))
    base = alt.Chart(race).encode(
        x=alt.X("Chance:Q", title="Chance of a podium", scale=alt.Scale(domain=[0, 1]),
                axis=alt.Axis(format=".0%", tickCount=5)),
        y=alt.Y("Driver:N", title=None, sort=race["Driver"].tolist(), axis=alt.Axis(labelLimit=200)),
        tooltip=["Driver:N", "Team:N", alt.Tooltip("Start:Q", title="Starting place", format=".0f"),
                 alt.Tooltip("Label:N", title="Chance")],
    )
    bars = base.mark_bar(size=14, cornerRadiusEnd=4).encode(color=colour)
    labels = base.mark_text(align="left", dx=5, color="gray").encode(text="Label:N")
    return (bars + labels).properties(height=alt.Step(24))


starters = load_starters()
tested = past_predictions(starters)
races = tested["RaceID"].nunique()
first, last = tested["Year"].min(), tested["Year"].max()
podiums = tested[tested["IsPodium"] == 1]
model_right = podiums["ModelPick"].sum() / races
grid_right = podiums["GridPick"].sum() / races
model_error = ((tested["Chance"] - tested["IsPodium"]) ** 2).mean()
grid_error = ((tested["GridChance"] - tested["IsPodium"]) ** 2).mean()

st.title("🔮 Podium Predictions")
st.write(
    "How likely each driver is to finish in the top three, estimated from starting place and the last "
    f"{podium_model.FORM_RACES} races of the driver and team."
)

next_tab, past_tab, accuracy_tab = st.tabs(["Next race", "Past races", "How accurate is it?"])

with next_tab:
    latest = starters[starters["RaceID"] == starters["RaceID"].max()].sort_values("Grid")
    st.write(
        f"This starts with the line-up and grid of the {latest['Year'].iloc[0]} {latest['Grand Prix'].iloc[0]} "
        "Grand Prix, the latest race in the data. After qualifying, change the grid places, drivers and teams to match "
        "the next race."
    )
    recent = starters[starters["Year"] >= starters["Year"].max() - 5]
    driver_ids = recent.drop_duplicates("DriverID", keep="last").set_index("Driver")["DriverID"]
    team_ids = recent.drop_duplicates("ConstructorID", keep="last").set_index("Team")["ConstructorID"]
    grid_column, chance_column = st.columns(2, gap="large")
    with grid_column:
        line_up = st.data_editor(
            latest[["Grid", "Driver", "Team"]].reset_index(drop=True),
            hide_index=True, num_rows="dynamic", width="stretch", height=600,
            column_config={
                "Grid": st.column_config.NumberColumn(
                    "Grid", min_value=1, max_value=30, step=1, help="Leave empty for a pit lane start"),
                "Driver": st.column_config.SelectboxColumn("Driver", options=sorted(driver_ids.index), required=True),
                "Team": st.column_config.SelectboxColumn("Team", options=sorted(team_ids.index), required=True),
            },
        ).dropna(subset=["Driver", "Team"])
    with chance_column:
        grid = line_up["Grid"].dropna()
        if line_up["Driver"].duplicated().any():
            twice = line_up.loc[line_up["Driver"].duplicated(), "Driver"].iloc[0]
            st.warning(f"{twice} is in the line-up twice. Remove or change one of the rows.")
        elif grid.duplicated().any():
            st.warning(f"Two drivers have grid place {grid[grid.duplicated()].iloc[0]:.0f}. Change one of them.")
        elif len(line_up) <= podium_model.PODIUM_PLACES or grid.empty:
            st.warning("Add at least four drivers, with grid places, to see their chances.")
        else:
            entered = line_up.assign(
                DriverID=line_up["Driver"].map(driver_ids), ConstructorID=line_up["Team"].map(team_ids)
            )
            st.altair_chart(chance_bars(next_predictions(starters, entered), alt.value(ACCENT)), width="stretch")
    st.caption("The chances in a race add up to 300%, because there are three podium places.")

with past_tab:
    season_column, race_column = st.columns(2)
    year = season_column.selectbox("Season", sorted(tested["Year"].unique(), reverse=True))
    season = tested[tested["Year"] == year]
    grand_prix = race_column.selectbox("Grand Prix", season["Grand Prix"].unique()[::-1])
    race = season[season["Grand Prix"] == grand_prix].sort_values("Chance", ascending=False)
    race = race.assign(Outcome=race["IsPodium"].map({1: PODIUM, 0: OTHER}))
    right = int((race["ModelPick"] & (race["IsPodium"] == 1)).sum())
    st.subheader(f"{right} of the model's top three finished on the podium")
    st.write(f"The model behind these chances learned only from seasons before {year}.")
    chance_column, result_column = st.columns(2, gap="large")
    with chance_column:
        colour = alt.Color("Outcome:N", title=None, legend=alt.Legend(orient="top"),
                           scale=alt.Scale(domain=[PODIUM, OTHER], range=[ACCENT, MUTED]))
        st.altair_chart(chance_bars(race, colour), width="stretch")
    with result_column:
        table = race[["Driver", "Team", "Grid", "Result", "Chance"]].assign(Chance=race["Chance"] * 100)
        st.dataframe(
            table, hide_index=True, width="stretch", height=600,
            column_config={"Chance": st.column_config.NumberColumn("Podium chance", format="%.0f%%")},
        )
        st.caption("No grid place usually means a pit lane start. The model puts those drivers behind the last grid place.")

with accuracy_tab:
    st.write(
        f"Tested on all {races} races from {first} to {last}. Each season was predicted by a model that had seen only "
        "earlier seasons."
    )
    tiles = st.columns(3)
    tiles[0].metric("Model's top three on the podium", f"{model_right:.2f} of 3")
    tiles[1].metric("First three on the grid on the podium", f"{grid_right:.2f} of 3")
    tiles[2].metric("Error in the chances, against grid place alone", f"{model_error / grid_error - 1:+.1%}",
                    help="Brier score: the average squared gap between the chance and what happened. Lower is better.")
    gap = model_right - grid_right
    if abs(gap) < 0.1:
        verdict = "Picking the first three on the grid names the podium about as well as the model does."
    elif gap > 0:
        verdict = "The model names more podium finishers than picking the first three on the grid."
    else:
        verdict = "Picking the first three on the grid names more podium finishers than the model does."
    if model_error < grid_error:
        verdict += " Recent form helps in another way: it makes each driver's chance closer to what happens."
    st.write(verdict)

    left, right = st.columns(2, gap="large")
    with left:
        st.subheader("Do the chances hold up?")
        st.write("If they do, the dots sit on the dashed line: of drivers given a 70% chance, 70% reach the podium.")
        bands = tested.groupby((tested["Chance"] * 10).astype(int).clip(upper=9)).agg(
            Predicted=("Chance", "mean"), Actual=("IsPodium", "mean"), Drivers=("Chance", "size")
        )
        percent = alt.Axis(format=".0%", tickCount=5)
        scale = alt.Scale(domain=[0, 1])
        line = alt.Chart(pd.DataFrame({"x": [0, 1], "y": [0, 1]})).mark_line(
            color=MUTED, strokeDash=[4, 4], strokeWidth=1).encode(x="x:Q", y="y:Q")
        dots = alt.Chart(bands).mark_circle(size=110, color=ACCENT, opacity=1).encode(
            x=alt.X("Predicted:Q", title="Chance the model gave", scale=scale, axis=percent),
            y=alt.Y("Actual:Q", title="Share who reached the podium", scale=scale, axis=percent),
            tooltip=[alt.Tooltip("Predicted:Q", format=".0%"), alt.Tooltip("Actual:Q", format=".0%"),
                     alt.Tooltip("Drivers:Q", title="Predictions", format=",")],
        )
        st.altair_chart((line + dots).properties(height=340), width="stretch")
    with right:
        st.subheader("Podium finishers named per race")
        st.write("The model's top three against the first three on the grid, by season.")
        by_season = podiums.groupby("Year")[["ModelPick", "GridPick"]].sum()
        by_season = by_season.div(tested.groupby("Year")["RaceID"].nunique(), axis=0)
        by_season = by_season.rename(columns={"ModelPick": "Model", "GridPick": "First three on the grid"})
        by_season = by_season.reset_index().melt("Year", var_name="Method", value_name="Named")
        chart = alt.Chart(by_season).mark_line(strokeWidth=2, point=alt.OverlayMarkDef(size=70)).encode(
            x=alt.X("Year:O", title="Season", axis=alt.Axis(labelAngle=0)),
            y=alt.Y("Named:Q", title="Named correctly, out of 3", scale=alt.Scale(domain=[0, 3]),
                    axis=alt.Axis(tickCount=4)),
            color=alt.Color("Method:N", title=None, legend=alt.Legend(orient="top", labelLimit=250),
                            scale=alt.Scale(domain=["Model", "First three on the grid"], range=[ACCENT, MUTED])),
            tooltip=["Year:O", "Method:N", alt.Tooltip("Named:Q", format=".2f")],
        )
        st.altair_chart(chart.properties(height=340), width="stretch")

    st.subheader("How it works")
    st.markdown(
        f"""
- A logistic regression uses six inputs: starting place, its logarithm, and the podium rate and average finishing order of the driver and of the team over their last {podium_model.FORM_RACES} races.
- It learns from every race since {podium_model.FIRST_TRAINING_SEASON}. The inputs and settings were chosen on 2010 to 2018, before looking at the test seasons.
- It does not know about weather, tyres, penalties given after qualifying, car upgrades or how a circuit suits a team.
- Form carries over from the previous season, so expect weaker predictions early in a year with new cars or new teams.
"""
    )
    st.subheader("What was tried to beat the grid")
    st.markdown(
        """
Three additions were compared on 2010 to 2018. Only the best was then tested on 2019 to 2026.

- **Qualifying time gap to the fastest car:** the best of the three, but it did not hold up. In the final test it named 2.01 of 3 podium finishers per race, against 2.03 without it and 2.05 for the first three on the grid. The error in the chances fell by 0.6%, too little to tell apart from luck.
- **Circuit:** how often the front three on the grid keep their places at each track made no useful difference.
- **Rain:** almost no difference over 20 wet races, and nobody knows for certain before the start.

So the simpler model stayed. Starting place already carries most of what qualifying says about a race.
"""
    )

st.markdown("---")
st.caption(SOURCES)
