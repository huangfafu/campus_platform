#!/usr/bin/env python
"""
测试采纳有悬赏的答案功能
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

def test_accept_answer_with_reward():
    """测试采纳有悬赏的答案功能"""
    client = Client()

    try:
        # 创建一个有悬赏的问题
        User = get_user_model()
        question_author = User.objects.filter(is_staff=False).first()
        if not question_author:
            print("没有找到普通用户")
            return

        # 创建有悬赏的问题
        from accounts.models import Post
        question = Post.objects.create(
            title="测试悬赏问题",
            content="这是一个测试悬赏问题",
            author=question_author,
            section="qa",
            reward_coins=10,  # 设置10个虚拟币悬赏
            status="approved"
        )
        print("创建了有悬赏的问题，ID:", question.id)

        # 创建答案
        answer = Answer.objects.create(
            content="这是一个测试答案",
            author=question_author,  # 用同一个用户创建答案（为了测试）
            question=question,
            status='pending'
        )
        print("创建了答案，ID:", answer.id)

        # 登录问题作者
        client.force_login(question_author)
        print("以问题作者身份登录:", question_author.username)

        # 检查初始虚拟币数量
        initial_coins = question_author.profile.coin
        print("初始虚拟币数量:", initial_coins)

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

            # 验证虚拟币是否增加
            question_author.profile.refresh_from_db()
            final_coins = question_author.profile.coin
            print("最终虚拟币数量:", final_coins)
            print("虚拟币变化:", final_coins - initial_coins)

        else:
            print("采纳失败! 响应内容:", response.content.decode())

    except Exception as e:
        print("测试过程中发生错误:", e)
        import traceback
        traceback.print_exc()

if __name__ == '__main__':
    print("开始测试采纳有悬赏答案功能...")
    test_accept_answer_with_reward()
    print("测试完成")