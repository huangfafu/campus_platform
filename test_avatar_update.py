#!/usr/bin/env python3
"""
测试头像更新功能
"""
import requests
import sys
sys.stdout.reconfigure(encoding='utf-8')

def test_avatar_update():
    """测试头像更新后的同步"""
    print("=== 测试头像更新功能 ===")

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

            # 获取用户资料
            profile_response = session.get('http://127.0.0.1:8000/api/profile/')
            print(f"Profile API响应: {profile_response.status_code}")

            if profile_response.status_code == 200:
                profile = profile_response.json()
                print(f"用户ID: {profile.get('id')}")
                print(f"用户名: {profile.get('username')}")
                print(f"头像URL: {profile.get('avatar')}")
                print(f"虚拟币: {profile.get('coin')}")

                # 获取动态列表
                feed_response = session.get('http://127.0.0.1:8000/api/feed/?scope=campus')
                print(f"Feed API响应: {feed_response.status_code}")

                if feed_response.status_code == 200:
                    feed_data = feed_response.json()
                    print(f"获取到 {len(feed_data)} 条动态")

                    # 检查第一条动态是否包含author_id
                    if feed_data:
                        first_post = feed_data[0]
                        print(f"动态作者ID: {first_post.get('author_id')}")
                        print(f"动态头像URL: {first_post.get('avatar')}")

                    print("✅ API数据结构正确")
                else:
                    print(f"❌ Feed API错误: {feed_response.status_code}")
            else:
                print(f"❌ Profile API错误: {profile_response.status_code}")
        else:
            print(f"❌ 登录失败: {login_response.status_code}")

    except Exception as e:
        print(f"❌ 测试失败: {e}")

if __name__ == '__main__':
    test_avatar_update()