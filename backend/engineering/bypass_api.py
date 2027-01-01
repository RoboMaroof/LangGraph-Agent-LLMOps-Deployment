"""Experimental entry point. Run instead of engineering.api against the same index."""
from engineering.api import create_app

app = create_app(bypass_no_search=True)
