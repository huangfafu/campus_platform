#!/usr/bin/env python
import os
import sys
import django
from django.conf import settings

# 添加项目路径
sys.path.insert(0, os.path.dirname(__file__))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'campus_platform.settings')

django.setup()

from accounts.models import Profile
from django.core.files.base import ContentFile
from django.test import RequestFactory

def test_avatar_url():
    """测试头像URL构建"""
    print("=== 测试头像URL构建 ===")

    # 查找有头像的用户
    profiles_with_avatar = Profile.objects.filter(avatar__isnull=False).exclude(avatar='')
    print(f"找到 {profiles_with_avatar.count()} 个有头像的用户")

    if profiles_with_avatar.exists():
        profile = profiles_with_avatar.first()
        print(f"用户: {profile.user.username}")
        print(f"头像字段值: {profile.avatar}")
        print(f"头像字段类型: {type(profile.avatar)}")

        try:
            print(f"头像URL: {profile.avatar.url}")
        except Exception as e:
            print(f"获取头像URL失败: {e}")

        # 创建测试请求
        factory = RequestFactory()
        request = factory.get('/')

        try:
            absolute_url = request.build_absolute_uri(profile.avatar.url)
            print(f"绝对URL: {absolute_url}")
        except Exception as e:
            print(f"构建绝对URL失败: {e}")
    else:
        print("没有找到有头像的用户")

    # 测试空头像的情况
    print("\n=== 测试空头像 ===")
    profiles_without_avatar = Profile.objects.filter(avatar__isnull=True) | Profile.objects.filter(avatar='')
    if profiles_without_avatar.exists():
        profile = profiles_without_avatar.first()
        print(f"用户: {profile.user.username}")
        print(f"头像字段值: {profile.avatar}")
        print(f"头像字段类型: {type(profile.avatar)}")

if __name__ == '__main__':
    test_avatar_url()