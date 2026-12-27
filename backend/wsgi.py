"""
WSGI entry point for deploying HireWire's Flask backend on PythonAnywhere (Free Tier).
Point your PythonAnywhere WSGI configuration file to `from wsgi import application`.
"""

import os
import sys

BACKEND_DIR = os.path.dirname(os.path.abspath(__file__))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from dotenv import load_dotenv

load_dotenv(os.path.join(BACKEND_DIR, ".env"))

# Default to production security posture under WSGI unless overridden
os.environ.setdefault("HIREWIRE_ENV", "production")

from app import app as application  # noqa: E402, F401
