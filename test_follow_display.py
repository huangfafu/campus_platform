#!/usr/bin/env python3
"""
测试关注功能显示
"""
import requests
import sys
sys.stdout.reconfigure(encoding='utf-8')

def test_follow_display():
    """测试关注功能显示"""
    print("=== 测试关注功能显示 ===")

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

            # 获取动态列表
            feed_response = session.get('http://127.0.0.1:8000/api/feed/?scope=campus')
            print(f"动态列表响应: {feed_response.status_code}")

            if feed_response.status_code == 200:
                feed_data = feed_response.json()
                print(f"获取到 {len(feed_data)} 条动态")

                # 检查每条动态的数据结构
                for i, post in enumerate(feed_data[:3]):  # 只检查前3条
                    print(f"\n动态 {i+1}:")
                    print(f"  - 作者ID: {post.get('author_id')}")
                    print(f"  - 作者: {post.get('author')}")
                    print(f"  - 是否自己的帖子: {post.get('is_own_post')}")

                    # 测试关注状态API
                    author_id = post.get('author_id')
                    if author_id and author_id != 4:  # 假设alice的用户ID是4
                        follow_status_response = session.get(f'http://127.0.0.1:8000/api/follow/{author_id}/status/')
                        print(f"  - 关注状态API响应: {follow_status_response.status_code}")

                        if follow_status_response.status_code == 200:
                            status_data = follow_status_response.json()
                            print(f"  - 关注状态: {status_data}")

            else:
                print(f"❌ 获取动态列表失败: {feed_response.status_code}")

        else:
            print(f"❌ 登录失败: {login_response.status_code}")

    except Exception as e:
        print(f"❌ 测试失败: {e}")

if __name__ == '__main__':
    test_follow_display()