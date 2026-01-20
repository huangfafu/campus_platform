#!/usr/bin/env python3
import json
import urllib.request

URL = "http://127.0.0.1:8000/api/login/"

tests = [
    {"username": "admin", "password": "Admin123456!", "role": "admin"},
    {"username": "student1", "password": "Student123!", "role": "student"},
    {"username": "teacher1", "password": "Teacher123!", "role": "teacher"},
]

def post_json(url, data):
    req = urllib.request.Request(url, data=json.dumps(data).encode('utf-8'), headers={
        'Content-Type': 'application/json'
    })
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            status = resp.getcode()
            body = resp.read().decode('utf-8', errors='ignore')
            return status, body
    except urllib.error.HTTPError as e:
        try:
            body = e.read().decode('utf-8', errors='ignore')
        except Exception:
            body = ''
        return e.code, body
    except Exception as e:
        return None, str(e)

if __name__ == "__main__":
    results = {}
    for t in tests:
        status, body = post_json(URL, t)
        results[t['username']] = {"status": status, "body": body}
    print(json.dumps(results, ensure_ascii=False, indent=2))

