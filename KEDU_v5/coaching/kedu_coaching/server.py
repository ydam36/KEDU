"""Standalone entry point: uvicorn kedu_coaching.server:app."""
from .app import create_app
app = create_app()
