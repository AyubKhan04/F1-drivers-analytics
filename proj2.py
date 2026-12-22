import streamlit as st
import pandas as pd
import matplotlib.pyplot as plt
import seaborn as sns

from f1_data import SOURCES, load_stints

# Streamlit app configuration
st.set_page_config(page_title="Event Data Analytics", layout="wide")
st.title("📊 Event Data Analytics Dashboard")

# Load data
df = load_stints()

# Sidebar navigation
st.sidebar.title("Navigation")
page = st.sidebar.radio("Go to", ["Dataset Overview", "Analytics Dashboard", "Conclusions"])

if page == "Dataset Overview":
    st.header("Dataset Overview")
    st.write("Every race tyre stint since 2019.")

    # Display the dataset
    st.write(df)

    # Summary statistics
    st.subheader("Summary Statistics")
    st.write(df.describe())

    # Display unique values for selected columns
    st.subheader("Unique Values in Key Columns")
    st.write("**Event Names:**", df["EventName"].unique())
    st.write("**Drivers:**", df["Driver"].unique())
    st.write("**Teams:**", df["Team"].unique())
    st.write("**Compounds:**", df["Compound"].unique())

elif page == "Analytics Dashboard":
    st.header("Analytics Dashboard")
    st.write("Perform data analysis and visualize event performance metrics.")

    # Sidebar filters
    st.sidebar.header("Filters")
    selected_event = st.sidebar.selectbox("Select Event", df["EventName"].unique())
    selected_team = st.sidebar.multiselect("Select Teams", df["Team"].unique(), default=df["Team"].unique())
    selected_driver = st.sidebar.multiselect("Select Drivers", df["Driver"].unique(), default=df["Driver"].unique())

    # Filter the dataset
    filtered_df = df[
        (df["EventName"] == selected_event) &
        (df["Team"].isin(selected_team)) &
        (df["Driver"].isin(selected_driver))
    ]

    if filtered_df.empty:
        st.warning("No stints match these filters.")
        st.stop()

    st.subheader(f"Filtered Dataset: {selected_event}")
    st.write(filtered_df)

    # Visualization: Grid Position vs. Race Position
    st.subheader("Grid Position vs. Race Position")
    fig, ax = plt.subplots(figsize=(10, 6))
    sns.scatterplot(
        data=filtered_df,
        x="GridPosition",
        y="Position",
        hue="Compound",
        size="TyreAge",
        sizes=(50, 300),
        ax=ax
    )
    ax.set_title("Grid Position vs. Race Position")
    st.pyplot(fig)

    # Visualization: Stint Length Distribution
    st.subheader("Stint Length Distribution")
    fig, ax = plt.subplots(figsize=(10, 6))
    sns.histplot(filtered_df["StintLen"], bins=10, kde=filtered_df["StintLen"].nunique() > 1, ax=ax, color="blue")
    ax.set_title("Stint Length Distribution")
    st.pyplot(fig)

    # Visualization: Tyre Compound Analysis
    st.subheader("Tyre Compound Analysis")
    fig, ax = plt.subplots(figsize=(10, 6))
    sns.boxplot(data=filtered_df, x="Compound", y="Position", hue="Compound", palette="Set3", legend=False, ax=ax)
    ax.set_title("Tyre Compound vs. Race Position")
    st.pyplot(fig)

    # Visualization: Mean Track Temperature vs. Mean Air Temperature
    st.subheader("Mean Track Temperature vs. Mean Air Temperature")
    fig, ax = plt.subplots(figsize=(10, 6))
    sns.scatterplot(
        data=filtered_df,
        x="meanTrackTemp",
        y="meanAirTemp",
        hue="Rainfall",
        size="meanHumid",
        sizes=(50, 300),
        ax=ax
    )
    ax.set_title("Track vs. Air Temperature")
    st.pyplot(fig)

    # New Visualization: Lap Pace Across Stints
    st.subheader("Lap Pace Across Stints")
    st.caption("Average clean lap in each stint. Cars usually get quicker as they burn fuel.")
    fig, ax = plt.subplots(figsize=(10, 6))
    sns.lineplot(data=filtered_df, x="lapNumberAtBeginingOfStint", y="meanLapTime", hue="Driver", marker="o", ax=ax)
    ax.set_xlabel("Lap the stint began")
    ax.set_ylabel("Average clean lap (seconds)")
    ax.set_title("Lap Pace Across Stints")
    if ax.get_legend():
        sns.move_legend(ax, "upper left", bbox_to_anchor=(1, 1))
    st.pyplot(fig)

    # New Visualization: Temperature Impact on Stint Performance
    st.subheader("Temperature Impact on Stint Performance")
    fig, ax = plt.subplots(figsize=(10, 6))
    sns.scatterplot(data=filtered_df, x="meanTrackTemp", y="StintLen", hue="Compound", size="deg_slope", sizes=(50, 300), ax=ax)
    ax.set_title("Track Temperature vs. Stint Length (with Degradation Slope)")
    st.pyplot(fig)

    # New Visualization: Places Gained
    st.subheader("Places Gained From Grid to Finish")
    finishers = filtered_df.dropna(subset=["GridPosition", "Position"]).drop_duplicates("Driver")
    if finishers.empty:
        st.info("None of the selected drivers has both a grid place and a classified finish.")
    else:
        finishers = finishers.assign(PlacesGained=finishers["GridPosition"] - finishers["Position"])
        fig, ax = plt.subplots(figsize=(10, 6))
        sns.barplot(data=finishers.sort_values("PlacesGained", ascending=False), x="PlacesGained", y="Driver", ax=ax)
        ax.set_xlabel("Places gained")
        ax.set_ylabel("")
        ax.set_title("Places Gained From Grid to Finish")
        st.pyplot(fig)

