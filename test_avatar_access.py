#!/usr/bin/env python3
"""
测试头像URL是否能正常访问
"""
import requests
import sys
sys.stdout.reconfigure(encoding='utf-8')

def test_avatar_access():
    """测试头像文件是否能正常访问"""
    print("=== 测试头像文件访问 ===")

    avatar_url = "http://127.0.0.1:8000/media/avatars/avatar_4_1768720639.jpg"

    try:
        response = requests.get(avatar_url)
        print(f"头像URL: {avatar_url}")
        print(f"响应状态码: {response.status_code}")

        if response.status_code == 200:
            print("✅ 头像文件可以正常访问！")
            print(f"文件大小: {len(response.content)} bytes")
            print(f"Content-Type: {response.headers.get('content-type', 'unknown')}")
        else:
            print(f"❌ 头像文件访问失败: {response.status_code}")
            print(f"响应内容: {response.text}")

    except Exception as e:
        print(f"❌ 请求失败: {e}")

if __name__ == '__main__':
    test_avatar_access()