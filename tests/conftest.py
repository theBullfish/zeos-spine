"""Shared pytest configuration.

Default every test process to an in-memory SQLite store so that importing the
app (which builds a module-level Registry at import time) never touches a real
file on disk and tests never leak state through a shared DB file. Tests that
need durability across a simulated restart pass an explicit on-disk db_path.
"""

import os

os.environ.setdefault("SPINE_DB", ":memory:")
