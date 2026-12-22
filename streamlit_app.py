"""Entry point for the hosted app: the findings, dashboards and predictions behind one address."""
import streamlit as st

from f1_data import refresh_if_updated

refresh_if_updated()

st.navigation([
    st.Page("findings.py", title="Key findings", icon="🏁", url_path="findings", default=True),
    st.Page("proj.py", title="Driver careers", icon="🏎️", url_path="drivers"),
    st.Page("proj2.py", title="Race stints and tyres", icon="📊", url_path="stints"),
    st.Page("teammates.py", title="Teammates", icon="🤝", url_path="teammates"),
    st.Page("strategy.py", title="Tyre strategy", icon="🛞", url_path="strategy"),
    st.Page("predictions.py", title="Podium predictions", icon="🔮", url_path="predictions"),
]).run()
