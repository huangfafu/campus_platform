import json
import os
from datetime import datetime, timedelta

from django.contrib.auth import authenticate, login
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse, HttpRequest
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST, require_GET
from django.conf import settings
from django.core.paginator import Paginator
from django.db import models
from django.db.models import Sum
from django.utils import timezone

from django.contrib.auth.models import User
from .models import (
    Profile, CoinTransaction, ViolationReport, ViolationPenalty, TeacherVerification,
    Product, Order, Post, Comment, PostLike, CommentLike, UserFollow, ContentAuditRecord, SensitiveWord, OperationLog,
    Answer, AnswerLike, TaskAssignment
)


@csrf_exempt
@require_POST
def register_api(request: HttpRequest):
    """用户注册API"""
    try:
        data = json.loads(request.body.decode("utf-8"))
    except json.JSONDecodeError:
        return JsonResponse({"message": "请求格式错误"}, status=400)

    username = data.get("username", "").strip()
    email = data.get("email", "").strip()
    password = data.get("password", "")
    role = data.get("role", "student")
    teacher_id = data.get("teacher_id", "").strip() if role == "teacher" else None

    # 验证输入
    if not username or not email or not password:
        return JsonResponse({"message": "请填写完整信息"}, status=400)

    if role == "teacher" and not teacher_id:
        return JsonResponse({"message": "教师必须填写教师编号"}, status=400)

    if len(password) < 6:
        return JsonResponse({"message": "密码长度至少6位"}, status=400)

    if role not in ['student', 'teacher']:
        return JsonResponse({"message": "无效的用户角色"}, status=400)

    # 检查用户名是否已存在
    if User.objects.filter(username=username).exists():
        return JsonResponse({"message": "用户名已存在"}, status=400)

    # 检查邮箱是否已存在
    if User.objects.filter(email=email).exists():
        return JsonResponse({"message": "邮箱已被注册"}, status=400)

    # 检查教师编号是否已存在（仅教师）
    if role == "teacher" and Profile.objects.filter(teacher_id=teacher_id).exists():
        return JsonResponse({"message": "教师编号已被使用"}, status=400)

    try:
        # 创建用户
        user = User.objects.create_user(
            username=username,
            email=email,
            password=password,
            is_active=True
        )

        # 创建用户资料
        Profile.objects.create(
            user=user,
            role=role,
            teacher_id=teacher_id if role == 'teacher' else None,
            coin=100 if role == 'student' else 500,  # 教师初始多给一些虚拟币
        )

        return JsonResponse({
            "message": "注册成功",
            "role": role
        })

    except Exception as e:
        return JsonResponse({"message": f"注册失败: {str(e)}"}, status=500)


@csrf_exempt  # 前期开发方便，后续可以改为使用正确的 CSRF
@require_POST
def login_api(request: HttpRequest):
    try:
        data = json.loads(request.body.decode("utf-8"))
    except json.JSONDecodeError:
        return JsonResponse({"message": "请求格式错误"}, status=400)

    username = data.get("username", "").strip()
    password = data.get("password", "")
    role = data.get("role", "")

    if not username or not password or not role:
        return JsonResponse({"message": "请填写完整信息"}, status=400)

    user = authenticate(request, username=username, password=password)
    if user is None:
        return JsonResponse({"message": "账号或密码错误"}, status=400)

    try:
        profile = user.profile
    except Profile.DoesNotExist:
        return JsonResponse({"message": "账号未配置角色，请联系管理员"}, status=403)

    if profile.role != role:
        return JsonResponse({"message": "身份选择与账号角色不匹配"}, status=403)

    login(request, user)

    # 学生和教师都使用相同的仪表板界面
    if role in ["student", "teacher"]:
        redirect_url = "/student/dashboard/"
    else:
        redirect_url = "/admin/dashboard/"

    return JsonResponse({"message": "登录成功", "redirect": redirect_url})


@csrf_exempt
@login_required
@require_GET
def profile_api(request: HttpRequest):
    """获取用户资料"""
    user = request.user
    profile = user.profile

    return JsonResponse({
        "id": user.id,
        "username": user.username,
        "name": user.get_full_name() or user.username,
        "email": user.email,
        "avatar": getattr(profile, 'avatar', None) and request.build_absolute_uri('/media/' + profile.avatar.name) or '',
        "role": profile.role,
        "role_display": profile.get_role_display(),
        "coin": profile.coin,
        "level": profile.level,
        "posts": profile.posts_count,
        "active": profile.active_today,
        "date_joined": user.date_joined.strftime("%Y-%m-%d"),
        "last_login": user.last_login.strftime("%Y-%m-%d %H:%M") if user.last_login else None,
        "phone": profile.phone,
        "bio": profile.bio,
    })


@csrf_exempt
@login_required
@require_POST
def update_profile_api(request: HttpRequest):
    """更新用户资料"""
    user = request.user
    profile = user.profile

    try:
        data = json.loads(request.body.decode("utf-8"))
    except json.JSONDecodeError:
        return JsonResponse({"message": "请求格式错误"}, status=400)

    # 更新用户信息
    if "email" in data:
        user.email = data["email"]
    user.save()

    # 更新扩展资料
    if "phone" in data:
        profile.phone = data["phone"]
    if "bio" in data:
        profile.bio = data["bio"]
    profile.save()

    return JsonResponse({"message": "资料更新成功"})


@csrf_exempt
@login_required
@require_POST
def upload_avatar_api(request: HttpRequest):
    """上传头像"""
    user = request.user
    profile = user.profile

    if "avatar" not in request.FILES:
        return JsonResponse({"message": "请选择头像文件"}, status=400)

    avatar_file = request.FILES["avatar"]

    # 验证文件类型
    allowed_types = ["image/jpeg", "image/png", "image/gif", "image/webp"]
    if avatar_file.content_type not in allowed_types:
        return JsonResponse({"message": "只支持 JPEG、PNG、GIF、WebP 格式的图片"}, status=400)

    # 验证文件大小 (最大5MB)
    if avatar_file.size > 5 * 1024 * 1024:
        return JsonResponse({"message": "图片大小不能超过5MB"}, status=400)

    # 直接将文件赋值给ImageField，让Django处理文件保存
    profile.avatar = avatar_file
    profile.save()

    return JsonResponse({
        "message": "头像上传成功",
        "avatar_url": request.build_absolute_uri(profile.avatar.url)
    })


@csrf_exempt
@require_GET
def carousel_api(request: HttpRequest):
    """获取轮播图数据"""
    # 这里应该从数据库获取轮播图数据
    # 暂时返回一些示例数据
    carousel_data = [
        {
            "image_url": "https://images.unsplash.com/photo-1541339907198-e08756dedf3f?w=1200&h=400&fit=crop",
            "title": "欢迎来到校园综合服务平台",
            "description": "让校园生活更美好"
        },
        {
            "image_url": "https://images.unsplash.com/photo-1522202176988-66273c2fd55f?w=1200&h=400&fit=crop",
            "title": "学习资料共享",
            "description": "与同学们一起进步"
        },
        {
            "image_url": "https://images.unsplash.com/photo-1511632765486-a01980e01a18?w=1200&h=400&fit=crop",
            "title": "校园活动公告",
            "description": "关注最新校园动态"
        }
    ]

    return JsonResponse(carousel_data, safe=False)


@csrf_exempt
@login_required
@require_GET
def my_plants_api(request: HttpRequest):
    """获取用户拥有的绿植"""
    import json

    user = request.user
    profile = user.profile

    try:
        plants = json.loads(profile.owned_plants)
    except (json.JSONDecodeError, TypeError):
        plants = []

    # 如果用户还没有绿植，给一些示例数据
    if not plants:
        plants = [
            {
                "id": 1,
                "name": "樱花树",
                "alias": "",  # 别名
                "story": "",  # 故事
                "image": "https://via.placeholder.com/200x150/ffb6c1/ffffff?text=樱花树",
                "plant_date": "2024-01-01",
                "status": "健康",
                "description": "校园内的樱花树，为校园增添美丽",
                "is_shared": False  # 是否分享到商城
            },
            {
                "id": 2,
                "name": "绿萝",
                "alias": "",
                "story": "",
                "image": "https://via.placeholder.com/200x150/98fb98/ffffff?text=绿萝",
                "plant_date": "2024-01-15",
                "status": "茁壮",
                "description": "教室里的绿萝，净化空气",
                "is_shared": False
            }
        ]
        profile.owned_plants = json.dumps(plants)
        profile.save()

    return JsonResponse(plants, safe=False)


@csrf_exempt
@login_required
@require_POST
def update_plant_api(request: HttpRequest):
    """更新绿植信息（别名、故事、分享状态）"""
    import json

    user = request.user
    profile = user.profile

    try:
        data = json.loads(request.body.decode("utf-8"))
        plant_id = data.get("plant_id")
        alias = data.get("alias", "")
        story = data.get("story", "")
        is_shared = data.get("is_shared", False)

        plants = json.loads(profile.owned_plants)
        plant_found = False

        for plant in plants:
            if plant["id"] == plant_id:
                plant["alias"] = alias
                plant["story"] = story
                plant["is_shared"] = is_shared
                plant_found = True
                break

        if plant_found:
            profile.owned_plants = json.dumps(plants)
            profile.save()
            return JsonResponse({"message": "绿植信息更新成功"})
        else:
            return JsonResponse({"message": "绿植不存在"}, status=404)

    except Exception as e:
        return JsonResponse({"message": f"更新失败: {str(e)}"}, status=400)


@csrf_exempt
@login_required
@require_GET
def my_soil_api(request: HttpRequest):
    """获取用户拥有的土壤"""
    import json

    user = request.user
    profile = user.profile

    try:
        soil = json.loads(profile.owned_soil)
    except (json.JSONDecodeError, TypeError):
        soil = []

    return JsonResponse(soil, safe=False)


@csrf_exempt
@require_GET
def plant_stories_api(request: HttpRequest):
    """获取所有分享的绿植故事"""
    from django.contrib.auth.models import User
    import json

    stories = []
    profiles = Profile.objects.all()

    for profile in profiles:
        try:
            plants = json.loads(profile.owned_plants)
            for plant in plants:
                if plant.get("is_shared", False) and plant.get("story"):
                    stories.append({
                        "user_name": profile.user.get_full_name() or profile.user.username,
                        "user_avatar": profile.avatar.url if profile.avatar else None,
                        "plant_name": plant.get("name", ""),
                        "plant_alias": plant.get("alias", ""),
                        "plant_image": plant.get("image", ""),
                        "story": plant.get("story", ""),
                        "plant_date": plant.get("plant_date", ""),
                        "status": plant.get("status", "")
                    })
        except (json.JSONDecodeError, TypeError):
            continue

    # 按分享时间倒序排列（这里简化处理，实际应该记录分享时间）
    return JsonResponse(stories, safe=False)


# -----------------------
# 动态圈（Feed）API
# -----------------------
@csrf_exempt
@login_required
@require_GET
def feed_list(request: HttpRequest):
    """获取动态列表，支持 scope=campus|following"""
    scope = request.GET.get('scope', 'campus')
    page = int(request.GET.get('page', 1))

    # 基本查询：返回所有已通过的帖子（status=approved）
    posts_qs = Post.objects.filter(status='approved').select_related('author')

    # 根据scope过滤
    if scope == 'following':
        # 获取用户关注的用户ID列表
        following_user_ids = UserFollow.objects.filter(follower=request.user).values_list('followed_id', flat=True)
        # 只显示关注用户的动态
        posts_qs = posts_qs.filter(author_id__in=following_user_ids)
    # scope == 'campus' 时显示所有动态（默认行为）

    posts_qs = posts_qs.order_by('-created_at')
    paginator = Paginator(posts_qs, 20)
    page_obj = paginator.get_page(page)

    result = []
    for p in page_obj:
        result.append({
            'id': p.id,
            'author': p.author.get_full_name() or p.author.username,
            'author_id': p.author.id,
            'avatar': getattr(p.author.profile, 'avatar', None) and request.build_absolute_uri('/media/' + p.author.profile.avatar.name) or '',
            'content': p.content,
            'time': p.created_at.strftime('%Y-%m-%d %H:%M'),
            'likes': p.likes,
            'comments': p.replies,
            'tags': p.tags.split(',') if p.tags else [],
            'is_own_post': p.author.id == request.user.id
        })

    return JsonResponse(result, safe=False)


