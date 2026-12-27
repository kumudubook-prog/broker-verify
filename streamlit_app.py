"""Entry point for Streamlit Cloud.

Streamlit Cloud runs the app file with `streamlit run`, which needs an `st.App`
instance to serve as an ASGI wrapper. This file creates one that mounts the
FastAPI web UI (from `bv.web.server`) at the root URL.

The FastAPI app handles all requests to `/` and `/api/...`. Streamlit's internal
routes (like `/_stcore/...`) remain separate.

Keep the "Main file path" in Streamlit Cloud app settings set to `streamlit_app.py`.
"""

import sys
from pathlib import Path

# Streamlit Cloud installs from requirements.txt, so src/ needs to be on the path
sys.path.insert(0, str(Path(__file__).parent / "src"))

import streamlit as st
from starlette.routing import Route

from bv.web.server import app as web_app

_METHODS = ["GET", "POST", "PUT", "DELETE", "PATCH", "OPTIONS", "HEAD"]

# Mount only `/` and `/api/...` on st.App so Streamlit's internal health/core
# endpoints (`/_stcore/health`, etc.) are preserved for Streamlit Cloud.
app = st.App(
    __file__,
    routes=[
        Route("/", endpoint=web_app, methods=["GET", "HEAD"]),
        Route("/api/{path:path}", endpoint=web_app, methods=_METHODS),
    ],
)
