#!/usr/bin/env python3
"""
测试头像URL修复是否有效
"""
import os
import sys
import django
from django.conf import settings

# 添加项目根目录到Python路径
sys.path.insert(0, os.path.dirname(__file__))

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'campus_platform.settings')

django.setup()

from django.test import RequestFactory
from accounts.models import User, Profile

def test_avatar_url():
    """测试头像URL生成"""
    print("=== 测试头像URL生成 ===")
    print(f"MEDIA_URL: {settings.MEDIA_URL}")
    print(f"MEDIA_ROOT: {settings.MEDIA_ROOT}")

    # 创建模拟请求
    factory = RequestFactory()
    request = factory.get('/')

    try:
        # 获取有头像的用户
        users_with_avatars = User.objects.filter(profile__avatar__isnull=False)
        print(f"找到 {users_with_avatars.count()} 个有头像的用户")

        for user in users_with_avatars[:5]:  # 只测试前5个
            print(f"\n用户: {user.username}")

            # 检查头像是否存在
            avatar = getattr(user.profile, 'avatar', None)
            if avatar and avatar.name:  # 确保头像字段不为空且有文件名
                print(f"头像文件名: {avatar.name}")

                try:
                    print(f"头像URL: {avatar.url}")
                except ValueError:
                    print("头像URL: (无法访问)")

                # 测试我们修复的URL生成方式
                avatar_url = request.build_absolute_uri(settings.MEDIA_URL + avatar.name)
                print(f"生成的完整URL: {avatar_url}")

                # 检查这个URL是否能访问到文件
                expected_path = os.path.join(settings.MEDIA_ROOT, avatar.name)
                expected_exists = os.path.exists(expected_path)
                print(f"预期文件路径存在: {expected_exists} (路径: {expected_path})")

                # 检查文件是否存在
                file_path = avatar.path
                exists = os.path.exists(file_path)
                print(f"文件存在: {exists} (路径: {file_path})")
            else:
                print("头像: None/Empty")

    except Exception as e:
        print(f"测试失败: {e}")
        import traceback
        traceback.print_exc()

if __name__ == '__main__':
    test_avatar_url()