@csrf_exempt
@login_required
@require_POST
def feed_create(request: HttpRequest):
    """创建一条动态（发布到动态圈），前端只传 content 字段"""
    try:
        data = json.loads(request.body.decode('utf-8'))
    except Exception:
        return JsonResponse({'message': '请求格式错误'}, status=400)

    content = data.get('content', '').strip()
    if not content:
        return JsonResponse({'message': '内容不能为空'}, status=400)

    user = request.user
    profile = user.profile

    # 检查发布限制
    today = timezone.now().date()
    today_posts = Post.objects.filter(author=user, section='dynamic', created_at__date=today)

    # 检查是否是今天的第一条动态
    is_first_today = not today_posts.exists()

    # 检查上次发布的时间（包括所有动态）- 无论是不是第一条都要检查5分钟限制
    last_post = Post.objects.filter(author=user, section='dynamic').order_by('-created_at').first()
    if last_post:
        time_since_last_post = timezone.now() - last_post.created_at
        if time_since_last_post.total_seconds() < 300:  # 5分钟 = 300秒
            remaining_time = 300 - int(time_since_last_post.total_seconds())
            return JsonResponse({
                'message': f'发布过于频繁，请等待 {remaining_time} 秒后再发布'
            }, status=429)

    # 如果不是第一条，需要消费虚拟币
    if not is_first_today:
        POST_COST = 5  # 发布动态需要消耗的虚拟币数量
        if profile.coin < POST_COST:
            return JsonResponse({'message': f'虚拟币不足，需要 {POST_COST} 个虚拟币才能发布'}, status=400)

        # 扣除虚拟币
        profile.coin -= POST_COST
        profile.save()

        # 创建交易记录
        CoinTransaction.objects.create(
            user=user,
            amount=-POST_COST,
            transaction_type='post',
            description=f'发布动态消费 {POST_COST} 虚拟币',
            created_at=timezone.now()
        )

    post = Post.objects.create(title='', content=content, section='dynamic', author=user, status='pending', created_at=timezone.now())

    # 检查敏感词：如果包含敏感词则保持 pending 并提示等待审核；否则直接通过并返回帖子的基本数据
    contains_sensitive = False
    try:
        for sw in SensitiveWord.objects.filter(is_active=True):
            if sw.word and sw.word in content:
                contains_sensitive = True
                break
    except Exception:
        contains_sensitive = True

    if contains_sensitive:
        post.status = 'pending'
        post.review_notes = '包含敏感词，等待审核'
        post.save()
        OperationLog.objects.create(operator=user, module='content', action='create', description=f'发布动态(待审) {post.id}', target_type='post', target_id=post.id, ip_address=request.META.get('REMOTE_ADDR'), user_agent=request.META.get('HTTP_USER_AGENT','')[:500], created_at=timezone.now())
        return JsonResponse({'message': '发布成功，等待审核', 'post_id': post.id})
    else:
        post.status = 'approved'
        post.reviewed_by = None
        post.reviewed_at = timezone.now()
        post.save()
        OperationLog.objects.create(operator=user, module='content', action='create', description=f'发布动态 {post.id}', target_type='post', target_id=post.id, ip_address=request.META.get('REMOTE_ADDR'), user_agent=request.META.get('HTTP_USER_AGENT','')[:500], created_at=timezone.now())
        # 返回新帖数据，前端可以直接追加到列表
        post_data = {
            'id': post.id,
            'author': user.get_full_name() or user.username,
            'author_id': user.id,
            'avatar': getattr(user.profile, 'avatar', None) and request.build_absolute_uri(settings.MEDIA_URL + str(user.profile.avatar)) or '',
            'content': post.content,
            'time': post.created_at.strftime('%Y-%m-%d %H:%M'),
            'likes': post.likes,
            'comments': post.replies,
            'tags': post.tags.split(',') if post.tags else [],
            'is_own_post': True  # 新发布的动态一定是自己的
        }
        return JsonResponse({'message': '发布成功', 'post': post_data})


@csrf_exempt
@login_required
@require_GET
def feed_hot_tags(request: HttpRequest):
    # 返回热门标签（简化：统计 posts.tags）
    tags = {}
    for p in Post.objects.all():
        if p.tags:
            for t in p.tags.split(','):
                t = t.strip()
                if not t: continue
                tags[t] = tags.get(t, 0) + 1
    # 返回按数量排序的前10
    hot = sorted(tags.items(), key=lambda x: x[1], reverse=True)[:10]
    return JsonResponse([t[0] for t in hot], safe=False)


@csrf_exempt
@login_required
@require_GET
def feed_rank(request: HttpRequest):
    # 返回简单活跃度榜（按 profile.posts_count 或 coin）
    users = Profile.objects.order_by('-posts_count')[:10]
    data = [{'name': u.user.get_full_name() or u.user.username, 'score': u.posts_count} for u in users]
    return JsonResponse(data, safe=False)


@csrf_exempt
@login_required
@require_POST
def feed_like(request: HttpRequest, post_id: int):
    """给帖子点赞"""
    try:
        post = Post.objects.get(id=post_id)

        # 检查用户是否已经点赞过这个帖子
        existing_like = PostLike.objects.filter(user=request.user, post=post).first()

        if existing_like:
            # 已经点赞过，取消点赞
            existing_like.delete()
            post.likes -= 1
            post.save()

            OperationLog.objects.create(operator=request.user, module='content', action='delete', description=f'取消点赞帖子 {post.id}', target_type='post_like', target_id=post.id, ip_address=request.META.get('REMOTE_ADDR'), user_agent=request.META.get('HTTP_USER_AGENT','')[:500])
            return JsonResponse({"message": "已取消点赞", "likes": post.likes, "action": "unlike"})
        else:
            # 还没有点赞，添加点赞
            PostLike.objects.create(user=request.user, post=post)
            post.likes += 1
            post.save()

            OperationLog.objects.create(operator=request.user, module='content', action='create', description=f'点赞帖子 {post.id}', target_type='post_like', target_id=post.id, ip_address=request.META.get('REMOTE_ADDR'), user_agent=request.META.get('HTTP_USER_AGENT','')[:500])
            return JsonResponse({"message": "点赞成功", "likes": post.likes, "action": "like"})
    except Post.DoesNotExist:
        return JsonResponse({"message": "帖子不存在"}, status=404)
    except Exception as e:
        return JsonResponse({"message": f"点赞失败: {str(e)}"}, status=500)


@csrf_exempt
@login_required
@require_GET
def feed_comments_list(request: HttpRequest, post_id: int):
    """获取帖子的评论列表"""
    try:
        post = Post.objects.get(id=post_id)
    except Post.DoesNotExist:
        return JsonResponse({'message': '帖子不存在'}, status=404)

    comments = Comment.objects.filter(post=post, status='approved').select_related('author').order_by('created_at')
    result = []
    for c in comments:
        result.append({
            'id': c.id,
            'author_id': c.author.id,
            'author': c.author.get_full_name() or c.author.username,
            'avatar': getattr(c.author.profile, 'avatar', None) and request.build_absolute_uri('/media/' + c.author.profile.avatar.name) or '',
            'content': c.content,
            'time': c.created_at.strftime('%Y-%m-%d %H:%M'),
            'likes': c.likes,
        })

    return JsonResponse(result, safe=False)


@csrf_exempt
@login_required
@require_POST
def feed_comment_create(request: HttpRequest, post_id: int):
    """在帖子下创建评论并返回评论数据"""
    try:
        data = json.loads(request.body.decode('utf-8'))
    except Exception:
        return JsonResponse({'message': '请求格式错误'}, status=400)
    content = data.get('content', '').strip()
    if not content:
        return JsonResponse({'message': '内容不能为空'}, status=400)

    # 敏感词检查
    for sw in SensitiveWord.objects.filter(is_active=True):
        if sw.word and sw.word in content:
            return JsonResponse({'message': '评论包含敏感词，发布失败'}, status=400)

    try:
        post = Post.objects.get(id=post_id)
    except Post.DoesNotExist:
        return JsonResponse({'message': '帖子不存在'}, status=404)

    comment = Comment.objects.create(content=content, author=request.user, post=post, status='approved', created_at=timezone.now())
    post.replies += 1
    post.save()
    OperationLog.objects.create(operator=request.user, module='content', action='create', description=f'评论帖文 {post.id} 评论 {comment.id}', target_type='comment', target_id=comment.id, ip_address=request.META.get('REMOTE_ADDR'), user_agent=request.META.get('HTTP_USER_AGENT','')[:500], created_at=timezone.now())
    return JsonResponse({
        'message': '评论发布成功',
        'comment': {
            'id': comment.id,
            'author_id': request.user.id,
            'author': request.user.get_full_name() or request.user.username,
            'avatar': getattr(request.user.profile, 'avatar', None) and request.build_absolute_uri('/media/' + request.user.profile.avatar.name) or '',
            'content': comment.content,
            'time': comment.created_at.strftime('%Y-%m-%d %H:%M'),
            'likes': comment.likes
        }
    })


@csrf_exempt
@login_required
@require_POST
def feed_comment_like(request: HttpRequest, comment_id: int):
    """给评论点赞/取消点赞"""
    try:
        comment = Comment.objects.get(id=comment_id)

        # 检查用户是否已经点赞过这个评论
        existing_like = CommentLike.objects.filter(user=request.user, comment=comment).first()

        if existing_like:
            # 已经点赞过，取消点赞
            existing_like.delete()
            comment.likes -= 1
            comment.save()

            OperationLog.objects.create(operator=request.user, module='content', action='delete', description=f'取消点赞评论 {comment.id}', target_type='comment_like', target_id=comment.id, ip_address=request.META.get('REMOTE_ADDR'), user_agent=request.META.get('HTTP_USER_AGENT','')[:500])
            return JsonResponse({"message": "已取消点赞", "likes": comment.likes, "action": "unlike"})
        else:
            # 还没有点赞，添加点赞
            CommentLike.objects.create(user=request.user, comment=comment)
            comment.likes += 1
            comment.save()

            OperationLog.objects.create(operator=request.user, module='content', action='create', description=f'点赞评论 {comment.id}', target_type='comment_like', target_id=comment.id, ip_address=request.META.get('REMOTE_ADDR'), user_agent=request.META.get('HTTP_USER_AGENT','')[:500])
            return JsonResponse({"message": "评论点赞成功", "likes": comment.likes, "action": "like"})
    except Comment.DoesNotExist:
        return JsonResponse({"message": "评论不存在"}, status=404)
    except Exception as e:
        return JsonResponse({"message": f"操作失败: {str(e)}"}, status=500)


# QA相关API
@csrf_exempt
@require_GET
def qa_posts_list(request: HttpRequest):
    """获取问答/兼职帖子列表"""
    import json
    from django.db.models import Q, Count

    section = request.GET.get('section', 'qa')  # qa 或 job
    order = request.GET.get('order', 'latest')

    # 从数据库获取真实数据
    posts_query = Post.objects.filter(section=section, status__in=['pending', 'approved'])

    # 对于兼职任务，只显示未完成的任务（有未完成分配或无人接单）
    if section == 'job':
        from django.db.models import Exists, OuterRef
        # 只保留没有分配记录或有未完成分配记录的任务
        posts_query = posts_query.filter(
            Q(assignments__isnull=True) |  # 没有分配记录 或
            Exists(TaskAssignment.objects.filter(  # 有未完成的分配记录
                task=OuterRef('pk'),
                status__in=['pending', 'accepted', 'in_progress', 'cancelled']
            ))
        ).distinct()

    # 添加答案数量统计
    posts_query = posts_query.annotate(answers_count=Count('answers'))

    # 排序
    if order == 'latest':
        posts_query = posts_query.order_by('-created_at')
    elif order == 'popular':
        posts_query = posts_query.order_by('-views')
    elif order == 'hot':
        posts_query = posts_query.order_by('-answers_count')
    elif order == 'reward':
        posts_query = posts_query.order_by('-reward_coins')
    elif order == 'unanswered':
        posts_query = posts_query.filter(answers_count=0)
    elif order == 'my_answers':
        # 筛选用户回答过的问题
        answered_post_ids = Answer.objects.filter(
            author=request.user,
            status__in=['pending', 'approved']
        ).values_list('question_id', flat=True).distinct()
        posts_query = posts_query.filter(id__in=answered_post_ids).order_by('-created_at')
    elif order == 'my_tasks':
        # 筛选用户接单过的兼职任务
        assigned_task_ids = TaskAssignment.objects.filter(
            assignee=request.user
        ).values_list('task_id', flat=True).distinct()
        posts_query = posts_query.filter(id__in=assigned_task_ids).order_by('-created_at')

    posts_data = []
    for post in posts_query[:20]:  # 限制显示20条
        # 生成摘要
        excerpt = post.content[:100] + '...' if len(post.content) > 100 else post.content

        # 解析标签
        tags = post.tags.split(',') if post.tags else []

        # 任务状态信息（仅限兼职）
        task_status = None
        accepted_count = 0
        task_limit = getattr(post, 'task_limit', 1)  # 获取任务人数限制
        deadline = None

        if section == 'job':
            # 计算已接受任务的数量
            accepted_count = TaskAssignment.objects.filter(task=post).count()

            # 计算截止时间（如果有人接单）
            if accepted_count > 0:
                first_assignment = TaskAssignment.objects.filter(task=post).order_by('created_at').first()
                if first_assignment:
                    deadline = first_assignment.created_at + timezone.timedelta(hours=getattr(post, 'deadline_hours', 6))

            if accepted_count >= task_limit:
                task_status = 'full'
            elif accepted_count > 0:
                task_status = 'in_progress'
            else:
                task_status = 'available'

        posts_data.append({
            "id": post.id,
            "title": post.title,
            "excerpt": excerpt,
            "author": post.author.get_full_name() or post.author.username,
            "author_id": post.author.id,
            "is_own_post": post.author.id == request.user.id,
            "answers": post.answers_count,
            "views": post.views,
            "tags": tags,
            "type": section,
            "reward": float(post.reward_money),
            "created_at": post.created_at.strftime('%Y-%m-%d %H:%M'),
            "task_status": task_status,
            "accepted_count": accepted_count,
            "task_limit": task_limit,
            "deadline": deadline.strftime('%Y-%m-%d %H:%M') if deadline else None
        })

    # 如果没有真实数据，返回测试数据
    if not posts_data:
        if section == 'qa':
            posts_data = [
                {
                    "id": 0,
                    "title": "暂无问答内容",
                    "excerpt": "还没有用户发布问答内容，快来发布第一个问题吧！",
                    "author": "系统",
                    "answers": 0,
                    "views": 0,
                    "tags": [],
                    "type": "qa",
                    "reward": 0,
                    "created_at": "",
                    "task_status": None,
                    "accepted_count": 0,
                    "task_limit": 0
                }
            ]
        else:
            # 添加测试示例数据
            posts_data = [
                {
                    "id": 1001,
                    "title": "帮拿快递到宿舍楼下",
                    "excerpt": "快递到了校门口，需要人帮忙拿到宿舍楼下。快递不大不重，2分钟就搞定。要求：女生宿舍楼下。",
                    "author": "小明",
                    "author_id": 0,
                    "is_own_post": False,
                    "answers": 0,
                    "views": 15,
                    "tags": ["快递", "跑腿"],
                    "type": "job",
                    "reward": 5.0,
                    "created_at": "2026-01-20 10:30",
                    "task_status": "available",
                    "accepted_count": 0,
                    "task_limit": 2
                },
                {
                    "id": 1002,
                    "title": "图书馆帮借书",
                    "excerpt": "需要帮借几本书：《数据结构》、《算法导论》。我在图书馆门口等你，借好书后送到宿舍。",
                    "author": "小红",
                    "author_id": 0,
                    "is_own_post": False,
                    "answers": 0,
                    "views": 8,
                    "tags": ["图书馆", "借书"],
                    "type": "job",
                    "reward": 8.0,
                    "created_at": "2026-01-20 09:15",
                    "task_status": "available",
                    "accepted_count": 1,
                    "task_limit": 1
                },
                {
                    "id": 1003,
                    "title": "打印资料并装订",
                    "excerpt": "有20页资料需要打印并装订成册。资料已经发给你，打印要求：双面打印，A4纸，胶装。",
                    "author": "小刚",
                    "author_id": 0,
                    "is_own_post": False,
                    "answers": 0,
                    "views": 12,
                    "tags": ["打印", "装订"],
                    "type": "job",
                    "reward": 15.0,
                    "created_at": "2026-01-19 16:45",
                    "task_status": "available",
                    "accepted_count": 0,
                    "task_limit": 1
                },
                {
                    "id": 1004,
                    "title": "代购食堂饭票",
                    "excerpt": "需要买10张食堂饭票。要求：5张10元饭票，5张5元饭票。在食堂门口交易。",
                    "author": "小李",
                    "author_id": 0,
                    "is_own_post": False,
                    "answers": 0,
                    "views": 6,
                    "tags": ["代购", "食堂"],
                    "type": "job",
                    "reward": 3.0,
                    "created_at": "2026-01-20 11:20",
                    "task_status": "available",
                    "accepted_count": 0,
                    "task_limit": 3
                }
            ]

    return JsonResponse(posts_data, safe=False)


