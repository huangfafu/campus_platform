#!/usr/bin/env python3
import sqlite3
import json
from pathlib import Path
from django.conf import settings
from django.contrib.auth.models import User

RESULT = {"restored": [], "missing_in_sqlite": [], "errors": []}

sqlite_path = Path(settings.BASE_DIR) / "db.sqlite3"
if not sqlite_path.exists():
    print(json.dumps({"error": f"sqlite db not found at {sqlite_path}"}))
    raise SystemExit(1)

conn = sqlite3.connect(str(sqlite_path))
conn.row_factory = sqlite3.Row
cur = conn.cursor()

# Build map from username -> password hash in sqlite
cur.execute("SELECT username, password FROM auth_user")
rows = cur.fetchall()
pwd_map = {r["username"]: r["password"] for r in rows}

# Iterate Django users and restore password hash if exists in sqlite
for u in User.objects.all():
    try:
        uname = u.username
        if uname in pwd_map:
            original_hash = pwd_map[uname]
            # Skip if same
            if u.password != original_hash:
                u.password = original_hash
                u.save()
                RESULT["restored"].append(uname)
            else:
                # already same
                RESULT["restored"].append(uname)
        else:
            RESULT["missing_in_sqlite"].append(uname)
    except Exception as e:
        RESULT["errors"].append({"username": uname, "error": str(e)})

conn.close()
print(json.dumps(RESULT, ensure_ascii=False, indent=2))

