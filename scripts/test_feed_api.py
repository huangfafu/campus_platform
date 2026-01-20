import requests
import json

# Test login first
login_data = {'username': 'alice', 'password': 'Alice123!', 'role': 'student'}
try:
    response = requests.post('http://127.0.0.1:8000/api/login/', json=login_data, timeout=5)
    print('Login response:', response.status_code)
    print('Login response content:', response.text)
    if response.status_code == 200:
        session_data = response.json()
        print('Login successful, session_data:', session_data)

        # Test feed creation - use session cookie from response
        cookies = response.cookies
        sessionid = cookies.get('sessionid') if cookies else None
        print('Session ID from cookie:', sessionid)

        headers = {}
        if sessionid:
            headers['Cookie'] = f'sessionid={sessionid}'
        feed_data = {
            'title': '测试动态',
            'content': '这是一个测试动态发布',
            'section': 'dynamic',
            'reward_coins': 5
        }
        response = requests.post('http://127.0.0.1:8000/api/feed/create/', json=feed_data, headers=headers, timeout=5)
        print('Feed create response:', response.status_code)
        print('Response:', response.text)

        # 测试包含敏感词的内容
        print('\n--- Testing sensitive word detection ---')
        sensitive_feed_data = {
            'title': '测试敏感词',
            'content': '这是一个包含测试敏感词的内容',
            'section': 'dynamic',
            'reward_coins': 5
        }
        response = requests.post('http://127.0.0.1:8000/api/feed/create/', json=sensitive_feed_data, headers=headers, timeout=5)
        print('Sensitive feed create response:', response.status_code)
        print('Response:', response.text)
    else:
        print('Login failed:', response.text)
except Exception as e:
    print('Error:', e)