@csrf_exempt
@login_required
@require_POST
def qa_create_post(request: HttpRequest):
    """创建问答/兼职帖子"""
    import json

    user = request.user
    profile = user.profile

    try:
        data = json.loads(request.body.decode("utf-8"))
        title = data.get("title", "").strip()
        content = data.get("content", "").strip()
        section = data.get("section", "qa")
        post_type = data.get("type", "qa")

        if not title or not content:
            return JsonResponse({"message": "标题和内容不能为空"}, status=400)

        # 计算消耗的虚拟币
        if section == 'job':
            coin_cost = 3  # 发布兼职任务只消耗3个虚拟币
        else:
            coin_cost = 5 if post_type == 'qa' else 3  # 问答5币，普通兼职3币

        if profile.coin < coin_cost:
            return JsonResponse({"message": f"虚拟币不足，需要{coin_cost}个虚拟币"}, status=400)

        # 扣除虚拟币
        profile.coin -= coin_cost
        profile.save()

        # 创建交易记录
        CoinTransaction.objects.create(
            user=user,
            amount=-coin_cost,
            transaction_type='post',
            description=f'发布{section == "qa" and "问答" or "兼职"}帖子消费 {coin_cost} 虚拟币',
        )

        # 创建帖子
        reward_money = data.get("reward", 0) if section == 'job' else data.get("reward_coins", 0)
        task_limit = data.get("task_limit", 1) if section == 'job' else 0
        deadline_hours = data.get("deadline_hours", 6) if section == 'job' else 0

        post = Post.objects.create(
            title=title,
            content=content,
            section=section,
            author=user,
            reward_money=reward_money,
            tags=data.get("tags", ""),
            task_limit=task_limit,
            deadline_hours=deadline_hours,
            contact_info=data.get("contact_info", "").strip() if section == 'job' else "",
            status='pending'  # 需要审核
        )

        # 如果是兼职任务，创建任务分配记录
        if section == 'job':
            # 这里可以添加任务特定的字段处理
            pass

        # 记录操作日志
        OperationLog.objects.create(
            operator=user,
            module='content',
            action='create',
            description=f'发布{section == "qa" and "问答" or "兼职"}帖子 {post.id}',
            target_type='post',
            target_id=post.id,
            ip_address=request.META.get('REMOTE_ADDR'),
            user_agent=request.META.get('HTTP_USER_AGENT', '')[:500]
        )

        return JsonResponse({
            "message": "发布成功",
            "coin_cost": coin_cost,
            "remaining_coin": profile.coin,
            "post": {
                "id": post.id,
                "title": post.title,
                "content": post.content,
                "section": post.section,
                "reward": float(post.reward_money),
                "type": post_type,
                "status": post.status
            }
        })

    except Exception as e:
        return JsonResponse({"message": f"发布失败: {str(e)}"}, status=400)


@csrf_exempt
@require_GET
def qa_hot_tags(request: HttpRequest):
    """获取热门标签"""
    section = request.GET.get('section', 'qa')

    if section == 'qa':
        tags = ["Django", "前端", "数据库", "算法", "Java", "Python", "课程", "生活"]
    else:
        tags = ["跑腿", "快递", "代购", "家教", "兼职", "服务"]

    return JsonResponse(tags, safe=False)


# ===============================
# 问答答案相关API
# ===============================

@csrf_exempt
@login_required
@require_POST
def qa_answer_create(request: HttpRequest, question_id: int):
    """为问题创建答案"""
    try:
        data = json.loads(request.body.decode('utf-8'))
    except Exception:
        return JsonResponse({'message': '请求格式错误'}, status=400)

    content = data.get('content', '').strip()
    if not content:
        return JsonResponse({'message': '答案内容不能为空'}, status=400)

    # 检查问题是否存在且为问答类型
    try:
        question = Post.objects.get(id=question_id, section='qa', status__in=['pending', 'approved'])
    except Post.DoesNotExist:
        return JsonResponse({'message': '问题不存在或已被删除'}, status=404)

    # 检查用户是否已经回答过这个问题
    existing_answer = Answer.objects.filter(question=question, author=request.user).exists()
    if existing_answer:
        return JsonResponse({'message': '您已经回答过这个问题了'}, status=400)

    # 敏感词检查
    for sw in SensitiveWord.objects.filter(is_active=True):
        if sw.word and sw.word in content:
            return JsonResponse({'message': '答案包含敏感词，发布失败'}, status=400)

    answer = Answer.objects.create(
        content=content,
        author=request.user,
        question=question,
        status='pending'  # 答案需要审核
    )

    # 记录操作日志
    OperationLog.objects.create(
        operator=request.user,
        module='content',
        action='create',
        description=f'回答问题 {question.id} 答案 {answer.id}',
        target_type='answer',
        target_id=answer.id,
        ip_address=request.META.get('REMOTE_ADDR'),
        user_agent=request.META.get('HTTP_USER_AGENT', '')[:500]
    )

    return JsonResponse({
        'message': '答案发布成功，等待审核',
        'answer': {
            'id': answer.id,
            'content': answer.content,
            'author': request.user.get_full_name() or request.user.username,
            'author_id': request.user.id,
            'avatar': getattr(request.user.profile, 'avatar', None) and request.build_absolute_uri('/media/' + request.user.profile.avatar.name) or '',
            'time': answer.created_at.strftime('%Y-%m-%d %H:%M'),
            'likes': answer.likes,
            'status': answer.status
        }
    })


@csrf_exempt
@login_required
@require_GET
def qa_answers_list(request: HttpRequest, question_id: int):
    """获取问题的答案列表（按点赞数排序）"""
    try:
        question = Post.objects.get(id=question_id, section='qa', status__in=['pending', 'approved'])
    except Post.DoesNotExist:
        return JsonResponse({'message': '问题不存在'}, status=404)

    # 获取已审核通过的答案，按点赞数降序排列
    answers = Answer.objects.filter(
        question=question
    ).select_related('author').order_by('-likes', '-created_at')

    result = []
    for answer in answers:
        result.append({
            'id': answer.id,
            'content': answer.content,
            'author': answer.author.get_full_name() or answer.author.username,
            'author_id': answer.author.id,
            'avatar': getattr(answer.author.profile, 'avatar', None) and request.build_absolute_uri('/media/' + answer.author.profile.avatar.name) or '',
            'time': answer.created_at.strftime('%Y-%m-%d %H:%M'),
            'likes': answer.likes,
            'is_accepted': answer.is_accepted,
            'reward_coins': answer.reward_coins
        })

    return JsonResponse(result, safe=False)


@csrf_exempt
@login_required
@require_POST
def qa_answer_like(request: HttpRequest, answer_id: int):
    """给答案点赞/取消点赞"""
    try:
        answer = Answer.objects.get(id=answer_id)
    except Answer.DoesNotExist:
        return JsonResponse({'message': '答案不存在'}, status=404)

    # 检查用户是否已经点赞过
    existing_like = AnswerLike.objects.filter(user=request.user, answer=answer).first()

    if existing_like:
        # 已经点赞过，取消点赞
        existing_like.delete()
        answer.likes -= 1
        answer.save()

        # 记录操作日志
        OperationLog.objects.create(
            operator=request.user,
            module='content',
            action='delete',
            description=f'取消点赞答案 {answer.id}',
            target_type='answer_like',
            target_id=answer.id,
            ip_address=request.META.get('REMOTE_ADDR'),
            user_agent=request.META.get('HTTP_USER_AGENT', '')[:500]
        )

        return JsonResponse({
            'message': '已取消点赞',
            'likes': answer.likes,
            'action': 'unlike'
        })
    else:
        # 还没有点赞，添加点赞
        AnswerLike.objects.create(user=request.user, answer=answer)
        answer.likes += 1
        answer.save()

        # 记录操作日志
        OperationLog.objects.create(
            operator=request.user,
            module='content',
            action='create',
            description=f'点赞答案 {answer.id}',
            target_type='answer_like',
            target_id=answer.id,
            ip_address=request.META.get('REMOTE_ADDR'),
            user_agent=request.META.get('HTTP_USER_AGENT', '')[:500]
        )

        return JsonResponse({
            'message': '点赞成功',
            'likes': answer.likes,
            'action': 'like'
        })


@csrf_exempt
@login_required
@require_POST
def qa_answer_accept(request: HttpRequest, answer_id: int):
    """采纳答案（问题发起者专用）"""
    try:
        answer = Answer.objects.get(id=answer_id, status__in=['pending', 'approved'])
    except Answer.DoesNotExist:
        return JsonResponse({'message': '答案不存在或状态不允许采纳'}, status=404)

    # 检查是否是问题发起者
    if answer.question.author != request.user:
        return JsonResponse({'message': '只有问题发起者才能采纳答案'}, status=403)

    # 如果问题已经有采纳的答案，先取消之前的采纳
    previous_accepted = Answer.objects.filter(question=answer.question, is_accepted=True).first()
    if previous_accepted and previous_accepted != answer:
        # 取消之前的采纳，退还虚拟币
        previous_accepted.is_accepted = False
        if previous_accepted.reward_coins > 0:
            # 退还虚拟币给之前被采纳的回答者
            previous_accepted.author.profile.coin -= previous_accepted.reward_coins
            previous_accepted.author.profile.save()

            # 创建退还虚拟币的交易记录
            CoinTransaction.objects.create(
                user=previous_accepted.author,
                amount=-previous_accepted.reward_coins,  # 负数表示扣除
                transaction_type='answer_cancel',
                description=f'取消采纳答案，退还悬赏奖励 {previous_accepted.reward_coins} 虚拟币',
                admin_user=request.user
            )

            # 重置奖励金额
            previous_accepted.reward_coins = 0
        previous_accepted.save()

    # 检查问题是否有悬赏虚拟币（可选，如果没有悬赏也可以采纳，但不发放奖励）
    reward_coins = answer.question.reward_coins
    if reward_coins <= 0:
        # 如果没有悬赏，仍然允许采纳，但不发放奖励
        reward_coins = 0

    # 采纳答案
    answer.is_accepted = True
    answer.reward_coins = reward_coins
    answer.save()

    # 如果有悬赏虚拟币，给回答者发放奖励
    if reward_coins > 0:
        answer.author.profile.coin += reward_coins
        answer.author.profile.save()

        # 创建交易记录
        CoinTransaction.objects.create(
            user=answer.author,
            amount=reward_coins,
            transaction_type='answer',
            description=f'回答问题获得悬赏奖励 {reward_coins} 虚拟币',
            admin_user=request.user
        )

    # 记录操作日志
    OperationLog.objects.create(
        operator=request.user,
        module='content',
        action='update',
        description=f'采纳答案 {answer.id}，奖励 {answer.reward_coins} 虚拟币',
        target_type='answer',
        target_id=answer.id,
        ip_address=request.META.get('REMOTE_ADDR'),
        user_agent=request.META.get('HTTP_USER_AGENT', '')[:500]
    )

    message = '答案采纳成功'
    if previous_accepted and previous_accepted != answer:
        message += '（已取消之前的采纳）'

    return JsonResponse({
        'message': message,
        'reward_coins': answer.reward_coins,
        'previous_answer_cancelled': previous_accepted is not None and previous_accepted != answer
    })


