"""
Civic-Connect Web Entrypoint (Starlette + Uvicorn).

Run with:
    python app.py
or:
    uvicorn app:app --host 127.0.0.1 --port 8501 --reload
"""

from civic_connect.web import create_app, run_server

app = create_app()

if __name__ == "__main__":
    run_server()