elif page == "Conclusions":
    st.header("Conclusions and Insights")
    dry = df[df["Compound"].isin(["Soft", "Medium", "Hard"])]
    length = dry.groupby("Compound")["StintLen"].median()
    wear = dry.groupby("Compound")["deg_slope"].median()
    entries = df.drop_duplicates(["EventName", "Driver"])
    grid_link = entries["GridPosition"].corr(entries["Position"])
    heat_link = dry["meanTrackTemp"].corr(dry["StintLen"])
    st.write(f"""
    Calculated from {len(df):,} stints in {df["EventName"].nunique()} races:
    - **Grid Position vs. Race Position**: The correlation between grid place and finishing place is {grid_link:.2f} (1 would mean the order never changes).
    - **Stint Length**: The median stint is {length["Hard"]:.0f} laps on Hard tyres, {length["Medium"]:.0f} on Medium and {length["Soft"]:.0f} on Soft.
    - **Tyre Degradation**: In a typical stint, each extra lap of tyre age costs {wear["Hard"]:.3f} seconds on Hard, {wear["Medium"]:.3f} on Medium and {wear["Soft"]:.3f} on Soft, after allowing for fuel burn.
    - **Temperature Impact**: The correlation between track temperature and stint length is {heat_link:.2f} (0 would mean no link).

    Teams choose tyres to suit each race, so these figures describe what happened and do not prove cause.
    """)

    # Summary Visualization: Correlation Heatmap
    st.subheader("Feature Correlation Heatmap")
    fig, ax = plt.subplots(figsize=(12, 8))

    # Select only numeric columns for the correlation matrix
    numeric_cols = df.select_dtypes(include=["float64", "int64"]).columns
    corr_matrix = df[numeric_cols].corr()

    sns.heatmap(corr_matrix, annot=True, fmt=".2f", cmap="coolwarm", ax=ax)
    ax.set_title("Feature Correlation Matrix")
    st.pyplot(fig)


# Footer
st.markdown("---")
st.markdown("**📊 Powered by Pandas, Seaborn, and Streamlit**")
st.caption(SOURCES)
st.markdown("_Designed for Advanced Event Analytics Enthusiasts_")
