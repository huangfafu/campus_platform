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
from django.core.files import File

def fix_avatar_urls():
    """修复头像URL问题"""
    print("=== 修复头像URL问题 ===")

    # 查找所有有头像的用户
    profiles_with_avatar = Profile.objects.filter(avatar__isnull=False).exclude(avatar='')

    print(f"找到 {profiles_with_avatar.count()} 个有头像的用户")

    for profile in profiles_with_avatar:
        print(f"\n处理用户: {profile.user.username}")
        print(f"当前头像值: {profile.avatar}")
        print(f"头像类型: {type(profile.avatar)}")

        # 如果avatar是字符串（旧数据），需要重新处理
        if isinstance(profile.avatar, str):
            print("发现字符串类型的头像路径，需要修复")

            # 检查文件是否存在
            file_path = os.path.join(settings.MEDIA_ROOT, profile.avatar.name if hasattr(profile.avatar, 'name') else str(profile.avatar))
            print(f"文件路径: {file_path}")
            print(f"文件存在: {os.path.exists(file_path)}")

            if os.path.exists(file_path):
                try:
                    # 使用Django的File对象重新设置头像
                    with open(file_path, 'rb') as f:
                        django_file = File(f)
                        profile.avatar = django_file
                        profile.save()
                        print(f"OK 修复成功，新URL: {profile.avatar.url}")
                except Exception as e:
                    print(f"FAIL 修复失败: {e}")
            else:
                print("FAIL 文件不存在，清除头像")
                profile.avatar = None
                profile.save()
        else:
            # 检查是否已经是正确的ImageFieldFile
            try:
                url = profile.avatar.url
                print(f"OK 头像URL正常: {url}")
            except Exception as e:
                print(f"FAIL 头像URL异常: {e}")

if __name__ == '__main__':
    fix_avatar_urls()