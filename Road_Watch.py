"""
Backwards-compatible launcher for Civic-Connect.

Allows running the app via:
    streamlit run Road_Watch.py
Primary entrypoint is `app.py`.
"""

from civic_connect.ui import run_app

if __name__ == "__main__":
    run_app()
