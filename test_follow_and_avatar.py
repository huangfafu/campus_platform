#!/usr/bin/env python3
"""
测试关注功能和头像上传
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

            # 尝试关注用户ID=2
            follow_response = session.post('http://127.0.0.1:8000/api/follow/2/')
            print(f"关注API响应状态: {follow_response.status_code}")
            print(f"响应内容类型: {follow_response.headers.get('content-type', 'unknown')}")

            try:
                follow_data = follow_response.json()
                print(f"关注API响应数据: {follow_data}")
            except Exception as e:
                print(f"❌ JSON解析失败: {e}")
                print(f"原始响应内容: {follow_response.text}")

        else:
            print(f"❌ 登录失败: {login_response.status_code}")
            print(f"登录响应: {login_response.text}")

    except Exception as e:
        print(f"❌ 测试失败: {e}")

def test_avatar_upload():
    """测试头像上传"""
    print("\n=== 测试头像上传API ===")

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

            # 获取当前头像信息
            profile_response = session.get('http://127.0.0.1:8000/api/profile/')
            if profile_response.status_code == 200:
                profile = profile_response.json()
                print(f"当前头像URL: {profile.get('avatar', 'None')}")
            else:
                print(f"获取资料失败: {profile_response.status_code}")

            # 创建一个小的测试图片文件
            from PIL import Image
            import io

            # 创建一个简单的测试图片
            img = Image.new('RGB', (100, 100), color='red')
            img_buffer = io.BytesIO()
            img.save(img_buffer, format='PNG')
            img_buffer.seek(0)

            # 上传头像
            files = {'avatar': ('test.png', img_buffer, 'image/png')}
            upload_response = session.post('http://127.0.0.1:8000/api/profile/avatar/', files=files)
            print(f"头像上传响应状态: {upload_response.status_code}")
            print(f"响应内容类型: {upload_response.headers.get('content-type', 'unknown')}")

            try:
                upload_data = upload_response.json()
                print(f"头像上传响应数据: {upload_data}")
            except Exception as e:
                print(f"❌ JSON解析失败: {e}")
                print(f"原始响应内容: {upload_response.text}")

        else:
            print(f"❌ 登录失败: {login_response.status_code}")

    except Exception as e:
        print(f"❌ 测试失败: {e}")

if __name__ == '__main__':
    test_follow_api()
    test_avatar_upload()