@csrf_exempt
@require_GET
def qa_answerer_rank(request: HttpRequest):
    """获取解答者排行榜"""
    # 基于答案数量和获得的点赞数来排名
    from django.db.models import Count, Sum
    from django.contrib.auth.models import User

    # 统计每个用户的答案数量和总点赞数
    answer_stats = Answer.objects.filter(
        status__in=['pending', 'approved']  # 统计审核中和审核通过的答案
    ).values('author').annotate(
        answer_count=Count('id'),
        total_likes=Sum('likes')
    ).order_by('-total_likes', '-answer_count')[:10]  # 取前10名

    ranks = []
    for stat in answer_stats:
        try:
            user = User.objects.get(id=stat['author'])
            ranks.append({
                'name': user.get_full_name() or user.username,
                'count': stat['answer_count'],  # 答案数量
                'likes': stat['total_likes'] or 0,  # 总点赞数
                'score': stat['answer_count'] + (stat['total_likes'] or 0)  # 综合得分
            })
        except User.DoesNotExist:
            continue

    # 如果没有真实数据，返回默认的提示信息
    if not ranks:
        ranks = [
            {"name": "暂无数据", "count": 0, "likes": 0, "score": 0}
        ]

    return JsonResponse(ranks, safe=False)


# ===============================
# 兼职任务相关API
# ===============================

@csrf_exempt
@login_required
@require_POST
def qa_task_assign(request: HttpRequest, task_id: int):
    """申请接受兼职任务"""
    try:
        task = Post.objects.get(id=task_id, section='job', status='approved')
    except Post.DoesNotExist:
        return JsonResponse({'message': '任务不存在'}, status=404)

    # 检查是否已经有人接受了这个任务
    existing_assignment = TaskAssignment.objects.filter(task=task).exists()
    if existing_assignment:
        return JsonResponse({'message': '这个任务已经被别人接受了'}, status=400)

    # 检查用户是否已经接受过这个任务
    user_assignment = TaskAssignment.objects.filter(task=task, assignee=request.user).exists()
    if user_assignment:
        return JsonResponse({'message': '您已经接受过这个任务了'}, status=400)

    # 创建任务分配记录
    assignment = TaskAssignment.objects.create(
        task=task,
        assignee=request.user,
        status='accepted',
        reward_coins=task.reward_coins
    )

    # 记录操作日志
    OperationLog.objects.create(
        operator=request.user,
        module='content',
        action='create',
        description=f'接受兼职任务 {task.id}',
        target_type='task_assignment',
        target_id=assignment.id,
        ip_address=request.META.get('REMOTE_ADDR'),
        user_agent=request.META.get('HTTP_USER_AGENT', '')[:500]
    )

    return JsonResponse({
        'message': '任务接受成功，请按时完成',
        'assignment_id': assignment.id
    })


@csrf_exempt
@login_required
@require_POST
def qa_task_complete(request: HttpRequest, assignment_id: int):
    """完成兼职任务"""
    try:
        assignment = TaskAssignment.objects.select_related('task').get(id=assignment_id, assignee=request.user)
    except TaskAssignment.DoesNotExist:
        return JsonResponse({'message': '任务分配记录不存在'}, status=404)

    if assignment.status not in ['accepted', 'in_progress']:
        return JsonResponse({'message': '任务状态不正确'}, status=400)

    # 检查是否超时
    deadline_hours = getattr(assignment.task, 'deadline_hours', 6)
    deadline = assignment.created_at + timezone.timedelta(hours=deadline_hours)
    is_overdue = timezone.now() > deadline

    if is_overdue:
        # 超时处理：扣除100虚拟币
        penalty_amount = 100
        if request.user.profile.coin >= penalty_amount:
            request.user.profile.coin -= penalty_amount
            request.user.profile.save()

            # 创建处罚交易记录
            CoinTransaction.objects.create(
                user=request.user,
                amount=-penalty_amount,
                transaction_type='penalty',
                description=f'兼职任务超时处罚 {penalty_amount} 虚拟币',
            )

            # 创建违规处罚记录
            ViolationPenalty.objects.create(
                user=request.user,
                penalty_type='coin_deduct',
                reason=f'兼职任务超时：{assignment.task.title}',
                coin_amount=penalty_amount,
                admin_user=request.user  # 系统自动处罚
            )

            return JsonResponse({
                'message': f'任务已超时，已扣除{penalty_amount}虚拟币作为处罚',
                'penalty': penalty_amount,
                'is_overdue': True
            }, status=400)
        else:
            return JsonResponse({
                'message': f'任务已超时，虚拟币不足{penalty_amount}个，无法完成任务',
                'is_overdue': True
            }, status=400)

    # 更新任务状态
    assignment.status = 'completed'
    assignment.completed_at = timezone.now()
    assignment.rewarded_at = timezone.now()
    assignment.save()

    # 这里不发放虚拟币奖励，因为悬赏的是人民币，由发布者线下支付

    # 记录操作日志
    OperationLog.objects.create(
        operator=request.user,
        module='content',
        action='update',
        description=f'完成兼职任务 {assignment.task.id}',
        target_type='task_assignment',
        target_id=assignment.id,
        ip_address=request.META.get('REMOTE_ADDR'),
        user_agent=request.META.get('HTTP_USER_AGENT', '')[:500]
    )

    return JsonResponse({
        'message': '任务完成成功！请联系发布者领取人民币奖励',
        'reward_money': float(assignment.reward_money),
        'contact_shared': assignment.contact_shared
    })


@csrf_exempt
@login_required
@require_POST
def qa_task_cancel(request: HttpRequest, assignment_id: int):
    """发布者取消任务分配（下架任务）"""
    try:
        assignment = TaskAssignment.objects.select_related('task').get(id=assignment_id)
    except TaskAssignment.DoesNotExist:
        return JsonResponse({'message': '任务分配记录不存在'}, status=404)

    # 检查是否是任务发布者
    if assignment.task.author != request.user:
        return JsonResponse({'message': '只有任务发布者才能取消任务'}, status=403)

    if assignment.status in ['completed', 'cancelled']:
        return JsonResponse({'message': '任务已完成或已取消'}, status=400)

    # 更新任务状态
    assignment.status = 'cancelled'
    assignment.save()

    # 记录操作日志
    OperationLog.objects.create(
        operator=request.user,
        module='content',
        action='cancel',
        description=f'发布者取消任务分配 {assignment.task.id}',
        target_type='task_assignment',
        target_id=assignment.id,
        ip_address=request.META.get('REMOTE_ADDR'),
        user_agent=request.META.get('HTTP_USER_AGENT', '')[:500]
    )

    return JsonResponse({
        'message': '任务已取消，该接单者现在可以重新接单'
    })


@csrf_exempt
@login_required
@require_POST
def qa_task_delete(request: HttpRequest, task_id: int):
    """发布者删除/下架任务"""
    try:
        task = Post.objects.get(id=task_id, section='job')
    except Post.DoesNotExist:
        return JsonResponse({'message': '任务不存在'}, status=404)

    # 检查是否是任务发布者
    if task.author != request.user:
        return JsonResponse({'message': '只有任务发布者才能删除任务'}, status=403)

    # 检查是否有正在进行的任务分配
    active_assignments = TaskAssignment.objects.filter(
        task=task,
        status__in=['accepted', 'in_progress']
    ).exists()

    if active_assignments:
        return JsonResponse({'message': '任务有正在进行的接单，无法删除'}, status=400)

    # 删除任务及其所有分配记录
    TaskAssignment.objects.filter(task=task).delete()
    task.delete()

    # 记录操作日志
    OperationLog.objects.create(
        operator=request.user,
        module='content',
        action='delete',
        description=f'发布者删除兼职任务 {task_id}: {task.title}',
        target_type='post',
        target_id=task_id,
        ip_address=request.META.get('REMOTE_ADDR'),
        user_agent=request.META.get('HTTP_USER_AGENT', '')[:500]
    )

    return JsonResponse({
        'message': '任务已成功下架'
    })


@csrf_exempt
@login_required
@require_POST
def qa_task_update(request: HttpRequest, task_id: int):
    """发布者更新任务信息"""
    try:
        task = Post.objects.get(id=task_id, section='job')
    except Post.DoesNotExist:
        return JsonResponse({'message': '任务不存在'}, status=404)

    # 检查是否是任务发布者
    if task.author != request.user:
        return JsonResponse({'message': '只有任务发布者才能修改任务'}, status=403)

    # 检查是否有正在进行的任务分配
    active_assignments = TaskAssignment.objects.filter(
        task=task,
        status__in=['accepted', 'in_progress']
    ).exists()

    if active_assignments:
        return JsonResponse({'message': '任务有正在进行的接单，无法修改'}, status=400)

    try:
        data = json.loads(request.body.decode("utf-8"))
        title = data.get("title", "").strip()
        content = data.get("content", "").strip()
        reward_money = data.get("reward", 0)
        task_limit = data.get("task_limit", 1)
        deadline_hours = data.get("deadline_hours", 6)
        contact_info = data.get("contact_info", "").strip()

        if not title or not content:
            return JsonResponse({"message": "标题和内容不能为空"}, status=400)

        if reward_money <= 0:
            return JsonResponse({"message": "悬赏金额必须大于0"}, status=400)

        if task_limit <= 0:
            return JsonResponse({"message": "任务人数限制必须大于0"}, status=400)

        # 更新任务信息
        task.title = title
        task.content = content
        task.reward_money = reward_money
        task.task_limit = task_limit
        task.deadline_hours = deadline_hours
        task.contact_info = contact_info
        task.save()

        # 记录操作日志
        OperationLog.objects.create(
            operator=request.user,
            module='content',
            action='update',
            description=f'发布者更新兼职任务 {task_id}: {task.title}',
            target_type='post',
            target_id=task_id,
            ip_address=request.META.get('REMOTE_ADDR'),
            user_agent=request.META.get('HTTP_USER_AGENT', '')[:500]
        )

        return JsonResponse({
            'message': '任务信息已更新',
            'task': {
                'id': task.id,
                'title': task.title,
                'content': task.content,
                'reward_money': float(task.reward_money),
                'task_limit': task.task_limit,
                'deadline_hours': task.deadline_hours,
                'contact_info': task.contact_info
            }
        })

    except json.JSONDecodeError:
        return JsonResponse({"message": "请求格式错误"}, status=400)
    except Exception as e:
        return JsonResponse({"message": f"更新失败: {str(e)}"}, status=400)


@csrf_exempt
@login_required
@require_GET
def qa_task_assignments(request: HttpRequest, task_id: int):
    """获取任务的接单者列表（发布者专用）"""
    try:
        task = Post.objects.get(id=task_id, section='job')
    except Post.DoesNotExist:
        return JsonResponse({'message': '任务不存在'}, status=404)

    # 检查是否是任务发布者
    if task.author != request.user:
        return JsonResponse({'message': '只有任务发布者才能查看接单者列表'}, status=403)

    assignments = TaskAssignment.objects.filter(task=task).select_related('assignee').order_by('-created_at')

    result = []
    for assignment in assignments:
        result.append({
            'id': assignment.id,
            'assignee': {
                'id': assignment.assignee.id,
                'username': assignment.assignee.username,
                'name': assignment.assignee.get_full_name() or assignment.assignee.username
            },
            'status': assignment.status,
            'status_display': assignment.get_status_display(),
            'created_at': assignment.created_at.strftime('%Y-%m-%d %H:%M'),
            'can_cancel': assignment.status not in ['completed', 'cancelled']
        })

    return JsonResponse({
        'task': {
            'id': task.id,
            'title': task.title,
            'accepted_count': len([a for a in result if a['status'] == 'accepted']),
            'task_limit': task.task_limit
        },
        'assignments': result
    }, safe=False)


