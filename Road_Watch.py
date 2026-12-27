"""
Backwards-compatible launcher for Civic-Connect.

Allows running the app via:
    python Road_Watch.py
Primary entrypoint is `app.py`.
"""

from civic_connect.web import create_app, run_server

app = create_app()

if __name__ == "__main__":
    run_server()
