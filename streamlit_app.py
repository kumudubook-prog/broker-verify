"""Streamlit app entry point for Streamlit Cloud deployment.

Streamlit Cloud looks for streamlit_app.py at the root to run the app.
This file simply imports and runs the UI main function.
"""

import sys
from pathlib import Path

# Add src to path so imports work
sys.path.insert(0, str(Path(__file__).parent / "src"))

try:
    # Import and run the main Streamlit UI
    from bv.ui import main

    # Run at module level (Streamlit executes top-to-bottom, not via if __name__)
    main()
except Exception as e:
    import streamlit as st
    st.error(f"Failed to load app: {e}")
    import traceback
    st.write(traceback.format_exc())