@csrf_exempt
@login_required
@require_GET
def qa_my_tasks(request: HttpRequest):
    """获取我的任务列表"""
    assignments = TaskAssignment.objects.filter(
        assignee=request.user
    ).select_related('task').order_by('-created_at')

    result = []
    for assignment in assignments:
        result.append({
            'id': assignment.id,
            'task': {
                'id': assignment.task.id,
                'title': assignment.task.title,
                'content': assignment.task.content,
                'reward_money': float(assignment.task.reward_money)
            },
            'status': assignment.status,
            'status_display': assignment.get_status_display(),
            'created_at': assignment.created_at.strftime('%Y-%m-%d %H:%M'),
            'completed_at': assignment.completed_at.strftime('%Y-%m-%d %H:%M') if assignment.completed_at else None,
            'reward_money': float(assignment.reward_money),
            'contact_shared': assignment.contact_shared,
            'contact_shared_at': assignment.contact_shared_at.strftime('%Y-%m-%d %H:%M') if assignment.contact_shared_at else None
        })

    return JsonResponse(result, safe=False)


@csrf_exempt
@login_required
@require_GET
def qa_my_posts(request: HttpRequest):
    """获取我的发布的任务"""
    posts = Post.objects.filter(
        author=request.user,
        section='job'
    ).order_by('-created_at')

    result = []
    for post in posts:
        # 计算已接单数量
        accepted_count = TaskAssignment.objects.filter(task=post).count()

        result.append({
            'id': post.id,
            'title': post.title,
            'content': post.content,
            'reward_money': float(post.reward_money),
            'task_limit': post.task_limit,
            'deadline_hours': post.deadline_hours,
            'contact_info': post.contact_info,
            'status': post.status,
            'accepted_count': accepted_count,
            'created_at': post.created_at.strftime('%Y-%m-%d %H:%M'),
            'can_edit': accepted_count == 0,  # 没有人接单时可以编辑
            'can_delete': accepted_count == 0  # 没有人接单时可以删除
        })

    return JsonResponse(result, safe=False)


@csrf_exempt
@login_required
@require_POST
def qa_accept_task(request: HttpRequest):
    """接单任务"""
    import json
    from django.db import transaction

    user = request.user
    profile = user.profile

    try:
        data = json.loads(request.body.decode("utf-8"))
        task_id = data.get("task_id")

        # 获取任务信息
        try:
            task = Post.objects.get(id=task_id, section='job', status__in=['pending', 'approved'])
        except Post.DoesNotExist:
            return JsonResponse({"message": "任务不存在或不可接单"}, status=404)

        # 检查用户是否已经有进行中或已完成的这个任务
        existing_active_assignment = TaskAssignment.objects.filter(
            task=task,
            assignee=user,
            status__in=['accepted', 'in_progress', 'completed']
        ).exists()
        if existing_active_assignment:
            return JsonResponse({"message": "您已经接过这个任务了"}, status=400)

        # 检查用户当前接单数量（最多3个进行中的任务）
        active_assignments_count = TaskAssignment.objects.filter(
            assignee=user,
            status__in=['in_progress']  # 只统计进行中的任务
        ).count()
        if active_assignments_count >= 3:
            return JsonResponse({"message": "您最多只能同时接3个任务，请先完成当前任务"}, status=400)

        # 计算当前已接受任务的数量
        accepted_count = TaskAssignment.objects.filter(task=task).count()
        task_limit = getattr(task, 'task_limit', 1)  # 默认任务限制为1人

        if accepted_count >= task_limit:
            return JsonResponse({"message": "任务名额已满"}, status=400)

        # 使用事务确保数据一致性
        with transaction.atomic():
            # 创建任务分配记录
            assignment = TaskAssignment.objects.create(
                task=task,
                assignee=user,
                status='accepted',  # 直接设为已接受状态
                reward_money=task.reward_money,
                contact_shared=True,  # 接单时立即推送联系方式
                contact_shared_at=timezone.now()
            )

            # 记录操作日志
            OperationLog.objects.create(
                operator=user,
                module='task',
                action='accept',
                description=f'用户接单任务 {task.id}: {task.title}',
                target_type='task_assignment',
                target_id=assignment.id,
                ip_address=request.META.get('REMOTE_ADDR'),
                user_agent=request.META.get('HTTP_USER_AGENT', '')[:500]
            )

        return JsonResponse({
            "message": "接单成功",
            "task_id": task_id,
            "assignment_id": assignment.id,
            "contact_info": task.contact_info,  # 返回发布者的联系方式
            "reward_money": float(task.reward_money)
        })

    except json.JSONDecodeError:
        return JsonResponse({"message": "请求格式错误"}, status=400)
    except Exception as e:
        return JsonResponse({"message": f"接单失败: {str(e)}"}, status=400)


@csrf_exempt
@login_required
@require_POST
def qa_complete_task(request: HttpRequest):
    """完成任务"""
    import json

    user = request.user
    profile = user.profile

    try:
        data = json.loads(request.body.decode("utf-8"))
        task_id = data.get("task_id")

        # 这里应该从数据库获取任务信息并验证，暂时返回模拟结果
        task = {
            "id": task_id,
            "accepted_by_me": True,
            "reward": 5,
            "deadline": datetime.now() + timedelta(hours=1),  # 假设还没过期
            "publisher_id": 1
        }

        if not task["accepted_by_me"]:
            return JsonResponse({"message": "您没有接此任务"}, status=403)

        if task["deadline"] < datetime.now():
            # 超时处理：扣除虚拟币
            penalty = task["reward"] // 2  # 扣除一半悬赏
            if profile.coin >= penalty:
                profile.coin -= penalty
                profile.save()
                return JsonResponse({"message": f"任务已超时，扣除{penalty}虚拟币"}, status=400)
            else:
                return JsonResponse({"message": "任务已超时，虚拟币不足以支付罚款"}, status=400)

        # 发放奖励
        profile.coin += task["reward"]
        profile.save()

        return JsonResponse({
            "message": "任务完成",
            "reward": task["reward"],
            "remaining_coin": profile.coin
        })

    except Exception as e:
        return JsonResponse({"message": f"完成失败: {str(e)}"}, status=400)


# ===============================
# 管理员API
# ===============================

@login_required
@require_GET
def admin_dashboard_api(request):
    """管理员仪表板数据API"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)

    try:
        # 基本统计数据
        total_users = User.objects.count()
        active_users = Profile.objects.filter(active_today__gt=0).count()
        total_posts = Profile.objects.aggregate(total=Sum('posts_count'))['total'] or 0
        total_coins = Profile.objects.aggregate(total=Sum('coin'))['total'] or 0

        # 用户角色分布
        user_roles = {
            'students': Profile.objects.filter(role='student').count(),
            'teachers': Profile.objects.filter(role='teacher').count(),
        }

        # 近期活跃趋势（最近7天）
        today = timezone.now().date()
        activity_trend = {
            'labels': [],
            'data': []
        }

        for i in range(6, -1, -1):
            date = today - timedelta(days=i)
            count = Profile.objects.filter(
                active_today__gt=0,
                user__date_joined__date__lte=date
            ).count()
            activity_trend['labels'].append(date.strftime('%m-%d'))
            activity_trend['data'].append(count)

        return JsonResponse({
            'total_users': total_users,
            'active_users': active_users,
            'total_posts': total_posts,
            'total_coins': total_coins,
            'user_roles': user_roles,
            'activity_trend': activity_trend
        })

    except Exception as e:
        return JsonResponse({"message": f"获取数据失败: {str(e)}"}, status=500)


@login_required
@require_GET
def admin_users_api(request):
    """管理员用户管理API"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)

    try:
        # 获取查询参数
        page = int(request.GET.get('page', 1))
        search = request.GET.get('search', '')
        role = request.GET.get('role', '')
        status_filter = request.GET.get('status', '')

        # 构建查询
        users_query = User.objects.select_related('profile').all()

        if search:
            users_query = users_query.filter(username__icontains=search)

        if role:
            users_query = users_query.filter(profile__role=role)

        if status_filter == 'active':
            users_query = users_query.filter(is_active=True)
        elif status_filter == 'inactive':
            users_query = users_query.filter(is_active=False)

        # 分页
        paginator = Paginator(users_query.order_by('-date_joined'), 20)
        users_page = paginator.get_page(page)

        # 格式化用户数据
        users_data = []
        for user in users_page:
            profile = getattr(user, 'profile', None)
            users_data.append({
                'id': user.id,
                'username': user.username,
                'email': user.email,
                'role': profile.role if profile else 'unknown',
                'is_active': user.is_active,
                'date_joined': user.date_joined.isoformat(),
                'last_login': user.last_login.isoformat() if user.last_login else None,
                'posts_count': profile.posts_count if profile else 0,
                'coin': profile.coin if profile else 0,
            })

        return JsonResponse({
            'users': users_data,
            'pagination': {
                'current_page': users_page.number,
                'total_pages': paginator.num_pages,
                'has_previous': users_page.has_previous(),
                'has_next': users_page.has_next(),
                'total_count': paginator.count
            }
        })

    except Exception as e:
        return JsonResponse({"message": f"获取用户列表失败: {str(e)}"}, status=500)


@login_required
@require_POST
def admin_toggle_user_status(request, user_id):
    """管理员切换用户状态API"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)

    try:
        user = User.objects.get(id=user_id)
        old_status = user.is_active
        user.is_active = not user.is_active
        user.save()

        # 记录操作日志
        action = 'unban' if user.is_active else 'ban'
        log_admin_operation(
            request.user, 'user', action,
            f"{'启用' if user.is_active else '禁用'}用户 {user.username}",
            'user', user_id, request
        )

        return JsonResponse({
            "message": f"用户状态已{'启用' if user.is_active else '禁用'}",
            "is_active": user.is_active
        })

    except User.DoesNotExist:
        return JsonResponse({"message": "用户不存在"}, status=404)
    except Exception as e:
        return JsonResponse({"message": f"操作失败: {str(e)}"}, status=500)


@login_required
@require_GET
def admin_content_stats_api(request):
    """管理员内容统计API"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)

    try:
        # 这里需要根据实际的模型来统计内容
        # 暂时返回示例数据，实际需要根据你的数据模型调整
        return JsonResponse({
            'dynamic_posts': 0,  # 动态帖子数
            'qa_posts': 0,       # 问答帖子数
            'lost_found_posts': 0,  # 失物招领帖子数
            'resource_posts': 0,   # 学习资料帖子数
        })

    except Exception as e:
        return JsonResponse({"message": f"获取内容统计失败: {str(e)}"}, status=500)


@login_required
@require_POST
def admin_settings_api(request):
    """管理员设置API"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)

    try:
        # 这里可以保存系统设置到数据库或配置文件
        # 暂时只返回成功响应
        settings_data = json.loads(request.body)
        # TODO: 保存设置到数据库或配置文件

        return JsonResponse({"message": "设置保存成功"})

    except Exception as e:
        return JsonResponse({"message": f"保存设置失败: {str(e)}"}, status=500)


# ===============================
# 管理员用户管理API
# ===============================

@login_required
@require_GET
def admin_user_detail_api(request, user_id):
    """管理员查看用户详情API"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)

    try:
        user = User.objects.get(id=user_id)
        profile = getattr(user, 'profile', None)

        # 获取用户的交易记录
        transactions = CoinTransaction.objects.filter(user=user)[:10]  # 最近10条

        # 获取用户的违规记录
        violations = ViolationPenalty.objects.filter(user=user)[:5]  # 最近5条处罚

        # 获取用户的举报记录
        reports_made = ViolationReport.objects.filter(reporter=user)[:5]
        reports_received = ViolationReport.objects.filter(reported_user=user)[:5]

        user_data = {
            'id': user.id,
            'username': user.username,
            'email': user.email,
            'is_active': user.is_active,
            'date_joined': user.date_joined.isoformat(),
            'last_login': user.last_login.isoformat() if user.last_login else None,
            'profile': {
                'role': profile.role if profile else None,
                'phone': profile.phone if profile else None,
                'bio': profile.bio if profile else None,
                'coin': profile.coin if profile else 0,
                'level': profile.level if profile else 1,
                'posts_count': profile.posts_count if profile else 0,
                'active_today': profile.active_today if profile else 0,
                'teacher_id': profile.teacher_id if profile else None,
                'owned_plants': json.loads(profile.owned_plants) if profile and profile.owned_plants else [],
                'owned_soil': json.loads(profile.owned_soil) if profile and profile.owned_soil else [],
            } if profile else None,
            'recent_transactions': [{
                'id': t.id,
                'amount': t.amount,
                'type': t.get_transaction_type_display(),
                'description': t.description,
                'created_at': t.created_at.isoformat(),
            } for t in transactions],
            'recent_penalties': [{
                'id': p.id,
                'type': p.get_penalty_type_display(),
                'reason': p.reason,
                'coin_amount': p.coin_amount,
                'created_at': p.created_at.isoformat(),
            } for p in violations],
            'reports_stats': {
                'made': len(reports_made),
                'received': len(reports_received),
            }
        }

        return JsonResponse({'user': user_data})

    except User.DoesNotExist:
        return JsonResponse({"message": "用户不存在"}, status=404)
    except Exception as e:
        return JsonResponse({"message": f"获取用户详情失败: {str(e)}"}, status=500)


