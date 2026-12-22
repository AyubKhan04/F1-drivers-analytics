"""Tyre strategy: one-stop against two-stop at each circuit, and the places each gained or lost."""
import altair as alt
import pandas as pd
import streamlit as st

from f1_data import SOURCES, load_strategies

ONE, TWO, MORE = "One stop", "Two stops", "3+ stops"
COLOURS = {ONE: "#D5281E", TWO: "#3B82D6", MORE: "#B5B5B5"}
SIGNED = "datum.value == 0 ? '0' : format(datum.value, '+.0f')"
MIN_DRIVERS = 3  # on each strategy, before a race is compared
MIN_RACES = 3  # before a circuit gets an average
# The rules forced extra stops here: a limit on laps per tyre set in Qatar, two mandatory stops in Monaco.
FORCED_STOPS = {(2023, "Qatar"), (2025, "Qatar"), (2026, "Qatar"), (2025, "Monaco")}

st.set_page_config(page_title="F1 tyre strategy", layout="wide")


@st.cache_data
def usable_finishers(finishers):
    """Finishers in races where stop counts can be compared, and the reason each other race is left out."""
    races = finishers.groupby("RaceID").agg(
        Year=("Year", "first"), GP=("Grand Prix", "first"), Circuit=("Circuit", "first"),
        Wet=("Race Was Wet", "first"), Red=("Race Had Red Flag", "first"),
        Unknown=("Tyre Stops", lambda stops: stops.isna().mean()),
    )
    races["Reason"] = None
    races.loc[races["Unknown"] > 0.25, "Reason"] = "Tyre data is incomplete"
    races.loc[[key in FORCED_STOPS for key in zip(races["Year"], races["GP"])], "Reason"] = "Rules forced extra stops"
    races.loc[races["Red"] == 1, "Reason"] = "Red flag gave everyone a free tyre change"
    races.loc[races["Wet"] == 1, "Reason"] = "Rain tyres were used"

    used = finishers[finishers["RaceID"].isin(races.index[races["Reason"].isna()])]
    used = used.dropna(subset=["Grid", "Tyre Stops"])
    used = used.assign(
        Strategy=used["Tyre Stops"].map({1: ONE, 2: TWO}).fillna(MORE).where(used["Tyre Stops"] > 0),
        Gained=used["Grid"] - used["Finish"],
    ).dropna(subset=["Strategy"])
    # Places usually gained from each grid place. The back rows are pooled, because grids vary in size.
    usual = used.groupby(used["Grid"].clip(upper=20))["Gained"].transform("mean")
    return used.assign(Extra=used["Gained"] - usual), races.dropna(subset=["Reason"])


def compare(used):
    """One row per race with enough drivers on both strategies. Gap is in places, in favour of one stop."""
    both = used[used["Strategy"].isin([ONE, TWO])]
    keys = ["RaceID", "Year", "Grand Prix", "Circuit", "Race Had Safety Car"]
    table = both.groupby(keys + ["Strategy"]).agg(
        Drivers=("Extra", "size"), Gained=("Gained", "mean"), Extra=("Extra", "mean")
    ).unstack("Strategy")
    table = table[(table["Drivers"] >= MIN_DRIVERS).all(axis=1)]
    return pd.DataFrame({
        "One-stop drivers": table["Drivers"][ONE], "Two-stop drivers": table["Drivers"][TWO],
        "One-stop places": table["Gained"][ONE], "Two-stop places": table["Gained"][TWO],
        "Gap": table["Extra"][ONE] - table["Extra"][TWO],
    }).reset_index()


def places(value):
    return f"{value:+.1f}".replace("-", "−")


finishers = load_strategies()
used, left_out = usable_finishers(finishers)

st.title("🛞 Tyre Strategy: One Stop or Two?")
st.write(
    f"How one-stop and two-stop drivers fared at each circuit since {finishers['Year'].min()}, "
    "and how many places they gained or lost."
)
calm_only = st.toggle(
    "Only races without a safety car",
    help="A safety car makes stopping cheaper and bunches up the field, so it can reward or punish a strategy by luck. "
         "Virtual safety cars count too.",
)
compared = compare(used)
if calm_only:
    compared = compared[compared["Race Had Safety Car"] == 0]
    used = used[used["Race Had Safety Car"] == 0]

