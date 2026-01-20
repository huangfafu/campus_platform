#!/usr/bin/env python
"""
测试切换采纳答案功能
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
from accounts.models import Answer

def test_switch_accepted_answer():
    """测试切换采纳答案功能"""
    client = Client()

    # 找到一个已经有采纳答案的问题
    accepted_answers = Answer.objects.filter(is_accepted=True)
    if not accepted_answers.exists():
        print("没有已采纳的答案，无法测试切换功能")
        return

    # 获取第一个已采纳的答案
    current_accepted = accepted_answers.first()
    question = current_accepted.question

    print("当前已采纳答案ID:", current_accepted.id)
    print("问题ID:", question.id)
    print("问题标题:", question.title[:50])
    print("问题作者:", question.author.username)

    # 找到该问题的另一个答案（未采纳的）
    other_answers = Answer.objects.filter(question=question, is_accepted=False)
    if not other_answers.exists():
        print("该问题没有其他答案，无法测试切换")
        return

    new_answer = other_answers.first()
    print("将要采纳的新答案ID:", new_answer.id)
    print("新答案作者:", new_answer.author.username)

    # 记录初始虚拟币
    current_author_coins = current_accepted.author.profile.coin
    new_author_coins = new_answer.author.profile.coin

    print("当前采纳答案作者初始虚拟币:", current_author_coins)
    print("新答案作者初始虚拟币:", new_author_coins)

    # 以问题作者身份登录并切换采纳
    client.force_login(question.author)
    url = f'/api/qa/answers/{new_answer.id}/accept/'
    print("发送POST请求到:", url)

    response = client.post(url, follow=True)
    print("响应状态码:", response.status_code)

    if response.status_code == 200:
        data = response.json()
        print("切换成功! 消息:", data.get('message'))
        print("奖励虚拟币:", data.get('reward_coins'))
        print("是否取消了之前的采纳:", data.get('previous_answer_cancelled'))

        # 验证状态变化
        current_accepted.refresh_from_db()
        new_answer.refresh_from_db()

        print("原答案采纳状态:", current_accepted.is_accepted)
        print("新答案采纳状态:", new_answer.is_accepted)

        # 验证虚拟币变化
        current_accepted.author.profile.refresh_from_db()
        new_answer.author.profile.refresh_from_db()

        new_current_coins = current_accepted.author.profile.coin
        new_new_coins = new_answer.author.profile.coin

        print("当前采纳答案作者最终虚拟币:", new_current_coins)
        print("新答案作者最终虚拟币:", new_new_coins)
        print("虚拟币变化 - 原作者:", new_current_coins - current_author_coins)
        print("虚拟币变化 - 新作者:", new_new_coins - new_author_coins)

    else:
        print("切换失败! 响应内容:", response.content.decode())

if __name__ == '__main__':
    print("开始测试切换采纳答案功能...")
    test_switch_accepted_answer()
    print("测试完成")