@login_required
@require_POST
def admin_user_edit_api(request, user_id):
    """管理员编辑用户信息API"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)

    try:
        data = json.loads(request.body.decode("utf-8"))
        user = User.objects.get(id=user_id)

        # 更新基本信息
        if 'email' in data:
            user.email = data['email']
        if 'is_active' in data:
            user.is_active = data['is_active']

        user.save()

        # 更新Profile信息
        profile = getattr(user, 'profile', None)
        if profile:
            if 'phone' in data:
                profile.phone = data['phone']
            if 'bio' in data:
                profile.bio = data['bio']
            if 'role' in data:
                profile.role = data['role']
            # 支持为管理员指定上级管理员 managed_by（user id）
            if profile.role == 'admin' and 'managed_by' in data:
                try:
                    manager_id = int(data['managed_by'])
                    from django.contrib.auth.models import User as AuthUser
                    manager = AuthUser.objects.filter(id=manager_id).first()
                    profile.managed_by = manager
                except Exception:
                    # 保持原来的设置，不抛出错误
                    pass
            profile.save()

        return JsonResponse({"message": "用户信息更新成功"})

    except User.DoesNotExist:
        return JsonResponse({"message": "用户不存在"}, status=404)
    except Exception as e:
        return JsonResponse({"message": f"更新用户信息失败: {str(e)}"}, status=500)


@login_required
@require_POST
def admin_coin_adjust_api(request, user_id):
    """管理员调整用户虚拟币API"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)

    try:
        data = json.loads(request.body.decode("utf-8"))
        amount = int(data.get('amount', 0))
        reason = data.get('reason', '管理员调整')

        user = User.objects.get(id=user_id)
        profile = user.profile

        # 更新用户虚拟币
        profile.coin += amount
        if profile.coin < 0:
            profile.coin = 0
        profile.save()

        # 记录交易
        transaction_type = 'reward' if amount > 0 else 'penalty'
        CoinTransaction.objects.create(
            user=user,
            amount=amount,
            transaction_type=transaction_type,
            description=reason,
            admin_user=request.user
        )

        # 记录操作日志
        log_admin_operation(
            request.user, 'user', 'adjust',
            f"调整用户 {user.username} 虚拟币 {amount} 个，原因：{reason}",
            'user', user_id, request
        )

        return JsonResponse({
            "message": "虚拟币调整成功",
            "new_balance": profile.coin
        })

    except User.DoesNotExist:
        return JsonResponse({"message": "用户不存在"}, status=404)
    except Exception as e:
        return JsonResponse({"message": f"调整虚拟币失败: {str(e)}"}, status=500)


@login_required
@require_POST
def admin_batch_coin_reward_api(request):
    """管理员批量发放虚拟币API"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)

    try:
        data = json.loads(request.body.decode("utf-8"))
        user_ids = data.get('user_ids', [])
        amount = int(data.get('amount', 0))
        reason = data.get('reason', '批量奖励')

        if not user_ids or amount <= 0:
            return JsonResponse({"message": "参数无效"}, status=400)

        success_count = 0
        for user_id in user_ids:
            try:
                user = User.objects.get(id=user_id)
                profile = user.profile

                # 更新虚拟币
                profile.coin += amount
                profile.save()

                # 记录交易
                CoinTransaction.objects.create(
                    user=user,
                    amount=amount,
                    transaction_type='batch_reward',
                    description=reason,
                    admin_user=request.user
                )

                success_count += 1

            except Exception as e:
                continue  # 跳过失败的用户

        return JsonResponse({
            "message": f"批量奖励完成，成功发放给{success_count}个用户",
            "success_count": success_count
        })

    except Exception as e:
        return JsonResponse({"message": f"批量奖励失败: {str(e)}"}, status=500)


@login_required
@require_GET
def admin_coin_transactions_api(request):
    """管理员查看虚拟币交易记录API"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)

    try:
        # 获取查询参数
        user_id = request.GET.get('user_id')
        transaction_type = request.GET.get('type')
        page = int(request.GET.get('page', 1))

        # 构建查询
        transactions_query = CoinTransaction.objects.select_related('user', 'admin_user').all()

        if user_id:
            transactions_query = transactions_query.filter(user_id=user_id)
        if transaction_type:
            transactions_query = transactions_query.filter(transaction_type=transaction_type)

        # 分页
        paginator = Paginator(transactions_query.order_by('-created_at'), 50)
        transactions_page = paginator.get_page(page)

        # 格式化数据
        transactions_data = []
        for t in transactions_page:
            transactions_data.append({
                'id': t.id,
                'user': {
                    'id': t.user.id,
                    'username': t.user.username,
                },
                'amount': t.amount,
                'type': t.transaction_type,
                'type_display': t.get_transaction_type_display(),
                'description': t.description,
                'created_at': t.created_at.isoformat(),
                'admin_user': {
                    'id': t.admin_user.id,
                    'username': t.admin_user.username,
                } if t.admin_user else None,
            })

        return JsonResponse({
            'transactions': transactions_data,
            'pagination': {
                'current_page': transactions_page.number,
                'total_pages': paginator.num_pages,
                'has_previous': transactions_page.has_previous(),
                'has_next': transactions_page.has_next(),
                'total_count': paginator.count
            }
        })

    except Exception as e:
        return JsonResponse({"message": f"获取交易记录失败: {str(e)}"}, status=500)


@login_required
@require_GET
def admin_violation_reports_api(request):
    """管理员查看违规举报API"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)

    try:
        status = request.GET.get('status', 'pending')
        page = int(request.GET.get('page', 1))

        # 构建查询
        reports_query = ViolationReport.objects.select_related('reporter', 'reported_user', 'resolved_by').all()

        if status:
            reports_query = reports_query.filter(status=status)

        # 分页
        paginator = Paginator(reports_query.order_by('-created_at'), 20)
        reports_page = paginator.get_page(page)

        # 格式化数据
        reports_data = []
        for r in reports_page:
            reports_data.append({
                'id': r.id,
                'reporter': {
                    'id': r.reporter.id,
                    'username': r.reporter.username,
                },
                'reported_user': {
                    'id': r.reported_user.id,
                    'username': r.reported_user.username,
                },
                'violation_type': r.violation_type,
                'violation_type_display': r.get_violation_type_display(),
                'description': r.description,
                'evidence': r.evidence,
                'status': r.status,
                'status_display': r.get_status_display(),
                'created_at': r.created_at.isoformat(),
                'resolved_at': r.resolved_at.isoformat() if r.resolved_at else None,
                'resolved_by': {
                    'id': r.resolved_by.id,
                    'username': r.resolved_by.username,
                } if r.resolved_by else None,
                'resolution_note': r.resolution_note,
            })

        return JsonResponse({
            'reports': reports_data,
            'pagination': {
                'current_page': reports_page.number,
                'total_pages': paginator.num_pages,
                'has_previous': reports_page.has_previous(),
                'has_next': reports_page.has_next(),
                'total_count': paginator.count
            }
        })

    except Exception as e:
        return JsonResponse({"message": f"获取举报记录失败: {str(e)}"}, status=500)


@login_required
@require_POST
def admin_penalty_create_api(request):
    """管理员创建处罚API"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)

    try:
        data = json.loads(request.body.decode("utf-8"))
        user_id = data.get('user_id')
        penalty_type = data.get('penalty_type')
        reason = data.get('reason')
        coin_amount = int(data.get('coin_amount', 0))
        duration_days = int(data.get('duration_days', 0))
        report_id = data.get('report_id')

        user = User.objects.get(id=user_id)
        profile = user.profile

        # 创建处罚记录
        penalty = ViolationPenalty.objects.create(
            user=user,
            penalty_type=penalty_type,
            reason=reason,
            coin_amount=coin_amount,
            duration_days=duration_days,
            admin_user=request.user,
            related_report_id=report_id if report_id else None,
        )

        # 设置到期时间
        if duration_days > 0:
            penalty.expires_at = penalty.created_at + timedelta(days=duration_days)
            penalty.save()

        # 执行处罚
        if penalty_type == 'coin_deduct' and coin_amount > 0:
            profile.coin -= coin_amount
            if profile.coin < 0:
                profile.coin = 0
            profile.save()

            # 记录交易
            CoinTransaction.objects.create(
                user=user,
                amount=-coin_amount,
                transaction_type='penalty',
                description=f"违规处罚: {reason}",
                admin_user=request.user
            )

        elif penalty_type == 'ban':
            user.is_active = False
            user.save()

        # 更新相关举报状态
        if report_id:
            try:
                report = ViolationReport.objects.get(id=report_id)
                report.status = 'resolved'
                report.resolved_at = timezone.now()
                report.resolved_by = request.user
                report.resolution_note = reason
                report.save()
            except ViolationReport.DoesNotExist:
                pass

        # 记录操作日志
        penalty_type_display = penalty.get_penalty_type_display()
        log_admin_operation(
            request.user, 'violation', 'ban' if penalty_type == 'ban' else 'adjust',
            f"对用户 {user.username} 执行处罚：{penalty_type_display}，原因：{reason}",
            'violation_penalty', penalty.id, request
        )

        return JsonResponse({
            "message": "处罚执行成功",
            "penalty_id": penalty.id
        })

    except User.DoesNotExist:
        return JsonResponse({"message": "用户不存在"}, status=404)
    except Exception as e:
        return JsonResponse({"message": f"创建处罚失败: {str(e)}"}, status=500)


@login_required
@require_GET
def admin_teacher_verifications_api(request):
    """管理员查看教师认证审核API"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)

    try:
        status = request.GET.get('status', 'pending')
        page = int(request.GET.get('page', 1))

        # 构建查询
        verifications_query = TeacherVerification.objects.select_related('user', 'reviewed_by').all()

        if status:
            verifications_query = verifications_query.filter(status=status)

        # 分页
        paginator = Paginator(verifications_query.order_by('-submitted_at'), 20)
        verifications_page = paginator.get_page(page)

        # 格式化数据
        verifications_data = []
        for v in verifications_page:
            verifications_data.append({
                'id': v.id,
                'user': {
                    'id': v.user.id,
                    'username': v.user.username,
                    'email': v.user.email,
                },
                'teacher_id': v.teacher_id,
                'department': v.department,
                'position': v.position,
                'verification_documents': v.verification_documents,
                'status': v.status,
                'status_display': v.get_status_display(),
                'submitted_at': v.submitted_at.isoformat(),
                'reviewed_at': v.reviewed_at.isoformat() if v.reviewed_at else None,
                'reviewed_by': {
                    'id': v.reviewed_by.id,
                    'username': v.reviewed_by.username,
                } if v.reviewed_by else None,
                'review_notes': v.review_notes,
            })

        return JsonResponse({
            'verifications': verifications_data,
            'pagination': {
                'current_page': verifications_page.number,
                'total_pages': paginator.num_pages,
                'has_previous': verifications_page.has_previous(),
                'has_next': verifications_page.has_next(),
                'total_count': paginator.count
            }
        })

    except Exception as e:
        return JsonResponse({"message": f"获取教师认证审核失败: {str(e)}"}, status=500)


@login_required
@require_POST
def admin_teacher_verification_review_api(request, verification_id):
    """管理员审核教师认证API"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)

    try:
        data = json.loads(request.body.decode("utf-8"))
        action = data.get('action')  # 'approve', 'reject', 'needs_info'
        notes = data.get('notes', '')

        verification = TeacherVerification.objects.get(id=verification_id)

        if action == 'approve':
            verification.status = 'approved'
            # 更新用户角色为教师
            profile = verification.user.profile
            profile.role = 'teacher'
            profile.teacher_id = verification.teacher_id
            profile.save()

        elif action == 'reject':
            verification.status = 'rejected'

        elif action == 'needs_info':
            verification.status = 'needs_info'

        else:
            return JsonResponse({"message": "无效的操作"}, status=400)

        verification.reviewed_at = timezone.now()
        verification.reviewed_by = request.user
        verification.review_notes = notes
        verification.save()

        # 记录操作日志
        action_display = "通过" if action == 'approve' else "拒绝" if action == 'reject' else "要求补充信息"
        log_admin_operation(
            request.user, 'teacher', 'approve' if action == 'approve' else 'reject',
            f"教师认证审核：{action_display} {verification.user.username} 的申请",
            'teacher_verification', verification_id, request
        )

        return JsonResponse({
            "message": f"审核完成：{verification.get_status_display()}",
            "new_status": verification.status
        })

    except TeacherVerification.DoesNotExist:
        return JsonResponse({"message": "认证申请不存在"}, status=404)
    except Exception as e:
        return JsonResponse({"message": f"审核失败: {str(e)}"}, status=500)


# ===============================
# 商城管理API
# ===============================

