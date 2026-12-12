"""Vercel Python Runtime entrypoint.

This keeps the production app in app/main.py while giving Vercel a simple
api/index.py ASGI entrypoint.
"""

from app.main import app

__all__ = ["app"]
