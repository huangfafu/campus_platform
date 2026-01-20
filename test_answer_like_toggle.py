#!/usr/bin/env python
"""
测试答案点赞/取消点赞功能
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
from accounts.models import Answer, AnswerLike

def test_answer_like_toggle():
    """测试答案点赞/取消点赞功能"""
    client = Client()

    try:
        # 获取一个答案
        answer = Answer.objects.filter(status='approved').first()
        if not answer:
            # 如果没有approved的答案，获取第一个pending的答案
            answer = Answer.objects.filter(status='pending').first()

        if not answer:
            print("没有找到答案")
            return

        print("测试答案ID:", answer.id)
        print("答案内容:", answer.content[:50] + "...")
        print("初始点赞数:", answer.likes)

        # 获取测试用户
        from django.contrib.auth import get_user_model
        User = get_user_model()
        test_user = User.objects.filter(is_staff=False).first()
        if not test_user:
            print("没有找到测试用户")
            return

        print("测试用户:", test_user.username)

        # 登录用户
        client.force_login(test_user)

        # 第一次点赞
        print("\n=== 第一次点赞 ===")
        url = f'/api/qa/answers/{answer.id}/like/'
        response = client.post(url, follow=True)
        print("响应状态码:", response.status_code)

        if response.status_code == 200:
            data = response.json()
            print("操作:", data.get('action'))
            print("消息:", data.get('message'))
            print("点赞数:", data.get('likes'))

            # 检查数据库
            answer.refresh_from_db()
            print("数据库点赞数:", answer.likes)
            like_exists = AnswerLike.objects.filter(user=test_user, answer=answer).exists()
            print("点赞记录存在:", like_exists)
        else:
            print("操作失败:", response.content.decode())
            return

        # 第二次操作（应该取消点赞）
        print("\n=== 第二次操作（取消点赞）===")
        response = client.post(url, follow=True)
        print("响应状态码:", response.status_code)

        if response.status_code == 200:
            data = response.json()
            print("操作:", data.get('action'))
            print("消息:", data.get('message'))
            print("点赞数:", data.get('likes'))

            # 检查数据库
            answer.refresh_from_db()
            print("数据库点赞数:", answer.likes)
            like_exists = AnswerLike.objects.filter(user=test_user, answer=answer).exists()
            print("点赞记录存在:", like_exists)
        else:
            print("操作失败:", response.content.decode())

        # 第三次操作（应该重新点赞）
        print("\n=== 第三次操作（重新点赞）===")
        response = client.post(url, follow=True)
        print("响应状态码:", response.status_code)

        if response.status_code == 200:
            data = response.json()
            print("操作:", data.get('action'))
            print("消息:", data.get('message'))
            print("点赞数:", data.get('likes'))

            # 检查数据库
            answer.refresh_from_db()
            print("数据库点赞数:", answer.likes)
            like_exists = AnswerLike.objects.filter(user=test_user, answer=answer).exists()
            print("点赞记录存在:", like_exists)
        else:
            print("操作失败:", response.content.decode())

    except Exception as e:
        print("测试过程中发生错误:", e)
        import traceback
        traceback.print_exc()

if __name__ == '__main__':
    print("开始测试答案点赞/取消点赞功能...")
    test_answer_like_toggle()
    print("测试完成")