@login_required
@require_GET
def admin_shop_products_api(request):
    """管理员获取商品列表API"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)

    try:
        # 获取查询参数
        page = int(request.GET.get('page', 1))
        search = request.GET.get('search', '')
        category = request.GET.get('category', '')
        status = request.GET.get('status', '')

        # 构建查询
        products_query = Product.objects.select_related('created_by', 'reviewed_by').all()

        if search:
            products_query = products_query.filter(name__icontains=search)

        if category:
            products_query = products_query.filter(category=category)

        if status:
            products_query = products_query.filter(status=status)

        # 分页
        paginator = Paginator(products_query.order_by('-created_at'), 12)
        products_page = paginator.get_page(page)

        # 格式化数据
        products_data = []
        for product in products_page:
            products_data.append({
                'id': product.id,
                'name': product.name,
                'description': product.description[:100] + '...' if len(product.description) > 100 else product.description,
                'price': product.price,
                'category': product.category,
                'category_display': product.get_category_display(),
                'image': product.image.url if product.image else None,
                'stock': product.stock,
                'is_featured': product.is_featured,
                'status': product.status,
                'status_display': product.get_status_display(),
                'created_by': {
                    'id': product.created_by.id,
                    'username': product.created_by.username,
                },
                'created_at': product.created_at.isoformat(),
                'reviewed_at': product.reviewed_at.isoformat() if product.reviewed_at else None,
            })

        return JsonResponse({
            'products': products_data,
            'pagination': {
                'current_page': products_page.number,
                'total_pages': paginator.num_pages,
                'has_previous': products_page.has_previous(),
                'has_next': products_page.has_next(),
                'total_count': paginator.count
            }
        })

    except Exception as e:
        return JsonResponse({"message": f"获取商品列表失败: {str(e)}"}, status=500)


@login_required
@require_POST
def admin_shop_product_create_api(request):
    """管理员创建商品API"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)

    try:
        data = json.loads(request.body.decode("utf-8"))

        product = Product.objects.create(
            name=data.get('name'),
            description=data.get('description'),
            price=int(data.get('price', 0)),
            category=data.get('category', 'other'),
            stock=int(data.get('stock', 1)),
            is_featured=data.get('is_featured', False),
            created_by=request.user,
            status='active',  # 管理员创建直接上架
            reviewed_by=request.user,
            reviewed_at=timezone.now(),
            review_notes='管理员创建'
        )

        return JsonResponse({
            "message": "商品创建成功",
            "product_id": product.id
        })

    except Exception as e:
        return JsonResponse({"message": f"创建商品失败: {str(e)}"}, status=500)


@login_required
@require_POST
def admin_shop_product_update_api(request, product_id):
    """管理员更新商品API"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)

    try:
        data = json.loads(request.body.decode("utf-8"))
        product = Product.objects.get(id=product_id)

        # 更新字段
        for field in ['name', 'description', 'price', 'category', 'stock', 'is_featured', 'status']:
            if field in data:
                setattr(product, field, data[field])

        product.save()

        # 记录操作日志
        log_admin_operation(
            request.user, 'shop', 'update',
            f"更新商品：{product.name}",
            'product', product_id, request
        )

        return JsonResponse({"message": "商品更新成功"})

    except Product.DoesNotExist:
        return JsonResponse({"message": "商品不存在"}, status=404)
    except Exception as e:
        return JsonResponse({"message": f"更新商品失败: {str(e)}"}, status=500)


@login_required
@require_POST
def admin_shop_product_delete_api(request, product_id):
    """管理员删除商品API"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)

    try:
        product = Product.objects.get(id=product_id)
        product_name = product.name
        product.delete()

        # 记录操作日志
        log_admin_operation(
            request.user, 'shop', 'delete',
            f"删除商品：{product_name}",
            target_type='product', request=request
        )

        return JsonResponse({"message": "商品删除成功"})

    except Product.DoesNotExist:
        return JsonResponse({"message": "商品不存在"}, status=404)
    except Exception as e:
        return JsonResponse({"message": f"删除商品失败: {str(e)}"}, status=500)


@login_required
@require_GET
def admin_shop_orders_api(request):
    """管理员获取订单列表API"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)

    try:
        # 获取查询参数
        page = int(request.GET.get('page', 1))
        status = request.GET.get('status', '')
        search = request.GET.get('search', '')

        # 构建查询
        orders_query = Order.objects.select_related('buyer', 'product', 'processed_by').all()

        if status:
            orders_query = orders_query.filter(status=status)

        if search:
            orders_query = orders_query.filter(
                models.Q(order_number__icontains=search) |
                models.Q(buyer__username__icontains=search)
            )

        # 分页
        paginator = Paginator(orders_query.order_by('-created_at'), 20)
        orders_page = paginator.get_page(page)

        # 格式化数据
        orders_data = []
        for order in orders_page:
            orders_data.append({
                'id': order.id,
                'order_number': order.order_number,
                'buyer': {
                    'id': order.buyer.id,
                    'username': order.buyer.username,
                },
                'product': {
                    'id': order.product.id,
                    'name': order.product.name,
                    'price': order.product.price,
                },
                'quantity': order.quantity,
                'total_price': order.total_price,
                'status': order.status,
                'status_display': order.get_status_display(),
                'contact_info': order.contact_info,
                'delivery_address': order.delivery_address,
                'notes': order.notes,
                'created_at': order.created_at.isoformat(),
                'processed_at': order.processed_at.isoformat() if order.processed_at else None,
                'processed_by': {
                    'id': order.processed_by.id,
                    'username': order.processed_by.username,
                } if order.processed_by else None,
                'processing_notes': order.processing_notes,
            })

        return JsonResponse({
            'orders': orders_data,
            'pagination': {
                'current_page': orders_page.number,
                'total_pages': paginator.num_pages,
                'has_previous': orders_page.has_previous(),
                'has_next': orders_page.has_next(),
                'total_count': paginator.count
            }
        })

    except Exception as e:
        return JsonResponse({"message": f"获取订单列表失败: {str(e)}"}, status=500)


@login_required
@require_POST
def admin_shop_order_process_api(request, order_id):
    """管理员处理订单API"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)

    try:
        data = json.loads(request.body.decode("utf-8"))
        action = data.get('action')  # 'complete', 'cancel', 'refund'
        notes = data.get('notes', '')

        order = Order.objects.get(id=order_id)

        if action == 'complete':
            order.status = 'completed'
            # 可以在这里添加发货逻辑
        elif action == 'cancel':
            order.status = 'cancelled'
            # 退还虚拟币
            buyer_profile = order.buyer.profile
            buyer_profile.coin += order.total_price
            buyer_profile.save()

            CoinTransaction.objects.create(
                user=order.buyer,
                amount=order.total_price,
                transaction_type='refund',
                description=f'订单{order.order_number}退款',
                admin_user=request.user
            )
        elif action == 'refund':
            order.status = 'refunded'
            # 退还虚拟币
            buyer_profile = order.buyer.profile
            buyer_profile.coin += order.total_price
            buyer_profile.save()

            CoinTransaction.objects.create(
                user=order.buyer,
                amount=order.total_price,
                transaction_type='refund',
                description=f'订单{order.order_number}退款',
                admin_user=request.user
            )

        order.processed_by = request.user
        order.processed_at = timezone.now()
        order.processing_notes = notes
        order.save()

        # 记录操作日志
        action_display = "完成" if action == 'complete' else "取消" if action == 'cancel' else "退款"
        log_admin_operation(
            request.user, 'shop', 'update',
            f"订单处理：{action_display}订单 {order.order_number}",
            'order', order_id, request
        )

        return JsonResponse({
            "message": f"订单已{order.get_status_display()}",
            "new_status": order.status
        })

    except Order.DoesNotExist:
        return JsonResponse({"message": "订单不存在"}, status=404)
    except Exception as e:
        return JsonResponse({"message": f"处理订单失败: {str(e)}"}, status=500)


# ===============================
# 内容审核API
# ===============================

@login_required
@require_GET
def admin_content_pending_api(request):
    """管理员获取待审核内容API"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)

    try:
        page = int(request.GET.get('page', 1))
        content_type = request.GET.get('type', 'all')  # 'all', 'posts', 'comments', 'products'

        # 获取待审核内容
        pending_data = []

        if content_type in ['all', 'posts']:
            # 待审核帖子
            posts = Post.objects.filter(status='pending').select_related('author')[:10]
            for post in posts:
                pending_data.append({
                    'id': post.id,
                    'type': 'post',
                    'type_display': '帖子',
                    'title': post.title,
                    'content': post.content[:100] + '...' if len(post.content) > 100 else post.content,
                    'author': {
                        'id': post.author.id,
                        'username': post.author.username,
                    },
                    'section': post.section,
                    'section_display': post.get_section_display(),
                    'created_at': post.created_at.isoformat(),
                })

        if content_type in ['all', 'comments']:
            # 待审核评论
            comments = Comment.objects.filter(status='pending').select_related('author', 'post')[:10]
            for comment in comments:
                pending_data.append({
                    'id': comment.id,
                    'type': 'comment',
                    'type_display': '评论',
                    'title': comment.post.title,
                    'content': comment.content[:100] + '...' if len(comment.content) > 100 else comment.content,
                    'author': {
                        'id': comment.author.id,
                        'username': comment.author.username,
                    },
                    'section': 'comment',
                    'section_display': '评论',
                    'created_at': comment.created_at.isoformat(),
                })

        if content_type in ['all', 'products']:
            # 待审核商品
            products = Product.objects.filter(status='pending').select_related('created_by')[:10]
            for product in products:
                pending_data.append({
                    'id': product.id,
                    'type': 'product',
                    'type_display': '商品',
                    'title': product.name,
                    'content': product.description[:100] + '...' if len(product.description) > 100 else product.description,
                    'author': {
                        'id': product.created_by.id,
                        'username': product.created_by.username,
                    },
                    'section': 'shop',
                    'section_display': '商城',
                    'created_at': product.created_at.isoformat(),
                })

        # 按时间排序
        pending_data.sort(key=lambda x: x['created_at'], reverse=True)

        # 分页
        paginator = Paginator(pending_data, 20)
        page_obj = paginator.get_page(page)

        return JsonResponse({
            'pending_content': list(page_obj),
            'pagination': {
                'current_page': page_obj.number,
                'total_pages': paginator.num_pages,
                'has_previous': page_obj.has_previous(),
                'has_next': page_obj.has_next(),
                'total_count': paginator.count
            }
        })

    except Exception as e:
        return JsonResponse({"message": f"获取待审核内容失败: {str(e)}"}, status=500)


@login_required
@require_POST
def admin_content_review_api(request):
    """管理员审核内容API"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)

    try:
        data = json.loads(request.body.decode("utf-8"))
        content_type = data.get('content_type')  # 'post', 'comment', 'product'
        content_id = data.get('content_id')
        action = data.get('action')  # 'approve', 'reject'
        reason = data.get('reason', '')
        violation_type = data.get('violation_type', '')

        # 根据内容类型处理审核
        if content_type == 'post':
            content_obj = Post.objects.get(id=content_id)
            content_title = content_obj.title
            content_author = content_obj.author
        elif content_type == 'comment':
            content_obj = Comment.objects.get(id=content_id)
            content_title = f"评论：{content_obj.post.title}"
            content_author = content_obj.author
        elif content_type == 'product':
            content_obj = Product.objects.get(id=content_id)
            content_title = content_obj.name
            content_author = content_obj.created_by
        else:
            return JsonResponse({"message": "无效的内容类型"}, status=400)

        if action == 'approve':
            content_obj.status = 'approved'
            content_obj.review_notes = reason
        elif action == 'reject':
            content_obj.status = 'rejected'
            content_obj.review_notes = reason
            if content_type == 'post':
                # 删除违规帖子时退还虚拟币
                if hasattr(content_obj, 'reward_coins') and content_obj.reward_coins > 0:
                    content_author.profile.coin += content_obj.reward_coins
                    content_author.profile.save()

                    CoinTransaction.objects.create(
                        user=content_author,
                        amount=content_obj.reward_coins,
                        transaction_type='refund',
                        description=f'帖子"{content_obj.title}"被驳回，退还悬赏金',
                        admin_user=request.user
                    )
        else:
            return JsonResponse({"message": "无效的操作"}, status=400)

        content_obj.reviewed_by = request.user
        content_obj.reviewed_at = timezone.now()
        content_obj.save()

        # 创建审核记录
        audit_record = ContentAuditRecord.objects.create(
            content_type=content_type,
            content_id=content_id,
            content_title=content_title,
            content_author=content_author,
            action=action,
            reason=reason,
            violation_type=violation_type,
            auditor=request.user
        )

        # 记录操作日志
        action_display = "通过" if action == 'approve' else "驳回"
        log_admin_operation(
            request.user, 'content', 'approve' if action == 'approve' else 'reject',
            f"内容审核：{action_display} {content_type} '{content_title}'",
            'content_audit_record', audit_record.id, request
        )

        return JsonResponse({
            "message": f"内容审核{ '通过' if action == 'approve' else '驳回' }成功",
            "new_status": content_obj.status
        })

    except (Post.DoesNotExist, Comment.DoesNotExist, Product.DoesNotExist):
        return JsonResponse({"message": "内容不存在"}, status=404)
    except Exception as e:
        return JsonResponse({"message": f"审核失败: {str(e)}"}, status=500)


