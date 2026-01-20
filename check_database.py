#!/usr/bin/env python3
"""
检查当前数据库状态和数据
"""
import os
import sys
import django
from pathlib import Path

# 添加项目路径到Python路径
BASE_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE_DIR))

# 设置Django设置
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'campus_platform.settings')

# 初始化Django
django.setup()

from django.db import connection
from django.conf import settings
from accounts.models import Profile, Post, Comment, UserFollow, CoinTransaction

def check_database():
    """检查数据库配置和数据"""
    print("=== 数据库配置检查 ===")

    # 显示当前数据库配置
    db_config = settings.DATABASES['default']
    print(f"数据库引擎: {db_config['ENGINE']}")
    print(f"数据库名称: {db_config['NAME']}")
    print(f"数据库用户: {db_config['USER']}")
    print(f"数据库主机: {db_config['HOST']}:{db_config['PORT']}")

    # 检查数据库连接
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT VERSION()")
            version = cursor.fetchone()
            print(f"[OK] 数据库连接成功，版本: {version[0]}")
    except Exception as e:
        print(f"[ERROR] 数据库连接失败: {e}")
        return

    print("\n=== 数据统计 ===")

    # 统计各种数据
    try:
        # 用户数量
        from django.contrib.auth.models import User
        user_count = User.objects.count()
        print(f"用户数量: {user_count}")

        # 用户资料数量
        profile_count = Profile.objects.count()
        print(f"用户资料数量: {profile_count}")

        # 动态数量
        post_count = Post.objects.count()
        print(f"动态数量: {post_count}")

        # 评论数量
        comment_count = Comment.objects.count()
        print(f"评论数量: {comment_count}")

        # 关注关系数量
        follow_count = UserFollow.objects.count()
        print(f"关注关系数量: {follow_count}")

        # 虚拟币交易记录数量
        coin_transaction_count = CoinTransaction.objects.count()
        print(f"虚拟币交易记录数量: {coin_transaction_count}")

        print("\n=== 详细数据检查 ===")

        # 显示前5个用户
        if user_count > 0:
            print("\n前5个用户:")
            users = User.objects.all()[:5]
            for user in users:
                try:
                    profile = user.profile
                    print(f"  - {user.username} ({profile.get_role_display()}): {profile.coin}虚拟币, 发帖{profile.posts_count}次")
                except Exception as e:
                    print(f"  - {user.username}: 无资料 ({e})")

        # 显示前3条动态
        if post_count > 0:
            print("\n前3条动态:")
            posts = Post.objects.select_related('author').all()[:3]
            for post in posts:
                print(f"  - {post.author.username}: {post.content[:50]}...")

        # 显示前3条评论
        if comment_count > 0:
            print("\n前3条评论:")
            comments = Comment.objects.select_related('author', 'post').all()[:3]
            for comment in comments:
                print(f"  - {comment.author.username} 回复 {comment.post.content[:30]}...: {comment.content[:30]}...")

    except Exception as e:
        print(f"❌ 数据查询失败: {e}")

def check_sqlite_file():
    """检查SQLite文件是否存在"""
    sqlite_path = BASE_DIR / "db.sqlite3"
    print(f"\n=== SQLite文件检查 ===")
    print(f"SQLite文件路径: {sqlite_path}")
    print(f"SQLite文件存在: {sqlite_path.exists()}")

    if sqlite_path.exists():
        file_size = sqlite_path.stat().st_size
        print(f"SQLite文件大小: {file_size} bytes ({file_size/1024/1024:.2f} MB)")

if __name__ == '__main__':
    check_database()
    check_sqlite_file()