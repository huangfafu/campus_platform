#!/usr/bin/env python3
"""
测试feed_create API
"""
import requests
import sys
sys.stdout.reconfigure(encoding='utf-8')

def test_feed_create():
    """测试feed_create API"""
    print("=== 测试feed_create API ===")

    session = requests.Session()

    # 登录
    login_data = {
        'username': 'alice',
        'password': '123456',
        'role': 'student'
    }

    try:
        # 登录
        login_response = session.post('http://127.0.0.1:8000/api/login/', json=login_data)
        print(f"登录响应: {login_response.status_code}")

        if login_response.status_code == 200:
            print("✅ 登录成功")

            # 尝试创建动态
            feed_data = {
                'content': '测试动态',
                'tags': '测试'
            }

            feed_response = session.post('http://127.0.0.1:8000/api/feed/create/', json=feed_data)
            print(f"Feed create响应: {feed_response.status_code}")
            print(f"响应内容: {feed_response.text}")

            if feed_response.status_code == 200:
                try:
                    feed_data = feed_response.json()
                    print(f"Feed响应数据: {feed_data}")
                    print("✅ Feed create API工作正常")
                except Exception as e:
                    print(f"❌ JSON解析失败: {e}")
            else:
                print(f"❌ Feed create API错误: {feed_response.status_code}")

        else:
            print(f"❌ 登录失败: {login_response.status_code}")

    except Exception as e:
        print(f"❌ 测试失败: {e}")

if __name__ == '__main__':
    test_feed_create()