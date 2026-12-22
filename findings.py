"""Key findings: the app's front page. Every number is calculated from data/."""
import altair as alt
import streamlit as st

from f1_data import SOURCES, load_results, load_tyre_stints

ACCENT = "#D5281E"

st.set_page_config(page_title="F1 Analytics: key findings", layout="wide")


def bars(data, x, y, number_format, x_title, y_title, order=None):
    """One-colour bar chart with a value on each bar and a tooltip."""
    base = alt.Chart(data).encode(
        x=alt.X(f"{x}:O", title=x_title, sort=order, axis=alt.Axis(labelAngle=0)),
        y=alt.Y(f"{y}:Q", title=y_title, axis=alt.Axis(format=number_format, tickCount=4)),
        tooltip=[alt.Tooltip(f"{x}:O", title=x_title), alt.Tooltip(f"{y}:Q", title=y_title, format=number_format)],
    )
    columns = base.mark_bar(color=ACCENT, width=alt.RelativeBandSize(0.75), cornerRadiusEnd=4)
    labels = base.mark_text(dy=-8, color="gray", fontSize=10).encode(text=alt.Text(f"{y}:Q", format=number_format))
    return (columns + labels).properties(height=280)


def by_decade(rows, column, name):
    decades = (rows["Year"] // 10 * 10).astype(str) + "s"
    return rows.groupby(decades.rename("Decade"))[column].mean().rename(name).reset_index()


results = load_results()
poles = results[results["IsPole"] == 1]
winners = results[results["IsWin"] == 1]
starts = results[results["IsStart"] == 1]

pole_wins = by_decade(poles, "IsWin", "Win rate")
retirements = by_decade(starts, "IsDNF", "Retirement rate")
grid_wins = (
    winners["Grid"].value_counts(normalize=True).reindex(range(1, 11), fill_value=0)
    .rename_axis("Grid place").rename("Share of wins").reset_index()
)
stints = load_tyre_stints().groupby("Compound")["Stint Laps"].median()
stints = stints.reindex(["Soft", "Medium", "Hard"]).rename("Laps").reset_index()

front_row = (winners["Grid"] <= 2).mean()
outside_ten = (winners["Grid"] > 10).mean()
pole_low = pole_wins.loc[pole_wins["Win rate"].idxmin()]
dnf_high = retirements.loc[retirements["Retirement rate"].idxmax()]
pole_now, dnf_now = pole_wins.iloc[-1], retirements.iloc[-1]
laps = stints.set_index("Compound")["Laps"]

st.title("🏁 F1 Analytics: Key Findings")
st.write(
    f"What {results['RaceID'].nunique():,} Grands Prix from {results['Year'].min()} to {results['Year'].max()} show. "
    "Use the menu to explore the drivers and tyre stints behind them."
)

left, right = st.columns(2, gap="large")
with left:
    st.subheader(f"Pole position wins {poles['IsWin'].mean():.0%} of races")
    st.write(
        f"That was {pole_low['Win rate']:.0%} in the {pole_low['Decade']}. "
        f"In the {pole_now['Decade']} it is {pole_now['Win rate']:.0%}."
    )
    st.altair_chart(bars(pole_wins, "Decade", "Win rate", ".0%", "Decade", "Races won from pole"), width="stretch")
with right:
    st.subheader(f"{front_row:.0%} of winners start first or second")
    st.write(f"Only {outside_ten:.1%} of winners started outside the top ten.")
    st.altair_chart(bars(grid_wins, "Grid place", "Share of wins", ".0%", "Starting place", "Share of all wins"),
                    width="stretch")

left, right = st.columns(2, gap="large")
with left:
    st.subheader(f"Retirements are down to {dnf_now['Retirement rate']:.0%} of starts")
    st.write(f"In the {dnf_high['Decade']}, {dnf_high['Retirement rate']:.0%} of starts ended in retirement.")
    st.altair_chart(bars(retirements, "Decade", "Retirement rate", ".0%", "Decade", "Starts ending in retirement"),
                    width="stretch")
with right:
    st.subheader(f"{laps.idxmax()} tyres last longest: {laps.max():.0f} laps in a typical stint")
    st.write(
        f"The median stint since 2019 is {laps['Medium']:.0f} laps on Medium and {laps['Soft']:.0f} on Soft. "
        "Teams choose tyres to suit their strategy, so this shows how tyres are used, not only how they wear."
    )
    st.altair_chart(bars(stints, "Compound", "Laps", ".0f", "Tyre", "Median stint (laps)", ["Soft", "Medium", "Hard"]),
                    width="stretch")

st.markdown("---")
st.caption(SOURCES)
