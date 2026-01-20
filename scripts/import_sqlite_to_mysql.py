#!/usr/bin/env python3
import os
import json
import sqlite3
from pathlib import Path

from django.conf import settings
from django.contrib.auth import authenticate
from django.contrib.auth.models import User
from accounts.models import Profile

RESULT = {"imported": [], "skipped": [], "errors": []}

# Temporary password for imported accounts (will reset passwords)
TEMP_PASSWORD = "TempPass123!"

sqlite_path = Path(settings.BASE_DIR) / "db.sqlite3"
if not sqlite_path.exists():
    print(json.dumps({"error": f"sqlite db not found at {sqlite_path}"}))
    raise SystemExit(1)

conn = sqlite3.connect(str(sqlite_path))
conn.row_factory = sqlite3.Row
cur = conn.cursor()

# Select users from sqlite (exclude id=1 admin to avoid overwriting)
cur.execute("SELECT id, username, email, password, is_active, is_staff FROM auth_user")
rows = cur.fetchall()

for row in rows:
    try:
        uid = row["id"]
        username = row["username"]
        email = row["email"]
        is_active = bool(row["is_active"])
        is_staff = bool(row["is_staff"])

        # Skip admin (id==1) to avoid interfering
        if username == "admin":
            RESULT["skipped"].append(username)
            continue

        if User.objects.filter(username=username).exists():
            RESULT["skipped"].append(username)
            continue

        # Create user in MySQL via Django ORM
        new_user = User.objects.create_user(username=username, email=email, password=TEMP_PASSWORD)
        new_user.is_active = is_active
        new_user.is_staff = is_staff
        new_user.save()

        # Try to fetch profile data from sqlite accounts_profile
        try:
            cur.execute("SELECT role, coin, teacher_id, phone, bio FROM accounts_profile WHERE user_id=?", (uid,))
            p = cur.fetchone()
            if p:
                role = p["role"] if p["role"] else "student"
                coin = int(p["coin"]) if p["coin"] is not None else 0
                teacher_id = p["teacher_id"]
                phone = p["phone"]
                bio = p["bio"]
            else:
                role = "student"
                coin = 100
                teacher_id = None
                phone = None
                bio = ""
        except Exception:
            role = "student"
            coin = 100
            teacher_id = None
            phone = None
            bio = ""

        Profile.objects.create(
            user=new_user,
            role=role,
            coin=coin,
            teacher_id=teacher_id,
            phone=phone,
            bio=bio
        )

        # Test authenticate with TEMP_PASSWORD
        au = authenticate(username=username, password=TEMP_PASSWORD)
        RESULT["imported"].append({"username": username, "auth_ok": True if au else False})

    except Exception as e:
        RESULT["errors"].append({"username": row["username"], "error": str(e)})

conn.close()

print(json.dumps(RESULT, ensure_ascii=False, indent=2))

