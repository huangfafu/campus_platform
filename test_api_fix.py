#!/usr/bin/env python3
"""
测试API头像URL修复是否有效
"""
import sys
sys.stdout.reconfigure(encoding='utf-8')
import requests

def test_feed_api():
    """测试feed API的头像URL"""
    print("=== 测试Feed API头像URL ===")

    # 首先登录获取session
    session = requests.Session()

    # 登录
    login_data = {
        'username': 'alice',
        'password': '123456',
        'role': 'student'
    }

    try:
        login_response = session.post('http://127.0.0.1:8000/api/login/', json=login_data)
        print(f"登录响应: {login_response.status_code}")

        if login_response.status_code == 200:
            # 获取feed数据
            feed_response = session.get('http://127.0.0.1:8000/api/feed/?scope=campus')
            print(f"Feed API响应: {feed_response.status_code}")

            if feed_response.status_code == 200:
                data = feed_response.json()
                print(f"获取到 {len(data)} 条动态")

                if data:
                    # 查找alice发布的动态
                    alice_posts = [post for post in data if post.get('author_id') == 4]
                    if alice_posts:
                        alice_post = alice_posts[0]
                        print(f"找到alice的动态: {alice_post.get('author')}")
                        avatar_url = alice_post.get('avatar', '')
                        print(f"头像URL: {avatar_url}")

                        # 检查头像URL是否包含/media/
                        if avatar_url and '/media/' in avatar_url:
                            print("✅ 头像URL正确包含/media/前缀")
                        elif avatar_url:
                            print("❌ 头像URL缺少/media/前缀")
                        else:
                            print("ℹ️  alice没有头像URL")
                    else:
                        print("alice没有发布动态")

                    # 同时检查第一条动态
                    first_post = data[0]
                    print(f"\n第一条动态作者ID: {first_post.get('author_id')}")
                    avatar_url = first_post.get('avatar', '')
                    print(f"第一条动态头像URL: {avatar_url}")

                    # 检查头像URL是否包含/media/
                    avatar_url = first_post.get('avatar', '')
                    if avatar_url and '/media/' in avatar_url:
                        print("✅ 头像URL正确包含/media/前缀")
                    elif avatar_url:
                        print("❌ 头像URL缺少/media/前缀")
                    else:
                        print("ℹ️  没有头像URL（正常）")
            else:
                print(f"Feed API错误: {feed_response.text}")
        else:
            print(f"登录失败: {login_response.text}")

    except Exception as e:
        print(f"测试失败: {e}")

if __name__ == '__main__':
    test_feed_api()