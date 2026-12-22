"""Entry point for the hosted app: the findings, dashboards and predictions behind one address."""
import importlib
import sys
from pathlib import Path

import streamlit as st


def import_current(name):
    """Import a shared module, again if its file has changed.

    The hosted app keeps running when new code arrives. The pages are read again, but Python would go on
    using the module already in memory, and a page that needs a newer function would fail.
    """
    changed = (Path(__file__).resolve().parent / f"{name}.py").stat().st_mtime_ns
    module = sys.modules.get(name)
    if getattr(module, "_file_changed", None) != changed:
        sys.modules.pop(name, None)
        module = importlib.import_module(name)
        module._file_changed = changed
    return module


# Every module that the pages import from this repository belongs here.
f1_data = import_current("f1_data")
import_current("podium_model")

f1_data.refresh_if_updated()

st.navigation([
    st.Page("findings.py", title="Key findings", icon="🏁", url_path="findings", default=True),
    st.Page("proj.py", title="Driver careers", icon="🏎️", url_path="drivers"),
    st.Page("proj2.py", title="Race stints and tyres", icon="📊", url_path="stints"),
    st.Page("teammates.py", title="Teammates", icon="🤝", url_path="teammates"),
    st.Page("strategy.py", title="Tyre strategy", icon="🛞", url_path="strategy"),
    st.Page("predictions.py", title="Podium predictions", icon="🔮", url_path="predictions"),
]).run()
