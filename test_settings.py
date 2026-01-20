#!/usr/bin/env python
import os
import sys
import django
from pathlib import Path

# 添加项目根目录到Python路径
BASE_DIR = Path(__file__).resolve().parent
sys.path.append(str(BASE_DIR))

# 设置Django环境
os.environ['DJANGO_SETTINGS_MODULE'] = 'campus_platform.settings'
django.setup()

from django.conf import settings
from accounts.models import Profile

print("=== Django Settings Test ===")
print(f"MEDIA_URL: {repr(settings.MEDIA_URL)}")
print(f"MEDIA_ROOT: {repr(settings.MEDIA_ROOT)}")
print(f"MEDIA_ROOT type: {type(settings.MEDIA_ROOT)}")

# 转换为Path对象检查
from pathlib import Path
from django.conf import settings as django_settings
print(f"BASE_DIR: {repr(django_settings.BASE_DIR)}")
print(f"BASE_DIR type: {type(django_settings.BASE_DIR)}")

if django_settings.BASE_DIR:
    expected_media_root = django_settings.BASE_DIR / "media"
    print(f"Expected MEDIA_ROOT: {expected_media_root}")

media_root_path = Path(settings.MEDIA_ROOT) if settings.MEDIA_ROOT else Path.cwd() / "media"
print(f"Actual MEDIA_ROOT path: {media_root_path}")
print(f"MEDIA_ROOT exists: {media_root_path.exists()}")

# 检查头像文件
avatars_dir = settings.MEDIA_ROOT / "avatars"
print(f"Avatars dir exists: {avatars_dir.exists()}")
if avatars_dir.exists():
    files = list(avatars_dir.glob("*"))
    print(f"Avatar files: {len(files)}")
    for f in files[:2]:
        print(f"  - {f.name}")

# 测试数据库
try:
    profiles = Profile.objects.exclude(avatar__isnull=True).exclude(avatar='')
    print(f"\nProfiles with avatars: {profiles.count()}")

    for profile in profiles[:2]:
        print(f"User {profile.user.username}:")
        print(f"  Avatar field: {repr(str(profile.avatar))}")
        if profile.avatar:
            print(f"  Avatar URL: {profile.avatar.url}")
            print(f"  File exists: {profile.avatar.path.exists()}")
        print()
except Exception as e:
    print(f"Error testing profiles: {e}")