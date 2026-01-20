#!/usr/bin/env python3
"""
测试全局头像和虚拟币同步更新机制
"""
import requests
import sys
sys.stdout.reconfigure(encoding='utf-8')

def test_global_updates():
    """测试全局更新机制"""
    print("=== 测试全局头像和虚拟币同步更新机制 ===")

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

            # 获取初始虚拟币数量和今天的动态数量
            profile_response = session.get('http://127.0.0.1:8000/api/profile/')
            if profile_response.status_code == 200:
                initial_profile = profile_response.json()
                initial_coin = initial_profile.get('coin', 0)
                print(f"初始虚拟币: {initial_coin}")

                # 获取今天的动态列表
                feed_response = session.get('http://127.0.0.1:8000/api/feed/?scope=campus')
                today_posts = 0
                if feed_response.status_code == 200:
                    feed_data = feed_response.json()
                    # 检查今天发布的动态数量
                    from datetime import datetime
                    today = datetime.now().date()
                    for post in feed_data:
                        try:
                            post_date = datetime.fromisoformat(post['time'].split(' ')[0]).date()
                            if post_date == today and post.get('author') == 'alice':
                                today_posts += 1
                        except:
                            pass
                    print(f"今天已发布的动态数量: {today_posts}")

                # 发布一个动态
                post_data = {
                    'content': '测试全局更新机制的动态 - ' + str(datetime.now())
                }

                post_response = session.post('http://127.0.0.1:8000/api/feed/create/', json=post_data)
                print(f"发布动态响应: {post_response.status_code}")

                if post_response.status_code == 200:
                    post_result = post_response.json()
                    print(f"发布动态结果: {post_result}")

                    # 再次获取虚拟币数量
                    profile_response2 = session.get('http://127.0.0.1:8000/api/profile/')
                    if profile_response2.status_code == 200:
                        updated_profile = profile_response2.json()
                        updated_coin = updated_profile.get('coin', 0)
                        print(f"发布后虚拟币: {updated_coin}")

                        # 判断是否应该消耗虚拟币
                        should_cost = today_posts > 0  # 如果今天已经有动态发布了，就应该消耗
                        expected_coin = initial_coin - (5 if should_cost else 0)

                        print(f"应该消耗虚拟币: {should_cost} (今天第{today_posts + 1}条动态)")
                        print(f"期望虚拟币: {expected_coin}, 实际虚拟币: {updated_coin}")

                        if updated_coin == expected_coin:
                            print("✅ 虚拟币更新正确")
                        else:
                            print(f"❌ 虚拟币更新异常")
                    else:
                        print(f"❌ 获取更新后资料失败: {profile_response2.status_code}")
                else:
                    print(f"❌ 发布动态失败: {post_response.status_code}")
                    print(f"错误信息: {post_response.text}")

            else:
                print(f"❌ 获取初始资料失败: {profile_response.status_code}")

        else:
            print(f"❌ 登录失败: {login_response.status_code}")

    except Exception as e:
        print(f"❌ 测试失败: {e}")

if __name__ == '__main__':
    test_global_updates()