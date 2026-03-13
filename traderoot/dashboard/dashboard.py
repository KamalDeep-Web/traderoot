"""Simple CLI entrypoint for the dashboard.

Run with:

    streamlit run traderoot/dashboard/dashboard.py

This delegates to the Streamlit implementation by default.
"""
from __future__ import annotations

from traderoot.dashboard.streamlit_dashboard import run_streamlit


if __name__ == "__main__":
    run_streamlit()
