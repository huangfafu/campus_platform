#!/usr/bin/env python
import os
import sys
import django
from django.conf import settings

# 添加项目路径
sys.path.insert(0, os.path.dirname(__file__))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'campus_platform.settings')

django.setup()

from django.test import RequestFactory
from accounts.views import feed_list

def test_feed_api():
    """测试feed_list API"""
    print("=== 测试feed_list API ===")

    factory = RequestFactory()
    request = factory.get('/api/feed/?scope=campus')

    try:
        response = feed_list(request)
        print(f"API响应状态: {response.status_code}")
        print("测试成功")
    except Exception as e:
        print(f"API测试失败: {e}")
        import traceback
        traceback.print_exc()

if __name__ == '__main__':
    test_feed_api()