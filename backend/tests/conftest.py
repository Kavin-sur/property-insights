"""Test settings: a throwaway database and a known admin account, set before the app is imported."""

import os
import tempfile
from pathlib import Path

_tmp = Path(tempfile.mkdtemp(prefix="pi-test-"))
os.environ["APP_DB"] = str(_tmp / "test.sqlite3")
os.environ["ADMIN_EMAIL"] = "admin@example.com"
os.environ["ADMIN_PASSWORD"] = "admin-pass-123"
