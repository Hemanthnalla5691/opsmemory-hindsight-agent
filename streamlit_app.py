from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import streamlit as st
from dotenv import load_dotenv

st.set_page_config(
    page_title="OpsMemory | Self-Learning AP Agent",
    layout="wide",
    initial_sidebar_state="collapsed",
)

SECRET_ENV_KEYS = (
    "HINDSIGHT_API_KEY",
    "HINDSIGHT_API_URL",
    "HINDSIGHT_BANK_ID",
    "GROQ_API_KEY",
    "GROQ_PRIMARY_MODEL",
    "GROQ_FALLBACK_MODEL",
    "USE_FASTAPI_BACKEND",
    "BACKEND_URL",
)


def bridge_env_and_secrets() -> None:
    """Load local .env and safely bridge Streamlit Cloud root-level secrets into os.environ."""
    load_dotenv(ROOT_DIR / ".env")
    try:
        secrets_obj = st.secrets
        for key in SECRET_ENV_KEYS:
            try:
                if key in secrets_obj:
                    val = secrets_obj[key]
                    if val is not None and str(val).strip():
                        os.environ[key] = str(val).strip()
            except Exception:
                continue
    except Exception:
        # Local runs without .streamlit/secrets.toml must never error.
        pass


def _has_streamlit_context() -> bool:
    try:
        from streamlit.runtime.scriptrunner import get_script_run_ctx

        return get_script_run_ctx() is not None
    except Exception:
        return False


bridge_env_and_secrets()

from frontend.app import run_app  # noqa: E402

if __name__ == "__main__" or _has_streamlit_context():
    run_app()
