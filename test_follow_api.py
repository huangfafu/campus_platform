#!/usr/bin/env python3
"""
测试关注API
"""
import requests
import sys
sys.stdout.reconfigure(encoding='utf-8')

def test_follow_api():
    """测试关注API"""
    print("=== 测试关注API ===")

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

            # 尝试关注用户ID=1
            follow_response = session.post('http://127.0.0.1:8000/api/follow/1/', json={})
            print(f"关注API响应: {follow_response.status_code}")
            print(f"响应内容: {follow_response.text}")

            if follow_response.status_code == 200:
                try:
                    follow_data = follow_response.json()
                    print(f"关注响应数据: {follow_data}")
                    print("✅ 关注API工作正常")
                except Exception as e:
                    print(f"❌ JSON解析失败: {e}")
            else:
                print(f"❌ 关注API错误: {follow_response.status_code}")

        else:
            print(f"❌ 登录失败: {login_response.status_code}")

    except Exception as e:
        print(f"❌ 测试失败: {e}")

if __name__ == '__main__':
    test_follow_api()