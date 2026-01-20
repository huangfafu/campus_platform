#!/usr/bin/env python3
"""
测试答案提交功能
"""
import requests
import sys
sys.stdout.reconfigure(encoding='utf-8')

def test_answer_submit():
    """测试答案提交功能"""
    print("=== 测试答案提交功能 ===")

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

            # 获取问答列表，找到一个问题ID
            qa_response = session.get('http://127.0.0.1:8000/api/qa/posts/?section=qa')
            print(f"问答列表响应: {qa_response.status_code}")

            if qa_response.status_code == 200:
                qa_posts = qa_response.json()
                print(f"获取到 {len(qa_posts)} 个问答帖子")

                if qa_posts and qa_posts[0]['id'] != 0:  # 确保不是"暂无数据"的占位符
                    question_id = qa_posts[0]['id']
                    print(f"使用问题ID: {question_id}")

                    # 提交答案
                    answer_data = {
                        'content': f'这是通过API测试提交的答案 - {question_id}'
                    }

                    answer_response = session.post(f'http://127.0.0.1:8000/api/qa/questions/{question_id}/answer/', json=answer_data)
                    print(f"提交答案响应: {answer_response.status_code}")

                    if answer_response.status_code == 200:
                        answer_result = answer_response.json()
                        print(f"✅ 答案提交成功: {answer_result}")

                        # 获取答案列表验证
                        answers_response = session.get(f'http://127.0.0.1:8000/api/qa/questions/{question_id}/answers/')
                        print(f"获取答案列表响应: {answers_response.status_code}")

                        if answers_response.status_code == 200:
                            answers = answers_response.json()
                            print(f"✅ 获取到 {len(answers)} 个答案")
                        else:
                            print(f"❌ 获取答案列表失败: {answers_response.status_code}")
                            print(f"错误信息: {answers_response.text}")
                    else:
                        print(f"❌ 提交答案失败: {answer_response.status_code}")
                        print(f"错误信息: {answer_response.text}")
                else:
                    print("❌ 没有找到有效的问题ID")
            else:
                print(f"❌ 获取问答列表失败: {qa_response.status_code}")
                print(f"错误信息: {qa_response.text}")

        else:
            print(f"❌ 登录失败: {login_response.status_code}")

    except Exception as e:
        print(f"❌ 测试失败: {e}")

if __name__ == '__main__':
    test_answer_submit()