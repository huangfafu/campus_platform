#!/usr/bin/env python
"""
测试采纳答案功能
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
from django.contrib.auth import get_user_model
from accounts.models import Answer, Post

def test_accept_answer():
    """测试采纳答案功能"""
    client = Client()

    # 获取第一个pending状态的答案
    try:
        answer = Answer.objects.filter(status='pending').first()
        if not answer:
            print("没有找到pending状态的答案")
            return

        print("找到答案 ID:", answer.id)
        print("答案状态:", answer.status)
        print("问题标题:", answer.question.title[:50] + "...")
        print("问题作者:", answer.question.author.username)
        print("答案作者:", answer.author.username)
        print("悬赏虚拟币:", answer.question.reward_coins)

        # 登录问题作者
        client.force_login(answer.question.author)
        print("以问题作者身份登录:", answer.question.author.username)

        # 尝试采纳答案
        url = f'/api/qa/answers/{answer.id}/accept/'
        print("发送POST请求到:", url)

        response = client.post(url, follow=True)
        print("响应状态码:", response.status_code)

        if response.status_code == 200:
            data = response.json()
            print("采纳成功! 消息:", data.get('message'))
            print("奖励虚拟币:", data.get('reward_coins'))

            # 验证答案状态
            answer.refresh_from_db()
            print("答案采纳状态:", answer.is_accepted)
            print("答案奖励金额:", answer.reward_coins)

        else:
            print("采纳失败! 响应内容:", response.content.decode())

    except Exception as e:
        print("测试过程中发生错误:", e)
        import traceback
        traceback.print_exc()

if __name__ == '__main__':
    print("开始测试采纳答案功能...")
    test_accept_answer()
    print("测试完成")