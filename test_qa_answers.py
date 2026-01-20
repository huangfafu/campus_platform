#!/usr/bin/env python3
"""
测试问答答案功能
"""
import requests
import sys
sys.stdout.reconfigure(encoding='utf-8')

def test_qa_answers():
    """测试问答答案功能"""
    print("=== 测试问答答案功能 ===")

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

            # 先创建一个问答帖子
            qa_post_data = {
                'title': '测试问答帖子',
                'content': '这是一个测试的问题，请大家来回答',
                'type': 'qa',
                'reward_coins': 10
            }

            qa_response = session.post('http://127.0.0.1:8000/api/qa/posts/create/', json=qa_post_data)
            print(f"创建问答帖子响应: {qa_response.status_code}")

            if qa_response.status_code == 200:
                qa_result = qa_response.json()
                question_id = qa_result.get('post', {}).get('id')
                print(f"✅ 问答帖子创建成功，ID: {question_id}")

                if question_id:
                    # 提交答案
                    answer_data = {
                        'content': '这是一个测试答案，希望能帮助到你'
                    }

                    answer_response = session.post(f'http://127.0.0.1:8000/api/qa/questions/{question_id}/answer/', json=answer_data)
                    print(f"提交答案响应: {answer_response.status_code}")

                    if answer_response.status_code == 200:
                        answer_result = answer_response.json()
                        answer_id = answer_result.get('answer', {}).get('id')
                        print(f"✅ 答案提交成功，ID: {answer_id}")

                        # 获取答案列表
                        answers_response = session.get(f'http://127.0.0.1:8000/api/qa/questions/{question_id}/answers/')
                        print(f"获取答案列表响应: {answers_response.status_code}")

                        if answers_response.status_code == 200:
                            answers = answers_response.json()
                            print(f"✅ 获取到 {len(answers)} 个答案")

                            if answers:
                                first_answer = answers[0]
                                print(f"答案内容: {first_answer.get('content', '')[:30]}...")
                                print(f"点赞数: {first_answer.get('likes', 0)}")

                        # 测试点赞答案
                        if answer_id:
                            like_response = session.post(f'http://127.0.0.1:8000/api/qa/answers/{answer_id}/like/')
                            print(f"点赞答案响应: {like_response.status_code}")

                            if like_response.status_code == 200:
                                like_result = like_response.json()
                                print(f"✅ 答案点赞成功，新点赞数: {like_result.get('likes', 0)}")

                    else:
                        print(f"❌ 提交答案失败: {answer_response.status_code}")
                        print(f"错误信息: {answer_response.text}")

            else:
                print(f"❌ 创建问答帖子失败: {qa_response.status_code}")
                print(f"错误信息: {qa_response.text}")

        else:
            print(f"❌ 登录失败: {login_response.status_code}")

    except Exception as e:
        print(f"❌ 测试失败: {e}")

if __name__ == '__main__':
    test_qa_answers()