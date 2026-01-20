#!/usr/bin/env python3
"""
测试URL解析
"""
import os
import sys
import django

# 设置Django环境
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'campus_platform.settings')
django.setup()

from django.urls import resolve, Resolver404

def test_url_resolution():
    """测试URL解析"""
    print("=== 测试URL解析 ===")

    test_urls = [
        '/api/follow/1/',
        '/api/unfollow/1/',
        '/api/follow/1/status/',
        '/api/following/',
        '/api/followers/',
    ]

    for url in test_urls:
        try:
            match = resolve(url)
            print(f"✅ {url} -> {match.view_name} ({match.func})")
        except Resolver404:
            print(f"❌ {url} -> 未找到匹配的URL模式")
        except Exception as e:
            print(f"❌ {url} -> 错误: {e}")

if __name__ == '__main__':
    test_url_resolution()