#!/usr/bin/env python3
"""
调试关注功能API
"""
import requests
import sys
sys.stdout.reconfigure(encoding='utf-8')

def debug_follow_api():
    """调试关注API"""
    print("=== 调试关注功能API ===")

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
        print(f"登录响应内容: {login_response.text}")

        if login_response.status_code == 200:
            print("✅ 登录成功")

            # 测试关注API
            follow_response = session.post('http://127.0.0.1:8000/api/follow/5/', json={})
            print(f"\n关注API响应状态: {follow_response.status_code}")
            print(f"响应头: {dict(follow_response.headers)}")
            print(f"响应内容: {follow_response.text}")

            if follow_response.status_code == 200:
                try:
                    data = follow_response.json()
                    print(f"✅ JSON解析成功: {data}")
                except Exception as e:
                    print(f"❌ JSON解析失败: {e}")
            else:
                print(f"❌ 关注API失败: {follow_response.status_code}")

        else:
            print(f"❌ 登录失败: {login_response.status_code}")

    except Exception as e:
        print(f"❌ 测试失败: {e}")

if __name__ == '__main__':
    debug_follow_api()