average, ahead = compared["Gap"].mean(), (compared["Gap"] > 0).mean()
tiles = st.columns(3)
tiles[0].metric("Races compared", len(compared),
                help=f"Dry races with at least {MIN_DRIVERS} finishers on each strategy.")
tiles[1].metric("One-stop drivers' average advantage", f"{places(average)} places",
                help="Places gained by one-stop drivers minus two-stop drivers in the same race, "
                     "after allowing for where each driver started.")
tiles[2].metric("Races where one-stop drivers did better", f"{ahead:.0%}")
st.info(
    "**This is a link, not proof that stopping once is faster.** A second stop can be the result of a bad race, such as "
    "damage, a puncture or worn tyres, and some drivers gamble on one because they have little to lose. "
    "The data does not show why a driver stopped.",
    icon="⚠️",
)

st.subheader("The gap at each circuit")
counts = compared["Circuit"].value_counts()
st.write(
    "Each dot is one race. Right of zero, one-stop drivers did better than two-stop drivers from similar grid places. "
    f"The bar marks the average, shown only for circuits with {MIN_RACES} or more races to compare. "
    "Dots spread on both sides of zero mean the circuit has no clear pattern."
)
circuits = compared.groupby("Circuit")["Gap"].agg(["mean", "size"])
averages = circuits[circuits["size"] >= MIN_RACES].rename(columns={"mean": "Average", "size": "Races"}).reset_index()
circuits["Enough"] = circuits["size"] >= MIN_RACES
order = circuits.sort_values(["Enough", "mean"], ascending=False).index.tolist()
dots_data = compared.assign(
    Race=compared["Year"].astype(str) + " " + compared["Grand Prix"],
    Conditions=compared["Race Had Safety Car"].map({0: "No safety car", 1: "Safety car or virtual safety car"}),
)
reach = max(2, compared["Gap"].abs().max()) + 0.5
x = alt.X("Gap:Q", title="Places better for one stop  →", scale=alt.Scale(domain=[-reach, reach], nice=False),
          axis=alt.Axis(labelExpr=SIGNED, tickCount=9))
y = alt.Y("Circuit:N", title=None, sort=order, axis=alt.Axis(labelLimit=200))
zero = alt.Chart(pd.DataFrame({"zero": [0]})).mark_rule(color="gray", strokeWidth=1).encode(x="zero:Q")
dots = alt.Chart(dots_data).mark_circle(size=80, color=COLOURS[ONE], opacity=0.55).encode(
    x=x, y=y,
    tooltip=["Race:N", alt.Tooltip("Gap:Q", title="Places better for one stop", format="+.1f"),
             "One-stop drivers:Q", "Two-stop drivers:Q", "Conditions:N"],
)
marks = alt.Chart(averages).mark_tick(color="gray", thickness=4, size=20).encode(
    x=alt.X("Average:Q"), y=y,
    tooltip=["Circuit:N", alt.Tooltip("Average:Q", format="+.1f"), "Races:Q"],
)
st.altair_chart((zero + dots + marks).properties(height=alt.Step(26)), width="stretch")

st.subheader("Look at one circuit")
countries = finishers.drop_duplicates("Circuit").set_index("Circuit")["Country"]
options = sorted(finishers["Circuit"].unique())
busiest = counts.index[0] if len(counts) else options[0]
circuit = st.selectbox("Circuit", options, index=options.index(busiest),
                       format_func=lambda name: name if name == countries[name] else f"{name}, {countries[name]}")
here = used[used["Circuit"] == circuit]
here_compared = compared[compared["Circuit"] == circuit]
if here.empty:
    st.write("No race here can be used" + (" without a safety car." if calm_only else "."))
