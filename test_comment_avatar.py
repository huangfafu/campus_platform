#!/usr/bin/env python3
"""
测试评论头像URL修复是否有效
"""
import requests
import sys
sys.stdout.reconfigure(encoding='utf-8')

def test_comment_avatar():
    """测试评论头像URL生成"""
    print("=== 测试评论头像URL ===")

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
            # 获取动态数据，找到有评论的动态
            feed_response = session.get('http://127.0.0.1:8000/api/feed/?scope=campus')
            print(f"Feed API响应: {feed_response.status_code}")

            if feed_response.status_code == 200:
                data = feed_response.json()
                print(f"获取到 {len(data)} 条动态")

                # 找到有评论的动态
                post_with_comments = None
                for post in data:
                    if post.get('comments', 0) > 0:
                        post_with_comments = post
                        break

                if post_with_comments:
                    post_id = post_with_comments['id']
                    print(f"找到有评论的动态ID: {post_id}")

                    # 获取评论
                    comments_response = session.get(f'http://127.0.0.1:8000/api/feed/{post_id}/comments/')
                    print(f"Comments API响应: {comments_response.status_code}")

                    if comments_response.status_code == 200:
                        comments = comments_response.json()
                        print(f"获取到 {len(comments)} 条评论")

                        if comments:
                            first_comment = comments[0]
                            print(f"第一条评论作者: {first_comment.get('author')}")
                            avatar_url = first_comment.get('avatar', '')
                            print(f"评论头像URL: {avatar_url}")

                            # 检查头像URL是否包含/media/
                            if avatar_url and '/media/' in avatar_url:
                                print("✅ 评论头像URL正确包含/media/前缀")
                            elif avatar_url:
                                print("❌ 评论头像URL缺少/media/前缀")
                            else:
                                print("ℹ️  评论没有头像URL")
                        else:
                            print("这条动态没有评论内容")
                    else:
                        print(f"获取评论失败: {comments_response.status_code}")
                else:
                    print("没有找到有评论的动态")
            else:
                print(f"Feed API错误: {feed_response.text}")
        else:
            print(f"登录失败: {login_response.text}")

    except Exception as e:
        print(f"测试失败: {e}")

if __name__ == '__main__':
    test_comment_avatar()