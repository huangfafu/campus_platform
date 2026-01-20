#!/usr/bin/env python
"""
检查已采纳的答案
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

from accounts.models import Answer

def check_accepted_answers():
    """检查已采纳的答案"""
    answers = Answer.objects.filter(is_accepted=True)
    print("已采纳的答案数量:", answers.count())

    for answer in answers[:10]:  # 只显示前10个
        print("答案ID:", answer.id)
        print("问题ID:", answer.question.id)
        print("问题标题:", answer.question.title[:30] + "...")
        print("答案作者:", answer.author.username)
        print("奖励虚拟币:", answer.reward_coins)
        print("---")

    # 检查答案ID 10的情况
    try:
        answer_10 = Answer.objects.get(id=10)
        print("检查答案ID 10:")
        print("答案ID:", answer_10.id)
        print("问题ID:", answer_10.question.id)
        print("问题标题:", answer_10.question.title[:50])
        print("答案状态:", answer_10.status)
        print("是否已采纳:", answer_10.is_accepted)
        accepted_count = Answer.objects.filter(question=answer_10.question, is_accepted=True).count()
        print("该问题已采纳答案数量:", accepted_count)
        if accepted_count > 0:
            accepted_answers = Answer.objects.filter(question=answer_10.question, is_accepted=True)
            print("已采纳的答案ID:", [a.id for a in accepted_answers])
    except Answer.DoesNotExist:
        print("答案ID 10不存在")

if __name__ == '__main__':
    check_accepted_answers()