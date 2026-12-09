"""
Vercel serverless entry point.

Vercel looks for a WSGI callable at api/index.py.
We just re-export the Flask app object from backend/app.py so Vercel can
invoke it directly.  sys.path is extended so the backend package imports work.
"""
import sys
import os

# Make backend/ importable as a package
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))

from app import app  # noqa: F401  — Vercel needs the name `app`
