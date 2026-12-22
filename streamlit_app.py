"""Entry point for the hosted app: the findings and both dashboards behind one address."""
import streamlit as st

st.navigation([
    st.Page("findings.py", title="Key findings", icon="🏁", url_path="findings", default=True),
    st.Page("proj.py", title="Driver careers", icon="🏎️", url_path="drivers"),
    st.Page("proj2.py", title="Race stints and tyres", icon="📊", url_path="stints"),
]).run()