@login_required
@require_GET
def admin_content_audit_records_api(request):
    """管理员获取审核记录API"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)

    try:
        page = int(request.GET.get('page', 1))
        auditor_id = request.GET.get('auditor')
        content_type = request.GET.get('type')
        date_filter = request.GET.get('date')

        # 构建查询
        records_query = ContentAuditRecord.objects.select_related('auditor', 'content_author').all()

        if auditor_id:
            records_query = records_query.filter(auditor_id=auditor_id)

        if content_type:
            records_query = records_query.filter(content_type=content_type)

        if date_filter:
            records_query = records_query.filter(audited_at__date=date_filter)

        # 分页
        paginator = Paginator(records_query.order_by('-audited_at'), 20)
        records_page = paginator.get_page(page)

        # 格式化数据
        records_data = []
        for record in records_page:
            records_data.append({
                'id': record.id,
                'content_type': record.content_type,
                'content_type_display': record.get_content_type_display(),
                'content_id': record.content_id,
                'content_title': record.content_title,
                'content_author': {
                    'id': record.content_author.id,
                    'username': record.content_author.username,
                },
                'action': record.action,
                'action_display': record.get_action_display(),
                'reason': record.reason,
                'violation_type': record.violation_type,
                'auditor': {
                    'id': record.auditor.id,
                    'username': record.auditor.username,
                },
                'audited_at': record.audited_at.isoformat(),
            })

        return JsonResponse({
            'audit_records': records_data,
            'pagination': {
                'current_page': records_page.number,
                'total_pages': paginator.num_pages,
                'has_previous': records_page.has_previous(),
                'has_next': records_page.has_next(),
                'total_count': paginator.count
            }
        })

    except Exception as e:
        return JsonResponse({"message": f"获取审核记录失败: {str(e)}"}, status=500)


# ===============================
# 敏感词管理API
# ===============================

@login_required
@require_GET
def admin_sensitive_words_api(request):
    """管理员获取敏感词列表API"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)

    try:
        page = int(request.GET.get('page', 1))
        search = request.GET.get('search', '')
        category = request.GET.get('category', '')
        is_active = request.GET.get('active', '')

        # 构建查询
        words_query = SensitiveWord.objects.select_related('created_by').all()

        if search:
            words_query = words_query.filter(word__icontains=search)

        if category:
            words_query = words_query.filter(category=category)

        if is_active:
            words_query = words_query.filter(is_active=is_active.lower() == 'true')

        # 分页
        paginator = Paginator(words_query.order_by('-created_at'), 20)
        words_page = paginator.get_page(page)

        # 格式化数据
        words_data = []
        for word in words_page:
            words_data.append({
                'id': word.id,
                'word': word.word,
                'category': word.category,
                'category_display': word.get_category_display(),
                'level': word.level,
                'level_display': word.get_level_display(),
                'description': word.description,
                'is_active': word.is_active,
                'trigger_count': word.trigger_count,
                'last_triggered': word.last_triggered.isoformat() if word.last_triggered else None,
                'created_by': {
                    'id': word.created_by.id,
                    'username': word.created_by.username,
                },
                'created_at': word.created_at.isoformat(),
            })

        return JsonResponse({
            'sensitive_words': words_data,
            'pagination': {
                'current_page': words_page.number,
                'total_pages': paginator.num_pages,
                'has_previous': words_page.has_previous(),
                'has_next': words_page.has_next(),
                'total_count': paginator.count
            }
        })

    except Exception as e:
        return JsonResponse({"message": f"获取敏感词列表失败: {str(e)}"}, status=500)


@login_required
@require_POST
def admin_sensitive_word_create_api(request):
    """管理员创建敏感词API"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)

    try:
        data = json.loads(request.body.decode("utf-8"))

        word = SensitiveWord.objects.create(
            word=data.get('word'),
            category=data.get('category', 'other'),
            level=data.get('level', 'medium'),
            description=data.get('description', ''),
            created_by=request.user
        )

        return JsonResponse({
            "message": "敏感词添加成功",
            "word_id": word.id
        })

    except Exception as e:
        return JsonResponse({"message": f"添加敏感词失败: {str(e)}"}, status=500)


@login_required
@require_POST
def admin_sensitive_word_update_api(request, word_id):
    """管理员更新敏感词API"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)

    try:
        data = json.loads(request.body.decode("utf-8"))
        word = SensitiveWord.objects.get(id=word_id)

        # 更新字段
        for field in ['word', 'category', 'level', 'description', 'is_active']:
            if field in data:
                setattr(word, field, data[field])

        word.save()

        # 记录操作日志
        log_admin_operation(
            request.user, 'system', 'update',
            f"更新敏感词：{word.word}",
            'sensitive_word', word_id, request
        )

        return JsonResponse({"message": "敏感词更新成功"})

    except SensitiveWord.DoesNotExist:
        return JsonResponse({"message": "敏感词不存在"}, status=404)
    except Exception as e:
        return JsonResponse({"message": f"更新敏感词失败: {str(e)}"}, status=500)


@login_required
@require_POST
def admin_sensitive_word_delete_api(request, word_id):
    """管理员删除敏感词API"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)

    try:
        word = SensitiveWord.objects.get(id=word_id)
        word.delete()

        return JsonResponse({"message": "敏感词删除成功"})

    except SensitiveWord.DoesNotExist:
        return JsonResponse({"message": "敏感词不存在"}, status=404)
    except Exception as e:
        return JsonResponse({"message": f"删除敏感词失败: {str(e)}"}, status=500)


@csrf_exempt
def get_sensitive_words_api(request):
    """获取敏感词列表API（前端检查用）"""
    try:
        # 只获取活跃的敏感词
        words = SensitiveWord.objects.filter(is_active=True).values_list('word', flat=True)
        return JsonResponse({"words": list(words)}, safe=False)
    except Exception as e:
        return JsonResponse({"message": f"获取敏感词失败: {str(e)}"}, status=500)


# ===============================
# 操作日志API
# ===============================

@login_required
@require_GET
def admin_operation_logs_api(request):
    """管理员获取操作日志API"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)

    try:
        page = int(request.GET.get('page', 1))
        operator_id = request.GET.get('operator')
        module = request.GET.get('module')
        action = request.GET.get('action')
        date_filter = request.GET.get('date')

        # 构建查询
        logs_query = OperationLog.objects.select_related('operator').all()

        if operator_id:
            logs_query = logs_query.filter(operator_id=operator_id)

        if module:
            logs_query = logs_query.filter(module=module)

        if action:
            logs_query = logs_query.filter(action=action)

        if date_filter:
            logs_query = logs_query.filter(created_at__date=date_filter)

        # 分页
        paginator = Paginator(logs_query.order_by('-created_at'), 30)
        logs_page = paginator.get_page(page)

        # 格式化数据
        logs_data = []
        for log in logs_page:
            logs_data.append({
                'id': log.id,
                'operator': {
                    'id': log.operator.id,
                    'username': log.operator.username,
                },
                'module': log.module,
                'module_display': log.get_module_display(),
                'action': log.action,
                'action_display': log.get_action_display(),
                'description': log.description,
                'target_type': log.target_type,
                'target_id': log.target_id,
                'ip_address': log.ip_address,
                'created_at': log.created_at.isoformat(),
            })

        return JsonResponse({
            'operation_logs': logs_data,
            'pagination': {
                'current_page': logs_page.number,
                'total_pages': paginator.num_pages,
                'has_previous': logs_page.has_previous(),
                'has_next': logs_page.has_next(),
                'total_count': paginator.count
            }
        })

    except Exception as e:
        return JsonResponse({"message": f"获取操作日志失败: {str(e)}"}, status=500)


def log_admin_operation(user, module, action, description, target_type=None, target_id=None, request=None):
    """记录管理员操作日志的辅助函数"""
    try:
        ip_address = request.META.get('REMOTE_ADDR') if request else None
        user_agent = request.META.get('HTTP_USER_AGENT') if request else None

        OperationLog.objects.create(
            operator=user,
            module=module,
            action=action,
            description=description,
            target_type=target_type,
            target_id=target_id,
            ip_address=ip_address,
            user_agent=user_agent[:500] if user_agent else None  # 限制长度
        )
    except Exception as e:
        # 日志记录失败不影响正常业务
        print(f"记录操作日志失败: {str(e)}")
        pass


# ===============================
# 关注功能API
# ===============================

@csrf_exempt
@login_required
@require_POST
def follow_user(request: HttpRequest, user_id: int):
    """关注用户"""
    try:
        target_user = User.objects.get(id=user_id)

        # 不能关注自己
        if request.user.id == user_id:
            return JsonResponse({'message': '不能关注自己'}, status=400)

        # 检查是否已经关注
        existing_follow = UserFollow.objects.filter(follower=request.user, followed=target_user).exists()
        if existing_follow:
            return JsonResponse({'message': '已经关注过了'}, status=400)

        # 创建关注关系
        follow = UserFollow.objects.create(follower=request.user, followed=target_user)

        # 记录操作日志
        OperationLog.objects.create(
            operator=request.user,
            module='user',
            action='create',
            description=f'关注用户 {target_user.username}',
            target_type='user',
            target_id=target_user.id,
            ip_address=request.META.get('REMOTE_ADDR'),
            user_agent=request.META.get('HTTP_USER_AGENT', '')[:500]
        )

        return JsonResponse({
            'message': '关注成功',
            'follow_id': follow.id,
            'followed_user': target_user.username
        })

    except User.DoesNotExist:
        return JsonResponse({'message': '用户不存在'}, status=404)
    except Exception as e:
        return JsonResponse({'message': f'关注失败: {str(e)}'}, status=500)


@csrf_exempt
@login_required
@require_POST
def unfollow_user(request: HttpRequest, user_id: int):
    """取消关注用户"""
    try:
        target_user = User.objects.get(id=user_id)

        # 查找关注关系
        follow = UserFollow.objects.filter(follower=request.user, followed=target_user).first()
        if not follow:
            return JsonResponse({'message': '还未关注此用户'}, status=400)

        # 删除关注关系
        follow.delete()

        # 记录操作日志
        OperationLog.objects.create(
            operator=request.user,
            module='user',
            action='delete',
            description=f'取消关注用户 {target_user.username}',
            target_type='user',
            target_id=target_user.id,
            ip_address=request.META.get('REMOTE_ADDR'),
            user_agent=request.META.get('HTTP_USER_AGENT', '')[:500]
        )

        return JsonResponse({
            'message': '取消关注成功',
            'unfollowed_user': target_user.username
        })

    except User.DoesNotExist:
        return JsonResponse({'message': '用户不存在'}, status=404)
    except Exception as e:
        return JsonResponse({'message': f'取消关注失败: {str(e)}'}, status=500)


@csrf_exempt
@login_required
@require_GET
def follow_status(request: HttpRequest, user_id: int):
    """获取关注状态"""
    try:
        target_user = User.objects.get(id=user_id)

        # 检查是否关注
        is_following = UserFollow.objects.filter(follower=request.user, followed=target_user).exists()

        # 获取关注数和粉丝数
        following_count = UserFollow.objects.filter(follower=target_user).count()
        followers_count = UserFollow.objects.filter(followed=target_user).count()

        return JsonResponse({
            'is_following': is_following,
            'following_count': following_count,
            'followers_count': followers_count,
            'target_user': target_user.username
        })

    except User.DoesNotExist:
        return JsonResponse({'message': '用户不存在'}, status=404)
    except Exception as e:
        return JsonResponse({'message': f'获取关注状态失败: {str(e)}'}, status=500)


@csrf_exempt
@login_required
@require_GET
def following_list(request: HttpRequest):
    """获取我的关注列表"""
    try:
        following = UserFollow.objects.filter(follower=request.user).select_related('followed').order_by('-created_at')

        result = []
        for follow in following:
            result.append({
                'user_id': follow.followed.id,
                'username': follow.followed.username,
                'full_name': follow.followed.get_full_name() or follow.followed.username,
                'avatar': getattr(follow.followed.profile, 'avatar', None) and request.build_absolute_uri('/media/' + follow.followed.profile.avatar.name) or '',
                'role': follow.followed.profile.role,
                'followed_at': follow.created_at.strftime('%Y-%m-%d %H:%M')
            })

        return JsonResponse(result, safe=False)

    except Exception as e:
        return JsonResponse({'message': f'获取关注列表失败: {str(e)}'}, status=500)


@csrf_exempt
@login_required
@require_GET
def followers_list(request: HttpRequest):
    """获取我的粉丝列表"""
    try:
        followers = UserFollow.objects.filter(followed=request.user).select_related('follower').order_by('-created_at')

        result = []
        for follow in followers:
            result.append({
                'user_id': follow.follower.id,
                'username': follow.follower.username,
                'full_name': follow.follower.get_full_name() or follow.follower.username,
                'avatar': getattr(follow.follower.profile, 'avatar', None) and request.build_absolute_uri('/media/' + follow.follower.profile.avatar.name) or '',
                'role': follow.follower.profile.role,
                'followed_at': follow.created_at.strftime('%Y-%m-%d %H:%M')
            })

        return JsonResponse(result, safe=False)

    except Exception as e:
        return JsonResponse({'message': f'获取粉丝列表失败: {str(e)}'}, status=500)
