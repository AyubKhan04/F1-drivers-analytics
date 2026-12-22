"""Entry point for the hosted app: both dashboards behind one address."""
import streamlit as st

st.navigation([
    st.Page("proj.py", title="Driver careers", icon="🏎️", url_path="drivers", default=True),
    st.Page("proj2.py", title="Race stints and tyres", icon="📊", url_path="stints"),
]).run()
