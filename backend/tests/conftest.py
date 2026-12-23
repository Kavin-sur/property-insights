"""Test settings: a throwaway database, a known admin account, demonstration email and no update schedule.
Set before the app is imported."""

import os
import tempfile
from pathlib import Path

_tmp = Path(tempfile.mkdtemp(prefix="pi-test-"))
os.environ["APP_DB"] = str(_tmp / "test.sqlite3")
os.environ["ADMIN_EMAIL"] = "admin@example.com"
os.environ["ADMIN_PASSWORD"] = "admin-pass-123"
os.environ["AUTO_UPDATE"] = "off"
for k in ("BREVO_API_KEY", "SMTP_HOST", "MAIL_MODE"):
    os.environ.pop(k, None)
