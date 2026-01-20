#!/usr/bin/env python3
import os
import sys
import django

# 设置Django环境
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'campus_platform.settings')
django.setup()

from accounts.models import Post

print("=== 检查问答帖子 ===")

qa_posts = Post.objects.filter(section='qa')
print(f"问答帖子总数: {qa_posts.count()}")

for post in qa_posts[:5]:
    print(f"ID {post.id}: {post.title} - 状态: {post.status}")

print("\n=== 检查兼职任务 ===")

job_posts = Post.objects.filter(section='job')
print(f"兼职任务总数: {job_posts.count()}")

for post in job_posts[:3]:
    print(f"ID {post.id}: {post.title} - 状态: {post.status}")