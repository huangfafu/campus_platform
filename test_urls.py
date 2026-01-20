#!/usr/bin/env python3
"""
测试URL配置
"""
import os
import sys
import django
from django.conf import settings
from django.urls import resolve, reverse

# 添加项目路径
sys.path.insert(0, os.path.dirname(__file__))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'campus_platform.settings')

django.setup()

def test_urls():
    """测试URL解析"""
    print("=== 测试URL解析 ===")

    test_urls = [
        '/api/follow/5/',
        '/api/unfollow/5/',
        '/api/follow/5/status/',
        '/api/following/',
        '/api/followers/',
    ]

    for url in test_urls:
        try:
            match = resolve(url)
            print(f"✅ {url} -> {match.view_name}")
        except Exception as e:
            print(f"❌ {url} -> {e}")

    # 测试反向解析
    try:
        url = reverse('follow_user', kwargs={'user_id': 5})
        print(f"✅ reverse('follow_user', user_id=5) -> {url}")
    except Exception as e:
        print(f"❌ reverse('follow_user') -> {e}")

if __name__ == '__main__':
    test_urls()