else:
    here = here.assign(Race=here["Year"].astype(str) + " " + here["Grand Prix"])
    here["Order"] = here["Strategy"].map({name: place for place, name in enumerate(COLOURS)})
    colour = alt.Color("Strategy:N", title=None, sort=list(COLOURS), legend=alt.Legend(orient="top"),
                       scale=alt.Scale(domain=list(COLOURS), range=list(COLOURS.values())))
    race_order = here.sort_values("RaceID")["Race"].unique().tolist()
    share_column, gain_column = st.columns(2, gap="large")
    with share_column:
        st.markdown("**How many finishers used each strategy**")
        shares = here.groupby(["Race", "Strategy", "Order"]).size().rename("Drivers").reset_index()
        chart = alt.Chart(shares).mark_bar(size=18).encode(
            x=alt.X("Drivers:Q", title="Finishers", axis=alt.Axis(tickMinStep=1)),
            y=alt.Y("Race:N", title=None, sort=race_order, axis=alt.Axis(labelLimit=200)),
            color=colour, order="Order:Q", tooltip=["Race:N", "Strategy:N", "Drivers:Q"],
        )
        st.altair_chart(chart.properties(height=alt.Step(34)), width="stretch")
    with gain_column:
        st.markdown("**Average places gained from the grid**")
        gains = here[here["Strategy"] != MORE].groupby(["Race", "Strategy"]).agg(
            Places=("Gained", "mean"), Drivers=("Gained", "size")).reset_index()
        chart = alt.Chart(gains).mark_circle(size=130, opacity=0.9).encode(
            x=alt.X("Places:Q", title="Places gained (+) or lost (−)", axis=alt.Axis(labelExpr=SIGNED, tickMinStep=1)),
            y=alt.Y("Race:N", title=None, sort=race_order, scale=alt.Scale(domain=race_order),
                    axis=alt.Axis(labelLimit=200, grid=True)),
            color=alt.Color("Strategy:N", title=None, sort=[ONE, TWO], legend=alt.Legend(orient="top"),
                            scale=alt.Scale(domain=[ONE, TWO], range=[COLOURS[ONE], COLOURS[TWO]])),
            tooltip=["Race:N", "Strategy:N", alt.Tooltip("Places:Q", title="Places gained", format="+.1f"), "Drivers:Q"],
        )
        st.altair_chart((zero + chart).properties(height=alt.Step(34)), width="stretch")
    st.caption(
        "Finishers can gain places on average, because they move up whenever someone retires. "
        "A dot can stand for a single driver: hover to see how many."
    )

    table = here_compared.sort_values("RaceID", ascending=False)
    if table.empty:
        st.write(f"No race here had at least {MIN_DRIVERS} finishers on each strategy, so there is no fair comparison.")
    else:
        better = int((table["Gap"] > 0).sum())
        st.write(
            f"One-stop drivers did better in {better} of the {len(table)} "
            f"race{'s' if len(table) != 1 else ''} that can be compared here, after allowing for grid place."
        )
        st.dataframe(
            table.assign(SafetyCar=table["Race Had Safety Car"] == 1)[[
                "Year", "Grand Prix", "One-stop drivers", "Two-stop drivers", "One-stop places", "Two-stop places",
                "Gap", "SafetyCar"]],
            hide_index=True, width="stretch",
            column_config={
                "Year": st.column_config.NumberColumn("Season", format="%d"),
                "One-stop places": st.column_config.NumberColumn("Places gained, one stop", format="%+.1f"),
                "Two-stop places": st.column_config.NumberColumn("Places gained, two stops", format="%+.1f"),
                "Gap": st.column_config.NumberColumn(
                    "Gap after allowing for grid", format="%+.1f", help="Positive means one-stop drivers did better."),
                "SafetyCar": st.column_config.CheckboxColumn("Safety car"),
            },
        )
skipped = left_out[left_out["Circuit"] == circuit].sort_index()
if len(skipped):
    st.markdown("**Races left out here**\n" + "\n".join(
        f"- {race.Year} {race.GP}: {race.Reason[0].lower() + race.Reason[1:]}" for race in skipped.itertuples()))

with st.expander("How this is worked out"):
    st.markdown(
        f"""
- **Stops** are changes to a different set of tyres, counted from the lap data. Penalties served without a tyre change do not count.
- **Races left out:** {len(left_out)} of {finishers['RaceID'].nunique()}, because of rain tyres, a red flag, rules that forced extra stops or incomplete tyre data. Under a red flag everyone can change tyres for free, so stop counts no longer describe a strategy.
- **Only finishers count.** Retirements are left out, which hides any strategy that ended in a crash or breakdown. So are pit lane starts, which have no grid place.
- **Allowing for grid place:** a driver starting last can only move up, and a driver on pole can only move down. Each driver's gain is compared with the average gain from the same grid place in all the races used.
- **Comparing within a race:** the gap is the one-stop average minus the two-stop average in the same race, so weather, retirements and track are the same for both groups.
- **Not allowed for:** car pace, damage, tyre choice, team orders and who had a safety car at the right moment.
"""
    )

st.markdown("---")
st.caption(SOURCES)
