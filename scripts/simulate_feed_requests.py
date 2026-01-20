import requests, json

BASE = "http://127.0.0.1:8000"

def simulate():
    s = requests.Session()
    r = s.post(f"{BASE}/api/login/", json={"username":"alice","password":"Alice123!","role":"student"})
    print("login", r.status_code, r.text)
    r2 = s.post(f"{BASE}/api/feed/create/", json={"content":"这是一个正常的测试动态，用于验证发布显示。"})
    print("create normal", r2.status_code, r2.text)
    l = s.get(f"{BASE}/api/feed/?scope=campus")
    print("list status", l.status_code, "count", len(l.json()))
    r3 = s.post(f"{BASE}/api/feed/create/", json={"content":"这是包含spamword的敏感测试"})
    print("create sensitive", r3.status_code, r3.text)
    posts = l.json()
    if posts:
        pid = posts[0]['id']
        rc = s.post(f"{BASE}/api/feed/{pid}/comment/", json={"content":"包含badword的评论"})
        print("comment sensitive", rc.status_code, rc.text)

if __name__ == '__main__':
    simulate()

