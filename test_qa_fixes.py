#!/usr/bin/env python3
"""
测试问答区修复功能
"""
import requests
import sys
sys.stdout.reconfigure(encoding='utf-8')

def test_qa_fixes():
    """测试问答区的修复功能"""
    print("=== 测试问答区修复功能 ===")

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

            # 1. 测试获取问答帖子列表（应该是空的或真实的）
            qa_response = session.get('http://127.0.0.1:8000/api/qa/posts/?section=qa')
            print(f"问答列表响应: {qa_response.status_code}")

            if qa_response.status_code == 200:
                qa_posts = qa_response.json()
                print(f"✅ 获取到 {len(qa_posts)} 个问答帖子")

                if qa_posts:
                    first_post = qa_posts[0]
                    print(f"第一个帖子: {first_post.get('title', 'N/A')}")
                    print(f"作者: {first_post.get('author', 'N/A')}")
                    print(f"答案数: {first_post.get('answers', 0)}")
                    print(f"创建时间: {first_post.get('created_at', 'N/A')}")

            # 2. 测试解答者排行榜
            rank_response = session.get('http://127.0.0.1:8000/api/qa/answerer/rank/')
            print(f"排行榜响应: {rank_response.status_code}")

            if rank_response.status_code == 200:
                ranks = rank_response.json()
                print(f"✅ 获取到 {len(ranks)} 个排行榜数据")

                if ranks:
                    first_rank = ranks[0]
                    print(f"第一名: {first_rank.get('name', 'N/A')}")
                    print(f"答案数: {first_rank.get('count', 0)}")
                    print(f"总点赞: {first_rank.get('likes', 0)}")
                    print(f"综合得分: {first_rank.get('score', 0)}")

            # 3. 创建一个测试问答帖子
            test_post_data = {
                'title': '测试问答修复功能',
                'content': '这是一个测试问题，用于验证问答功能是否正常工作。',
                'type': 'qa',
                'reward_coins': 5
            }

            create_response = session.post('http://127.0.0.1:8000/api/qa/posts/create/', json=test_post_data)
            print(f"创建问答帖子响应: {create_response.status_code}")

            if create_response.status_code == 200:
                create_result = create_response.json()
                question_id = create_result.get('post', {}).get('id')
                print(f"✅ 问答帖子创建成功，ID: {question_id}")

                if question_id:
                    # 4. 提交答案
                    answer_data = {
                        'content': '这是对测试问题的答案，希望能帮助到你！'
                    }

                    answer_response = session.post(f'http://127.0.0.1:8000/api/qa/questions/{question_id}/answer/', json=answer_data)
                    print(f"提交答案响应: {answer_response.status_code}")

                    if answer_response.status_code == 200:
                        answer_result = answer_response.json()
                        answer_id = answer_result.get('answer', {}).get('id')
                        print(f"✅ 答案提交成功，ID: {answer_id}")

                        # 5. 获取答案列表
                        answers_response = session.get(f'http://127.0.0.1:8000/api/qa/questions/{question_id}/answers/')
                        print(f"获取答案列表响应: {answers_response.status_code}")

                        if answers_response.status_code == 200:
                            answers = answers_response.json()
                            print(f"✅ 获取到 {len(answers)} 个答案")

                            # 6. 再次获取问答列表，检查答案数量是否更新
                            qa_response2 = session.get('http://127.0.0.1:8000/api/qa/posts/?section=qa')
                            if qa_response2.status_code == 200:
                                qa_posts2 = qa_response2.json()
                                if qa_posts2:
                                    # 找到刚创建的帖子
                                    test_post = next((p for p in qa_posts2 if p.get('id') == question_id), None)
                                    if test_post:
                                        print(f"帖子答案数更新: {test_post.get('answers', 0)}")

            else:
                print(f"❌ 创建问答帖子失败: {create_response.status_code}")
                print(f"错误信息: {create_response.text}")

        else:
            print(f"❌ 登录失败: {login_response.status_code}")

    except Exception as e:
        print(f"❌ 测试失败: {e}")

if __name__ == '__main__':
    test_qa_fixes()