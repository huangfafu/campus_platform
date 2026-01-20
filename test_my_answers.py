#!/usr/bin/env python
"""
测试"我的回答"功能
"""
import os
import sys
import django
from pathlib import Path

# 添加项目根目录到Python路径
BASE_DIR = Path(__file__).resolve().parent
sys.path.append(str(BASE_DIR))

# 设置Django环境
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'campus_platform.settings')
django.setup()

from django.test import Client
from accounts.models import Answer, Post

def test_my_answers():
    """测试我的回答功能"""
    client = Client()

    try:
        # 获取一个有答案的用户
        answered_users = Answer.objects.filter(status__in=['pending', 'approved']).values_list('author', flat=True).distinct()
        if not answered_users:
            print("没有用户回答过问题，无法测试")
            return

        test_user_id = answered_users[0]
        from django.contrib.auth import get_user_model
        User = get_user_model()
        test_user = User.objects.get(id=test_user_id)

        print("测试用户:", test_user.username)

        # 登录用户
        client.force_login(test_user)

        # 获取该用户回答过的问题数量
        answered_questions = Answer.objects.filter(
            author=test_user,
            status__in=['pending', 'approved']
        ).values_list('question', flat=True).distinct()

        print("用户回答过的问题数量:", len(answered_questions))

        # 测试我的回答API
        response = client.get('/api/qa/posts/?section=qa&order=my_answers')
        print("API响应状态码:", response.status_code)

        if response.status_code == 200:
            data = response.json()
            print("返回的问题数量:", len(data))
            print("第一个问题标题:", data[0]['title'][:50] if data else "无数据")

            # 验证返回的问题都是用户回答过的
            question_ids = [item['id'] for item in data]
            print("返回的问题ID:", question_ids[:5])  # 只显示前5个

            # 检查这些问题是否都在用户回答过的列表中
            answered_question_ids = list(answered_questions)
            invalid_questions = [qid for qid in question_ids if qid not in answered_question_ids]

            if invalid_questions:
                print("❌ 发现无效问题（用户未回答过）:", invalid_questions)
            else:
                print("✅ 所有返回的问题都是用户回答过的")

        else:
            print("❌ API调用失败:", response.content.decode())

    except Exception as e:
        print("测试过程中发生错误:", e)
        import traceback
        traceback.print_exc()

if __name__ == '__main__':
    print("开始测试我的回答功能...")
    test_my_answers()
    print("测试完成")