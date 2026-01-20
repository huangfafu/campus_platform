#!/usr/bin/env python3
"""
测试头像和虚拟币更新功能
"""
import requests
import sys
sys.stdout.reconfigure(encoding='utf-8')

def test_avatar_and_coin_updates():
    """测试头像和虚拟币更新"""
    print("=== 测试头像和虚拟币更新功能 ===")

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
            # 测试profile API
            profile_response = session.get('http://127.0.0.1:8000/api/profile/')
            if profile_response.status_code == 200:
                profile = profile_response.json()
                print(f"用户资料 - 头像: {profile.get('avatar', 'None')}")
                print(f"用户资料 - 虚拟币: {profile.get('coin', 'None')}")

                # 测试评论创建API返回头像
                test_post_id = 1  # 假设有一个测试帖子
                comment_data = {'content': '测试评论头像显示'}
                comment_response = session.post(f'http://127.0.0.1:8000/api/feed/{test_post_id}/comment/', json=comment_data)

                if comment_response.status_code == 200:
                    comment_result = comment_response.json()
                    print(f"评论创建响应: {comment_result.get('message')}")
                    if 'comment' in comment_result:
                        comment = comment_result['comment']
                        print(f"新评论头像: {comment.get('avatar', 'None')}")
                else:
                    print(f"评论创建失败: {comment_response.status_code}")
            else:
                print(f"Profile API失败: {profile_response.status_code}")
        else:
            print(f"登录失败: {login_response.status_code}")

    except Exception as e:
        print(f"测试失败: {e}")

if __name__ == '__main__':
    test_avatar_and_coin_updates()