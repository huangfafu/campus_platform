import json
import os
import time
from functools import wraps
from datetime import datetime, timedelta
from urllib.parse import quote

from django.contrib.auth import authenticate, login
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse, HttpRequest
from django.shortcuts import render, get_object_or_404
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST, require_GET, require_http_methods
from django.conf import settings
from django.core.paginator import Paginator
from django.db import models, transaction
from django.db.models import Sum, F, Q
from django.utils import timezone

from django.contrib.auth.models import User


def admin_api_must_login(view_func):
    """管理员 JSON API：未登录返回 401 JSON，避免 fetch 跟随登录页 HTML 导致误判成功或 JSON 解析失败。"""

    @wraps(view_func)
    def _wrapped(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return JsonResponse({"message": "请先登录"}, status=401)
        return view_func(request, *args, **kwargs)

    return _wrapped


from .models import (
    Profile, CoinTransaction, ViolationReport, ViolationPenalty, TeacherVerification,
    Product, Order, Post, Comment, PostLike, CommentLike, UserFollow, ContentAuditRecord, SensitiveWord, OperationLog,
    Answer, AnswerLike, TaskAssignment, Notification, LostFound, LearningResource, ResourceDownload, ResourceRating, ResourceReport,
    Department, Course, SystemSettings,
    ResourceLike, ResourceDislike, ResourceFavorite,
    FleaMarketItem, FleaMarketFavorite, FleaMarketOrder, FleaMarketReview, FleaMarketReport, SoilArea, AdoptionPlant, PlantStoryLike,
    PlantStoryFavorite, PlantStoryComment,
    WarehouseItem, CampusMap, SystemSettings
)


def edit_soil_story_page(request: HttpRequest, area_id):
    """编辑绿植故事页面（传递 area_id 给模板）"""
    return render(request, "edit_soil_story.html", {"area_id": area_id})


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
    student_id = data.get("student_id", "").strip() if role == "student" else None

    # 验证输入
    if not username or not email or not password:
        return JsonResponse({"message": "请填写完整信息"}, status=400)

    if role == "student" and not student_id:
        return JsonResponse({"message": "学生必须填写学号"}, status=400)
    
    # 学生学号只能包含数字
    if role == "student" and student_id and not student_id.isdigit():
        return JsonResponse({"message": "学号只能包含数字"}, status=400)

    if role == "teacher" and not teacher_id:
        return JsonResponse({"message": "教师必须填写教师编号"}, status=400)

    if role not in ['student', 'teacher']:
        return JsonResponse({"message": "无效的用户角色"}, status=400)

    if SystemSettings.get_bool("maintenance_mode", False):
        return JsonResponse({"message": "系统维护中，暂停止新用户注册"}, status=503)

    min_len = max(1, min(SystemSettings.get_int("min_password_length", 8), 128))
    if len(password) < min_len:
        return JsonResponse({"message": f"密码长度至少{min_len}位"}, status=400)

    # 检查用户名是否已存在
    if User.objects.filter(username=username).exists():
        return JsonResponse({"message": "用户名已存在"}, status=400)

    # 检查邮箱是否已存在
    if User.objects.filter(email=email).exists():
        return JsonResponse({"message": "邮箱已被注册"}, status=400)

    # 检查教师编号是否已存在（仅教师）
    if role == "teacher" and Profile.objects.filter(teacher_id=teacher_id).exists():
        return JsonResponse({"message": "教师编号已被使用"}, status=400)
    
    # 检查学号是否已存在（仅学生）
    if role == "student" and student_id and Profile.objects.filter(student_id=student_id).exists():
        return JsonResponse({"message": "学号已被注册"}, status=400)

    try:
        # 教师需管理员在「教师认证」中通过后方可登录，注册后账号为未激活
        is_active = role != "teacher"
        user = User.objects.create_user(
            username=username,
            email=email,
            password=password,
            is_active=is_active,
        )

# 创建用户资料 - 从系统设置读取初始虚拟币
        initial_coin = SystemSettings.get_int('user_initial_coin', 100)
        try:
            if role == 'student':
                setting = SystemSettings.objects.filter(key='student_initial_coin').first()
                if setting:
                    initial_coin = setting.get_int()
            else:
                setting = SystemSettings.objects.filter(key='teacher_initial_coin').first()
                if setting:
                    initial_coin = setting.get_int()
        except Exception:
            pass  # 使用默认值
        
        Profile.objects.create(
            user=user,
            role=role,
            teacher_id=teacher_id if role == 'teacher' else None,
            student_id=student_id if role == 'student' else None,
            coin=initial_coin,
        )

        if role == "teacher":
            TeacherVerification.objects.create(
                user=user,
                teacher_id=teacher_id,
                department="注册待审核",
                position="注册待审核",
                verification_documents="",
                status="pending",
            )

        msg = (
            "注册成功，请等待管理员在后台「教师认证」中审核，通过后即可使用职工号登录"
            if role == "teacher"
            else "注册成功"
        )
        return JsonResponse({"message": msg, "role": role})

    except Exception as e:
        return JsonResponse({"message": f"注册失败: {str(e)}"}, status=500)


@csrf_exempt  # 前期开发方便，后续可以改为使用正确的 CSRF
@require_POST
def login_api(request: HttpRequest):
    try:
        data = json.loads(request.body.decode("utf-8"))
    except json.JSONDecodeError as e:
        print(f"[Login] JSON解析错误: {e}")
        return JsonResponse({"message": "请求格式错误"}, status=400)

    username = data.get("username", "").strip() if data.get("username") else ""
    password = data.get("password", "") if data.get("password") else ""
    role = data.get("role", "") if data.get("role") else ""

    print(f"[Login] 尝试登录: username={username}, role={role}")

    if not username or not password or not role:
        print(f"[Login] 字段验证失败: username={bool(username)}, password={bool(password)}, role={bool(role)}")
        return JsonResponse({"message": "请填写完整信息"}, status=400)

    # 教师必须使用 Profile.teacher_id（职工号）登录，不可用昵称/用户名
    print(f"[Login] 开始验证用户凭据...")
    if role == "teacher":
        profile = (
            Profile.objects.filter(teacher_id=username, role="teacher")
            .select_related("user")
            .first()
        )
        if not profile:
            print(f"[Login] 职工号不存在或非教师: {username}")
            return JsonResponse({"message": "职工号不存在，请使用注册时填写的教师编号登录"}, status=400)
        user = profile.user
    elif role == "student":
        # 学生必须使用 Profile.student_id（学号）登录
        profile = (
            Profile.objects.filter(student_id=username, role="student")
            .select_related("user")
            .first()
        )
        if not profile:
            print(f"[Login] 学号不存在或非学生: {username}")
            return JsonResponse({"message": "学号不存在，请使用注册时填写的学号登录"}, status=400)
        user = profile.user
    else:
        user = User.objects.filter(username=username).first()

    if user is None or not user.check_password(password):
        print(f"[Login] 账号或密码错误")
        return JsonResponse({"message": "账号或密码错误"}, status=400)

    try:
        profile = user.profile
        print(f"[Login] 用户Profile: role={profile.role}")
    except Profile.DoesNotExist:
        print(f"[Login] Profile不存在")
        return JsonResponse({"message": "账号未配置角色，请联系管理员"}, status=403)

    if profile.role != role:
        print(f"[Login] 角色不匹配: expected={role}, actual={profile.role}")
        return JsonResponse({"message": "身份选择与账号角色不匹配"}, status=403)

    # 教师认证：新注册教师有 TeacherVerification 记录，须审核通过；历史教师无记录则仍按 is_active 判断
    if profile.role == "teacher":
        try:
            tv = user.teacher_verification
        except TeacherVerification.DoesNotExist:
            tv = None
        if tv:
            if tv.status == "pending":
                return JsonResponse(
                    {"message": "教师账号正在审核中，管理员通过后方可登录"},
                    status=403,
                )
            if tv.status == "rejected":
                return JsonResponse(
                    {"message": "教师认证未通过，请联系管理员"},
                    status=403,
                )
            if tv.status == "needs_info":
                return JsonResponse(
                    {"message": "请按管理员要求补充资料后等待审核"},
                    status=403,
                )
            if tv.status != "approved":
                return JsonResponse({"message": "教师账号暂不可用，请联系管理员"}, status=403)

    if not user.is_active:
        print(f"[Login] 用户已被禁用或未激活: {username}")
        return JsonResponse({"message": "账号已被禁用或未激活，请联系管理员"}, status=403)

    if SystemSettings.get_bool("maintenance_mode", False) and not user.is_staff:
        return JsonResponse({"message": "系统维护中，请稍后再试（管理员仍可登录）"}, status=503)

    print(f"[Login] 登录成功，准备重定向")
    login(request, user)

    # 每日登录奖励（自动发放，不重复）+ 重置今日活跃数
    try:
        today = timezone.localdate()
        profile = user.profile  # 重新获取确保是最新的

        # 重置昨日的今日活跃数（仅在跨天时重置）
        if profile.last_login_reward_date and profile.last_login_reward_date != today:
            # 昨天有活跃记录，今天登录时重置 active_today
            profile.active_today = 0
            print(f"[Login] 重置昨日活跃数: 用户={user.username}")

        # 检查今天是否已发放过登录奖励
        if profile.last_login_reward_date != today:
            daily_reward = SystemSettings.get_int('daily_login_reward', 10)
            if daily_reward > 0:
                profile.coin += daily_reward
                profile.last_login_reward_date = today
                profile.save()
                print(f"[Login] 发放每日登录奖励: {daily_reward} 虚拟币")
        else:
            profile.save()  # 保存重置的 active_today
    except Exception as e:
        print(f"[Login] 每日登录奖励发放失败: {e}")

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

    # 计算当前用户分享到绿植故事墙的故事数量（含 owned_plants 与 SoilArea）
    import json
    shared_stories_count = 0
    try:
        # 1) 旧数据：profile.owned_plants 中已分享且有故事内容的
        try:
            plants = json.loads(profile.owned_plants or "[]")
        except (json.JSONDecodeError, TypeError):
            plants = []
        for plant in plants:
            story = plant.get("story")
            if not story or not str(story).strip():
                continue
            is_shared = plant.get("is_shared", False)
            if is_shared is True or is_shared == "true" or is_shared == "1":
                shared_stories_count += 1
        # 2) SoilArea：当前用户已种植且 is_shared=True 且有故事内容的
        soil_shared = SoilArea.objects.filter(
            planted_by=user, is_shared=True
        ).exclude(story_content__isnull=True).exclude(story_content="").count()
        shared_stories_count += soil_shared
    except Exception:
        shared_stories_count = 0

    # 已命名树木数（地图 SoilArea 中当前用户且已命名）
    total_trees = SoilArea.objects.filter(
        planted_by=user, is_active=True
    ).exclude(tree_name__isnull=True).exclude(tree_name="").count()
    # 认养绿植数
    total_adopted = AdoptionPlant.objects.filter(adopted_by=user).count()

    response = JsonResponse({
        "id": user.id,
        "username": user.username,
        "name": user.get_full_name() or user.username,
        "student_id": (profile.student_id or "").strip() if profile.role == "student" else "",
        "teacher_id": (profile.teacher_id or "").strip() if profile.role == "teacher" else "",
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
        "total_stories": shared_stories_count,
        "total_trees": total_trees,
        "total_adopted": total_adopted,
    })
    
    # 禁用缓存，确保故事墙统计实时更新
    response['Cache-Control'] = 'no-cache, no-store, must-revalidate, private'
    response['Pragma'] = 'no-cache'
    response['Expires'] = '0'
    return response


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
@login_required
@require_POST
def upload_plant_image_api(request: HttpRequest):
    """上传绿植图片"""
    import os
    from django.conf import settings
    
    user = request.user
    profile = user.profile

    if "image" not in request.FILES:
        return JsonResponse({"message": "请选择图片文件"}, status=400)

    image_file = request.FILES["image"]

    # 验证文件类型
    allowed_types = ["image/jpeg", "image/png", "image/gif", "image/webp"]
    if image_file.content_type not in allowed_types:
        return JsonResponse({"message": "只支持 JPEG、PNG、GIF、WebP 格式的图片"}, status=400)

    # 验证文件大小 (最大2MB)
    if image_file.size > 2 * 1024 * 1024:
        return JsonResponse({"message": "图片大小不能超过2MB"}, status=400)

    # 生成文件名：plant_用户ID_时间戳.扩展名
    ext = os.path.splitext(image_file.name)[1]
    filename = f"plant_{user.id}_{int(time.time())}{ext}"
    
    # 保存到 media/plants/ 目录
    plants_dir = os.path.join(settings.MEDIA_ROOT, 'plants')
    os.makedirs(plants_dir, exist_ok=True)
    
    filepath = os.path.join(plants_dir, filename)
    with open(filepath, 'wb+') as destination:
        for chunk in image_file.chunks():
            destination.write(chunk)
    
    # 返回图片URL
    image_url = request.build_absolute_uri(f'/media/plants/{filename}')
    
    return JsonResponse({
        "message": "图片上传成功",
        "image_url": image_url
    })


@csrf_exempt
@never_cache
@require_GET
def carousel_api(request: HttpRequest):
    """获取轮播图数据（仅 is_active=True；禁用后学生端不应再看到）"""
    try:
        from .models import FeedCarousel
        
        # 从数据库获取启用的轮播图，按order排序
        carousels = FeedCarousel.objects.filter(is_active=True).order_by('order', '-created_at')
        
        carousel_data = []
        for carousel in carousels:
            item = {
                "id": carousel.id,
                "image_url": carousel.image.url if carousel.image else "",
                "title": carousel.title,
                "link_type": carousel.link_type,
                "link_url": carousel.link_url if carousel.link_type == 'url' else "",
                "link_post_id": carousel.link_post.id if carousel.link_post else None
            }
            carousel_data.append(item)
            
            # 增加浏览量
            carousel.views += 1
            carousel.save(update_fields=['views'])
        
        return JsonResponse(carousel_data, safe=False)
    except Exception as e:
        # 如果出错，返回空数组
        return JsonResponse([], safe=False)


@csrf_exempt
@login_required
@require_GET
def my_plants_api(request: HttpRequest):
    """获取用户拥有的绿植/土壤区域"""
    import json
    from .models import SoilArea

    user = request.user
    profile = user.profile

    # 首先从 SoilArea 模型获取用户购买的土壤区域
    soil_areas = SoilArea.objects.filter(planted_by=user)
    
    # 将 SoilArea 转换为绿植格式
    enhanced_plants = []
    for area in soil_areas:
        try:
            story_images = json.loads(area.story_images) if area.story_images else []
        except:
            story_images = []
        
        plant = {
            "id": area.id,
            "area_id": area.id,
            "name": area.tree_name or area.name or "未命名区域",
            "alias": area.tree_name or "",
            "story": area.story_content or "",
            "story_title": area.story_title or "",
            "story_images": story_images,
            "image": story_images[0] if story_images else f"https://via.placeholder.com/200x150/98fb98/ffffff?text={area.name or '绿植'}",
            "plant_date": area.planted_at.strftime('%Y-%m-%d') if area.planted_at else None,
            "status": "已种植" if area.status == 'planted' else area.get_status_display(),
            "description": area.description or "",
            "location": area.location or "",
            "product_type": area.product_type,
            "is_shared": area.is_shared,  # 读取实际的分享状态字段
            "is_on_sale": False,
            "reward_total": 0,
            "likes": 0,
            "tree_species": area.tree_species or "",
        }
        enhanced_plants.append(plant)

    # 仅展示从校园地图购买的土壤/命名权（SoilArea），不再合并旧的 profile.owned_plants，
    # 避免列表中出现无法编辑的“废数据”，编辑时统一走 /api/soil-areas/<id>/story/

    # 获取用户拥有的土壤数量
    soil_count = soil_areas.count()

    # 获取用户是否有命名权
    has_naming_right = soil_areas.filter(product_type='naming_right').exists()
    
    # 也检查仓库物品
    if not has_naming_right:
        try:
            items = json.loads(getattr(profile, 'warehouse_items', '[]'))
            for item in items:
                if item.get('type') == 'naming_right':
                    has_naming_right = True
                    break
                product = item.get('product', {})
                product_name = product.get('name', '')
                if '命名' in product_name:
                    has_naming_right = True
                    break
        except:
            pass

    return JsonResponse({
        "plants": enhanced_plants,
        "soil_count": soil_count,
        "has_naming_right": has_naming_right,
        "can_share_story": soil_count > 0
    })


@csrf_exempt
@login_required
@require_POST
def update_plant_api(request: HttpRequest):
    """更新绿植信息（别名、故事、分享状态、图片）"""
    import json

    user = request.user
    profile = user.profile

    try:
        data = json.loads(request.body.decode("utf-8"))
        plant_id = data.get("plant_id")
        alias = data.get("alias", "")
        story = data.get("story", "")
        image = data.get("image", "")
        is_shared = data.get("is_shared", False)

        # 首先检查是否是 SoilArea 模型中的绿植
        try:
            from .models import SoilArea
            # 尝试将 plant_id 转换为整数
            try:
                area_id = int(plant_id)
            except (ValueError, TypeError):
                area_id = None

            if area_id:
                area = SoilArea.objects.filter(id=area_id, planted_by=user).first()
                if area:
                    # 更新 SoilArea 的故事字段
                    area.tree_name = alias
                    area.story_content = story
                    if image:
                        # 将图片保存到 story_images
                        try:
                            current_images = json.loads(area.story_images) if area.story_images else []
                        except:
                            current_images = []
                        # 如果是新图片，添加到图片列表
                        if image not in current_images:
                            current_images.insert(0, image)
                            area.story_images = json.dumps(current_images)
                    area.story_updated_at = timezone.now()
                    area.is_shared = is_shared  # 更新分享状态
                    area.save()
                    return JsonResponse({"message": "绿植信息更新成功"})
        except Exception as e:
            # 如果 SoilArea 更新失败，继续尝试旧系统
            pass

        # 然后检查 profile.owned_plants JSON
        plants = json.loads(profile.owned_plants)
        plant_found = False

        for plant in plants:
            if plant["id"] == plant_id:
                plant["alias"] = alias
                plant["story"] = story
                plant["image"] = image
                plant["is_shared"] = is_shared
                # 确保reward_total字段存在
                if "reward_total" not in plant:
                    plant["reward_total"] = 0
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
@require_POST
def delete_plant_api(request: HttpRequest):
    """删除绿植"""
    import json

    user = request.user
    profile = user.profile

    try:
        data = json.loads(request.body.decode("utf-8"))
        plant_id = data.get("plant_id")

        if not plant_id:
            return JsonResponse({"message": "请指定要删除的绿植ID"}, status=400)

        plants = json.loads(profile.owned_plants)
        plant_count_before = len(plants)

        # 过滤掉要删除的绿植
        plants = [plant for plant in plants if plant.get("id") != plant_id]

        if len(plants) == plant_count_before:
            return JsonResponse({"message": "绿植不存在"}, status=404)

        profile.owned_plants = json.dumps(plants)
        profile.save()

        return JsonResponse({"message": "删除成功"})

    except Exception as e:
        return JsonResponse({"message": f"删除失败: {str(e)}"}, status=400)


@csrf_exempt
@login_required
@require_GET
def my_soil_api(request: HttpRequest):
    """获取用户拥有的土壤"""
    import json

    user = request.user
    profile = user.profile

    # 首先从 SoilArea 模型获取用户购买的土壤区域
    try:
        from .models import SoilArea
        soil_areas = SoilArea.objects.filter(
            planted_by=user,
            is_active=True
        ).select_related('map')

        soil_data = []
        for area in soil_areas:
            try:
                story_images = json.loads(area.story_images) if area.story_images else []
            except:
                story_images = []

            soil_data.append({
                'id': area.id,
                'area_id': area.id,
                'name': area.name,
                'location': area.location,
                'area_size': float(area.area_size),
                'status': area.status,
                'price': area.price,
                'description': area.description,
                'tree_name': area.tree_name,
                'tree_species': area.tree_species,
                'story_title': area.story_title,
                'story_content': area.story_content,
                'story_images': story_images,
                'planted_at': area.planted_at.strftime('%Y-%m-%d') if area.planted_at else None,
                'pos_x': float(area.pos_x) if area.pos_x else None,
                'pos_y': float(area.pos_y) if area.pos_y else None,
            })

        # 仅返回地图（SoilArea）数据，不再合并 profile.owned_soil 旧数据
        return JsonResponse(soil_data, safe=False)
    except Exception as e:
        return JsonResponse([], safe=False)


@login_required
def campus_map_view(request: HttpRequest):
    """校园地图页面视图（完整版定义见文件底部，此处保留以兼容旧引用）"""
    from .models import CampusMap, SoilArea

    campus_map = CampusMap.objects.filter(is_active=True).first()
    areas = SoilArea.objects.filter(is_active=True).select_related('planted_by', 'product')

    available_count = areas.filter(status='available').count()
    planted_count = areas.filter(status='planted').count()
    my_plant_count = areas.filter(planted_by=request.user).count()

    areas_data = []
    for area in areas:
        areas_data.append({
            'id': area.id,
            'name': area.name,
            'location': area.location,
            'pos_x': float(area.pos_x) if area.pos_x else 50,
            'pos_y': float(area.pos_y) if area.pos_y else 50,
            'status': area.status,
            'price': area.price,
            'description': area.description,
        })

    return render(request, 'campus_map.html', {
        'campus_map': campus_map,
        'areas': areas_data,
        'available_count': available_count,
        'planted_count': planted_count,
        'my_plant_count': my_plant_count,
        'is_admin': request.user.profile.role == 'admin',
    })


@csrf_exempt
@require_GET
def plant_stories_api(request: HttpRequest):
    """获取所有分享的绿植故事"""
    from django.contrib.auth.models import User
    import json
    from .models import PlantStoryLike, PlantStoryFavorite, SoilArea, UserFollow

    stories = []
    profiles = Profile.objects.all()

    def plant_is_shared(plant_obj):
        """Robust check for whether a plant is shared (accept different truthy representations)."""
        for key in ("is_shared", "shared", "shared_to_public"):
            if key in plant_obj:
                val = plant_obj.get(key)
                if isinstance(val, bool) and val:
                    return True
                if isinstance(val, str) and val.strip().lower() in ("1", "true", "yes", "y"):
                    return True
                if isinstance(val, int) and val != 0:
                    return True
        return False

    # 首先从 SoilArea 模型获取已分享的故事（仅 is_shared=True 的才展示在故事墙）
    try:
        shared_areas = SoilArea.objects.filter(
            is_active=True,
            status='planted',
            is_shared=True
        ).select_related('planted_by', 'planted_by__profile')

        for area in shared_areas:
            # 检查是否有故事内容
            story_text = (area.story_content or "").strip()
            if story_text:
                # 为故事生成唯一ID
                story_id = f"soil_{area.id}"
                user = area.planted_by

                if user and hasattr(user, 'profile'):
                    profile = user.profile
                    # 与点赞 API 一致：土壤故事使用 story_id 格式 "soil_<id>" 作为 plant_id 存储
                    soil_plant_id = f"soil_{area.id}"
                    try:
                        likes_count = PlantStoryLike.objects.filter(owner=user, plant_id=soil_plant_id).count()
                        user_liked = False
                        user_favorited = False
                        is_following_author = False
                        if request.user.is_authenticated:
                            user_liked = PlantStoryLike.objects.filter(owner=user, plant_id=soil_plant_id, user=request.user).exists()
                            user_favorited = PlantStoryFavorite.objects.filter(owner=user, plant_id=soil_plant_id, user=request.user).exists()
                            is_following_author = UserFollow.objects.filter(follower=request.user, followed=user).exists()
                    except Exception:
                        likes_count = 0
                        user_liked = False
                        user_favorited = False
                        is_following_author = False

                    # 获取故事图片
                    try:
                        story_images = json.loads(area.story_images) if area.story_images else []
                    except:
                        story_images = []
                    plant_image = story_images[0] if story_images else f"https://via.placeholder.com/200x150/98fb98/ffffff?text={area.name or '绿植'}"

                    stories.append({
                        "id": story_id,
                        "user_id": user.id,
                        "user_name": user.get_full_name() or user.username,
                        "user_avatar": profile.avatar.url if profile.avatar else None,
                        "plant_name": area.tree_name or area.name or "未命名区域",
                        "plant_alias": area.tree_name or "",
                        "plant_image": plant_image,
                        "story": story_text,
                        "plant_date": area.planted_at.strftime('%Y-%m-%d') if area.planted_at else "",
                        "status": "已种植",
                        "reward_total": 0,
                        "likes": likes_count,
                        "user_liked": user_liked,
                        "user_favorited": user_favorited,
                        "is_following": is_following_author,
                        "is_soil_area": True  # 标记来自 SoilArea
                    })
    except Exception as e:
        pass

    # 然后从 profile.owned_plants JSON 获取故事
    for profile in profiles:
        try:
            plants = json.loads(profile.owned_plants)
            debug_enabled = (request.user.is_authenticated and getattr(request.user, 'is_staff', False)) or request.GET.get('debug') == '1'
            for plant in plants:
                story_text = (plant.get("story") or "")
                if isinstance(story_text, str):
                    story_text = story_text.strip()
                # include if shared, or if this is the requesting user's own plant with a non-empty story
                if (plant_is_shared(plant) and story_text):
                    # 为故事生成唯一ID (用户ID + 绿植ID)
                    story_id = f"{profile.user.id}_{plant.get('id')}"
                    # use PlantStoryLike to count likes and determine user_liked
                    try:
                        likes_count = PlantStoryLike.objects.filter(owner=profile.user, plant_id=str(plant.get("id"))).count()
                        user_liked = False
                        user_favorited = False
                        is_following_author = False
                        if request.user.is_authenticated:
                            user_liked = PlantStoryLike.objects.filter(owner=profile.user, plant_id=str(plant.get("id")), user=request.user).exists()
                            user_favorited = PlantStoryFavorite.objects.filter(owner=profile.user, plant_id=str(plant.get("id")), user=request.user).exists()
                            is_following_author = UserFollow.objects.filter(
                                follower=request.user, followed=profile.user
                            ).exists()
                        db_error = False
                    except Exception as db_e:
                        # If the PlantStoryLike table does not exist yet (migrations not applied),
                        # fallback to reading likes and liked_by from profile JSON to avoid 500 errors.
                        likes_count = int(plant.get("likes", 0))
                        # determine if current user liked this plant from the stored JSON liked_by list
                        try:
                            liked_by_list = plant.get("liked_by", []) or []
                            liked_by_set = set(str(x) for x in liked_by_list)
                            user_liked = request.user.is_authenticated and str(request.user.id) in liked_by_set
                        except Exception:
                            user_liked = False
                        user_favorited = False
                        is_following_author = False
                        # Try to reconcile JSON-stored likes into the PlantStoryLike table if possible.
                        # This helps when some environments still use profile JSON while DB is available.
                        try:
                            from .models import PlantStoryLike
                            for liker_id_str in liked_by_set:
                                try:
                                    liker_id = int(liker_id_str)
                                    # create missing records but ignore duplicates
                                    PlantStoryLike.objects.get_or_create(user_id=liker_id, owner=profile.user, plant_id=str(plant.get("id")))
                                except Exception:
                                    # ignore per-record errors to avoid failing the whole page
                                    continue
                        except Exception:
                            # if reconciliation fails, ignore silently — still render based on JSON
                            pass
                        db_error = True

                    stories.append({
                        "id": story_id,
                        "user_id": profile.user.id,
                        "user_name": profile.user.get_full_name() or profile.user.username,
                        "user_avatar": profile.avatar.url if profile.avatar else None,
                        "plant_name": plant.get("name", ""),
                        "plant_alias": plant.get("alias", ""),
                        "plant_image": plant.get("image", ""),
                        "story": story_text,
                        "plant_date": plant.get("plant_date", ""),
                        "status": plant.get("status", ""),
                        "reward_total": plant.get("reward_total", 0),
                        "likes": likes_count,
                        "user_liked": user_liked,
                        "user_favorited": user_favorited,
                        "is_following": is_following_author,
                    })
                    # attach debug info when enabled (staff or ?debug=1)
                    if debug_enabled:
                        stories[-1]["debug_plant"] = plant
        except (json.JSONDecodeError, TypeError):
            continue

    # 按分享时间倒序排列（这里简化处理，实际应该记录分享时间）
    response = JsonResponse(stories, safe=False)
    # 禁用缓存，确保故事墙实时更新
    response['Cache-Control'] = 'no-cache, no-store, must-revalidate, private'
    response['Pragma'] = 'no-cache'
    response['Expires'] = '0'
    return response


@csrf_exempt
@login_required
@require_POST
def reward_story_api(request: HttpRequest):
    """打赏绿植故事API"""
    import json
    from django.contrib.auth.models import User

    try:
        data = json.loads(request.body.decode("utf-8"))
        
        # 支持两种参数格式：
        # 1. {story_id: "soil_39", amount: N} - 土壤故事墙格式
        # 2. {story_id: "userId_plantId", amount: N} - 旧格式
        # 3. {user_id: N, plant_id: M, amount: N} - 旧格式兼容
        story_id = data.get("story_id")
        user_id = data.get("user_id")
        plant_id = data.get("plant_id")
        amount = data.get("amount", 0)

        # 如果前端传的是 story_id，解析出 user_id 和 plant_id
        if story_id and not (user_id and plant_id):
            try:
                parts = str(story_id).split('_', 1)
                if len(parts) == 2:
                    # 检查是否是 soil_<soilAreaId> 格式
                    if parts[0] == 'soil':
                        # 土壤故事墙格式，需要从 SoilArea 获取 owner
                        try:
                            from .models import SoilArea
                            soil_id = int(parts[1])
                            soil = SoilArea.objects.select_related('planted_by', 'created_by').get(id=soil_id)
                            owner = soil.planted_by or soil.created_by
                            if not owner:
                                return JsonResponse({"message": "该故事未绑定用户"}, status=404)
                            user_id = owner.id
                            plant_id = story_id  # 使用完整的 story_id 作为标识
                        except SoilArea.DoesNotExist:
                            return JsonResponse({"message": "土壤区域不存在"}, status=404)
                        except Exception:
                            return JsonResponse({"message": "无效的土壤故事ID"}, status=400)
                    else:
                        # 旧格式：userId_plantId
                        user_id = parts[0]
                        plant_id = parts[1]
                else:
                    return JsonResponse({"message": "无效的故事ID格式"}, status=400)
            except Exception:
                return JsonResponse({"message": "无法解析故事ID"}, status=400)

        if not user_id or not plant_id or amount <= 0:
            return JsonResponse({"message": "参数不完整"}, status=400)

        # 检查打赏者是否有足够的虚拟币
        rewarder_profile = request.user.profile
        if rewarder_profile.coin < amount:
            return JsonResponse({"message": "虚拟币不足"}, status=400)

        # 查找被打赏的用户
        try:
            rewarded_user = User.objects.get(id=user_id)
            rewarded_profile = rewarded_user.profile
        except User.DoesNotExist:
            return JsonResponse({"message": "用户不存在"}, status=404)

        # 判断是否是土壤故事墙格式
        is_soil_story = str(plant_id).startswith('soil_')

        if is_soil_story:
            # 土壤故事墙打赏：直接增加用户虚拟币，不依赖于 owned_plants
            rewarded_profile.coin += amount
        else:
            # 传统绿植打赏：需要在 owned_plants 中查找绿植
            plants = json.loads(rewarded_profile.owned_plants or "[]")
            plant_found = False

            for plant in plants:
                if str(plant.get("id")) == str(plant_id):
                    plant["reward_total"] = plant.get("reward_total", 0) + amount
                    plant_found = True
                    break

            if not plant_found:
                return JsonResponse({"message": "绿植不存在"}, status=404)

            # 更新数据库
            rewarded_profile.owned_plants = json.dumps(plants)
            rewarded_profile.coin += amount

        rewarded_profile.save()

        # 创建通知告知被打赏者
        try:
            Notification.objects.create(
                recipient=rewarded_user,
                notification_type='story_reward',
                title='收到打赏！',
                content=f'{request.user.get_full_name() or request.user.username} 打赏了您 {amount} 虚拟币，感谢支持绿植文化分享！',
            )
        except Exception as e:
            print(f"创建打赏通知失败: {e}")

        # 扣除打赏者的虚拟币
        rewarder_profile.coin -= amount
        rewarder_profile.save()

        return JsonResponse({
            "message": "打赏成功",
            "remaining_coin": rewarder_profile.coin
        })

    except Exception as e:
        return JsonResponse({"message": f"打赏失败: {str(e)}"}, status=400)


# -----------------------
# 动态圈（Feed）API
# -----------------------
@csrf_exempt
@login_required
@require_POST
def plant_story_like(request: HttpRequest):
    """切换（点赞/取消点赞）绿植故事的接口
    请求体 JSON:
    - 旧格式: { "user_id": <story_owner_user_id>, "plant_id": <plant_id> }
    - 推荐: { "story_id": "<ownerId>_<plantId>" } 或 { "story_id": "soil_<soilAreaId>" }
    """
    import json
    from django.contrib.auth.models import User
    # ensure model is available in this scope (avoid NameError if module-level import issues)
    from .models import PlantStoryLike

    def _resolve_story_owner_and_plant_id(story_id_value: str):
        """支持两种 story_id:
        - "<ownerId>_<plantId>"（历史格式）
        - "soil_<soilAreaId>"（土壤故事墙格式）
        返回 (owner_user_obj, plant_id_str) 或 (None, None, JsonResponse)
        """
        from .models import SoilArea
        story_id_str = str(story_id_value or "").strip()
        if not story_id_str:
            return None, None, JsonResponse({"message": "story_id 不能为空"}, status=400)

        parts = story_id_str.split('_', 1)
        if len(parts) != 2:
            return None, None, JsonResponse({"message": "无效的故事ID"}, status=400)

        # 新格式：soil_<soilAreaId>
        if parts[0] == 'soil':
            try:
                soil_id = int(parts[1])
            except Exception:
                return None, None, JsonResponse({"message": "无效的土壤故事ID"}, status=400)
            try:
                soil = SoilArea.objects.select_related('planted_by', 'created_by').get(id=soil_id)
            except SoilArea.DoesNotExist:
                return None, None, JsonResponse({"message": "土壤区域不存在"}, status=404)
            owner = soil.planted_by or soil.created_by
            if not owner:
                return None, None, JsonResponse({"message": "该故事未绑定用户"}, status=404)
            # 使用完整 story_id 作为 plant_id，避免与旧数字 plant_id 冲突
            return owner, story_id_str, None

        # 旧格式：<ownerId>_<plantId>
        try:
            owner_id = int(parts[0])
        except Exception:
            return None, None, JsonResponse({"message": "无效的故事ID"}, status=400)
        plant_id_str = parts[1]
        try:
            owner = User.objects.get(id=owner_id)
        except User.DoesNotExist:
            return None, None, JsonResponse({"message": "用户不存在"}, status=404)
        return owner, plant_id_str, None

    try:
        data = json.loads(request.body.decode('utf-8'))
    except Exception:
        # Try to accept form-encoded POST or fallback keys
        try:
            data = request.POST.dict()
        except Exception:
            data = {}

    # support alternative payload shapes: {story_id: "owner_plant"} or direct user_id/plant_id
    target_user_id = data.get('user_id') or data.get('owner') or None
    plant_id = data.get('plant_id') or data.get('plant') or None
    # allow story_id like "123_456" or "soil_39"
    story_id_payload = data.get('story_id')
    if story_id_payload:
        owner_obj, plant_id_from_story, err_resp = _resolve_story_owner_and_plant_id(story_id_payload)
        if err_resp is None:
            target_user_id = target_user_id or getattr(owner_obj, 'id', None)
            plant_id = plant_id or plant_id_from_story
        else:
            # 若显式传了 story_id，则优先返回解析错误，避免继续走到 ValueError/400 误导
            return err_resp

    # If user is not authenticated, return JSON 401 instead of redirecting to login page.
    import logging
    logger = logging.getLogger(__name__)
    if not request.user.is_authenticated:
        logger.warning("plant_story_like: unauthenticated request. Request info: %s", {"path": request.path, "method": request.method})
        return JsonResponse({"message": "需要登录"}, status=401)

    if not target_user_id or plant_id is None:
        # Log request info for debugging missing parameters
        try:
            raw_body = request.body.decode('utf-8')
        except Exception:
            raw_body = str(request.body)
        request_info = {
            "path": request.path,
            "method": request.method,
            "content_type": request.META.get('CONTENT_TYPE'),
            "body": raw_body,
            "post": dict(request.POST),
            "query": dict(request.GET),
        }
        # Server-side log for debugging
        import logging
        logger = logging.getLogger(__name__)
        logger.warning("plant_story_like: missing params. Request info: %s", request_info)
        return JsonResponse({"message": "参数不完整, 需要 user_id (或 story_id) 和 plant_id"}, status=400)
    if not target_user_id or plant_id is None:
        return JsonResponse({"message": "参数不完整"}, status=400)

    # 当 target_user_id 来自旧格式参数时，仍需转换成用户对象
    try:
        target_user = User.objects.get(id=target_user_id)
    except Exception:
        return JsonResponse({"message": "用户不存在"}, status=404)

    # Try to use PlantStoryLike model; if DB table isn't present, fallback to updating profile JSON
    try:
        plant_id_str = str(plant_id)
        existing = PlantStoryLike.objects.filter(user=request.user, owner=target_user, plant_id=plant_id_str).first()
        if existing:
            existing.delete()
            action = 'unlike'
        else:
            # 使用 get_or_create 避免竞态条件导致的唯一索引冲突
            try:
                PlantStoryLike.objects.get_or_create(user=request.user, owner=target_user, plant_id=plant_id_str)
                action = 'like'
            except Exception as create_error:
                # 可能是唯一索引冲突（并发请求），再次查询确认状态
                if 'Duplicate entry' in str(create_error) or '1062' in str(create_error):
                    existing = PlantStoryLike.objects.filter(user=request.user, owner=target_user, plant_id=plant_id_str).first()
                    if existing:
                        existing.delete()
                        action = 'unlike'
                    else:
                        # 仍然无法确定状态，返回错误
                        raise ValueError("无法确定点赞状态")

        likes = PlantStoryLike.objects.filter(owner=target_user, plant_id=plant_id_str).count()
        # Log the successful DB action for debugging persistence issues
        try:
            logger.info("plant_story_like: %s by user=%s owner=%s plant=%s likes=%s", action, request.user.id, target_user.id, plant_id, likes)
        except Exception:
            # logger may not be defined in some code paths; ignore logging errors
            pass

        # Try to sync the profile JSON likes count (best-effort)
        try:
            profile = target_user.profile
            plants = json.loads(profile.owned_plants or "[]")
            updated = False
            for plant in plants:
                if str(plant.get("id")) == str(plant_id):
                    plant["likes"] = likes
                    updated = True
                    break
            if updated:
                profile.owned_plants = json.dumps(plants, ensure_ascii=False)
                profile.save(update_fields=['owned_plants'])
        except Exception:
            pass

        message_text = "点赞成功" if action == 'like' else "已取消点赞"
        return JsonResponse({"message": message_text, "likes": likes, "action": action})
    except Exception as db_exc:
        # Log DB exception details to aid debugging (why fallback branch is taken)
        try:
            import logging, traceback
            logger = logging.getLogger(__name__)
            logger.exception("plant_story_like: DB operation failed, entering fallback. Exception: %s", str(db_exc))
        except Exception:
            # best-effort logging; ignore logging failures
            pass
        # Fallback: update profile.owned_plants directly if the PlantStoryLike table is missing
        try:
            profile = target_user.profile
            plants = json.loads(profile.owned_plants or "[]")
            plant_found = False
            for plant in plants:
                if str(plant.get("id")) == str(plant_id):
                    # normalize liked_by to set of strings for robust membership checks
                    existing_liked_by = plant.get("liked_by", []) or []
                    liked_by_set = set(str(x) for x in existing_liked_by)
                    user_id_str = str(request.user.id)
                    if user_id_str in liked_by_set:
                        liked_by_set.remove(user_id_str)
                        plant["likes"] = max(0, int(plant.get("likes", 0)) - 1)
                        action = 'unlike'
                    else:
                        liked_by_set.add(user_id_str)
                        plant["likes"] = int(plant.get("likes", 0)) + 1
                        action = 'like'
                    plant["liked_by"] = list(liked_by_set)
                    likes = int(plant.get("likes", 0))
                    plant_found = True
                    break
            if not plant_found:
                return JsonResponse({"message": "绿植不存在"}, status=404)
            profile.owned_plants = json.dumps(plants, ensure_ascii=False)
            profile.save(update_fields=['owned_plants'])
            message_text = "点赞成功" if action == 'like' else "已取消点赞"
            return JsonResponse({"message": message_text, "likes": likes, "action": action, "fallback": True})
        except Exception as e:
            return JsonResponse({"message": f"点赞失败: {str(e)}"}, status=500)


@csrf_exempt
@login_required
@require_POST
def plant_story_favorite(request: HttpRequest):
    """收藏/取消收藏绿植故事"""
    import json
    from .models import PlantStoryFavorite
    
    try:
        data = json.loads(request.body.decode("utf-8"))
        
        # 支持两种格式：
        # 1. story_id: "soil_<soilAreaId>" 或 "ownerId_plantId"
        # 2. 旧格式: user_id + plant_id
        story_id = data.get("story_id")
        user_id = data.get("user_id")
        plant_id = data.get("plant_id")
        action = data.get("action", "favorite")  # favorite 或 unfavorite
        
        # 如果前端传的是 story_id，解析出 user_id 和 plant_id
        if story_id and not (user_id and plant_id):
            try:
                parts = str(story_id).split('_', 1)
                if len(parts) == 2:
                    # 检查是否是 soil_<soilAreaId> 格式
                    if parts[0] == 'soil':
                        # 土壤故事墙格式，需要从 SoilArea 获取 owner
                        try:
                            soil_id = int(parts[1])
                            from .models import SoilArea
                            soil = SoilArea.objects.select_related('planted_by', 'created_by').get(id=soil_id)
                            owner = soil.planted_by or soil.created_by
                            if not owner:
                                return JsonResponse({"message": "该故事未绑定用户"}, status=404)
                            user_id = owner.id
                            plant_id = story_id  # 使用完整的 story_id
                        except SoilArea.DoesNotExist:
                            return JsonResponse({"message": "土壤区域不存在"}, status=404)
                        except Exception:
                            return JsonResponse({"message": "无效的土壤故事ID"}, status=400)
                    else:
                        # 旧格式：userId_plantId
                        user_id = parts[0]
                        plant_id = parts[1]
                else:
                    return JsonResponse({"message": "无效的故事ID格式"}, status=400)
            except Exception:
                return JsonResponse({"message": "无法解析故事ID"}, status=400)
        
        if not user_id or not plant_id:
            return JsonResponse({"message": "参数不完整"}, status=400)
        
        # 获取被收藏故事的所属用户
        try:
            owner = User.objects.get(id=user_id)
        except User.DoesNotExist:
            return JsonResponse({"message": "用户不存在"}, status=404)
        
        # 检查是否已收藏
        existing = PlantStoryFavorite.objects.filter(
            user=request.user, owner=owner, plant_id=str(plant_id)
        ).first()
        
        if action == 'favorite':
            if existing:
                return JsonResponse({"message": "已收藏过该故事", "favorited": True})
            PlantStoryFavorite.objects.create(
                user=request.user, owner=owner, plant_id=str(plant_id)
            )
            return JsonResponse({"message": "收藏成功", "favorited": True})
        else:
            if existing:
                existing.delete()
                return JsonResponse({"message": "已取消收藏", "favorited": False})
            return JsonResponse({"message": "尚未收藏该故事", "favorited": False})
    
    except Exception as e:
        return JsonResponse({"message": f"操作失败: {str(e)}"}, status=500)


@csrf_exempt
@login_required
@require_GET
def plant_story_my_favorites(request: HttpRequest):
    """获取我收藏的故事列表"""
    from .models import PlantStoryFavorite
    
    favorites = PlantStoryFavorite.objects.filter(
        user=request.user
    ).select_related('owner').order_by('-created_at')
    
    result = []
    for fav in favorites:
        try:
            owner_profile = fav.owner.profile
            plants = json.loads(owner_profile.owned_plants or "[]")
            # 找到对应的绿植
            plant = next((p for p in plants if str(p.get("id")) == str(fav.plant_id)), None)
            if plant:
                story_text = (plant.get("story") or "").strip()
                if story_text:
                    result.append({
                        "id": f"{fav.owner.id}_{fav.plant_id}",
                        "user_id": fav.owner.id,
                        "user_name": fav.owner.get_full_name() or fav.owner.username,
                        "user_avatar": owner_profile.avatar.url if owner_profile.avatar else None,
                        "plant_name": plant.get("name", ""),
                        "plant_alias": plant.get("alias", ""),
                        "plant_image": plant.get("image", ""),
                        "story": story_text,
                        "plant_date": plant.get("plant_date", ""),
                        "status": plant.get("status", ""),
                        "favorite_time": fav.created_at.strftime("%Y-%m-%d %H:%M")
                    })
        except Exception:
            continue
    
    return JsonResponse(result, safe=False)


@csrf_exempt
@login_required
@require_GET
def plant_story_comments(request: HttpRequest, story_id: str):
    """获取故事的评论列表"""
    from .models import PlantStoryComment
    from .models import SoilArea
    
    story_id_str = str(story_id or "").strip()
    parts = story_id_str.split('_', 1)
    if len(parts) != 2:
        return JsonResponse({"message": "无效的故事ID"}, status=400)

    # 新格式：soil_<soilAreaId>
    if parts[0] == 'soil':
        try:
            soil_id = int(parts[1])
        except Exception:
            return JsonResponse({"message": "无效的土壤故事ID"}, status=400)
        try:
            soil = SoilArea.objects.select_related('planted_by', 'created_by').get(id=soil_id)
        except SoilArea.DoesNotExist:
            return JsonResponse({"message": "土壤区域不存在"}, status=404)
        owner = soil.planted_by or soil.created_by
        if not owner:
            return JsonResponse({"message": "该故事未绑定用户"}, status=404)
        plant_id = story_id_str  # 存储/查询使用完整 "soil_<id>"
    else:
        # 旧格式：<ownerId>_<plantId>
        try:
            owner_id = int(parts[0])
        except Exception:
            return JsonResponse({"message": "无效的故事ID"}, status=400)
        plant_id = parts[1]
        try:
            owner = User.objects.get(id=owner_id)
        except User.DoesNotExist:
            return JsonResponse({"message": "用户不存在"}, status=404)
    
    comments = PlantStoryComment.objects.filter(
        owner=owner, plant_id=plant_id
    ).select_related('user').order_by('created_at')
    
    result = []
    for comment in comments:
        result.append({
            "id": comment.id,
            "user_id": comment.user.id,
            "user_name": comment.user.get_full_name() or comment.user.username,
            "user_avatar": comment.user.profile.avatar.url if comment.user.profile.avatar else None,
            "content": comment.content,
            "created_at": comment.created_at.strftime("%Y-%m-%d %H:%M")
        })
    
    return JsonResponse(result, safe=False)


@csrf_exempt
@login_required
@require_POST
def plant_story_comment_create(request: HttpRequest, story_id: str):
    """发表评论"""
    import json
    from .models import PlantStoryComment
    from .models import SoilArea
    
    story_id_str = str(story_id or "").strip()
    parts = story_id_str.split('_', 1)
    if len(parts) != 2:
        return JsonResponse({"message": "无效的故事ID"}, status=400)

    # 新格式：soil_<soilAreaId>
    if parts[0] == 'soil':
        try:
            soil_id = int(parts[1])
        except Exception:
            return JsonResponse({"message": "无效的土壤故事ID"}, status=400)
        try:
            soil = SoilArea.objects.select_related('planted_by', 'created_by').get(id=soil_id)
        except SoilArea.DoesNotExist:
            return JsonResponse({"message": "土壤区域不存在"}, status=404)
        owner = soil.planted_by or soil.created_by
        if not owner:
            return JsonResponse({"message": "该故事未绑定用户"}, status=404)
        plant_id = story_id_str
    else:
        # 旧格式：<ownerId>_<plantId>
        try:
            owner_id = int(parts[0])
        except Exception:
            return JsonResponse({"message": "无效的故事ID"}, status=400)
        plant_id = parts[1]
        try:
            owner = User.objects.get(id=owner_id)
        except User.DoesNotExist:
            return JsonResponse({"message": "用户不存在"}, status=404)
    
    try:
        data = json.loads(request.body.decode("utf-8"))
        content = data.get("content", "").strip()
        
        if not content:
            return JsonResponse({"message": "评论内容不能为空"}, status=400)
        
        if len(content) > 500:
            return JsonResponse({"message": "评论内容不能超过500字"}, status=400)
        
        # 创建评论
        comment = PlantStoryComment.objects.create(
            user=request.user,
            owner=owner,
            plant_id=plant_id,
            content=content
        )
        
        return JsonResponse({
            "message": "评论成功",
            "comment": {
                "id": comment.id,
                "user_id": comment.user.id,
                "user_name": comment.user.get_full_name() or comment.user.username,
                "user_avatar": comment.user.profile.avatar.url if comment.user.profile.avatar else None,
                "content": comment.content,
                "created_at": comment.created_at.strftime("%Y-%m-%d %H:%M")
            }
        })
    
    except Exception as e:
        return JsonResponse({"message": f"评论失败: {str(e)}"}, status=500)


@csrf_exempt
@login_required
@never_cache
@require_GET
def feed_list(request: HttpRequest):
    """获取动态列表，支持 scope=campus|following"""
    scope = request.GET.get('scope', 'campus')
    page = int(request.GET.get('page', 1))

    # 仅动态圈 + 已通过；置顶优先，其余按发布时间倒序
    posts_qs = Post.objects.filter(
        status='approved', section='dynamic'
    ).select_related('author', 'author__profile')

    # 根据scope过滤
    if scope == 'following':
        # 获取用户关注的用户ID列表
        following_user_ids = UserFollow.objects.filter(follower=request.user).values_list('followed_id', flat=True)
        # 只显示关注用户的动态
        posts_qs = posts_qs.filter(author_id__in=following_user_ids)
    # scope == 'campus' 时显示所有动态（默认行为）

    posts_qs = posts_qs.order_by('-is_top', '-created_at')
    paginator = Paginator(posts_qs, 20)
    page_obj = paginator.get_page(page)

    # 获取当前用户的点赞记录（一次性查询，避免N+1问题）
    user_liked_posts = set()
    if request.user.is_authenticated:
        post_ids = [p.id for p in page_obj]
        user_liked_posts = set(PostLike.objects.filter(
            user=request.user,
            post_id__in=post_ids
        ).values_list('post_id', flat=True))

    result = []
    for p in page_obj:
        # 使用本地时区格式化时间
        local_time = timezone.localtime(p.created_at)
        result.append({
            'id': p.id,
            'author': p.author.get_full_name() or p.author.username,
            'author_id': p.author.id,
            'avatar': getattr(p.author.profile, 'avatar', None) and request.build_absolute_uri('/media/' + p.author.profile.avatar.name) or '',
            'content': p.content,
            'time': local_time.strftime('%Y-%m-%d %H:%M'),
            'likes': p.likes,
            'comments': p.replies,
            'tags': p.tags.split(',') if p.tags else [],
            'is_own_post': p.author.id == request.user.id,
            'image_url': p.image.url if p.image else None,
            'user_liked': p.id in user_liked_posts,  # 新增：用户是否已点赞
            'is_top': bool(p.is_top),
        })

    return JsonResponse(result, safe=False)


@csrf_exempt
@login_required
@require_POST
def feed_create(request: HttpRequest):
    """创建一条动态（发布到动态圈），支持文本和图片"""
    # 支持两种提交方式：JSON和FormData
    if request.content_type and 'application/json' in request.content_type:
        try:
            data = json.loads(request.body.decode('utf-8'))
            image_file = None
        except Exception:
            return JsonResponse({'message': '请求格式错误'}, status=400)
    else:
        # FormData提交
        data = request.POST.dict()
        image_file = request.FILES.get('image')

    content = data.get('content', '').strip()
    if not content:
        return JsonResponse({'message': '内容不能为空'}, status=400)

    user = request.user
    profile = user.profile

    # 检查发布限制 - 使用本地时区获取今天日期
    now = timezone.now()
    today = now.date()

    # 检查是否是今天的第一条动态
    # 注意：直接用 DATE() 函数比较，避免 Django ORM 时区转换问题
    today_posts_count = Post.objects.raw(
        "SELECT id FROM accounts_post WHERE author_id=%s AND section='dynamic' AND DATE(created_at)=%s",
        [user.id, today]
    )
    # 转换为列表来获取数量（raw query 需要这样计算）
    today_posts_list = list(today_posts_count)
    is_first_today = len(today_posts_list) == 0
    print(f"[FeedCreate] 检查今天第一条: today={today}, today_posts.count={len(today_posts_list)}, is_first_today={is_first_today}")

    # 检查上次发布的时间（包括所有动态）- 无论是不是第一条都要检查5分钟限制
    last_post = Post.objects.filter(author=user, section='dynamic').order_by('-created_at').first()
    if last_post:
        time_since_last_post = now - last_post.created_at
        if time_since_last_post.total_seconds() < 300:  # 5分钟 = 300秒
            remaining_time = 300 - int(time_since_last_post.total_seconds())
            return JsonResponse({
                'message': f'发布过于频繁，请等待 {remaining_time} 秒后再发布'
            }, status=429)

    # 如果不是第一条，需要消费虚拟币
    if not is_first_today:
        # 从系统设置读取发布动态消耗的虚拟币数量
        POST_COST = SystemSettings.get_int('post_cost', 5)
        try:
            setting = SystemSettings.objects.filter(key='post_cost').first()
            if setting:
                POST_COST = int(setting.value)
        except Exception:
            pass
        
        print(f"[FeedCreate] 不是今天第一条，POST_COST={POST_COST}, profile.coin={profile.coin}")
        
        if profile.coin < POST_COST:
            return JsonResponse({'message': f'虚拟币不足，需要 {POST_COST} 个虚拟币才能发布'}, status=400)

        # 扣除虚拟币
        profile.coin -= POST_COST
        profile.save()  # 重要：保存扣除后的虚拟币
        print(f"[FeedCreate] 扣除虚拟币后，profile.coin={profile.coin}")

        # 创建交易记录
        CoinTransaction.objects.create(
            user=user,
            amount=-POST_COST,
            transaction_type='post',
            description=f'发布动态消费 {POST_COST} 虚拟币',
            created_at=timezone.now()
        )
    else:
        print(f"[FeedCreate] 今天第一条动态，免费发布")

    post = Post.objects.create(
        title='', 
        content=content, 
        section='dynamic', 
        author=user, 
        status='pending', 
        created_at=timezone.now(),
        image=image_file  # 保存图片
    )

    # 检查敏感词：如果包含敏感词则保持 pending 并提示等待审核；否则直接通过并返回帖子的基本数据
    contains_sensitive = False
    try:
        # 检查敏感词检查是否启用
        check_enabled = SystemSettings.get_bool('sensitive_word_check_enabled', True)
        if check_enabled:
            for sw in SensitiveWord.objects.filter(is_active=True):
                if sw.word and sw.word in content:
                    contains_sensitive = True
                    break
    except Exception as e:
        # 敏感词检查出错时，默认不阻止发布（设为False允许发布）
        print(f"敏感词检查出错: {e}")
        contains_sensitive = False

    # 更新用户的发帖数和今日活跃（所有情况都要更新）
    profile.posts_count += 1
    profile.active_today += 1
    profile.save()
    print(f"[FeedCreate] 更新 stats: posts_count={profile.posts_count}, active_today={profile.active_today}")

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
        
        # 确保返回的 profile 数据是最新的
        profile.refresh_from_db()
        print(f"[FeedCreate] 返回前 profile.coin={profile.coin}")
        
        # 使用本地时区格式化新动态的时间
        local_time = timezone.localtime(post.created_at)
        
        OperationLog.objects.create(operator=user, module='content', action='create', description=f'发布动态 {post.id}', target_type='post', target_id=post.id, ip_address=request.META.get('REMOTE_ADDR'), user_agent=request.META.get('HTTP_USER_AGENT','')[:500], created_at=timezone.now())
        # 返回新帖数据，前端可以直接追加到列表
        post_data = {
            'id': post.id,
            'author': user.get_full_name() or user.username,
            'author_id': user.id,
            'avatar': getattr(user.profile, 'avatar', None) and request.build_absolute_uri(settings.MEDIA_URL + str(user.profile.avatar)) or '',
            'content': post.content,
            'time': local_time.strftime('%Y-%m-%d %H:%M'),
            'likes': post.likes,
            'comments': post.replies,
            'tags': post.tags.split(',') if post.tags else [],
            'is_own_post': True,  # 新发布的动态一定是自己的
            'image_url': post.image.url if post.image else None,
            'is_top': bool(post.is_top),
            'user_liked': False,  # 新发布的动态，用户还未点赞
            'coin': profile.coin,  # 返回当前虚拟币数量给前端
            'is_first': is_first_today,  # 返回是否是今天第一条（用于前端显示提示）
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
    """返回本周活跃度榜（按 profile.active_today 和 posts_count 排序）"""
    # 按今日活跃数和总发帖数综合排序
    users = Profile.objects.select_related('user').order_by('-active_today', '-posts_count')[:10]
    data = [{'name': u.user.get_full_name() or u.user.username, 'score': u.active_today} for u in users]
    return JsonResponse(data, safe=False)


@csrf_exempt
@login_required
@require_POST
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
            post.likes = max(0, post.likes - 1)
            post.save()

            OperationLog.objects.create(operator=request.user, module='content', action='delete', description=f'取消点赞帖子 {post.id}', target_type='post_like', target_id=post.id, ip_address=request.META.get('REMOTE_ADDR'), user_agent=request.META.get('HTTP_USER_AGENT','')[:500])
            return JsonResponse({"message": "已取消点赞", "likes": post.likes, "action": "unlike"})
        else:
            # 还没有点赞，添加点赞
            PostLike.objects.create(user=request.user, post=post)
            post.likes += 1
            post.save()

            # 更新点赞者的今日活跃
            try:
                profile = request.user.profile
                profile.active_today += 1
                profile.save()
            except Exception:
                pass

            OperationLog.objects.create(operator=request.user, module='content', action='create', description=f'点赞帖子 {post.id}', target_type='post_like', target_id=post.id, ip_address=request.META.get('REMOTE_ADDR'), user_agent=request.META.get('HTTP_USER_AGENT','')[:500])
            return JsonResponse({"message": "点赞成功", "likes": post.likes, "action": "like"})
    except Post.DoesNotExist:
        return JsonResponse({"message": "帖子不存在"}, status=404)
    except Exception as e:
        import traceback
        return JsonResponse({"message": f"点赞失败: {str(e)}"}, status=500)


@csrf_exempt
@login_required
@require_GET
def feed_comments_list(request: HttpRequest, post_id: int):
    """获取帖子的评论列表，支持分页"""
    try:
        post = Post.objects.get(id=post_id)
    except Post.DoesNotExist:
        return JsonResponse({'message': '帖子不存在'}, status=404)

    # 获取分页参数
    page = int(request.GET.get('page', 1))
    per_page = int(request.GET.get('per_page', 10))

    comments_qs = Comment.objects.filter(post=post, status='approved').select_related('author', 'author__profile').order_by('created_at')
    
    # 计算总数
    total_count = comments_qs.count()
    
    # 分页
    start = (page - 1) * per_page
    end = start + per_page
    comments = comments_qs[start:end]
    
    # 获取当前用户对这些评论的点赞记录
    user_liked_comments = set()
    if request.user.is_authenticated and comments:
        comment_ids = [c.id for c in comments]
        user_liked_comments = set(CommentLike.objects.filter(
            user=request.user,
            comment_id__in=comment_ids
        ).values_list('comment_id', flat=True))
    
    result = []
    for c in comments:
        result.append({
            'id': c.id,
            'author_id': c.author.id,
            'author': c.author.get_full_name() or c.author.username,
            'avatar': getattr(c.author.profile, 'avatar', None) and request.build_absolute_uri('/media/' + c.author.profile.avatar.name) or '',
            'content': c.content,
            'time': timezone.localtime(c.created_at).strftime('%Y-%m-%d %H:%M'),
            'likes': c.likes,
            'user_liked': c.id in user_liked_comments  # 新增：用户是否已点赞此评论
        })

    return JsonResponse({
        'comments': result,
        'total': total_count,
        'page': page,
        'per_page': per_page,
        'has_more': end < total_count
    })


@csrf_exempt
@login_required
@require_POST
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

    # 更新评论者的今日活跃
    try:
        profile = request.user.profile
        profile.active_today += 1
        profile.save()
    except Exception:
        pass

    comment_reward = SystemSettings.get_int("comment_reward", 0)
    if comment_reward > 0:
        try:
            author_profile = request.user.profile
            author_profile.coin += comment_reward
            author_profile.save(update_fields=["coin"])
            CoinTransaction.objects.create(
                user=request.user,
                amount=comment_reward,
                transaction_type="reward",
                description="发表评论奖励",
            )
        except Exception:
            pass

    OperationLog.objects.create(operator=request.user, module='content', action='create', description=f'评论帖文 {post.id} 评论 {comment.id}', target_type='comment', target_id=comment.id, ip_address=request.META.get('REMOTE_ADDR'), user_agent=request.META.get('HTTP_USER_AGENT','')[:500], created_at=timezone.now())
    return JsonResponse({
        'message': '评论发布成功',
        'comment': {
            'id': comment.id,
            'author_id': request.user.id,
            'author': request.user.get_full_name() or request.user.username,
            'avatar': getattr(request.user.profile, 'avatar', None) and request.build_absolute_uri('/media/' + request.user.profile.avatar.name) or '',
            'content': comment.content,
            'time': timezone.localtime(comment.created_at).strftime('%Y-%m-%d %H:%M'),
            'likes': comment.likes,
            'user_liked': False  # 新评论默认未点赞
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
            comment.likes = max(0, comment.likes - 1)
            comment.save()
            
            print(f"DEBUG: 用户 {request.user.id} 取消点赞评论 {comment.id}，当前点赞数: {comment.likes}")

            OperationLog.objects.create(operator=request.user, module='content', action='delete', description=f'取消点赞评论 {comment.id}', target_type='comment_like', target_id=comment.id, ip_address=request.META.get('REMOTE_ADDR'), user_agent=request.META.get('HTTP_USER_AGENT','')[:500])
            return JsonResponse({"message": "已取消点赞", "likes": comment.likes, "action": "unlike"})
        else:
            # 还没有点赞，添加点赞
            CommentLike.objects.create(user=request.user, comment=comment)
            comment.likes += 1
            comment.save()
            
            print(f"DEBUG: 用户 {request.user.id} 点赞评论 {comment.id}，当前点赞数: {comment.likes}")

            OperationLog.objects.create(operator=request.user, module='content', action='create', description=f'点赞评论 {comment.id}', target_type='comment_like', target_id=comment.id, ip_address=request.META.get('REMOTE_ADDR'), user_agent=request.META.get('HTTP_USER_AGENT','')[:500])
            return JsonResponse({"message": "评论点赞成功", "likes": comment.likes, "action": "like"})
    except Comment.DoesNotExist:
        return JsonResponse({"message": "评论不存在"}, status=404)
    except Exception as e:
        import traceback
        print(f"评论点赞失败详细错误: {traceback.format_exc()}")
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

    # 管理员下架的兼职不在广场列表展示（「我的接单」仍可见，避免用户找不到已接任务）
    if section == 'job' and order != 'my_tasks':
        posts_query = posts_query.filter(job_admin_disabled=False)

    # 发布者下架的任务不在广场展示（但"我的发布"仍可见）
    if section == 'job' and order not in ['my_tasks', 'my_posts']:
        posts_query = posts_query.filter(publisher_disabled=False)

    # 对于兼职任务，显示可以接单的任务（名额未满的任务）
    # 但在"我的接单"视图中，需要显示所有用户接过的任务
    if section == 'job' and order != 'my_tasks':
        from django.db.models import Exists, OuterRef, Count, Q
        # 显示名额未满的任务（活跃接单数量 < 任务限制数量）
        # 活跃接单指状态为'accepted'或'in_progress'的分配
        posts_query = posts_query.annotate(
            active_accepted_count=Count('assignments', filter=Q(assignments__status__in=['accepted', 'in_progress']))
        ).filter(
            Q(active_accepted_count__lt=F('task_limit'))  # 活跃名额未满
        )

    # 添加答案数量统计
    posts_query = posts_query.annotate(answers_count=Count('answers'))

    # 排序
    if order == 'latest':
        posts_query = posts_query.order_by('-created_at')
    elif order == 'popular':
        posts_query = posts_query.order_by('-views')
    elif order == 'hot':
        # 兼职任务：按接单人数排序；问答区：按回答数排序
        if section == 'job':
            from django.db.models import Count
            posts_query = posts_query.annotate(
                accepted_count_ann=Count('assignments', filter=Q(assignments__status__in=['accepted', 'in_progress']))
            ).order_by('-accepted_count_ann', '-reward_money')
        else:
            posts_query = posts_query.order_by('-answers_count')
    elif order == 'reward':
        posts_query = posts_query.order_by('-reward_money')
    elif order == 'unanswered':
        # 兼职任务：只显示没有活跃接单的任务（名额未满且无人接单）
        # 问答区：显示没有回答的问题
        if section == 'job':
            # 兼职任务：显示没有活跃接单的任务
            posts_query = posts_query.annotate(
                active_accepted_count=Count('assignments', filter=Q(assignments__status__in=['accepted', 'in_progress', 'completed']))
            ).filter(
                Q(active_accepted_count=0)  # 没有人接单或所有接单都完成了
            )
        else:
            posts_query = posts_query.filter(answers_count=0)
    elif order == 'my_answers':
        # 筛选用户回答过的问题
        answered_post_ids = Answer.objects.filter(
            author=request.user,
            status__in=['pending', 'approved']
        ).values_list('question_id', flat=True).distinct()
        posts_query = posts_query.filter(id__in=answered_post_ids).order_by('-created_at')
    elif order == 'my_tasks':
        # 筛选用户接过的所有兼职任务（包括已完成的）
        assigned_task_ids = TaskAssignment.objects.filter(
            assignee=request.user,
            status__in=['accepted', 'in_progress', 'completed']  # 显示所有接过的任务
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
            # 检查并处理超时接单：自动取消超时接单，使任务重新上架
            now = timezone.now()
            deadline_hours = getattr(post, 'deadline_hours', 6)
            overdue_assignments = TaskAssignment.objects.filter(
                task=post,
                status__in=['accepted', 'in_progress'],
                created_at__lt=now - timezone.timedelta(hours=deadline_hours)
            )
            for assignment in overdue_assignments:
                # 扣除超时者虚拟币作为处罚
                penalty = int(float(assignment.reward_money) // 2) if assignment.reward_money else SystemSettings.get_int('task_overdue_penalty', 5)
                if assignment.assignee.profile.coin >= penalty:
                    assignment.assignee.profile.coin -= penalty
                    assignment.assignee.profile.save()
                    CoinTransaction.objects.create(
                        user=assignment.assignee,
                        amount=-penalty,
                        transaction_type='task_overdue_penalty',
                        description=f'任务超时，系统自动取消接单，扣除{penalty}虚拟币',
                        admin_user=post.author
                    )
                # 更新接单状态为已取消
                assignment.status = 'cancelled'
                assignment.save()

                # 通知接单者
                Notification.objects.create(
                    recipient=assignment.assignee,
                    notification_type='task_timeout',
                    title='任务超时已自动取消',
                    content=f'您接取的任务"{post.title}"因超时未完成已被系统自动取消，扣除{penalty}虚拟币。',
                    related_task=post
                )

                # 通知发布者：任务超时被取消
                Notification.objects.create(
                    recipient=post.author,
                    notification_type='task_timeout',
                    title='任务超时已自动取消',
                    content=f'您发布的任务"{post.title}"因接单者超时未完成已被系统自动取消，任务已重新上架。',
                    related_task=post
                )

            # 计算活跃的已接受任务的数量（排除已取消的）
            accepted_count = TaskAssignment.objects.filter(
                task=post,
                status__in=['accepted', 'in_progress']  # 只统计活跃分配
            ).count()

            # 计算截止时间（如果有人接单）
            if accepted_count > 0:
                first_assignment = TaskAssignment.objects.filter(task=post, status__in=['accepted', 'in_progress']).order_by('created_at').first()
                if first_assignment:
                    deadline = first_assignment.created_at + timezone.timedelta(hours=deadline_hours)

            if accepted_count >= task_limit:
                task_status = 'full'
            elif accepted_count > 0:
                task_status = 'in_progress'
            else:
                task_status = 'available'

        # 检查当前用户是否已经接了这个任务以及任务状态
        is_accepted_by_me = False
        task_completed_by_me = False

        # 对于"我的接单"视图，检查实际的任务分配状态
        if order == 'my_tasks':
            # 虽然查询已经过滤了进行中的任务，但这里还是要检查实际状态
            assignment = TaskAssignment.objects.filter(
                task=post,
                assignee=request.user
            ).first()
            if assignment:
                if assignment.status == 'completed':
                    task_completed_by_me = True
                elif assignment.status in ['accepted', 'in_progress']:
                    is_accepted_by_me = True
        elif section == 'job':
            assignment = TaskAssignment.objects.filter(
                task=post,
                assignee=request.user
            ).first()
            if assignment:
                if assignment.status == 'completed':
                    task_completed_by_me = True
                elif assignment.status in ['accepted', 'in_progress']:
                    is_accepted_by_me = True

        posts_data.append({
            "id": post.id,
            "title": post.title,
            "excerpt": excerpt,
            "author": post.author.get_full_name() or post.author.username,
            "author_id": post.author.id,
            "is_own_post": post.author.id == request.user.id,
            "is_accepted_by_me": is_accepted_by_me,
            "task_completed_by_me": task_completed_by_me,
            "answers": post.answers_count,
            "views": post.views,
            "tags": tags,
            "type": section,
            "reward": float(post.reward_money),
            "created_at": timezone.localtime(post.created_at).strftime('%Y-%m-%d %H:%M'),
            "task_status": task_status,
            "accepted_count": accepted_count,
            "task_limit": task_limit,
            "deadline": timezone.localtime(deadline).strftime('%Y-%m-%d %H:%M') if deadline else None,
            "deadline_hours": post.deadline_hours if section == 'job' else None,
            "contact_info": post.contact_info if section == 'job' else None,
        })

    # 如果没有真实数据，返回测试数据
    # 但是对于"我的接单"，如果没有真实任务就返回空列表
    if not posts_data:
        if order == 'my_tasks':
            posts_data = []  # 我的接单没有任务时返回空列表
        elif section == 'qa':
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

        # 从系统设置读取发布问答/兼职消耗的虚拟币数量
        if section == 'job':
            coin_cost = SystemSettings.get_int('job_post_cost', 3)  # 发布兼职任务
        else:
            coin_cost = SystemSettings.get_int('qa_post_cost', 5) if post_type == 'qa' else SystemSettings.get_int('job_post_cost', 3)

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
        # 从系统设置读取任务默认时限
        task_deadline_hours = SystemSettings.get_int('task_deadline_hours', 6)
        deadline_hours = data.get("deadline_hours", task_deadline_hours) if section == 'job' else 0

        # 根据帖子类型设置任务限制：兼职有任务限制，问答没有
        post_task_limit = data.get("task_limit", SystemSettings.get_int('task_default_limit', 1)) if section == 'job' else 0

        post = Post.objects.create(
            title=title,
            content=content,
            section=section,
            author=user,
            reward_money=reward_money,
            tags=data.get("tags", ""),
            task_limit=post_task_limit,
            deadline_hours=deadline_hours,
            contact_info=data.get("contact_info", "").strip() if section == 'job' else "",
            status='approved'  # 发布内容直接通过审核
        )

        # 如果是兼职任务，创建任务分配记录
        if section == 'job':
            # 这里可以添加任务特定的字段处理
            pass

        # 如果问答帖子设置了悬赏虚拟币，先扣除并记录
        if section == 'qa' and reward_money > 0:
            if profile.coin < reward_money:
                return JsonResponse({"message": f"虚拟币不足悬赏金额，需要{reward_money}个虚拟币"}, status=400)

            # 扣除悬赏虚拟币
            profile.coin -= reward_money
            profile.save()

            # 创建悬赏虚拟币扣除记录
            CoinTransaction.objects.create(
                user=user,
                amount=-reward_money,
                transaction_type='qa_reward_locked',
                description=f'发布问答帖子 {post.id}，悬赏 {reward_money} 虚拟币',
            )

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
            "reward_coins": reward_money if section == 'qa' else 0,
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
            'time': timezone.localtime(answer.created_at).strftime('%Y-%m-%d %H:%M'),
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
        # 检查当前用户是否点赞过
        user_liked = AnswerLike.objects.filter(user=request.user, answer=answer).exists()
        result.append({
            'id': answer.id,
            'content': answer.content,
            'author': answer.author.get_full_name() or answer.author.username,
            'author_id': answer.author.id,
            'avatar': getattr(answer.author.profile, 'avatar', None) and request.build_absolute_uri('/media/' + answer.author.profile.avatar.name) or '',
            'time': timezone.localtime(answer.created_at).strftime('%Y-%m-%d %H:%M'),
            'likes': answer.likes,
            'is_accepted': answer.is_accepted,
            'reward_coins': answer.reward_coins,
            'user_liked': user_liked  # 添加用户是否点赞过
        })

    # 添加禁止缓存的头，确保每次请求都获取最新数据
    response = JsonResponse(result, safe=False)
    response['Cache-Control'] = 'no-cache, no-store, must-revalidate'
    response['Pragma'] = 'no-cache'
    response['Expires'] = '0'
    return response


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

    # 检查不能采纳自己的答案
    if answer.author == request.user:
        return JsonResponse({'message': '不能采纳自己的答案'}, status=403)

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
    reward_coins = int(answer.question.reward_money) if answer.question.reward_money else 0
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


@csrf_exempt
@require_GET
def qa_task_publisher_rank(request: HttpRequest):
    """获取任务发布者排行榜"""
    # 基于发布任务数量和任务活跃度来排名
    from django.db.models import Count, Sum
    from django.contrib.auth.models import User

    # 统计每个用户的任务数量和总活跃接单数
    task_stats = Post.objects.filter(
        section='job',
        status__in=['pending', 'approved']  # 只统计审核通过的任务
    ).values('author').annotate(
        task_count=Count('id'),
        total_accepted=Count('assignments')  # 总分配数量作为活跃度指标
    ).order_by('-total_accepted', '-task_count')[:10]  # 按活跃度排序，取前10名

    ranks = []
    for stat in task_stats:
        try:
            user = User.objects.get(id=stat['author'])
            ranks.append({
                'name': user.get_full_name() or user.username,
                'count': stat['task_count'],  # 任务数量
                'likes': stat['total_accepted'] or 0,  # 总接单数（用likes字段存储）
                'score': stat['task_count'] + (stat['total_accepted'] or 0)  # 综合得分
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

    if getattr(task, 'job_admin_disabled', False):
        return JsonResponse({'message': '该任务已下架，暂时无法接单'}, status=400)

    # 获取任务人数限制
    task_limit = getattr(task, 'task_limit', 1)
    
    # 计算当前活跃的已接受任务数量（只统计 accepted 和 in_progress 状态）
    active_accepted_count = TaskAssignment.objects.filter(
        task=task,
        status__in=['accepted', 'in_progress']
    ).count()
    
    # 检查任务名额是否已满
    if active_accepted_count >= task_limit:
        return JsonResponse({'message': f'任务名额已满（{task_limit}人）'}, status=400)

    # 检查用户是否已经接受过这个任务（活跃状态）
    user_assignment = TaskAssignment.objects.filter(
        task=task, 
        assignee=request.user,
        status__in=['accepted', 'in_progress']
    ).exists()
    if user_assignment:
        return JsonResponse({'message': '您已经接过这个任务了'}, status=400)

    # 检查每天接单数量限制（从系统设置读取，默认5单）
    from datetime import timedelta
    today_start = timezone.now().replace(hour=0, minute=0, second=0, microsecond=0)
    daily_accepted_count = TaskAssignment.objects.filter(
        assignee=request.user,
        created_at__gte=today_start,
        status__in=['accepted', 'in_progress', 'completed']
    ).count()
    max_daily_tasks = SystemSettings.get_int('max_daily_tasks', 5)
    if daily_accepted_count >= max_daily_tasks:
        return JsonResponse({
            'message': f'您今天已接了 {daily_accepted_count} 单，达到每天接单上限（{max_daily_tasks}单），请明天再来接单',
            'code': 'max_daily_reached',
            'daily_count': daily_accepted_count,
            'max_daily': max_daily_tasks
        }, status=400)

    # 获取用户填写的联系方式
    import json
    try:
        data = json.loads(request.body.decode("utf-8"))
        assignee_contact = data.get('assignee_contact', '').strip()
    except:
        assignee_contact = ''

    # 创建任务分配记录
    assignment = TaskAssignment.objects.create(
        task=task,
        assignee=request.user,
        status='accepted',
        reward_money=task.reward_money,
        assignee_contact=assignee_contact
    )

    # 通知任务发布者
    Notification.objects.create(
        recipient=task.author,
        notification_type='task_accepted',
        title='有新用户接单',
        content=f'用户"{request.user.get_full_name() or request.user.username}"已接取您的任务"{task.title}"，请等待其完成。',
        related_task=task,
        related_assignment=assignment
    )

    # 计算更新后的活跃接单数量
    new_active_count = active_accepted_count + 1
    is_full = new_active_count >= task_limit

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
        'message': '任务接单成功！',
        'assignment_id': assignment.id,
        'notification_sent': True,
        'is_full': is_full,
        'active_count': new_active_count,
        'task_limit': task_limit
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
        # 从系统设置读取任务超时处罚虚拟币数量
        penalty_amount = SystemSettings.get_int('task_overdue_penalty', 100)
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

    # 创建通知给接收者
    Notification.objects.create(
        recipient=assignment.assignee,
        notification_type='task_cancelled',
        title='任务被发布者取消',
        content=f'您接取的任务"{assignment.task.title}"已被发布者取消。如有疑问，请联系发布者。',
        related_task=assignment.task,
        related_assignment=assignment
    )

    # 返回成功响应，包含通知信息
    return JsonResponse({
        "message": "任务已取消，接收者已收到通知",
        "notification_sent": True
    })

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
    """发布者下架任务（软删除，任务不在广场展示，可在"我的发布"中查看）"""
    try:
        task = Post.objects.get(id=task_id, section='job')
    except Post.DoesNotExist:
        return JsonResponse({'message': '任务不存在'}, status=404)

    # 检查是否是任务发布者
    if task.author != request.user:
        return JsonResponse({'message': '只有任务发布者才能下架任务'}, status=403)

    # 检查是否有正在进行的任务分配
    active_assignments = TaskAssignment.objects.filter(
        task=task,
        status__in=['accepted', 'in_progress']
    ).exists()

    if active_assignments:
        return JsonResponse({'message': '任务有正在进行的接单，无法下架'}, status=400)

    # 软删除：标记为发布者下架
    task.publisher_disabled = True
    task.save(update_fields=['publisher_disabled'])

    # 取消所有未完成的接单记录
    TaskAssignment.objects.filter(task=task).update(status='cancelled')

    # 记录操作日志
    OperationLog.objects.create(
        operator=request.user,
        module='content',
        action='disable',
        description=f'发布者下架兼职任务 {task_id}: {task.title}',
        target_type='post',
        target_id=task_id,
        ip_address=request.META.get('REMOTE_ADDR'),
        user_agent=request.META.get('HTTP_USER_AGENT', '')[:500]
    )

    return JsonResponse({
        'message': '任务已下架，可在"我的发布"中查看'
    })


@csrf_exempt
@login_required
@require_POST
def qa_question_delete(request: HttpRequest, question_id: int):
    """发布者删除/下架问答帖子"""
    try:
        task = Post.objects.get(id=question_id, section='qa')
    except Post.DoesNotExist:
        return JsonResponse({'message': '问题不存在'}, status=404)

    # 检查是否是问题发布者
    if task.author != request.user:
        return JsonResponse({'message': '只有问题发布者才能删除问题'}, status=403)

    # 如果有悬赏虚拟币且没有答案被采纳，退还悬赏虚拟币
    if task.reward_money > 0:
        # 检查是否有被采纳的答案
        has_accepted_answer = Answer.objects.filter(
            question=task,
            is_accepted=True
        ).exists()

        if not has_accepted_answer:
            # 退还悬赏虚拟币给发布者
            task.author.profile.coin += task.reward_money
            task.author.profile.save()

            # 创建退还虚拟币的交易记录
            CoinTransaction.objects.create(
                user=task.author,
                amount=task.reward_money,
                transaction_type='qa_reward_refund',
                description=f'删除问答帖子 {question_id}，退还悬赏 {task.reward_money} 虚拟币',
            )

    # 删除问题的所有答案
    Answer.objects.filter(question=task).delete()
    task.delete()

    # 记录操作日志
    OperationLog.objects.create(
        operator=request.user,
        module='content',
        action='delete',
        description=f'发布者删除问答帖子 {question_id}: {task.title}',
        target_type='post',
        target_id=question_id,
        ip_address=request.META.get('REMOTE_ADDR'),
        user_agent=request.META.get('HTTP_USER_AGENT', '')[:500]
    )

    return JsonResponse({
        'message': '问题已成功删除'
    })


@csrf_exempt
@login_required
@require_POST
def qa_task_republish(request: HttpRequest, task_id: int):
    """发布者重新发布任务（重新激活，使任务重新可接单）"""
    try:
        task = Post.objects.get(id=task_id, section='job')
    except Post.DoesNotExist:
        return JsonResponse({'message': '任务不存在'}, status=404)

    # 检查是否是任务发布者
    if task.author != request.user:
        return JsonResponse({'message': '只有任务发布者才能重新发布任务'}, status=403)

    # 检查是否有正在进行的任务分配（有则不能重新发布）
    active_assignments = TaskAssignment.objects.filter(
        task=task,
        status__in=['accepted', 'in_progress']
    ).exists()

    if active_assignments:
        return JsonResponse({'message': '任务有正在进行的接单，无法重新发布'}, status=400)

    # 取消所有旧的接单记录（使任务可重新接单）
    old_assignments = TaskAssignment.objects.filter(task=task)
    old_count = old_assignments.count()
    old_assignments.delete()

    # 重新上架：取消发布者下架标记
    task.publisher_disabled = False
    task.save(update_fields=['publisher_disabled'])

    # 记录操作日志
    OperationLog.objects.create(
        operator=request.user,
        module='content',
        action='republish',
        description=f'发布者重新发布兼职任务 {task_id}: {task.title}（清理{old_count}条旧接单记录）',
        target_type='post',
        target_id=task_id,
        ip_address=request.META.get('REMOTE_ADDR'),
        user_agent=request.META.get('HTTP_USER_AGENT', '')[:500]
    )

    return JsonResponse({
        'message': '任务已重新发布，可重新接单',
        'task_id': task_id,
        'old_assignments_cleared': old_count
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
        task_limit = data.get("task_limit", SystemSettings.get_int('task_default_limit', 1))
        # 从系统设置读取任务默认时限
        task_deadline_hours = SystemSettings.get_int('task_deadline_hours', 6)
        deadline_hours = data.get("deadline_hours", task_deadline_hours)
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

    assignments = TaskAssignment.objects.filter(task=task).select_related('assignee', 'assignee__profile').order_by('-created_at')

    result = []
    for assignment in assignments:
        result.append({
            'id': assignment.id,
            'assignee': {
                'id': assignment.assignee.id,
                'username': assignment.assignee.username,
                'name': assignment.assignee.get_full_name() or assignment.assignee.username,
                'contact_info': assignment.assignee_contact or '未填写'
            },
            'status': assignment.status,
            'status_display': assignment.get_status_display(),
            'created_at': timezone.localtime(assignment.created_at).strftime('%Y-%m-%d %H:%M'),
            'can_cancel': assignment.status not in ['completed', 'cancelled']
        })

    return JsonResponse({
        'task': {
            'id': task.id,
            'title': task.title,
            'content': task.content,
            'accepted_count': len([a for a in result if a['status'] in ['accepted', 'in_progress']]),
            'task_limit': task.task_limit,
            'reward': float(task.reward_money) if task.reward_money else 0,
            'deadline_hours': task.deadline_hours,
            'contact_info': task.contact_info,
        },
        'assignments': result
    }, safe=False)


@require_GET
def qa_notifications(request: HttpRequest):
    """获取用户的通知列表"""
    notifications = Notification.objects.filter(recipient=request.user).order_by('-created_at')

    result = []
    for notification in notifications[:10]:  # 限制最多返回10条
        result.append({
            'id': notification.id,
            'type': notification.notification_type,
            'type_display': notification.get_notification_type_display(),
            'title': notification.title,
            'content': notification.content,
            'is_read': notification.is_read,
            'created_at': timezone.localtime(notification.created_at).strftime('%Y-%m-%d %H:%M'),
            'related_task_id': notification.related_task.id if notification.related_task else None,
            'related_task_title': notification.related_task.title if notification.related_task else None,
            'related_lostfound_id': notification.related_lostfound.id if notification.related_lostfound else None,
            'related_lostfound_item': notification.related_lostfound.item if notification.related_lostfound else None
        })

    # 计算未读通知数量
    unread_count = Notification.objects.filter(recipient=request.user, is_read=False).count()

    resp = JsonResponse({
        'notifications': result,
        'unread_count': unread_count,
        'has_more': notifications.count() > 10  # 标记是否还有更多
    })
    # 禁止缓存：否则标记已读后 GET 仍可能拿到旧列表，角标与列表不更新（仅开控制台禁用缓存时正常）
    resp['Cache-Control'] = 'no-store, no-cache, must-revalidate, max-age=0'
    resp['Pragma'] = 'no-cache'
    return resp


@require_GET
def qa_notifications_all(request: HttpRequest):
    """获取用户的通知列表（支持分页）"""
    page = int(request.GET.get('page', 1))
    page_size = 10
    offset = (page - 1) * page_size

    notifications = Notification.objects.filter(recipient=request.user).order_by('-created_at')
    total = notifications.count()
    total_pages = (total + page_size - 1) // page_size  # 向上取整

    result = []
    for notification in notifications[offset:offset + page_size]:
        result.append({
            'id': notification.id,
            'type': notification.notification_type,
            'type_display': notification.get_notification_type_display(),
            'title': notification.title,
            'content': notification.content,
            'is_read': notification.is_read,
            'created_at': timezone.localtime(notification.created_at).strftime('%Y-%m-%d %H:%M'),
            'related_task_id': notification.related_task.id if notification.related_task else None,
            'related_task_title': notification.related_task.title if notification.related_task else None,
            'related_lostfound_id': notification.related_lostfound.id if notification.related_lostfound else None,
            'related_lostfound_item': notification.related_lostfound.item if notification.related_lostfound else None
        })

    # 计算未读通知数量
    unread_count = Notification.objects.filter(recipient=request.user, is_read=False).count()

    resp = JsonResponse({
        'notifications': result,
        'unread_count': unread_count,
        'total': total,
        'page': page,
        'total_pages': total_pages,
        'has_more': page < total_pages
    })
    resp['Cache-Control'] = 'no-store, no-cache, must-revalidate, max-age=0'
    resp['Pragma'] = 'no-cache'
    return resp


@require_POST
def qa_notification_mark_read(request: HttpRequest, notification_id: int):
    """标记通知为已读"""
    try:
        notification = Notification.objects.get(id=notification_id, recipient=request.user)
        notification.is_read = True
        notification.save()
        return JsonResponse({'success': True, 'message': '已标记为已读'})
    except Notification.DoesNotExist:
        return JsonResponse({'success': False, 'message': '通知不存在'}, status=404)


@require_POST
def qa_notification_mark_all_read(request: HttpRequest):
    """标记所有通知为已读"""
    Notification.objects.filter(recipient=request.user, is_read=False).update(is_read=True)
    return JsonResponse({'success': True, 'message': '已标记所有通知为已读'})


@csrf_exempt
@login_required
@require_GET
def qa_my_tasks(request: HttpRequest):
    """获取我的任务列表（显示进行中的任务和已过期的任务）"""
    from django.db import transaction

    # 获取默认时限设置
    default_deadline_hours = SystemSettings.get_int('task_deadline_hours', 6)

    # 只显示进行中的任务（不显示已取消和已完成的）
    assignments = TaskAssignment.objects.filter(
        assignee=request.user,
        status__in=['accepted', 'in_progress']
    ).select_related('task')

    result = []
    now = timezone.now()
    expired_count = 0
    cancelled_count = 0

    with transaction.atomic():
        for assignment in assignments:
            # 获取任务的时限，如果为 None 或 0 则使用默认值
            deadline_hours = getattr(assignment.task, 'deadline_hours', None)
            # 确保 deadline_hours 是有效值（大于0）
            if not deadline_hours or deadline_hours <= 0:
                deadline_hours = default_deadline_hours

            # 使用当前assignment的接单时间来计算截止时间
            # 这是用户实际接单的时间，是正确的
            effective_created_at = assignment.created_at
            deadline = effective_created_at + timezone.timedelta(hours=deadline_hours)
            is_expired = now > deadline

            # 统计已过期和已取消的任务
            if assignment.status == 'cancelled':
                cancelled_count += 1
                # 如果已经被取消但余额不足，则恢复为进行中（允许用户查看）
                if is_expired:
                    continue  # 跳过已取消的任务
            elif is_expired:
                expired_count += 1

            # 获取发布者的联系方式
            publisher_contact = assignment.task.contact_info or "暂未填写"

            result.append({
                'id': assignment.id,
                'task': {
                    'id': assignment.task.id,
                    'title': assignment.task.title,
                    'content': assignment.task.content,
                    'reward_money': float(assignment.task.reward_money) if assignment.task.reward_money else 0,
                    'deadline_hours': deadline_hours,
                    'contact_info': assignment.task.contact_info or '',
                    'publisher_contact': publisher_contact,
                    'publisher_name': assignment.task.author.get_full_name() or assignment.task.author.username
                },
                'status': assignment.status,
                'status_display': assignment.get_status_display(),
                'created_at': timezone.localtime(effective_created_at).strftime('%Y-%m-%d %H:%M'),
                'completed_at': timezone.localtime(assignment.completed_at).strftime('%Y-%m-%d %H:%M') if assignment.completed_at else None,
                'reward_money': float(assignment.reward_money) if assignment.reward_money else 0,
                'contact_shared': assignment.contact_shared,
                'contact_shared_at': timezone.localtime(assignment.contact_shared_at).strftime('%Y-%m-%d %H:%M') if assignment.contact_shared_at else None,
                'is_expired': is_expired,
                'deadline': timezone.localtime(deadline).strftime('%Y-%m-%d %H:%M'),
                'remaining_seconds': max(0, int((deadline - now).total_seconds()))
            })

    return JsonResponse({
        'tasks': result,
        'expired_count': expired_count,
        'cancelled_count': cancelled_count
    })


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
        # 计算各种状态的分配数量
        active_count = TaskAssignment.objects.filter(
            task=post,
            status__in=['accepted', 'in_progress']
        ).count()

        completed_count = TaskAssignment.objects.filter(
            task=post,
            status='completed'
        ).count()

        total_assignments = TaskAssignment.objects.filter(task=post).count()

        result.append({
            'id': post.id,
            'title': post.title,
            'content': post.content,
            'reward_money': float(post.reward_money),
            'task_limit': post.task_limit,
            'deadline_hours': post.deadline_hours,
            'contact_info': post.contact_info,
            'status': post.status,
            'publisher_disabled': post.publisher_disabled,  # 是否被发布者下架
            'accepted_count': active_count,  # 活跃接单数量
            'completed_count': completed_count,  # 已完成数量
            'total_assignments': total_assignments,  # 总分配数量
            'created_at': timezone.localtime(post.created_at).strftime('%Y-%m-%d %H:%M'),
            'can_edit': active_count == 0,  # 没有活跃接单时可以编辑
            'can_delete': active_count == 0,  # 没有活跃接单时可以删除
            'has_completed_assignments': completed_count > 0  # 是否有已完成的分配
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
        assignee_contact = data.get("assignee_contact", "").strip()

        # 保存用户的默认联系方式
        if assignee_contact:
            profile.default_contact = assignee_contact
            profile.save()

        # 获取任务信息
        try:
            task = Post.objects.get(id=task_id, section='job', status__in=['pending', 'approved'])
        except Post.DoesNotExist:
            return JsonResponse({"message": "任务不存在或不可接单"}, status=404)

        # 检查是否是任务发布者自己（防止自己接自己的任务）
        if task.author == user:
            return JsonResponse({"message": "不能接自己的任务"}, status=400)

        # 检查用户是否已经有进行中或已完成的任务记录
        existing_assignment = TaskAssignment.objects.filter(
            task=task,
            assignee=user,
            status__in=['accepted', 'in_progress', 'completed']
        ).first()
        if existing_assignment:
            if existing_assignment.status in ['accepted', 'in_progress']:
                return JsonResponse({"message": "您已经接过这个任务了"}, status=400)
            elif existing_assignment.status == 'completed':
                return JsonResponse({"message": "您已经完成过这个任务了"}, status=400)

        # 检查是否有已取消的记录（允许重新接单）
        cancelled_assignment = TaskAssignment.objects.filter(
            task=task,
            assignee=user,
            status='cancelled'
        ).first()

        # 从系统设置读取最大同时接单数
        max_concurrent_tasks = SystemSettings.get_int('max_concurrent_tasks', 5)
        active_assignments_count = TaskAssignment.objects.filter(
            assignee=user,
            status__in=['accepted', 'in_progress']  # 只统计真正进行中的任务
        ).count()
        if active_assignments_count >= max_concurrent_tasks:
            return JsonResponse({
                "message": f"您当前有 {active_assignments_count} 个进行中的任务，已达到同时接单上限（{max_concurrent_tasks}个），请先完成当前任务后再接新任务",
                "code": "max_concurrent_reached",
                "current_count": active_assignments_count,
                "max_count": max_concurrent_tasks
            }, status=400)

        # 计算当前已接受任务的数量（只统计进行中的，排除已取消和已完成的）
        accepted_count = TaskAssignment.objects.filter(
            task=task,
            status__in=['accepted', 'in_progress']
        ).count()
        task_limit = getattr(task, 'task_limit', 1)  # 默认任务限制为1人

        if accepted_count >= task_limit:
            return JsonResponse({"message": "任务名额已满"}, status=400)

        # 使用事务确保数据一致性
        with transaction.atomic():
            # 如果有已取消的记录，更新它；否则创建新记录
            if cancelled_assignment:
                cancelled_assignment.status = 'accepted'
                cancelled_assignment.reward_money = task.reward_money
                cancelled_assignment.assignee_contact = assignee_contact
                cancelled_assignment.contact_shared = True
                cancelled_assignment.contact_shared_at = timezone.now()
                cancelled_assignment.completed_at = None
                cancelled_assignment.created_at = timezone.now()  # 重置接单时间
                cancelled_assignment.save()
                assignment = cancelled_assignment
            else:
                # 创建任务分配记录
                assignment = TaskAssignment.objects.create(
                    task=task,
                    assignee=user,
                    status='accepted',  # 直接设为已接受状态
                    reward_money=task.reward_money,
                    assignee_contact=assignee_contact,  # 保存接单者的联系方式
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

        # 通知任务发布者
        Notification.objects.create(
            recipient=task.author,
            notification_type='task_accepted',
            title='有新用户接单',
            content=f'用户"{user.get_full_name() or user.username}"已接取您的任务"{task.title}"，请等待其完成。',
            related_task=task,
            related_assignment=assignment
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
def qa_abandon_task(request: HttpRequest):
    """放弃任务（接单者主动放弃超时任务）"""
    import json
    from django.db import transaction

    user = request.user
    profile = user.profile

    try:
        data = json.loads(request.body.decode("utf-8"))
        assignment_id = data.get("assignment_id")

        if not assignment_id:
            return JsonResponse({"message": "缺少任务分配ID"}, status=400)

        # 获取任务分配记录
        try:
            assignment = TaskAssignment.objects.select_related('task').get(
                id=assignment_id,
                assignee=user
            )
        except TaskAssignment.DoesNotExist:
            return JsonResponse({"message": "任务记录不存在"}, status=404)

        # 检查任务状态
        if assignment.status not in ['accepted', 'in_progress']:
            return JsonResponse({"message": f"当前任务状态为{assignment.get_status_display()}，无法放弃"}, status=400)

        # 检查是否超时
        task = assignment.task
        deadline_hours = getattr(task, 'deadline_hours', None)
        if not deadline_hours or deadline_hours <= 0:
            deadline_hours = SystemSettings.get_int('task_deadline_hours', 6)
        deadline = assignment.created_at + timezone.timedelta(hours=deadline_hours)
        is_overdue = timezone.now() > deadline

        # 使用事务确保数据一致性
        with transaction.atomic():
            penalty = 0
            if is_overdue:
                # 超时放弃：扣除一半悬赏作为罚款（取整，避免小数）
                penalty = int(assignment.reward_money // 2)
                # 只有虚拟币余额足够时才扣除
                if profile.coin >= penalty:
                    profile.coin -= penalty
                    profile.save()
                else:
                    # 余额不足，提示用户
                    penalty = 0  # 实际未扣除

            # 更新任务状态为已取消
            assignment.status = 'cancelled'
            assignment.completed_at = timezone.now()
            assignment.save()

            # 通知任务发布者：有人放弃了任务，任务重新上架
            Notification.objects.create(
                recipient=task.author,
                notification_type='task_abandoned',
                title='接单者放弃了任务',
                content=f'用户"{user.get_full_name() or user.username}"放弃了任务"{task.title}"，任务已重新上架，可被其他人接单。',
                related_task=task,
                related_assignment=assignment
            )

            # 记录操作日志
            OperationLog.objects.create(
                operator=user,
                module='task',
                action='abandon',
                description=f'用户放弃任务 {task.id}: {task.title}，扣除{penalty}虚拟币' if penalty > 0 else f'用户放弃任务 {task.id}: {task.title}',
                target_type='task_assignment',
                target_id=assignment.id,
                ip_address=request.META.get('REMOTE_ADDR'),
                user_agent=request.META.get('HTTP_USER_AGENT', '')[:500]
            )

        # 刷新虚拟币余额
        profile.refresh_from_db()

        # 返回扣费信息
        return JsonResponse({
            "message": "已放弃任务",
            "penalty": penalty,
            "penalty_skipped": penalty == 0 and is_overdue,
            "current_coin": int(profile.coin)
        })

    except json.JSONDecodeError:
        return JsonResponse({"message": "请求格式错误"}, status=400)
    except Exception as e:
        return JsonResponse({"message": f"放弃任务失败: {str(e)}"}, status=400)


def qa_complete_task(request: HttpRequest):
    """完成任务"""
    import json
    from django.db import transaction

    user = request.user
    profile = user.profile

    try:
        data = json.loads(request.body.decode("utf-8"))

        # 支持两种参数：task_id（Post的ID）或 assignment_id（TaskAssignment的ID）
        task_id = data.get("task_id")
        assignment_id = data.get("assignment_id")

        assignment = None

        # 优先使用assignment_id
        if assignment_id:
            try:
                assignment = TaskAssignment.objects.get(
                    id=assignment_id,
                    assignee=user
                )
                task = assignment.task
            except TaskAssignment.DoesNotExist:
                return JsonResponse({"message": "任务分配记录不存在"}, status=404)
        elif task_id:
            # 通过task_id查找
            try:
                task = Post.objects.get(id=task_id, section='job')
            except Post.DoesNotExist:
                return JsonResponse({"message": "任务不存在"}, status=404)

            # 获取用户的任务分配记录
            try:
                assignment = TaskAssignment.objects.get(
                    task=task,
                    assignee=user
                )
            except TaskAssignment.DoesNotExist:
                return JsonResponse({"message": "您没有接此任务"}, status=403)
        else:
            return JsonResponse({"message": "缺少task_id或assignment_id参数"}, status=400)

        # 检查任务状态
        if assignment.status == 'cancelled':
            return JsonResponse({"message": "该任务已被回收", "task_cancelled": True}, status=400)
        elif assignment.status == 'completed':
            return JsonResponse({"message": "任务已完成"}, status=400)
        elif assignment.status not in ['accepted', 'in_progress']:
            return JsonResponse({"message": "任务状态不允许完成"}, status=400)

        # 检查是否超时
        deadline = assignment.created_at + timezone.timedelta(hours=getattr(task, 'deadline_hours', 6))
        is_overdue = timezone.now() > deadline

        # 使用事务确保数据一致性
        with transaction.atomic():
            if is_overdue:
                # 超时处理：扣除虚拟币罚款
                penalty = assignment.reward_money // 2  # 扣除一半悬赏作为罚款
                if profile.coin >= penalty:
                    profile.coin -= penalty
                    profile.save()

                    # 更新任务分配状态为已取消（因为超时）
                    assignment.status = 'cancelled'
                    assignment.completed_at = timezone.now()
                    assignment.save()

                    # 记录操作日志
                    OperationLog.objects.create(
                        operator=user,
                        module='task',
                        action='overdue',
                        description=f'任务超时完成 {task.id}: {task.title}，扣除{penalty}虚拟币',
                        target_type='task_assignment',
                        target_id=assignment.id,
                        ip_address=request.META.get('REMOTE_ADDR'),
                        user_agent=request.META.get('HTTP_USER_AGENT', '')[:500]
                    )

                    return JsonResponse({
                        "message": f"任务已超时，扣除{penalty}虚拟币罚款",
                        "penalty": penalty,
                        "remaining_coin": profile.coin
                    })
                else:
                    return JsonResponse({"message": "任务已超时，虚拟币不足以支付罚款"}, status=400)
            else:
                    # 正常完成：发放固定1虚拟币奖励
                    # 注：悬赏金额(reward_money)是线下现金交易，不计入虚拟币奖励
                    task_reward = 1  # 完成兼职任务固定获得1虚拟币
                    profile.coin += task_reward
                    profile.save()

                    # 更新任务分配状态为已完成
                    assignment.status = 'completed'
                    assignment.completed_at = timezone.now()
                    assignment.save()

                    # 记录操作日志
                    OperationLog.objects.create(
                        operator=user,
                        module='task',
                        action='complete',
                        description=f'完成任务 {task.id}: {task.title}，获得{task_reward}虚拟币',
                        target_type='task_assignment',
                        target_id=assignment.id,
                        ip_address=request.META.get('REMOTE_ADDR'),
                        user_agent=request.META.get('HTTP_USER_AGENT', '')[:500]
                    )

                    return JsonResponse({
                        "message": "任务完成！奖励已发放",
                        "reward": task_reward,
                        "remaining_coin": int(profile.coin)
                    })

    except json.JSONDecodeError:
        return JsonResponse({"message": "请求格式错误"}, status=400)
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

        # 近7天每日新增用户趋势
        today = timezone.now().date()
        activity_trend = {
            'labels': [],
            'data': []
        }

        for i in range(6, -1, -1):
            date = today - timedelta(days=i)
            count = User.objects.filter(date_joined__date=date).count()
            activity_trend['labels'].append(date.strftime('%m-%d'))
            activity_trend['data'].append(count)

        pending_reports = ViolationReport.objects.filter(status='pending').count()

        # 今日虚拟币交易统计
        today_transactions = CoinTransaction.objects.filter(created_at__date=today)
        today_coin_amount = today_transactions.filter(amount__gt=0).aggregate(
            total=Sum('amount')
        )['total'] or 0
        today_coin_count = today_transactions.count()

        return JsonResponse({
            'total_users': total_users,
            'active_users': active_users,
            'total_posts': total_posts,
            'total_coins': total_coins,
            'user_roles': user_roles,
            'activity_trend': activity_trend,
            'pending_reports': pending_reports,
            'today_coin_amount': today_coin_amount,
            'today_coin_count': today_coin_count,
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
            # 获取角色显示名称
            role = profile.role if profile else 'unknown'
            role_display = dict(profile.ROLE_CHOICES).get(role, role) if profile else '未知'
            # 获取学号/工号（根据角色返回对应字段）
            if profile and profile.role == 'student':
                id_number = profile.student_id or ''
            elif profile and profile.role == 'teacher':
                id_number = profile.teacher_id or ''
            else:
                id_number = ''
            users_data.append({
                'id': user.id,
                'username': user.username,
                'email': user.email,
                'role': role,
                'role_display': role_display,
                'is_active': user.is_active,
                'date_joined': user.date_joined.isoformat(),
                'last_login': user.last_login.isoformat() if user.last_login else None,
                'student_id': id_number,  # 学号/工号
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


# ===============================
# 问答/兼职管理API（新增）
# ===============================

@admin_api_must_login
@require_GET
def admin_qa_questions_api(request):
    """管理员获取问答问题列表API"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)

    try:
        from django.db.models import Exists, OuterRef

        page = int(request.GET.get('page', 1))
        search = request.GET.get('search', '')
        status_filter = request.GET.get('status', 'all')
        order = request.GET.get('order', 'latest')

        # 子查询标注每个问题是否已有被采纳的答案
        accepted_answer_subq = Answer.objects.filter(
            question=OuterRef('pk'), is_accepted=True
        )
        questions_query = (
            Post.objects.filter(section='qa')
            .select_related('author', 'author__profile')
            .annotate(
                is_resolved_ann=Exists(accepted_answer_subq),
                answers_count_ann=models.Count('answers', distinct=True),
            )
        )

        if search:
            questions_query = questions_query.filter(
                Q(title__icontains=search) | Q(content__icontains=search)
            )

        # 状态筛选：all=全部, unsolved=待解决, solved=已解决
        if status_filter == 'unsolved':
            questions_query = questions_query.filter(is_resolved_ann=False)
        elif status_filter == 'solved':
            questions_query = questions_query.filter(is_resolved_ann=True)

        if order == 'hot':
            questions_query = questions_query.order_by('-views', '-likes')
        elif order == 'reward':
            questions_query = questions_query.order_by('-reward_money')
        else:
            questions_query = questions_query.order_by('-created_at')

        paginator = Paginator(questions_query, 20)
        questions_page = paginator.get_page(page)

        questions_data = []
        for post in questions_page:
            profile = getattr(post.author, 'profile', None)
            answers_count = getattr(post, 'answers_count_ann', 0) or 0

            questions_data.append({
                'id': post.id,
                'title': post.title,
                'content': post.content[:200] if len(post.content) > 200 else post.content,
                'author_id': post.author.id,
                'author_name': post.author.username,
                'author_role': profile.role if profile else 'unknown',
                'views': post.views,
                'likes': post.likes,
                'answers': answers_count,
                'answers_count': answers_count,
                'is_resolved': post.is_resolved_ann,
                'reward': float(post.reward_money) if post.reward_money else 0,
                'tags': post.tags.split(',') if post.tags else [],
                'created_at': post.created_at.isoformat(),
            })

        return JsonResponse({
            'questions': questions_data,
            'pagination': {
                'current_page': questions_page.number,
                'total_pages': paginator.num_pages,
                'has_previous': questions_page.has_previous(),
                'has_next': questions_page.has_next(),
                'total_count': paginator.count,
            }
        })

    except Exception as e:
        return JsonResponse({"message": f"获取问题列表失败: {str(e)}"}, status=500)


@admin_api_must_login
@require_GET
def admin_qa_question_detail_api(request, question_id):
    """管理员获取问题详情API"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)

    try:
        post = Post.objects.filter(id=question_id, section='qa').select_related('author', 'author__profile').first()
        if not post:
            exists_other = Post.objects.filter(id=question_id).values_list('section', flat=True).first()
            if exists_other:
                return JsonResponse(
                    {"message": "该 ID 不是问答帖（可能为动态或兼职），请从对应板块查看"},
                    status=404,
                )
            return JsonResponse(
                {"message": "问题不存在或已删除，请刷新列表后重试"},
                status=404,
            )

        profile = getattr(post.author, 'profile', None)
        answers = Answer.objects.filter(question=post).select_related('author', 'author__profile').order_by('-likes', '-created_at')

        answers_data = []
        for answer in answers:
            answer_profile = getattr(answer.author, 'profile', None)
            answers_data.append({
                'id': answer.id,
                'content': answer.content,
                'author_id': answer.author.id,
                'author_name': answer.author.username,
                'author_role': answer_profile.role if answer_profile else 'unknown',
                'likes': answer.likes,
                'is_accepted': answer.is_accepted,
                'created_at': answer.created_at.isoformat(),
            })

        return JsonResponse({
            'question': {
                'id': post.id,
                'title': post.title,
                'content': post.content,
                'author_id': post.author.id,
                'author_name': post.author.username,
                'author_role': profile.role if profile else 'unknown',
                'views': post.views,
                'likes': post.likes,
                'reward': float(post.reward_money) if post.reward_money else 0,
                'tags': post.tags.split(',') if post.tags else [],
                'created_at': post.created_at.isoformat(),
            },
            'answers': answers_data,
            'answers_count': len(answers_data),
            'is_resolved': post.answers.filter(is_accepted=True).exists(),
        })

    except Exception as e:
        return JsonResponse({"message": f"获取问题详情失败: {str(e)}"}, status=500)


@admin_api_must_login
@require_POST
def admin_qa_question_delete_api(request, question_id):
    """管理员删除问题API"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)

    try:
        post = Post.objects.filter(id=question_id, section='qa').first()
        if not post:
            # 幂等：记录已无时仍返回 200，便于前端刷新列表，避免列表“幽灵行”反复点删除报 404
            return JsonResponse(
                {"message": "问题已不存在或已删除", "already_gone": True},
                status=200,
            )

        question_title = post.title
        post.delete()

        log_admin_operation(
            request.user, 'content', 'delete',
            f"删除问答问题：{question_title}",
            'post', question_id, request
        )

        return JsonResponse({"message": "问题已删除"})

    except Exception as e:
        return JsonResponse({"message": f"删除失败: {str(e)}"}, status=500)


@admin_api_must_login
@require_GET
def admin_qa_answers_api(request):
    """管理员获取答案列表API"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)

    try:
        page = int(request.GET.get('page', 1))
        search = request.GET.get('search', '')
        filter_kind = request.GET.get('filter', 'all')

        answers_query = Answer.objects.filter(
            question__section='qa'
        ).select_related('author', 'author__profile', 'question', 'question__author', 'question__author__profile')

        if filter_kind == 'accepted':
            answers_query = answers_query.filter(is_accepted=True)
        elif filter_kind == 'pending':
            answers_query = answers_query.filter(is_accepted=False)

        if search:
            answers_query = answers_query.filter(
                Q(content__icontains=search) |
                Q(author__username__icontains=search) |
                Q(question__title__icontains=search)
            )

        answers_query = answers_query.order_by('-likes', '-created_at')

        paginator = Paginator(answers_query, 20)
        answers_page = paginator.get_page(page)

        answers_data = []
        for answer in answers_page:
            answer_profile = getattr(answer.author, 'profile', None)
            q = answer.question
            q_author = getattr(q, 'author', None)
            q_profile = getattr(q_author, 'profile', None) if q_author else None
            answers_data.append({
                'id': answer.id,
                'content': answer.content[:200] if len(answer.content) > 200 else answer.content,
                'author_id': answer.author.id,
                'author_name': answer.author.username,
                'author_role': answer_profile.role if answer_profile else 'unknown',
                'question_id': q.id,
                'question_title': q.title[:200] if len(q.title) > 200 else q.title,
                'question': {
                    'id': q.id,
                    'title': q.title,
                    'author_name': q_author.username if q_author else '',
                    'author_role': q_profile.role if q_profile else 'unknown',
                },
                'likes': answer.likes,
                'is_accepted': answer.is_accepted,
                'created_at': answer.created_at.isoformat(),
            })

        return JsonResponse({
            'answers': answers_data,
            'pagination': {
                'current_page': answers_page.number,
                'total_pages': paginator.num_pages,
                'has_previous': answers_page.has_previous(),
                'has_next': answers_page.has_next(),
                'total_count': paginator.count,
            }
        })

    except Exception as e:
        return JsonResponse({"message": f"获取答案列表失败: {str(e)}"}, status=500)


@admin_api_must_login
@require_POST
def admin_qa_answer_delete_api(request, answer_id):
    """管理员删除答案API"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)

    try:
        answer = Answer.objects.select_related('author', 'question').filter(id=answer_id).first()
        if not answer:
            return JsonResponse(
                {"message": "答案已不存在或已删除", "already_gone": True},
                status=200,
            )

        answer_content = answer.content[:50]
        answer.delete()

        log_admin_operation(
            request.user, 'content', 'delete',
            f"删除答案：{answer_content}...",
            'answer', answer_id, request
        )

        return JsonResponse({"message": "答案已删除"})

    except Exception as e:
        return JsonResponse({"message": f"删除失败: {str(e)}"}, status=500)


@admin_api_must_login
@require_GET
def admin_qa_tasks_api(request):
    """管理员获取兼职任务列表API"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)

    try:
        from django.db.models import Count, Exists, OuterRef

        page = int(request.GET.get('page', 1))
        search = request.GET.get('search', '')
        status_filter = request.GET.get('status', 'all')
        order = request.GET.get('order', 'latest')

        # 用注解计算各任务的完成数量和是否有进行中的接单
        has_active_subq = TaskAssignment.objects.filter(
            task=OuterRef('pk'), status__in=['accepted', 'in_progress']
        )
        tasks_query = (
            Post.objects.filter(section='job')
            .select_related('author', 'author__profile')
            .annotate(
                completed_count_ann=Count(
                    'assignments',
                    filter=Q(assignments__status='completed'),
                    distinct=True
                ),
                accepted_count_ann=Count(
                    'assignments',
                    filter=Q(assignments__status__in=['accepted', 'in_progress']),
                    distinct=True
                ),
                has_active_ann=Exists(has_active_subq),
            )
        )

        if search:
            tasks_query = tasks_query.filter(
                Q(title__icontains=search) | Q(content__icontains=search)
            )

        # 状态筛选：all=全部(不含下架), active=进行中, completed=已完成, expired=已过期, disabled=已下架
        if status_filter == 'active':
            # 进行中：未达到完成数 且 管理员未下架
            tasks_query = tasks_query.filter(
                completed_count_ann__lt=F('task_limit')
            ).exclude(job_admin_disabled=True)
        elif status_filter == 'completed':
            # 已完成：达到完成数 且 管理员未下架
            tasks_query = tasks_query.filter(
                completed_count_ann__gte=F('task_limit')
            ).exclude(job_admin_disabled=True)
        elif status_filter == 'expired':
            # 已过期：没有进行中的接单 且 未达到完成数 且 管理员未下架
            tasks_query = tasks_query.filter(
                has_active_ann=False,
                completed_count_ann__lt=F('task_limit')
            ).exclude(job_admin_disabled=True)
        elif status_filter == 'disabled':
            tasks_query = tasks_query.filter(job_admin_disabled=True)
        else:
            # status=all: 显示所有任务（包括已下架的），管理员需要看到完整列表
            # 后续渲染时会根据 admin_disabled 字段判断是否显示"已下架"标签
            # 不再过滤 job_admin_disabled=False，保留所有任务
            pass

        if order == 'reward':
            tasks_query = tasks_query.order_by('-reward_money', '-created_at')
        elif order == 'popular':
            tasks_query = tasks_query.order_by('-views', '-created_at')
        else:
            tasks_query = tasks_query.order_by('-created_at')

        paginator = Paginator(tasks_query, 20)
        tasks_page = paginator.get_page(page)

        tasks_data = []
        for post in tasks_page:
            profile = getattr(post.author, 'profile', None) if post.author else None
            completed_count = post.completed_count_ann
            accepted_count = post.accepted_count_ann
            admin_off = bool(getattr(post, 'job_admin_disabled', False))

            # 计算任务状态（管理员下架时为 cancelled）
            if admin_off:
                task_status = 'cancelled'
            elif completed_count >= post.task_limit:
                task_status = 'completed'
            elif post.has_active_ann or accepted_count < post.task_limit:
                task_status = 'active'
            else:
                task_status = 'expired'

            tasks_data.append({
                'id': post.id,
                'title': post.title,
                'content': post.content[:200] if len(post.content) > 200 else post.content,
                'author_id': post.author.id,
                'author_name': post.author.username,
                'author_role': profile.role if profile else 'unknown',
                'reward': float(post.reward_money) if post.reward_money else 0,
                'task_limit': post.task_limit,
                'deadline_hours': post.deadline_hours,
                'views': post.views,
                'accepted_count': accepted_count,
                'completed_count': completed_count,
                'status': task_status,
                'admin_disabled': admin_off,
                'created_at': post.created_at.isoformat(),
            })

        return JsonResponse({
            'tasks': tasks_data,
            'pagination': {
                'current_page': tasks_page.number,
                'total_pages': paginator.num_pages,
                'has_previous': tasks_page.has_previous(),
                'has_next': tasks_page.has_next(),
                'total_count': paginator.count,
            }
        })

    except Exception as e:
        return JsonResponse({"message": f"获取任务列表失败: {str(e)}"}, status=500)


@admin_api_must_login
@require_GET
def admin_qa_task_detail_api(request, task_id):
    """管理员获取任务详情API"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)

    try:
        post = Post.objects.filter(id=task_id, section='job').select_related('author').first()
        if not post:
            return JsonResponse({"message": "任务不存在"}, status=404)

        profile = getattr(post.author, 'profile', None)
        from accounts.models import TaskAssignment
        assignments = TaskAssignment.objects.filter(task=post).select_related('assignee', 'assignee__profile').order_by('-created_at')

        assignments_data = []
        for assignment in assignments:
            assignee_profile = getattr(assignment.assignee, 'profile', None)
            assignments_data.append({
                'id': assignment.id,
                'assignee_id': assignment.assignee.id,
                'assignee_name': assignment.assignee.username,
                'assignee_role': assignee_profile.role if assignee_profile else 'unknown',
                'status': assignment.status,
                'status_display': assignment.get_status_display(),
                'reward': float(assignment.reward_money) if assignment.reward_money else 0,
                'created_at': assignment.created_at.isoformat(),
            })

        return JsonResponse({
            'task': {
                'id': post.id,
                'title': post.title,
                'content': post.content,
                'author_id': post.author.id,
                'author_name': post.author.username,
                'author_role': profile.role if profile else 'unknown',
                'reward': float(post.reward_money) if post.reward_money else 0,
                'task_limit': post.task_limit,
                'deadline_hours': post.deadline_hours,
                'contact_info': post.contact_info,
                'views': post.views,
                'admin_disabled': bool(post.job_admin_disabled),
                'created_at': post.created_at.isoformat(),
            },
            'assignments': assignments_data,
            'accepted_count': len([a for a in assignments_data if a['status'] in ['accepted', 'in_progress']]),
            'completed_count': len([a for a in assignments_data if a['status'] == 'completed']),
        })

    except Exception as e:
        return JsonResponse({"message": f"获取任务详情失败: {str(e)}"}, status=500)


@admin_api_must_login
@require_POST
def admin_qa_task_disable_api(request, task_id):
    """管理员下架任务API（不删除，学生端不可见，可重新上架）"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)

    try:
        post = Post.objects.filter(id=task_id, section='job').first()
        if not post:
            return JsonResponse({"message": "任务不存在"}, status=404)

        post.job_admin_disabled = True
        post.save(update_fields=['job_admin_disabled'])

        log_admin_operation(
            request.user, 'content', 'update',
            f"管理员下架任务：{post.title}",
            'post', task_id, request
        )

        return JsonResponse({"message": "任务已下架，学生端将不再展示"})

    except Exception as e:
        return JsonResponse({"message": f"下架失败: {str(e)}"}, status=500)


@admin_api_must_login
@require_POST
def admin_qa_task_enable_api(request, task_id):
    """管理员重新上架任务API"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)

    try:
        post = Post.objects.filter(id=task_id, section='job').first()
        if not post:
            return JsonResponse({"message": "任务不存在"}, status=404)

        post.job_admin_disabled = False
        post.save(update_fields=['job_admin_disabled'])

        log_admin_operation(
            request.user, 'content', 'update',
            f"管理员重新上架任务：{post.title}",
            'post', task_id, request
        )

        return JsonResponse({"message": "任务已重新上架"})

    except Exception as e:
        return JsonResponse({"message": f"上架失败: {str(e)}"}, status=500)


@admin_api_must_login
@require_POST
def admin_qa_task_delete_api(request, task_id):
    """管理员删除任务API（彻底删除，慎重使用）"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)

    try:
        from django.db import connection
        from accounts.models import TaskAssignment

        post = Post.objects.filter(id=task_id, section='job').first()
        if not post:
            return JsonResponse(
                {"message": "任务已不存在或已删除", "already_gone": True},
                status=200,
            )

        task_title = post.title
        TaskAssignment.objects.filter(task=post).update(status='cancelled')
        post.delete()

        # 强制关闭数据库连接，确保数据一致性
        connection.close()

        log_admin_operation(
            request.user, 'content', 'delete',
            f"管理员删除任务：{task_title}",
            'post', task_id, request
        )

        return JsonResponse({"message": "任务已删除", "deleted_id": task_id})

    except Exception as e:
        return JsonResponse({"message": f"删除任务失败: {str(e)}"}, status=500)


@admin_api_must_login
@require_GET
def admin_qa_stats_api(request):
    """管理员获取问答/兼职统计API"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)

    try:
        from django.utils import timezone
        from datetime import timedelta

        # 使用section字段过滤，qa=问答，job=兼职
        total_questions = Post.objects.filter(section='qa').count()
        total_tasks = Post.objects.filter(section='job').count()
        total_answers = Answer.objects.count()

        from accounts.models import TaskAssignment
        completed_tasks = TaskAssignment.objects.filter(status='completed').count()
        total_rewards = TaskAssignment.objects.filter(status='completed').aggregate(
            total=models.Sum('reward_money')
        )['total'] or 0

        today = timezone.now().date()
        today_questions = Post.objects.filter(section='qa', created_at__date=today).count()
        today_tasks = Post.objects.filter(section='job', created_at__date=today).count()
        today_answers = Answer.objects.filter(created_at__date=today).count()

        return JsonResponse({
            'overview': {
                'total_questions': total_questions,
                'total_tasks': total_tasks,
                'total_answers': total_answers,
                'completed_tasks': completed_tasks,
                'total_rewards': float(total_rewards),
            },
            'today': {
                'questions': today_questions,
                'tasks': today_tasks,
                'answers': today_answers,
            },
        })

    except Exception as e:
        return JsonResponse({"message": f"获取统计失败: {str(e)}"}, status=500)


# ===============================
# 失物招领管理API（新增）
# ===============================

@login_required
@require_GET
def admin_lostfound_items_api(request):
    """管理员获取失物招领列表API"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)

    try:
        page = int(request.GET.get('page', 1))
        search = request.GET.get('search', '')
        type_filter = request.GET.get('type', '')  # all, lost, found
        status_filter = request.GET.get('status', '')  # all, active, resolved, expired
        category = request.GET.get('category', '')
        order = request.GET.get('order', 'latest')

        from accounts.models import LostFound
        items_query = LostFound.objects.select_related('author').all()

        if search:
            items_query = items_query.filter(
                Q(item__icontains=search) |
                Q(description__icontains=search) |
                Q(place__icontains=search)
            )

        if type_filter in ['lost', 'found']:
            items_query = items_query.filter(type=type_filter)

        if status_filter in ['active', 'resolved', 'expired']:
            items_query = items_query.filter(status=status_filter)

        if category:
            items_query = items_query.filter(category=category)

        if order == 'urgent':
            # 按浏览量排序（紧急程度）
            items_query = items_query.order_by('-views', '-created_at')
        else:
            items_query = items_query.order_by('-created_at')

        paginator = Paginator(items_query, 20)
        items_page = paginator.get_page(page)

        items_data = []
        for item in items_page:
            profile = getattr(item.author, 'profile', None)
            items_data.append({
                'id': item.id,
                'type': item.type,
                'type_display': item.get_type_display(),
                'category': item.category,
                'category_display': item.get_category_display(),
                'item_name': item.item,
                'place': item.place,
                'campus': item.campus,
                'campus_display': item.get_campus_display(),
                'description': item.description[:200] if len(item.description) > 200 else item.description,
                'author_id': item.author.id,
                'author_name': item.author.username,
                'author_role': profile.role if profile else 'unknown',
                'status': item.status,
                'status_display': item.get_status_display(),
                'views': item.views,
                'datetime': item.datetime.isoformat() if item.datetime else None,
                'created_at': item.created_at.isoformat(),
                'has_image': bool(item.image),
            })

        return JsonResponse({
            'items': items_data,
            'stats': {
                'total_lost': LostFound.objects.filter(type='lost').count(),
                'total_found': LostFound.objects.filter(type='found').count(),
                'total_resolved': LostFound.objects.filter(status='resolved').count(),
                'total_active': LostFound.objects.filter(status='active').count(),
            },
            'pagination': {
                'current_page': items_page.number,
                'total_pages': paginator.num_pages,
                'has_previous': items_page.has_previous(),
                'has_next': items_page.has_next(),
            }
        })

    except Exception as e:
        return JsonResponse({"message": f"获取列表失败: {str(e)}"}, status=500)


@login_required
@require_GET
def admin_lostfound_item_detail_api(request, item_id):
    """管理员获取失物招领详情API"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)

    try:
        from accounts.models import LostFound
        item = LostFound.objects.select_related('author').filter(id=item_id).first()
        if not item:
            return JsonResponse({"message": "记录不存在"}, status=404)

        profile = getattr(item.author, 'profile', None)
        image_url = item.image.url if item.image else None

        return JsonResponse({
            'item': {
                'id': item.id,
                'type': item.type,
                'type_display': item.get_type_display(),
                'category': item.category,
                'category_display': item.get_category_display(),
                'item_name': item.item,
                'place': item.place,
                'campus': item.campus,
                'campus_display': item.get_campus_display(),
                'description': item.description,
                'contact': item.contact,
                'image_url': image_url,
                'author_id': item.author.id,
                'author_name': item.author.username,
                'author_role': profile.role if profile else 'unknown',
                'status': item.status,
                'status_display': item.get_status_display(),
                'views': item.views,
                'datetime': item.datetime.isoformat() if item.datetime else None,
                'created_at': item.created_at.isoformat(),
                'updated_at': item.updated_at.isoformat(),
            }
        })

    except Exception as e:
        return JsonResponse({"message": f"获取详情失败: {str(e)}"}, status=500)


@csrf_exempt
@login_required
@require_POST
def admin_lostfound_update_status_api(request, item_id):
    """管理员更新失物招领状态API"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)

    try:
        from accounts.models import LostFound
        import logging
        logger = logging.getLogger('django')
        
        # 检查请求体是否为空
        if not request.body:
            return JsonResponse({"message": "请求体为空"}, status=400)
        
        data = json.loads(request.body)
        new_status = data.get('status')

        if new_status not in ['active', 'resolved', 'expired']:
            return JsonResponse({"message": "无效的状态"}, status=400)

        # 使用 get() 而不是 first() 以便在找不到时抛出异常
        try:
            item = LostFound.objects.get(id=item_id)
        except LostFound.DoesNotExist:
            return JsonResponse({"message": "记录不存在"}, status=404)

        old_status = item.status
        logger.warning(f"[LostFound Update] id={item_id}, old_status={old_status}, new_status={new_status}")
        
        # 直接更新，不使用 refresh_from_db
        LostFound.objects.filter(id=item_id).update(status=new_status)
        
        # 重新查询验证
        item_after = LostFound.objects.get(id=item_id)
        logger.warning(f"[LostFound Update] After update: id={item_id}, status={item_after.status}")
        
        log_admin_operation(
            request.user, 'content', 'update',
            f"更新失物招领状态: {item.item} ({old_status} -> {new_status})",
            'lostfound', item_id, request
        )

        return JsonResponse({
            "message": "状态已更新",
            "status": item_after.status,
            "status_display": item_after.get_status_display()
        })

    except Exception as e:
        print(f"[ERROR] 更新失物招领状态失败: {str(e)}")
        import traceback
        traceback.print_exc()
        return JsonResponse({"message": f"更新失败: {str(e)}"}, status=500)


@csrf_exempt
@login_required
@require_POST
def admin_lostfound_delete_api(request, item_id):
    """管理员删除失物招领记录API"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)

    try:
        from accounts.models import LostFound
        import logging
        logger = logging.getLogger('django')
        
        # 使用 get() 以便在找不到时抛出异常
        try:
            item = LostFound.objects.get(id=item_id)
        except LostFound.DoesNotExist:
            logger.warning(f"[LostFound Delete] 记录 {item_id} 不存在")
            return JsonResponse({"message": "记录不存在"}, status=404)

        item_name = item.item
        logger.warning(f"[LostFound Delete] 删除记录 id={item_id}, name={item_name}")
        
        # 执行删除
        deleted_count, _ = LostFound.objects.filter(id=item_id).delete()
        logger.warning(f"[LostFound Delete] 已删除 {deleted_count} 条记录")
        
        # 验证删除
        still_exists = LostFound.objects.filter(id=item_id).exists()
        logger.warning(f"[LostFound Delete] 验证删除后 id={item_id} 是否还存在: {still_exists}")
        
        log_admin_operation(
            request.user, 'content', 'delete',
            f"删除失物招领记录: {item_name}",
            'lostfound', item_id, request
        )

        return JsonResponse({"message": "记录已删除"})

    except Exception as e:
        print(f"[ERROR] 删除失物招领失败: {str(e)}")
        import traceback
        traceback.print_exc()
        return JsonResponse({"message": f"删除失败: {str(e)}"}, status=500)


@login_required
@require_GET
def admin_lostfound_stats_api(request):
    """管理员获取失物招领统计API"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)

    try:
        from accounts.models import LostFound
        from django.utils import timezone
        from datetime import timedelta

        # 基本统计
        total_items = LostFound.objects.count()
        lost_count = LostFound.objects.filter(type='lost').count()
        found_count = LostFound.objects.filter(type='found').count()
        resolved_count = LostFound.objects.filter(status='resolved').count()
        active_count = LostFound.objects.filter(status='active').count()

        # 今日统计
        today = timezone.now().date()
        today_items = LostFound.objects.filter(created_at__date=today).count()
        today_lost = LostFound.objects.filter(type='lost', created_at__date=today).count()
        today_found = LostFound.objects.filter(type='found', created_at__date=today).count()
        today_resolved = LostFound.objects.filter(status='resolved', updated_at__date=today).count()

        # 本周统计
        week_ago = today - timedelta(days=7)
        week_items = LostFound.objects.filter(created_at__gte=week_ago).count()

        # 按分类统计
        category_stats = LostFound.objects.values('category').annotate(
            count=models.Count('id')
        ).order_by('-count')

        # 按校区统计
        campus_stats = LostFound.objects.values('campus').annotate(
            count=models.Count('id')
        ).order_by('-count')

        # 最常丢失物品
        top_lost_items = LostFound.objects.filter(type='lost').values('item').annotate(
            count=models.Count('id')
        ).order_by('-count')[:5]

        # 最近找回
        recent_resolved = LostFound.objects.filter(
            status='resolved'
        ).order_by('-updated_at')[:5].values('id', 'item', 'type', 'updated_at')

        return JsonResponse({
            'overview': {
                'total': total_items,
                'lost': lost_count,
                'found': found_count,
                'resolved': resolved_count,
                'active': active_count,
                'resolution_rate': round(resolved_count / total_items * 100, 2) if total_items > 0 else 0,
            },
            'today': {
                'total': today_items,
                'lost': today_lost,
                'found': today_found,
                'resolved': today_resolved,
            },
            'week': {
                'total': week_items,
            },
            'category_stats': [
                {'category': c['category'], 'count': c['count']}
                for c in category_stats
            ],
            'campus_stats': [
                {'campus': c['campus'], 'count': c['count']}
                for c in campus_stats
            ],
            'top_lost_items': [
                {'item': i['item'], 'count': i['count']}
                for i in top_lost_items
            ],
            'recent_resolved': [
                {'id': r['id'], 'item': r['item'], 'type': r['type'], 'updated_at': r['updated_at'].isoformat()}
                for r in recent_resolved
            ],
        })

    except Exception as e:
        return JsonResponse({"message": f"获取统计失败: {str(e)}"}, status=500)


# ===============================
# 学习资源管理API（新增）
# ===============================

@login_required
@require_GET
def admin_resources_api(request):
    """管理员获取学习资源列表API"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)

    try:
        # 确保表存在
        ensure_learning_tables()

        page = int(request.GET.get('page', 1))
        search = request.GET.get('search', '')
        status_filter = request.GET.get('status', '')  # all, pending, approved, rejected
        type_filter = request.GET.get('type', '')
        course_id = request.GET.get('course', '')
        order = request.GET.get('order', 'latest')

        from accounts.models import LearningResource, Course
        resources_query = LearningResource.objects.select_related('author', 'course', 'course__department').all()

        if search:
            resources_query = resources_query.filter(
                Q(title__icontains=search) |
                Q(description__icontains=search)
            )

        if status_filter in ['pending', 'approved', 'rejected']:
            resources_query = resources_query.filter(status=status_filter)

        if type_filter:
            resources_query = resources_query.filter(type=type_filter)

        if course_id:
            resources_query = resources_query.filter(course_id=course_id)

        if order == 'popular':
            resources_query = resources_query.order_by('-downloads', '-views')
        elif order == 'rating':
            resources_query = resources_query.order_by('-rating', '-created_at')
        else:
            resources_query = resources_query.order_by('-created_at')

        paginator = Paginator(resources_query, 20)
        resources_page = paginator.get_page(page)

        resources_data = []
        for resource in resources_page:
            resources_data.append({
                'id': resource.id,
                'title': resource.title,
                'description': resource.description[:200] if resource.description and len(resource.description) > 200 else resource.description,
                'type': resource.type,
                'type_display': resource.get_type_display(),
                'course_id': resource.course.id if resource.course else None,
                'course_name': str(resource.course) if resource.course else None,
                'author_id': resource.author.id,
                'author_name': resource.author.username,
                'status': resource.status,
                'status_display': resource.get_status_display(),
                'downloads': resource.downloads,
                'views': resource.views,
                'rating': float(resource.rating) if resource.rating else 0,
                'rating_count': resource.rating_count,
                'is_active': resource.is_active,
                'has_file': bool(resource.file),
                'has_link': bool(resource.link),
                'created_at': resource.created_at.isoformat(),
                'updated_at': resource.updated_at.isoformat(),
            })

        return JsonResponse({
            'resources': resources_data,
            'pagination': {
                'current_page': resources_page.number,
                'total_pages': paginator.num_pages,
                'has_previous': resources_page.has_previous(),
                'has_next': resources_page.has_next(),
            }
        })

    except Exception as e:
        return JsonResponse({"message": f"获取资源列表失败: {str(e)}"}, status=500)


@login_required
@require_GET
def admin_resource_detail_api(request, resource_id):
    """管理员获取资源详情API"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)

    try:
        ensure_learning_tables()

        from accounts.models import LearningResource
        resource = LearningResource.objects.select_related('author', 'course', 'course__department').filter(id=resource_id).first()
        if not resource:
            return JsonResponse({"message": "资源不存在"}, status=404)

        download_url = resource.get_download_url()

        return JsonResponse({
            'resource': {
                'id': resource.id,
                'title': resource.title,
                'description': resource.description,
                'type': resource.type,
                'type_display': resource.get_type_display(),
                'course_id': resource.course.id if resource.course else None,
                'course_name': str(resource.course) if resource.course else None,
                'author_id': resource.author.id,
                'author_name': resource.author.username,
                'status': resource.status,
                'status_display': resource.get_status_display(),
                'downloads': resource.downloads,
                'views': resource.views,
                'rating': float(resource.rating) if resource.rating else 0,
                'rating_count': resource.rating_count,
                'likes': resource.likes,
                'favorites': resource.favorites,
                'is_active': resource.is_active,
                'download_url': download_url,
                'file_name': resource.file.name if resource.file else None,
                'link': resource.link,
                'created_at': resource.created_at.isoformat(),
                'updated_at': resource.updated_at.isoformat(),
            }
        })

    except Exception as e:
        return JsonResponse({"message": f"获取详情失败: {str(e)}"}, status=500)


@login_required
@require_POST
def admin_resource_approve_api(request, resource_id):
    """管理员审核通过资源API"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)

    try:
        ensure_learning_tables()

        from accounts.models import LearningResource
        resource = LearningResource.objects.filter(id=resource_id).first()
        if not resource:
            return JsonResponse({"message": "资源不存在"}, status=404)

        resource.status = 'approved'
        resource.is_active = True
        resource.save()

        log_admin_operation(
            request.user, 'content', 'approve',
            f"审核通过学习资源：{resource.title}",
            'resource', resource_id, request
        )

        return JsonResponse({"message": "资源已通过审核"})

    except Exception as e:
        return JsonResponse({"message": f"审核失败: {str(e)}"}, status=500)


@login_required
@require_POST
def admin_resource_reject_api(request, resource_id):
    """管理员拒绝资源API"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)

    try:
        ensure_learning_tables()

        data = json.loads(request.body)
        reason = data.get('reason', '')

        from accounts.models import LearningResource
        resource = LearningResource.objects.filter(id=resource_id).first()
        if not resource:
            return JsonResponse({"message": "资源不存在"}, status=404)

        resource.status = 'rejected'
        resource.is_active = False
        resource.save()

        log_admin_operation(
            request.user, 'content', 'reject',
            f"审核拒绝学习资源：{resource.title}，原因：{reason}",
            'resource', resource_id, request
        )

        return JsonResponse({"message": "资源已拒绝"})

    except Exception as e:
        return JsonResponse({"message": f"审核失败: {str(e)}"}, status=500)


@login_required
@require_POST
def admin_resource_delete_api(request, resource_id):
    """管理员删除资源API"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)

    try:
        ensure_learning_tables()

        from accounts.models import LearningResource
        resource = LearningResource.objects.filter(id=resource_id).first()
        if not resource:
            return JsonResponse({"message": "资源不存在"}, status=404)

        resource_title = resource.title
        resource.delete()

        log_admin_operation(
            request.user, 'content', 'delete',
            f"删除学习资源：{resource_title}",
            'resource', resource_id, request
        )

        return JsonResponse({"message": "资源已删除"})

    except Exception as e:
        return JsonResponse({"message": f"删除失败: {str(e)}"}, status=500)


@login_required
@require_GET
@never_cache
def admin_resource_reports_api(request):
    """管理员获取学习资料举报列表（待处理 / 已处理）"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)

    try:
        ensure_learning_tables()

        resolved = request.GET.get("resolved", "0")  # 0 待处理 1 已处理 all 全部
        page = int(request.GET.get("page", 1))

        qs = ResourceReport.objects.select_related(
            "resource", "resource__course", "user"
        ).order_by("-created_at")

        if resolved == "0":
            qs = qs.filter(is_resolved=False)
        elif resolved == "1":
            qs = qs.filter(is_resolved=True)

        paginator = Paginator(qs, 20)
        reports_page = paginator.get_page(page)

        reason_labels = dict(ResourceReport.REPORT_CHOICES)
        rows = []
        for r in reports_page:
            res = r.resource
            rows.append({
                "id": r.id,
                "reason": r.reason,
                "reason_display": reason_labels.get(r.reason, r.reason),
                "description": r.description or "",
                "created_at": r.created_at.isoformat(),
                "is_resolved": r.is_resolved,
                "reporter_name": r.user.username,
                "reporter_id": r.user.id,
                "resource": {
                    "id": res.id,
                    "title": res.title,
                    "course_name": str(res.course) if res.course else "",
                    "type": res.type,
                    "author_name": res.author.username,
                    "is_active": res.is_active,
                    "status": res.status,
                },
            })

        return JsonResponse({
            "reports": rows,
            "pagination": {
                "current_page": reports_page.number,
                "total_pages": paginator.num_pages,
                "has_previous": reports_page.has_previous(),
                "has_next": reports_page.has_next(),
                "total_count": paginator.count,
            },
        })

    except Exception as e:
        return JsonResponse({"message": f"获取举报列表失败: {str(e)}"}, status=500)


@login_required
@require_POST
def admin_resource_report_handle_api(request, report_id: int):
    """管理员处理学习资料举报"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)

    try:
        data = json.loads(request.body.decode("utf-8"))
    except json.JSONDecodeError:
        return JsonResponse({"message": "请求格式错误"}, status=400)

    action = data.get("action", "")
    note = (data.get("note") or "").strip()

    if action not in ("dismiss", "deactivate", "delete"):
        return JsonResponse({"message": "无效的操作"}, status=400)

    try:
        ensure_learning_tables()

        report = ResourceReport.objects.select_related("resource").filter(id=report_id).first()
        if not report:
            return JsonResponse({"message": "举报不存在"}, status=404)
        if report.is_resolved:
            return JsonResponse({"message": "该举报已处理"}, status=400)

        resource = report.resource
        title = resource.title

        if action == "dismiss":
            report.is_resolved = True
            report.save(update_fields=["is_resolved"])
            log_admin_operation(
                request.user, "content", "resolve",
                f"驳回学习资料举报 #{report_id}（资料保留）：{title}。备注：{note}",
                "resource_report", report_id, request,
            )
            return JsonResponse({"message": "已驳回举报，资料保留"})

        if action == "deactivate":
            resource.is_active = False
            resource.save(update_fields=["is_active"])
            ResourceReport.objects.filter(resource=resource, is_resolved=False).update(is_resolved=True)
            log_admin_operation(
                request.user, "content", "ban",
                f"学习资料因举报下架：{title}。备注：{note}",
                "learning_resource", resource.id, request,
            )
            return JsonResponse({"message": "资料已下架，相关举报已结案"})

        # delete
        rid = resource.id
        resource.delete()
        log_admin_operation(
            request.user, "content", "delete",
            f"因举报删除学习资料：{title}。备注：{note}",
            "learning_resource", rid, request,
        )
        return JsonResponse({"message": "资料已删除，举报已结案"})

    except Exception as e:
        return JsonResponse({"message": f"处理失败: {str(e)}"}, status=500)


@login_required
@require_GET
def admin_resource_categories_api(request):
    """管理员获取资源分类API"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)

    try:
        ensure_learning_tables()

        from accounts.models import Course, Department
        from django.db.models import Count, Q
        
        # 获取院系及其课程数量
        departments = Department.objects.filter(is_active=True).annotate(
            course_count=Count('courses', filter=Q(courses__is_active=True))
        ).order_by('name')

        # 获取课程及其资源数量
        courses = Course.objects.filter(is_active=True).annotate(
            resource_count=Count('learning_resources')
        ).select_related('department').order_by('department__name', 'name')

        departments_data = []
        for dept in departments:
            departments_data.append({
                'id': dept.id,
                'name': dept.name,
                'code': dept.code,
                'course_count': dept.course_count,
            })

        courses_data = []
        for course in courses:
            courses_data.append({
                'id': course.id,
                'name': course.name,
                'code': course.code,
                'department_id': course.department.id if course.department else None,
                'department_name': str(course.department) if course.department else None,
                'credits': float(course.credits) if course.credits else 0,
                'resource_count': course.resource_count,
            })

        response = JsonResponse({
            'departments': departments_data,
            'courses': courses_data,
            'type_choices': [
                {'value': t[0], 'label': t[1]}
                for t in LearningResource.TYPE_CHOICES
            ],
        })
        
        # 禁用缓存
        response['Cache-Control'] = 'no-cache, no-store, must-revalidate'
        response['Pragma'] = 'no-cache'
        response['Expires'] = '0'
        
        return response

    except Exception as e:
        return JsonResponse({"message": f"获取分类失败: {str(e)}"}, status=500)


@login_required
@require_GET
def admin_resources_stats_api(request):
    """管理员获取学习资源统计API"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)

    try:
        ensure_learning_tables()

        from accounts.models import LearningResource
        from django.utils import timezone
        from datetime import timedelta

        # 基本统计
        total_resources = LearningResource.objects.count()
        approved_resources = LearningResource.objects.filter(status='approved').count()
        pending_resources = LearningResource.objects.filter(status='pending').count()
        rejected_resources = LearningResource.objects.filter(status='rejected').count()

        # 下载统计
        total_downloads = LearningResource.objects.aggregate(
            total=models.Sum('downloads')
        )['total'] or 0

        # 评分统计
        avg_rating = LearningResource.objects.aggregate(
            avg=models.Avg('rating')
        )['avg'] or 0

        # 今日统计
        today = timezone.now().date()
        today_resources = LearningResource.objects.filter(created_at__date=today).count()
        today_downloads = LearningResource.objects.filter(
            created_at__date=today
        ).aggregate(total=models.Sum('downloads'))['total'] or 0

        # 按类型统计
        type_stats = LearningResource.objects.values('type').annotate(
            count=models.Count('id'),
            downloads=models.Sum('downloads')
        ).order_by('-count')

        # 热门资源
        hot_resources = LearningResource.objects.filter(
            status='approved'
        ).order_by('-downloads', '-views')[:10].values(
            'id', 'title', 'type', 'downloads', 'views', 'rating'
        )

        # 活跃上传者
        top_authors = LearningResource.objects.values('author__username').annotate(
            count=models.Count('id')
        ).order_by('-count')[:10]

        result = {
            'success': True,
            'overview': {
                'total': total_resources,
                'approved': approved_resources,
                'pending': pending_resources,
                'rejected': rejected_resources,
                'total_downloads': total_downloads,
                'avg_rating': round(float(avg_rating), 2),
            },
            'today': {
                'resources': today_resources,
                'downloads': today_downloads,
            },
            'type_stats': [
                {'type': t['type'], 'count': t['count'], 'downloads': t['downloads'] or 0}
                for t in type_stats
            ],
            'hot_resources': [
                {
                    'id': r['id'],
                    'title': r['title'],
                    'type': r['type'],
                    'downloads': r['downloads'],
                    'views': r['views'],
                    'rating': float(r['rating']) if r['rating'] else 0,
                }
                for r in hot_resources
            ],
            'top_authors': [
                {'username': a['author__username'], 'count': a['count']}
                for a in top_authors
            ],
        }
        
        print(f"[DEBUG] 学习资料统计API返回: {result}")
        return JsonResponse(result)

    except Exception as e:
        import traceback
        error_msg = f"获取统计失败: {str(e)}\n{traceback.format_exc()}"
        print(f"[ERROR] {error_msg}")
        return JsonResponse({"success": False, "message": error_msg}, status=500)


# ===============================
# 违规举报管理扩展API（新增）
# ===============================

@login_required
@require_GET
def admin_violation_reports_pending_api(request):
    """管理员获取待处理举报列表API"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)

    try:
        page = int(request.GET.get('page', 1))
        search = request.GET.get('search', '')
        type_filter = request.GET.get('type', '')  # all, pending, investigating, resolved, dismissed

        reports_query = ViolationReport.objects.select_related(
            'reporter', 'reported_user', 'resolved_by'
        ).all()

        if type_filter in ['pending', 'investigating', 'resolved', 'dismissed']:
            reports_query = reports_query.filter(status=type_filter)
        else:
            # 默认显示待处理和调查中的
            reports_query = reports_query.filter(status__in=['pending', 'investigating'])

        if search:
            reports_query = reports_query.filter(
                Q(description__icontains=search) |
                Q(reporter__username__icontains=search) |
                Q(reported_user__username__icontains=search)
            )

        reports_query = reports_query.order_by('-created_at')

        paginator = Paginator(reports_query, 20)
        reports_page = paginator.get_page(page)

        reports_data = []
        for report in reports_page:
            reports_data.append({
                'id': report.id,
                'violation_type': report.violation_type,
                'violation_type_display': report.get_violation_type_display(),
                'description': report.description[:200] if len(report.description) > 200 else report.description,
                'evidence': report.evidence,
                'status': report.status,
                'status_display': report.get_status_display(),
                'reporter_id': report.reporter.id,
                'reporter_name': report.reporter.username,
                'reported_user_id': report.reported_user.id,
                'reported_user_name': report.reported_user.username,
                'resolution_note': report.resolution_note,
                'created_at': report.created_at.isoformat(),
                'resolved_at': report.resolved_at.isoformat() if report.resolved_at else None,
            })

        return JsonResponse({
            'reports': reports_data,
            'pagination': {
                'current_page': reports_page.number,
                'total_pages': paginator.num_pages,
                'has_previous': reports_page.has_previous(),
                'has_next': reports_page.has_next(),
            }
        })

    except Exception as e:
        return JsonResponse({"message": f"获取举报列表失败: {str(e)}"}, status=500)


@login_required
@require_POST
def admin_violation_report_handle_api(request, report_id):
    """管理员处理举报API"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)

    try:
        data = json.loads(request.body)
        action = data.get('action')  # investigate, resolve, dismiss
        resolution_note = data.get('resolution_note', '')

        report = ViolationReport.objects.filter(id=report_id).first()
        if not report:
            return JsonResponse({"message": "举报不存在"}, status=404)

        prev_status = report.status

        if action == 'investigate':
            report.status = 'investigating'
            message = "举报已标记为调查中"
        elif action == 'resolve':
            report.status = 'resolved'
            report.resolved_by = request.user
            report.resolved_at = timezone.now()
            report.resolution_note = resolution_note
            message = "举报已处理并结案"
        elif action == 'dismiss':
            report.status = 'dismissed'
            report.resolved_by = request.user
            report.resolved_at = timezone.now()
            report.resolution_note = resolution_note
            message = "举报已驳回"
        else:
            return JsonResponse({"message": "无效的操作"}, status=400)

        report.save()

        if action == "resolve" and prev_status != "resolved":
            rr = SystemSettings.get_int("valid_report_reward", 0)
            if rr > 0 and report.reporter_id:
                try:
                    rep_prof = report.reporter.profile
                    rep_prof.coin += rr
                    rep_prof.save(update_fields=["coin"])
                    CoinTransaction.objects.create(
                        user=report.reporter,
                        amount=rr,
                        transaction_type="reward",
                        description="有效举报奖励（管理员结案）",
                    )
                except Exception:
                    pass

        log_admin_operation(
            request.user, 'violation', action,
            f"处理举报 #{report_id}：{message}",
            'violation_report', report_id, request
        )

        return JsonResponse({
            "message": message,
            "status": report.status,
            "status_display": report.get_status_display()
        })

    except Exception as e:
        return JsonResponse({"message": f"处理失败: {str(e)}"}, status=500)


@login_required
@require_GET
def admin_violation_blacklist_api(request):
    """管理员获取黑名单列表API"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)

    try:
        page = int(request.GET.get('page', 1))
        search = request.GET.get('search', '')

        # 获取所有被封禁的用户（通过处罚记录）
        banned_user_ids = ViolationPenalty.objects.filter(
            penalty_type='ban',
            expires_at__gt=timezone.now()
        ).values_list('user_id', flat=True).distinct()

        users_query = User.objects.filter(id__in=banned_user_ids).select_related('profile').all()

        if search:
            users_query = users_query.filter(username__icontains=search)

        paginator = Paginator(users_query, 20)
        users_page = paginator.get_page(page)

        banned_users = []
        for user in users_page:
            profile = getattr(user, 'profile', None)
            latest_penalty = ViolationPenalty.objects.filter(
                user=user, penalty_type='ban'
            ).order_by('-created_at').first()

            banned_users.append({
                'id': user.id,
                'username': user.username,
                'email': user.email,
                'role': profile.role if profile else 'unknown',
                'coin': profile.coin if profile else 0,
                'ban_reason': latest_penalty.reason if latest_penalty else '',
                'ban_expires_at': latest_penalty.expires_at.isoformat() if latest_penalty and latest_penalty.expires_at else None,
                'ban_created_at': latest_penalty.created_at.isoformat() if latest_penalty else None,
            })

        return JsonResponse({
            'banned_users': banned_users,
            'pagination': {
                'current_page': users_page.number,
                'total_pages': paginator.num_pages,
                'has_previous': users_page.has_previous(),
                'has_next': users_page.has_next(),
            }
        })

    except Exception as e:
        return JsonResponse({"message": f"获取黑名单失败: {str(e)}"}, status=500)


@login_required
@require_POST
def admin_violation_blacklist_add_api(request):
    """管理员添加用户到黑名单API"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)

    try:
        data = json.loads(request.body.decode('utf-8'))
        user_id = data.get('user_id')
        reason = data.get('reason', '')
        days = int(data.get('days', 7))

        if not user_id:
            return JsonResponse({"message": "用户ID不能为空"}, status=400)

        user = User.objects.get(id=user_id)

        expires_at = timezone.now() + timedelta(days=days)
        ViolationPenalty.objects.create(
            user=user,
            penalty_type='ban',
            reason=reason,
            expires_at=expires_at,
            duration_days=days,
            admin_user=request.user
        )

        # 实际禁用账号
        user.is_active = False
        user.save(update_fields=['is_active'])

        log_admin_operation(
            request.user, 'violation', 'ban',
            f"封禁用户 {user.username}，原因：{reason}，时长：{days}天",
            'user', user_id, request
        )

        return JsonResponse({
            "message": f"已封禁用户 {user.username}，时长：{days}天",
            "expires_at": expires_at.isoformat()
        })

    except User.DoesNotExist:
        return JsonResponse({"message": "用户不存在"}, status=404)
    except Exception as e:
        return JsonResponse({"message": f"封禁失败: {str(e)}"}, status=500)


@login_required
@require_POST
def admin_violation_blacklist_remove_api(request, user_id):
    """管理员将用户移出黑名单API"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)

    try:
        user = User.objects.get(id=user_id)

        now = timezone.now()
        updated = ViolationPenalty.objects.filter(
            user=user,
            penalty_type='ban',
            expires_at__gt=now
        ).update(expires_at=now)

        if updated > 0:
            # 恢复账号可用状态
            user.is_active = True
            user.save(update_fields=['is_active'])

            log_admin_operation(
                request.user, 'violation', 'unban',
                f"解除用户 {user.username} 的封禁",
                'user', user_id, request
            )
            return JsonResponse({"message": f"已解除用户 {user.username} 的封禁"})
        else:
            return JsonResponse({"message": "该用户不在黑名单中"})

    except User.DoesNotExist:
        return JsonResponse({"message": "用户不存在"}, status=404)
    except Exception as e:
        return JsonResponse({"message": f"解除封禁失败: {str(e)}"}, status=500)


@login_required
@require_GET
def admin_violation_penalties_api(request):
    """管理员获取处罚记录列表API"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)

    try:
        page = int(request.GET.get('page', 1))
        search = request.GET.get('search', '')
        type_filter = request.GET.get('type', '')  # all, warning, coin_deduct, mute, ban, delete_content

        penalties_query = ViolationPenalty.objects.select_related(
            'user', 'admin_user', 'related_report'
        ).all()

        if search:
            penalties_query = penalties_query.filter(
                Q(user__username__icontains=search) |
                Q(reason__icontains=search)
            )

        if type_filter in ['warning', 'coin_deduct', 'mute', 'ban', 'delete_content']:
            penalties_query = penalties_query.filter(penalty_type=type_filter)

        penalties_query = penalties_query.order_by('-created_at')

        paginator = Paginator(penalties_query, 20)
        penalties_page = paginator.get_page(page)

        penalties_data = []
        for penalty in penalties_page:
            user_profile = getattr(penalty.user, 'profile', None)
            penalties_data.append({
                'id': penalty.id,
                'penalty_type': penalty.penalty_type,
                'penalty_type_display': penalty.get_penalty_type_display(),
                'reason': penalty.reason,
                'coin_amount': penalty.coin_amount,
                'duration_days': penalty.duration_days,
                'user_id': penalty.user.id,
                'user_name': penalty.user.username,
                'user_role': user_profile.role if user_profile else 'unknown',
                'admin_id': penalty.admin_user.id if penalty.admin_user else None,
                'admin_name': penalty.admin_user.username if penalty.admin_user else None,
                'expires_at': penalty.expires_at.isoformat() if penalty.expires_at else None,
                'created_at': penalty.created_at.isoformat(),
            })

        return JsonResponse({
            'penalties': penalties_data,
            'pagination': {
                'current_page': penalties_page.number,
                'total_pages': paginator.num_pages,
                'has_previous': penalties_page.has_previous(),
                'has_next': penalties_page.has_next(),
            }
        })

    except Exception as e:
        return JsonResponse({"message": f"获取处罚记录失败: {str(e)}"}, status=500)


@login_required
@require_GET
def admin_violation_stats_api(request):
    """管理员获取违规统计API"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)

    try:
        from django.utils import timezone
        from datetime import timedelta

        # 基本统计
        total_reports = ViolationReport.objects.count()
        pending_reports = ViolationReport.objects.filter(status='pending').count()
        resolved_reports = ViolationReport.objects.filter(status='resolved').count()
        dismissed_reports = ViolationReport.objects.filter(status='dismissed').count()

        total_penalties = ViolationPenalty.objects.count()
        active_bans = ViolationPenalty.objects.filter(
            penalty_type='ban',
            expires_at__gt=timezone.now()
        ).count()

        # 今日统计
        today = timezone.now().date()
        today_reports = ViolationReport.objects.filter(created_at__date=today).count()
        today_penalties = ViolationPenalty.objects.filter(created_at__date=today).count()

        # 按类型统计举报
        report_type_stats = ViolationReport.objects.values('violation_type').annotate(
            count=models.Count('id')
        ).order_by('-count')

        # 按类型统计处罚
        penalty_type_stats = ViolationPenalty.objects.values('penalty_type').annotate(
            count=models.Count('id')
        ).order_by('-count')

        # 违规最多的用户
        top_violators = ViolationReport.objects.values('reported_user__username').annotate(
            count=models.Count('id')
        ).order_by('-count')[:10]

        # 近期举报
        recent_reports = ViolationReport.objects.order_by('-created_at')[:10].values(
            'id', 'violation_type', 'status', 'created_at', 'reported_user__username'
        )

        return JsonResponse({
            'overview': {
                'total_reports': total_reports,
                'pending_reports': pending_reports,
                'resolved_reports': resolved_reports,
                'dismissed_reports': dismissed_reports,
                'total_penalties': total_penalties,
                'active_bans': active_bans,
            },
            'today': {
                'reports': today_reports,
                'penalties': today_penalties,
            },
            'report_type_stats': [
                {'type': t['violation_type'], 'count': t['count']}
                for t in report_type_stats
            ],
            'penalty_type_stats': [
                {'type': t['penalty_type'], 'count': t['count']}
                for t in penalty_type_stats
            ],
            'top_violators': [
                {'username': v['reported_user__username'], 'count': v['count']}
                for v in top_violators if v['reported_user__username']
            ],
            'recent_reports': [
                {
                    'id': r['id'],
                    'type': r['violation_type'],
                    'status': r['status'],
                    'username': r['reported_user__username'],
                    'created_at': r['created_at'].isoformat(),
                }
                for r in recent_reports
            ],
        })

    except Exception as e:
        return JsonResponse({"message": f"获取统计失败: {str(e)}"}, status=500)


def _settings_upsert(key: str, value, display_name: str, category: str = "other") -> None:
    """写入 SystemSettings；value 可为 str/int/bool。"""
    if value is None:
        return
    if isinstance(value, bool):
        val_str = "true" if value else "false"
    else:
        val_str = str(value).strip()
    SystemSettings.objects.update_or_create(
        key=key,
        defaults={
            "value": val_str,
            "name": display_name,
            "category": category,
            "description": "",
            "is_active": True,
        },
    )


@login_required
@never_cache
@require_http_methods(["GET", "POST"])
def admin_settings_api(request: HttpRequest):
    """管理员基础配置：GET 拉取当前值，POST 按分组写入 SystemSettings（与可视化后台表单对应）。"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)

    if request.method == "GET":
        g = lambda k, d=None: SystemSettings.get_value(k, d)
        gi = lambda k, d=0: SystemSettings.get_int(k, d)
        gb = lambda k, d=False: SystemSettings.get_bool(k, d)
        return JsonResponse({
            "general": {
                "siteName": g("site_name", "校园综合服务平台"),
                "siteDescription": g("site_description", "为校园师生提供综合服务的在线平台"),
                "contactEmail": g("contact_email", "admin@campus.edu.cn"),
                "pageSize": str(gi("admin_page_size", 20)),
                "timezone": g("timezone", "Asia/Shanghai"),
                "maintenanceMode": gb("maintenance_mode", False),
            },
            "security": {
                "minPasswordLength": gi("min_password_length", 8),
                "maxLoginAttempts": gi("max_login_attempts", 5),
                "accountLockTime": gi("account_lock_minutes", 30),
                "enableTwoFactor": gb("security_two_factor_enabled", True),
                "enableCaptcha": gb("security_captcha_enabled", True),
                "enableIpWhitelist": gb("security_ip_whitelist_enabled", False),
            },
            "notification": {
                "emailUserRegistration": gb("notify_email_registration", True),
                "emailViolationReport": gb("notify_email_violation", True),
                "emailTeacherApplication": gb("notify_email_teacher", True),
                "emailSystemAlert": gb("notify_email_system_alert", True),
                "inAppComments": gb("notify_inapp_comment", True),
                "inAppMentions": gb("notify_inapp_mention", True),
                "inAppLikes": gb("notify_inapp_like", True),
                "inAppSystem": gb("notify_inapp_system", True),
            },
            "coin": {
                "dailyLoginReward": gi("daily_login_reward", 10),
                "dailyCheckinReward": gi("daily_checkin_reward", 10),
                "dailyCheckinStreakBonus": gi("daily_checkin_streak_bonus", 0),
                "postReward": gi("post_cost", 5),
                "commentReward": gi("comment_reward", 2),
                "reportReward": gi("valid_report_reward", 3),
                "violationPenalty": gi("default_violation_penalty", 50),
                "teacherReward": gi("teacher_certification_reward", 100),
            },
        })

    try:
        body = json.loads(request.body.decode("utf-8") or "{}")
    except json.JSONDecodeError:
        return JsonResponse({"message": "请求格式错误"}, status=400)

    section = (body.get("section") or "").strip()
    payload = body.get("payload") or body.get("data") or {}
    if not isinstance(payload, dict):
        return JsonResponse({"message": "payload 须为对象"}, status=400)

    try:
        if section == "general":
            _settings_upsert("site_name", payload.get("siteName"), "网站名称", "other")
            _settings_upsert("site_description", payload.get("siteDescription"), "网站描述", "other")
            _settings_upsert("contact_email", payload.get("contactEmail"), "联系邮箱", "other")
            _settings_upsert("admin_page_size", payload.get("pageSize"), "管理端列表每页条数", "other")
            _settings_upsert("timezone", payload.get("timezone"), "时区", "other")
            _settings_upsert("maintenance_mode", bool(payload.get("maintenanceMode")), "维护模式", "other")
        elif section == "security":
            _settings_upsert("min_password_length", payload.get("minPasswordLength"), "密码最小长度", "other")
            _settings_upsert("max_login_attempts", payload.get("maxLoginAttempts"), "登录失败最大次数", "other")
            _settings_upsert("account_lock_minutes", payload.get("accountLockTime"), "账户锁定时间(分钟)", "other")
            _settings_upsert("security_two_factor_enabled", bool(payload.get("enableTwoFactor")), "启用两步验证", "other")
            _settings_upsert("security_captcha_enabled", bool(payload.get("enableCaptcha")), "启用验证码", "other")
            _settings_upsert("security_ip_whitelist_enabled", bool(payload.get("enableIpWhitelist")), "启用IP白名单", "other")
        elif section == "notification":
            _settings_upsert("notify_email_registration", bool(payload.get("emailUserRegistration")), "邮件-新用户注册", "other")
            _settings_upsert("notify_email_violation", bool(payload.get("emailViolationReport")), "邮件-违规举报", "other")
            _settings_upsert("notify_email_teacher", bool(payload.get("emailTeacherApplication")), "邮件-教师申请", "other")
            _settings_upsert("notify_email_system_alert", bool(payload.get("emailSystemAlert")), "邮件-系统警报", "other")
            _settings_upsert("notify_inapp_comment", bool(payload.get("inAppComments")), "站内-评论回复", "other")
            _settings_upsert("notify_inapp_mention", bool(payload.get("inAppMentions")), "站内-提及", "other")
            _settings_upsert("notify_inapp_like", bool(payload.get("inAppLikes")), "站内-点赞", "other")
            _settings_upsert("notify_inapp_system", bool(payload.get("inAppSystem")), "站内-系统消息", "other")
        elif section == "coin":
            _settings_upsert("daily_login_reward", payload.get("dailyLoginReward"), "每日登录奖励", "coin")
            _settings_upsert("daily_checkin_reward", payload.get("dailyCheckinReward"), "每日签到基础奖励", "coin")
            _settings_upsert("daily_checkin_streak_bonus", payload.get("dailyCheckinStreakBonus"), "连续签到额外奖励", "coin")
            _settings_upsert("post_cost", payload.get("postReward"), "发布动态消耗虚拟币", "post")
            _settings_upsert("comment_reward", payload.get("commentReward"), "发表评论奖励虚拟币", "coin")
            _settings_upsert("valid_report_reward", payload.get("reportReward"), "有效举报奖励虚拟币", "coin")
            _settings_upsert("default_violation_penalty", payload.get("violationPenalty"), "违规处罚基准(参考)", "coin")
            _settings_upsert("teacher_certification_reward", payload.get("teacherReward"), "教师认证通过奖励", "coin")
        else:
            return JsonResponse({"message": "未知的 section"}, status=400)

        log_admin_operation(
            request.user, "system", "update",
            f"保存基础配置：{section}",
            "system_settings", 0, request,
        )
        return JsonResponse({"message": "设置已保存并写入数据库"})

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

        # 获取角色显示名称
        role = profile.role if profile else None
        role_display = dict(Profile.ROLE_CHOICES).get(role, role) if profile else '未知'

        # 计算用户真实统计数据
        # 虚拟币：从 profile 获取
        user_coins = profile.coin if profile else 0

        # 种植树木数量：用户在 SoilArea 中已种植的数量
        total_trees = SoilArea.objects.filter(planted_by=user, status='planted').count()

        # 分享故事数量：用户在 SoilArea 中已共享且有故事的记录
        shared_stories = SoilArea.objects.filter(
            planted_by=user, is_shared=True
        ).exclude(story_content='').count()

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
            'role': role,
            'role_display': role_display,
            'date_joined': user.date_joined.isoformat(),
            'last_login': user.last_login.isoformat() if user.last_login else None,
            'coins': profile.coin if profile else 0,
            'total_trees': total_trees,
            'posts_count': profile.posts_count if profile else 0,
            'shared_stories': shared_stories,
            'profile': {
                'role': role,
                'role_display': role_display,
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
@never_cache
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
        status = request.GET.get('status', '')
        page = int(request.GET.get('page', 1))

        # 构建查询（status 为空或 all 表示全部）
        verifications_query = TeacherVerification.objects.select_related('user', 'reviewed_by').all()

        if status and status != 'all' and status in ('pending', 'approved', 'rejected', 'needs_info'):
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
        prev_teacher_status = verification.status

        if action == 'approve':
            verification.status = 'approved'
            # 更新用户角色为教师
            profile = verification.user.profile
            profile.role = 'teacher'
            profile.teacher_id = verification.teacher_id
            profile.save()
            u = verification.user
            u.is_active = True
            u.save(update_fields=['is_active'])
            tc_reward = SystemSettings.get_int("teacher_certification_reward", 0)
            if prev_teacher_status != "approved" and tc_reward > 0:
                try:
                    profile.coin += tc_reward
                    profile.save(update_fields=["coin"])
                    CoinTransaction.objects.create(
                        user=u,
                        amount=tc_reward,
                        transaction_type="reward",
                        description="教师认证通过奖励",
                    )
                except Exception:
                    pass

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
        delete_after_reject = data.get('delete_after_reject', False)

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
        new_status = content_obj.status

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

        # 驳回后删除内容（在审核记录创建之后）
        if action == 'reject' and delete_after_reject:
            content_obj.delete()

        return JsonResponse({
            "message": f"内容审核{ '通过' if action == 'approve' else '驳回' }成功",
            "new_status": new_status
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
    # 调试信息
    import logging
    logger = logging.getLogger(__name__)
    logger.info(f"admin_sensitive_word_create_api called by user: {request.user}, is_staff: {getattr(request.user, 'is_staff', 'N/A')}")
    
    if not request.user.is_staff:
        logger.warning(f"权限不足: user={request.user}, is_staff={request.user.is_staff}")
        return JsonResponse({"message": "权限不足"}, status=403)

    try:
        data = json.loads(request.body.decode("utf-8"))
        
        word = data.get('word', '').strip()
        if not word:
            return JsonResponse({"message": "敏感词不能为空"}, status=400)
        
        logger.info(f"创建敏感词: {word}")

        # 检查是否已存在
        if SensitiveWord.objects.filter(word=word).exists():
            return JsonResponse({"message": f"敏感词 '{word}' 已存在，无需重复添加"}, status=400)

        sensitive_word = SensitiveWord.objects.create(
            word=word,
            category=data.get('category', 'other'),
            level=data.get('level', 'medium'),
            description=data.get('description', ''),
            is_active=data.get('is_active', True),
            created_by=request.user
        )

        logger.info(f"敏感词创建成功: ID={sensitive_word.id}, word={word}")
        
        return JsonResponse({
            "message": "敏感词添加成功",
            "word_id": sensitive_word.id,
            "word": {
                'id': sensitive_word.id,
                'word': sensitive_word.word,
                'category': sensitive_word.category,
                'category_display': sensitive_word.get_category_display(),
                'level': sensitive_word.level,
                'level_display': sensitive_word.get_level_display(),
                'description': sensitive_word.description,
                'is_active': sensitive_word.is_active,
                'trigger_count': sensitive_word.trigger_count,
                'last_triggered': None,
                'created_by': {
                    'id': request.user.id,
                    'username': request.user.username,
                },
                'created_at': sensitive_word.created_at.isoformat(),
            }
        })

    except Exception as e:
        # 处理唯一键冲突错误
        if 'Duplicate entry' in str(e) and 'for key' in str(e):
            logger.warning(f"敏感词已存在: {word}")
            return JsonResponse({"message": f"敏感词 '{word}' 已存在"}, status=400)
        
        logger.error(f"添加敏感词失败: {str(e)}", exc_info=True)
        return JsonResponse({"message": f"添加敏感词失败: {str(e)}"}, status=500)


@login_required
@require_http_methods(["POST", "PUT"])
def admin_sensitive_word_update_api(request, word_id):
    """管理员更新敏感词API"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)

    try:
        data = json.loads(request.body.decode("utf-8"))
        word = SensitiveWord.objects.get(id=word_id)

        # 更新字段
        for field in ['word', 'category', 'level', 'description']:
            if field in data:
                setattr(word, field, data[field])
        
        # 处理 is_active，确保是布尔值
        if 'is_active' in data:
            word.is_active = str(data['is_active']).lower() in ('true', '1', 'yes')
        
        word.save()
        
        # 返回完整的更新后数据
        return JsonResponse({
            "message": "敏感词更新成功",
            "word": {
                'id': word.id,
                'word': word.word,
                'category': word.category,
                'level': word.level,
                'description': word.description,
                'is_active': word.is_active,
                'trigger_count': word.trigger_count,
                'created_at': word.created_at.isoformat() if word.created_at else None,
                'last_triggered': word.last_triggered.isoformat() if word.last_triggered else None,
            }
        })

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
@csrf_exempt
@login_required
@require_POST
def follow_user(request: HttpRequest, user_id: int):
    """关注用户"""
    try:
        target_user = User.objects.get(id=user_id)
        
        print(f"DEBUG: 关注请求 - 当前用户: {request.user.id} ({request.user.username}), 目标用户: {target_user.id} ({target_user.username})")

        # 不能关注自己
        if request.user.id == user_id:
            return JsonResponse({'message': '不能关注自己', 'is_following': False}, status=400)

        # 使用 get_or_create 避免重复关注问题
        follow, created = UserFollow.objects.get_or_create(
            follower=request.user, 
            followed=target_user
        )
        
        if not created:
            # 已经关注过了，返回成功状态（而不是400错误）
            print(f"DEBUG: 用户 {request.user.id} 已经关注过用户 {target_user.id}")
            return JsonResponse({
                'message': '已经关注过该用户',
                'status': 'already_following',
                'is_following': True
            })
        
        # 新创建的关注关系
        print(f"DEBUG: 用户 {request.user.id} 成功关注用户 {target_user.id}，关注关系ID: {follow.id}")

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
            'status': 'success',
            'is_following': True,
            'follow_id': follow.id,
            'followed_user': target_user.username
        })

    except User.DoesNotExist:
        return JsonResponse({'message': '用户不存在', 'is_following': False}, status=404)
    except Exception as e:
        import traceback
        print(f"关注失败详细错误: {traceback.format_exc()}")
        return JsonResponse({'message': f'关注失败: {str(e)}', 'is_following': False}, status=500)


@csrf_exempt
@login_required
@require_POST
def unfollow_user(request: HttpRequest, user_id: int):
    """取消关注用户"""
    try:
        target_user = User.objects.get(id=user_id)
        
        print(f"DEBUG: 取消关注请求 - 当前用户: {request.user.id} ({request.user.username}), 目标用户: {target_user.id} ({target_user.username})")

        # 查找关注关系
        follow = UserFollow.objects.filter(follower=request.user, followed=target_user).first()
        
        # 调试：列出当前用户的所有关注关系
        all_follows = UserFollow.objects.filter(follower=request.user).values_list('followed_id', flat=True)
        print(f"DEBUG: 用户 {request.user.id} 当前关注的所有用户ID: {list(all_follows)}")
        
        if not follow:
            # 没有关注关系，返回成功状态（而不是400错误）
            print(f"DEBUG: 未找到关注关系！follower={request.user.id}, followed={target_user.id}")
            return JsonResponse({
                'message': '未关注该用户',
                'status': 'not_following',
                'is_following': False
            })

        # 删除关注关系
        follow.delete()
        
        print(f"DEBUG: 用户 {request.user.id} 成功取消关注用户 {target_user.id}")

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
            'status': 'success',
            'is_following': False,
            'unfollowed_user': target_user.username
        })

    except User.DoesNotExist:
        return JsonResponse({'message': '用户不存在'}, status=404)
    except Exception as e:
        import traceback
        print(f"取消关注失败详细错误: {traceback.format_exc()}")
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
        
        print(f"DEBUG: 查询关注状态 - 当前用户: {request.user.id}, 目标用户: {target_user.id}, 是否关注: {is_following}")

        # 获取关注数和粉丝数
        following_count = UserFollow.objects.filter(follower=target_user).count()
        followers_count = UserFollow.objects.filter(followed=target_user).count()

        response = JsonResponse({
            'is_following': is_following,
            'following_count': following_count,
            'followers_count': followers_count,
            'target_user': target_user.username
        })
        response['Cache-Control'] = 'no-store, no-cache, must-revalidate, private'
        response['Pragma'] = 'no-cache'
        response['Expires'] = '0'
        return response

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


# ============ 失物招领相关API ============

@csrf_exempt
@require_POST
@login_required
@never_cache
def lostfound_update_status(request: HttpRequest):
    """更新失物招领物品状态API"""
    # Debug: received update status request
    try:
        print(f"Received update status request: user={request.user}, method={request.method}")
        print(f"Request data: {request.body.decode('utf-8')}")
        print(f"Cookies: {request.COOKIES}")
        print(f"Headers: {dict(request.headers)}")
    except Exception:
        # avoid encoding errors on some platforms/loggers
        pass

    # 检查用户登录状态
    if not request.user.is_authenticated:
        print("❌ 用户未登录")
        return JsonResponse({'message': '请先登录'}, status=401)

    try:
        data = json.loads(request.body.decode('utf-8'))
        print(f"📦 解析后的数据: {data}")

        item_id = data.get('item_id')
        new_status = data.get('status')
        print(f"🔍 item_id: {item_id} (类型: {type(item_id)})")

        # 确保item_id是整数
        try:
            item_id = int(item_id)
            print(f"✅ item_id转换为整数: {item_id}")
        except (ValueError, TypeError):
            print(f"❌ item_id无法转换为整数: {item_id}")
            return JsonResponse({'message': '物品ID格式错误'}, status=400)

        print(f"🔍 new_status: {new_status}")

        if not item_id or not new_status:
            print(f"❌ 缺少参数: item_id={item_id}, new_status={new_status}")
            return JsonResponse({'message': '缺少必要参数'}, status=400)

        # 验证状态值
        valid_statuses = ['active', 'resolved', 'expired']
        if new_status not in valid_statuses:
            return JsonResponse({'message': '无效的状态值'}, status=400)

        # 获取物品
        try:
            print(f"🔍 尝试获取物品 ID={item_id}")
            item = LostFound.objects.get(id=item_id)
            print(f"✅ 找到物品: {item} (作者: {item.author.username})")
        except LostFound.DoesNotExist:
            print(f"❌ 物品不存在: ID={item_id}")
            # 列出所有物品ID用于调试
            all_items = list(LostFound.objects.values_list('id', flat=True)[:10])
            print(f"📋 数据库中的物品ID: {all_items}")
            return JsonResponse({'message': '物品不存在'}, status=404)

        # 验证权限：只有发布者才能更新状态
        print(f"👤 物品作者: {item.author.username} (ID: {item.author.id})")
        print(f"👤 请求用户: {request.user.username} (ID: {request.user.id})")
        if item.author != request.user:
            print(f"❌ 权限验证失败: 用户 {request.user.username} 尝试操作作者为 {item.author.username} 的物品")
            return JsonResponse({'message': '无权限操作此物品'}, status=403)

        # 更新状态（使用update()确保直接更新数据库）
        updated = LostFound.objects.filter(id=item_id).update(status=new_status)
        print(f"✅ 数据库更新完成，影响行数={updated}")

        item.refresh_from_db()
        print(f"✅ 重新加载后status={item.status}, id={item.id}")

        # 当发布者确认物品已找回（resolved）时，把物品写入发布者的背包（WarehouseItem）
        if new_status == 'resolved':
            try:
                WarehouseItem.objects.create(
                    user=request.user,
                    product=None,
                    order=None,
                    snapshot=json.dumps({
                        'source': 'lostfound',
                        'lostfound_id': item.id,
                        'title': item.item
                    })
                )
            except Exception as e:
                print(f"创建仓库物品（失物认领）失败: {e}")

        return JsonResponse({
            'message': '状态更新成功',
            'item_id': item.id,
            'status': item.status,
            'updated': True
        }, status=200)

    except Exception as e:
        print(f"更新失物招领状态失败: {str(e)}")
        return JsonResponse({'message': f'更新状态失败: {str(e)}'}, status=500)


@csrf_exempt
@require_GET
@never_cache
def lostfound_list(request: HttpRequest):
    """失物招领列表API"""
    try:
        # 获取查询参数
        page = int(request.GET.get('page', 1))
        per_page = int(request.GET.get('per_page', 10))
        type_filter = request.GET.get('type', '')  # lost/found
        status_filter = request.GET.get('status', '')  # active/resolved
        category_filter = request.GET.get('category', '')
        campus_filter = request.GET.get('campus', '')
        search_query = request.GET.get('search', '').strip()
        sort_by = request.GET.get('sort', 'latest')  # latest/urgent

        # 构建查询
        queryset = LostFound.objects.all()

        # 类型筛选
        if type_filter:
            queryset = queryset.filter(type=type_filter)

        # 状态筛选
        if status_filter:
            queryset = queryset.filter(status=status_filter)

        # 分类筛选
        if category_filter:
            queryset = queryset.filter(category=category_filter)

        # 校区筛选
        if campus_filter:
            queryset = queryset.filter(campus=campus_filter)

        # 搜索筛选
        if search_query:
            queryset = queryset.filter(
                models.Q(item__icontains=search_query) |
                models.Q(place__icontains=search_query) |
                models.Q(description__icontains=search_query)
            )

        # 排序
        if sort_by == 'urgent':
            # 优先级排序：重要物品优先，然后按时间倒序
            priority_categories = ['card', 'electronics', 'wallet']
            queryset = queryset.annotate(
                priority=models.Case(
                    models.When(category__in=priority_categories, then=models.Value(1)),
                    default=models.Value(0),
                    output_field=models.IntegerField(),
                )
            ).order_by('-priority', '-created_at')
        else:
            queryset = queryset.order_by('-created_at')

        # 分页
        total_count = queryset.count()
        start = (page - 1) * per_page
        end = start + per_page
        items = queryset[start:end]

        # 格式化数据
        data = []
        for item in items:
            data.append({
                'id': item.id,
                'type': item.type,
                'category': item.category,
                'item': item.item,
                'place': item.place,
                'campus': item.campus,
                'datetime': item.datetime.strftime('%Y-%m-%d %H:%M'),
                'description': item.description,
                'contact': item.contact,
                'status': item.status,
                'author': item.author.username,
                'author_id': item.author.id,
                'created_at': item.created_at.isoformat(),
                'image_url': item.image.url if item.image else None,
                'views': item.views,
            })

        return JsonResponse({
            'items': data,
            'total_count': total_count,
            'page': page,
            'per_page': per_page,
            'total_pages': (total_count + per_page - 1) // per_page
        })

    except Exception as e:
        print(f"获取失物招领列表失败: {str(e)}")
        return JsonResponse({'message': f'获取失物招领列表失败: {str(e)}'}, status=500)


@csrf_exempt
@require_POST
@login_required
def lostfound_create(request: HttpRequest):
    """创建失物招领信息API"""
    try:
        # 支持两种提交方式：JSON和FormData
        if request.content_type and 'application/json' in request.content_type:
            data = json.loads(request.body.decode('utf-8'))
            image_file = None
        else:
            # FormData提交
            data = request.POST.dict()
            image_file = request.FILES.get('image')

        # 验证必填字段
        required_fields = ['type', 'category', 'item', 'place', 'campus', 'datetime', 'description', 'contact']
        for field in required_fields:
            if field not in data or not data[field]:
                return JsonResponse({'message': f'{field}字段不能为空'}, status=400)

        # 验证类型和分类
        if data['type'] not in ['lost', 'found']:
            return JsonResponse({'message': '类型必须是lost或found'}, status=400)

        valid_categories = ['card', 'key', 'electronics', 'wallet', 'clothing', 'stationery', 'umbrella', 'water_bottle', 'other']
        if data['category'] not in valid_categories:
            return JsonResponse({'message': '无效的物品分类'}, status=400)

        if data['campus'] not in ['main', 'east', 'west']:
            return JsonResponse({'message': '无效的校区'}, status=400)

        # 解析时间
        try:
            datetime_obj = datetime.fromisoformat(data['datetime'].replace('Z', '+00:00'))
        except:
            return JsonResponse({'message': '时间格式无效'}, status=400)

        # 检查用户虚拟币（发布需要消耗2个虚拟币）
        if request.user.profile.coin < 2:
            return JsonResponse({'message': '虚拟币不足，需要2个虚拟币才能发布'}, status=400)

        # 创建失物招领记录
        lostfound_item = LostFound.objects.create(
            type=data['type'],
            category=data['category'],
            item=data['item'][:100],  # 限制长度
            place=data['place'][:100],
            campus=data['campus'],
            datetime=datetime_obj,
            description=data['description'],
            contact=data['contact'],
            author=request.user,
            status='active',
            image=image_file  # 保存图片
        )

        # 扣除虚拟币
        # 从系统设置读取采纳答案消耗的虚拟币数量
        accept_cost = SystemSettings.get_int('answer_accept_cost', 2)
        request.user.profile.coin -= accept_cost
        request.user.profile.save()

        # 记录虚拟币交易
        CoinTransaction.objects.create(
            user=request.user,
            amount=-2,
            transaction_type='lostfound_publish',
            description=f'发布失物招领信息：{lostfound_item.item}'
        )

        return JsonResponse({
            'message': '发布成功！',
            'id': lostfound_item.id,
            'image_url': lostfound_item.image.url if lostfound_item.image else None
        })

    except json.JSONDecodeError:
        return JsonResponse({'message': '无效的JSON数据'}, status=400)
    except Exception as e:
        print(f"发布失物招领失败: {str(e)}")
        return JsonResponse({'message': f'发布失败: {str(e)}'}, status=500)


@csrf_exempt
@require_GET
def lostfound_recent_resolved(request: HttpRequest):
    """获取最近找回的物品API"""
    try:
        # 获取最近10个已找回的物品
        recent_items = LostFound.objects.filter(status='resolved').order_by('-updated_at')[:10]

        data = []
        for item in recent_items:
            # 格式化显示文本
            action_text = "找回" if item.type == 'lost' else "领回"
            data.append({
                'id': item.id,
                'text': f"🎉 {item.author.username}{action_text}了{item.item}",
                'updated_at': item.updated_at.isoformat(),
                'author': item.author.username,
                'item': item.item,
                'type': item.type
            })

        return JsonResponse({
            'items': data,
            'count': len(data)
        })

    except Exception as e:
        print(f"获取最近找回物品失败: {str(e)}")
        return JsonResponse({'message': f'获取数据失败: {str(e)}'}, status=500)


@csrf_exempt
@require_POST
@login_required
def lostfound_finder_contact(request: HttpRequest):
    """捡到者填写联系方式，通知失主"""
    try:
        import json
        data = json.loads(request.body)
        item_id = data.get('item_id')
        phone = data.get('phone', '').strip()
        contact = data.get('contact', '').strip()
        message = data.get('message', '').strip()

        if not item_id:
            return JsonResponse({'message': '物品ID不能为空'}, status=400)
        if not phone:
            return JsonResponse({'message': '手机号不能为空'}, status=400)
        if not contact:
            return JsonResponse({'message': '联系方式不能为空'}, status=400)

        try:
            item = LostFound.objects.get(id=item_id)
        except LostFound.DoesNotExist:
            return JsonResponse({'message': '物品不存在'}, status=404)

        if item.type != 'lost':
            return JsonResponse({'message': '只有丢失物品需要通知失主'}, status=400)

        if item.author == request.user:
            return JsonResponse({'message': '您是失主，无需通知自己'}, status=400)

        contact_info = f"{phone} / {contact}"
        if message:
            contact_info += f"\n留言：{message}"

        Notification.objects.create(
            recipient=item.author,
            notification_type='lostfound_finder',
            title=f'有人捡到了您的物品「{item.item}」！',
            content=f'好心人捡到了您丢失的「 {item.item} 」，联系方式如下：\n{contact_info}\n\n请及时与对方联系，确认物品信息后约定见面归还地点。',
            related_lostfound=item
        )

        return JsonResponse({'message': '已成功通知失主！'})
    except Exception as e:
        print(f"通知失主失败: {str(e)}")
        return JsonResponse({'message': f'通知失败: {str(e)}'}, status=500)


@csrf_exempt
@require_GET
def lostfound_stats(request: HttpRequest):
    """失物招领统计API"""
    try:
        # 获取本周统计数据
        week_ago = timezone.now() - timedelta(days=7)

        lost_count = LostFound.objects.filter(
            type='lost',
            created_at__gte=week_ago
        ).count()

        found_count = LostFound.objects.filter(
            type='found',
            created_at__gte=week_ago
        ).count()

        resolved_count = LostFound.objects.filter(
            status='resolved',
            updated_at__gte=week_ago
        ).count()

        # 获取最常丢失的物品类型
        top_lost_item = LostFound.objects.filter(
            type='lost',
            created_at__gte=week_ago
        ).values('category').annotate(
            count=models.Count('category')
        ).order_by('-count').first()

        top_lost_item_name = None
        if top_lost_item:
            # 将category代码转换为显示名称
            category_names = {
                'card': '校园卡/学生证',
                'key': '钥匙',
                'electronics': '电子产品',
                'wallet': '钱包',
                'clothing': '衣物',
                'stationery': '文具',
                'umbrella': '雨伞',
                'water_bottle': '水杯/水壶',
                'other': '其他'
            }
            top_lost_item_name = category_names.get(top_lost_item['category'], top_lost_item['category'])

        # 获取热门搜索词（基于物品名称的频率统计）
        hot_searches = LostFound.objects.filter(
            created_at__gte=week_ago
        ).values('item').annotate(
            count=models.Count('item')
        ).order_by('-count')[:10]

        hot_search_terms = [item['item'] for item in hot_searches if len(item['item']) <= 10]  # 限制长度
        if len(hot_search_terms) < 5:
            # 如果不够5个，添加一些默认的热门搜索词
            default_terms = ['校园卡', '钥匙', '水杯', '手机', '钱包']
            hot_search_terms.extend(default_terms[:5-len(hot_search_terms)])

        stats = {
            'lost_count': lost_count,
            'found_count': found_count,
            'resolved_count': resolved_count,
            'top_lost_item': top_lost_item_name,
            'hot_searches': hot_search_terms[:5]  # 最多返回5个
        }

        return JsonResponse(stats)

    except Exception as e:
        print(f"获取统计数据失败: {str(e)}")
        return JsonResponse({'message': f'获取统计数据失败: {str(e)}'}, status=500)


# ============ 学习资料相关API ============

def ensure_learning_tables():
    """确保学习资料相关的数据表存在"""
    from django.db import connection
    # 表名列表（与模型的 db_table 保持一致）
    required_tables = [
        'accounts_department',
        'accounts_course',
        'accounts_learningresource',
        'accounts_resourcelike',
        'accounts_resourcedislike',
        'accounts_resourcefavorite',
        'accounts_resourcedownload',
        'accounts_resourcerating',
        'accounts_resourcereport'
    ]

    try:
        # 使用 Django 的 introspection 来兼容不同数据库后端（SQLite / MySQL / Postgres）
        existing_tables = set(connection.introspection.table_names())
        missing_tables = [t for t in required_tables if t not in existing_tables]

        if missing_tables:
            print(f"警告: 缺少以下学习资料表: {', '.join(missing_tables)}")
            print("请运行 'python manage.py migrate' 来创建缺失的表")
        else:
            print("学习资料相关表检查完成，所有表都存在")

    except Exception as e:
        print(f"检查学习资料表时出错: {e}")
        import traceback
        traceback.print_exc()


def extract_http_url_from_text(text: str):
    """从分享文案中提取第一个 http(s) URL，用于浏览器打开。"""
    import re

    if not text or not isinstance(text, str):
        return None
    m = re.search(r"https?://[^\s<>'\"\]\)]+", text.strip())
    if not m:
        return None
    return m.group(0).rstrip(").,，。；;、]")


@csrf_exempt
@require_GET
def resources_list(request: HttpRequest):
    """获取学习资料列表API"""
    try:

        # 确保表存在
        ensure_learning_tables()

        # 获取查询参数
        course_filter = request.GET.get('course', '').strip()
        type_filter = request.GET.get('type', '').strip()
        search_query = request.GET.get('search', '').strip()
        sort_by = request.GET.get('sort', 'newest')  # newest, downloads, rating

        # 构建查询 - 暂时返回所有活跃资源，用于调试
        queryset = LearningResource.objects.filter(is_active=True)
        print(f"资源列表查询: 找到 {queryset.count()} 个活跃资源")

        # 筛选
        if course_filter:
            try:
                course_id = int(course_filter)
                queryset = queryset.filter(course_id=course_id)
            except (ValueError, TypeError):
                # 如果不是数字，当作课程名称进行包含匹配
                queryset = queryset.filter(course__name__icontains=course_filter)

        # 排序
        if sort_by == 'downloads':
            queryset = queryset.order_by('-downloads', '-created_at')
        elif sort_by == 'rating':
            queryset = queryset.order_by('-rating', '-rating_count', '-created_at')
        else:  # newest
            queryset = queryset.order_by('-created_at')

        print(f"DEBUG: Final queryset count: {queryset.count()}")

        # 获取用户互动状态（如果用户已登录）
        user_likes = set()
        user_dislikes = set()
        user_favorites = set()

        if hasattr(request, 'user') and request.user.is_authenticated:
            user_likes = set(ResourceLike.objects.filter(
                user=request.user,
                resource__in=queryset
            ).values_list('resource_id', flat=True))

            user_dislikes = set(ResourceDislike.objects.filter(
                user=request.user,
                resource__in=queryset
            ).values_list('resource_id', flat=True))

            user_favorites = set(ResourceFavorite.objects.filter(
                user=request.user,
                resource__in=queryset
            ).values_list('resource_id', flat=True))

        # 格式化数据
        resources = []
        for resource in queryset:
            resources.append({
                'id': resource.id,
                'title': resource.title,
                'course': resource.course.name,
                'course_id': resource.course.id,
                'course_code': resource.course.code,
                'type': resource.type,
                'type_name': resource.get_type_display(),
                'description': resource.description,
                'author': resource.author.username,
                'author_id': resource.author.id,
                'created_at': resource.created_at.isoformat(),
                'downloads': resource.downloads,
                'views': resource.views,
                'rating': float(resource.rating),
                'rating_count': resource.rating_count,
                'likes': resource.likes,
                'dislikes': resource.dislikes,
                'favorites': resource.favorites,
                'user_liked': resource.id in user_likes,
                'user_disliked': resource.id in user_dislikes,
                'user_favorited': resource.id in user_favorites,
                'link': resource.get_download_url(),
                'has_file': bool(resource.file),
                'has_link': bool(resource.link),
            })

        return JsonResponse({'resources': resources})

    except Exception as e:
        print(f"获取学习资料列表失败: {str(e)}")
        import traceback
        traceback.print_exc()
        return JsonResponse({'message': f'获取资料列表失败: {str(e)}'}, status=500)


@csrf_exempt
@require_POST
@login_required
def resources_create(request: HttpRequest):
    """创建学习资料（网盘链接方式）API"""
    try:
        # 确保表存在
        ensure_learning_tables()

        from accounts.models import Course

        # FormData / 表单字段优先（不依赖 Content-Type 是否含 multipart，避免部分环境解析异常）
        if request.POST:
            title = request.POST.get('title', '').strip()
            course_id = request.POST.get('course_id')
            resource_type = request.POST.get('type', 'note')
            description = request.POST.get('description', '').strip()
            link = request.POST.get('link', '').strip()
        elif request.body:
            try:
                data = json.loads(request.body.decode('utf-8'))
            except (json.JSONDecodeError, UnicodeDecodeError):
                return JsonResponse({'message': '请求格式错误，需要 JSON 或表单字段'}, status=400)
            title = data.get('title', '').strip()
            course_id = data.get('course_id')
            resource_type = data.get('type', 'note')
            description = data.get('description', '').strip()
            link = data.get('link', '').strip()
        else:
            return JsonResponse({'message': '请求体为空'}, status=400)

        if not title or not course_id or not link:
            return JsonResponse({'message': '标题、课程ID和下载链接不能为空'}, status=400)

        try:
            course_id_int = int(str(course_id).strip())
        except (ValueError, TypeError):
            return JsonResponse({'message': '课程ID无效'}, status=400)

        try:
            course = Course.objects.get(id=course_id_int, is_active=True)
        except Course.DoesNotExist:
            return JsonResponse({'message': '选择的课程不存在'}, status=400)

        # 创建资料
        resource = LearningResource.objects.create(
            title=title,
            course=course,
            type=resource_type,
            description=description,
            link=link,
            author=request.user,
            status='approved',  # 简单起见，链接方式直接通过审核
        )

        return JsonResponse({
            'message': '资料上传成功！',
            'resource_id': resource.id
        })

    except Exception as e:
        import traceback
        import sys
        
        # 获取完整的错误信息
        exc_type, exc_value, exc_traceback = sys.exc_info()
        
        print("=" * 60)
        print("创建学习资料失败 - 详细错误信息")
        print("=" * 60)
        print(f"异常类型: {exc_type.__name__ if exc_type else 'Unknown'}")
        print(f"异常消息: {str(e)}")
        print(f"请求方法: {request.method}")
        print(f"请求路径: {request.path}")
        print(f"Content-Type: {request.content_type}")
        print(f"用户: {request.user}")
        print(f"用户已认证: {hasattr(request.user, 'is_authenticated') and request.user.is_authenticated}")
        
        # 打印POST数据
        print("\nPOST数据:")
        for key in request.POST:
            print(f"  {key}: {request.POST[key]}")
        
        # 打印请求体前500字符
        print(f"\n请求体 (前500字符): {request.body[:500]}")
        
        print("\n完整堆栈:")
        traceback.print_exc()
        print("=" * 60)
        
        return JsonResponse({'message': f'上传失败: {str(e)}'}, status=500)


# ============ 专业管理API（管理员） ============

@csrf_exempt
@require_GET
@login_required
def departments_list(request: HttpRequest):
    """获取所有专业列表（管理员）API"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)

    try:
        from accounts.models import Department
        departments = Department.objects.all().order_by('name')

        departments_data = []
        for department in departments:
            departments_data.append({
                'id': department.id,
                'name': department.name,
                'code': department.code,
                'description': department.description,
                'is_active': department.is_active,
                'created_at': department.created_at.isoformat(),
                'updated_at': department.updated_at.isoformat(),
                'courses_count': department.courses.count(),
            })

        return JsonResponse({'departments': departments_data})

    except Exception as e:
        print(f"获取专业列表失败: {str(e)}")
        return JsonResponse({'message': f'获取专业列表失败: {str(e)}'}, status=500)


@csrf_exempt
@require_POST
@login_required
def departments_create(request: HttpRequest):
    """创建专业API"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)

    try:
        from accounts.models import Department

        data = json.loads(request.body.decode('utf-8'))

        name = data.get('name', '').strip()
        code = data.get('code', '').strip()
        description = data.get('description', '').strip()

        if not name:
            return JsonResponse({'message': '专业名称不能为空'}, status=400)

        # 检查专业名称是否已存在
        if Department.objects.filter(name=name).exists():
            return JsonResponse({'message': '专业名称已存在'}, status=400)

        department = Department.objects.create(
            name=name,
            code=code,
            description=description,
        )

        return JsonResponse({
            'message': '专业创建成功！',
            'department': {
                'id': department.id,
                'name': department.name,
                'code': department.code,
                'description': department.description,
                'is_active': department.is_active,
            }
        })

    except Exception as e:
        print(f"创建专业失败: {str(e)}")
        return JsonResponse({'message': f'创建专业失败: {str(e)}'}, status=500)


@csrf_exempt
@require_POST
@login_required
def departments_update(request: HttpRequest, department_id: int):
    """更新专业API"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)

    try:
        from accounts.models import Department

        department = Department.objects.get(id=department_id)

        data = json.loads(request.body.decode('utf-8'))

        name = data.get('name', '').strip()
        code = data.get('code', '').strip()
        description = data.get('description', '').strip()
        is_active = data.get('is_active', department.is_active)

        if not name:
            return JsonResponse({'message': '专业名称不能为空'}, status=400)

        # 检查专业名称是否与其他专业重复
        if Department.objects.filter(name=name).exclude(id=department_id).exists():
            return JsonResponse({'message': '专业名称已存在'}, status=400)

        department.name = name
        department.code = code
        department.description = description
        department.is_active = is_active
        department.save()

        return JsonResponse({
            'message': '专业更新成功！',
            'department': {
                'id': department.id,
                'name': department.name,
                'code': department.code,
                'description': department.description,
                'is_active': department.is_active,
            }
        })

    except Department.DoesNotExist:
        return JsonResponse({'message': '专业不存在'}, status=404)
    except Exception as e:
        print(f"更新专业失败: {str(e)}")
        return JsonResponse({'message': f'更新专业失败: {str(e)}'}, status=500)


@csrf_exempt
@require_POST
@login_required
def departments_delete(request: HttpRequest, department_id: int):
    """删除专业API"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)

    try:
        from accounts.models import Department

        department = Department.objects.get(id=department_id)

        # 检查是否有课程使用此专业
        if department.courses.exists():
            return JsonResponse({'message': '无法删除该专业，因为有课程正在使用它'}, status=400)

        department.delete()

        return JsonResponse({'message': '专业删除成功！'})

    except Department.DoesNotExist:
        return JsonResponse({'message': '专业不存在'}, status=404)
    except Exception as e:
        print(f"删除专业失败: {str(e)}")
        return JsonResponse({'message': f'删除专业失败: {str(e)}'}, status=500)


# ============ 课程管理API（管理员） ============

@csrf_exempt
@require_GET
@login_required
def courses_list(request: HttpRequest):
    """获取所有课程列表（管理员）API"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)

    try:
        from accounts.models import Course
        courses = Course.objects.all().order_by('name')

        courses_data = []
        for course in courses:
            courses_data.append({
                'id': course.id,
                'name': course.name,
                'code': course.code,
                'description': course.description,
                'department': course.department,
                'credits': float(course.credits),
                'is_active': course.is_active,
                'created_at': course.created_at.isoformat(),
                'updated_at': course.updated_at.isoformat(),
            })

        return JsonResponse({'courses': courses_data})

    except Exception as e:
        print(f"获取课程列表失败: {str(e)}")
        return JsonResponse({'message': f'获取课程列表失败: {str(e)}'}, status=500)


@csrf_exempt
@require_POST
@login_required
def courses_create(request: HttpRequest):
    """创建课程API"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)

    try:
        from accounts.models import Course

        data = json.loads(request.body.decode('utf-8'))

        name = data.get('name', '').strip()
        code = data.get('code', '').strip()
        description = data.get('description', '').strip()
        department = data.get('department', '').strip()
        credits = data.get('credits', 0.0)

        if not name:
            return JsonResponse({'message': '课程名称不能为空'}, status=400)

        # 检查课程名称是否已存在
        if Course.objects.filter(name=name).exists():
            return JsonResponse({'message': '课程名称已存在'}, status=400)

        course = Course.objects.create(
            name=name,
            code=code,
            description=description,
            department=department,
            credits=credits,
        )

        return JsonResponse({
            'message': '课程创建成功！',
            'course': {
                'id': course.id,
                'name': course.name,
                'code': course.code,
                'description': course.description,
                'department': course.department,
                'credits': float(course.credits),
                'is_active': course.is_active,
            }
        })

    except Exception as e:
        print(f"创建课程失败: {str(e)}")
        return JsonResponse({'message': f'创建课程失败: {str(e)}'}, status=500)


@csrf_exempt
@require_POST
@login_required
def courses_update(request: HttpRequest, course_id: int):
    """更新课程API"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)

    try:
        from accounts.models import Course

        course = Course.objects.get(id=course_id)

        data = json.loads(request.body.decode('utf-8'))

        name = data.get('name', '').strip()
        code = data.get('code', '').strip()
        description = data.get('description', '').strip()
        department = data.get('department', '').strip()
        credits = data.get('credits', course.credits)
        is_active = data.get('is_active', course.is_active)

        if not name:
            return JsonResponse({'message': '课程名称不能为空'}, status=400)

        # 检查课程名称是否与其他课程重复
        if Course.objects.filter(name=name).exclude(id=course_id).exists():
            return JsonResponse({'message': '课程名称已存在'}, status=400)

        course.name = name
        course.code = code
        course.description = description
        course.department = department
        course.credits = credits
        course.is_active = is_active
        course.save()

        return JsonResponse({
            'message': '课程更新成功！',
            'course': {
                'id': course.id,
                'name': course.name,
                'code': course.code,
                'description': course.description,
                'department': course.department,
                'credits': float(course.credits),
                'is_active': course.is_active,
            }
        })

    except Course.DoesNotExist:
        return JsonResponse({'message': '课程不存在'}, status=404)
    except Exception as e:
        print(f"更新课程失败: {str(e)}")
        return JsonResponse({'message': f'更新课程失败: {str(e)}'}, status=500)


@csrf_exempt
@require_POST
@login_required
def courses_delete(request: HttpRequest, course_id: int):
    """删除课程API"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)

    try:
        from accounts.models import Course

        course = Course.objects.get(id=course_id)

        # 检查是否有资料使用此课程
        if course.learning_resources.exists():
            return JsonResponse({'message': '无法删除该课程，因为有学习资料正在使用它'}, status=400)

        course.delete()

        return JsonResponse({'message': '课程删除成功！'})

    except Course.DoesNotExist:
        return JsonResponse({'message': '课程不存在'}, status=404)
    except Exception as e:
        print(f"删除课程失败: {str(e)}")
        return JsonResponse({'message': f'删除课程失败: {str(e)}'}, status=500)


@csrf_exempt
@require_POST
@login_required
def resources_upload(request: HttpRequest):
    """上传学习资料文件API"""
    try:
        # 确保表存在
        ensure_learning_tables()

        from accounts.models import Course

        title = request.POST.get('title', '').strip()
        course_id = request.POST.get('course_id')
        resource_type = request.POST.get('type', 'note')
        description = request.POST.get('description', '').strip()
        uploaded_file = request.FILES.get('file')

        if not title or not course_id or not uploaded_file:
            return JsonResponse({'message': '标题、课程ID和文件不能为空'}, status=400)

        try:
            course = Course.objects.get(id=course_id, is_active=True)
        except Course.DoesNotExist:
            return JsonResponse({'message': '选择的课程不存在'}, status=400)

        # 验证文件类型
        allowed_extensions = ['.pdf', '.doc', '.docx', '.ppt', '.pptx', '.zip', '.rar', '.txt', '.md']
        file_extension = '.' + uploaded_file.name.split('.')[-1].lower()
        if file_extension not in allowed_extensions:
            return JsonResponse({'message': '不支持的文件类型'}, status=400)

        # 验证文件大小 (最大50MB)
        max_size = 50 * 1024 * 1024
        if uploaded_file.size > max_size:
            return JsonResponse({'message': '文件大小不能超过50MB'}, status=400)
        if uploaded_file.size == 0:
            return JsonResponse({'message': '上传的文件是空的，请重新选择文件'}, status=400)

        # 验证文件魔数（确保文件格式与扩展名匹配）
        try:
            # 读取文件头部的魔数
            file_head = uploaded_file.read(8)
            uploaded_file.seek(0)  # 重置文件指针

            # 各文件格式的魔数（十六进制）
            magic_numbers = {
                '.pdf': [b'%PDF'],                    # PDF 文件
                '.docx': [b'PK\x03\x04'],             # Office Open XML (docx/xlsx/pptx) 和 ZIP
                '.xlsx': [b'PK\x03\x04'],
                '.pptx': [b'PK\x03\x04'],
                '.zip': [b'PK\x03\x04', b'PK\x05\x06'],  # ZIP 文件
                '.rar': [b'Rar!\x1a\x07'],             # RAR 文件
                '.doc': [b'\xd0\xcf\x11\xe0'],        # OLE2 格式（旧版 Office）
            }

            if file_extension in magic_numbers:
                valid_magic = magic_numbers[file_extension]
                is_valid = any(file_head.startswith(m) for m in valid_magic)
                if not is_valid:
                    return JsonResponse({
                        'message': f'文件内容与扩展名不匹配。请确保上传的是有效的 {file_extension.upper()} 文件，而不是损坏的文件或重命名的其他格式文件。'
                    }, status=400)
        except Exception as e:
            # 魔数检查失败不影响上传，只是警告
            print(f"文件魔数检查失败: {str(e)}")

        # 创建资料
        resource = LearningResource.objects.create(
            title=title,
            course=course,
            type=resource_type,
            description=description,
            file=uploaded_file,
            author=request.user,
            status='approved',  # 简单起见，文件上传也直接通过审核
        )

        return JsonResponse({
            'message': '文件上传成功！',
            'resource_id': resource.id
        })

    except Exception as e:
        print(f"上传学习资料文件失败: {str(e)}")
        return JsonResponse({'message': f'上传失败: {str(e)}'}, status=500)


@csrf_exempt
@require_GET
def resources_courses(request: HttpRequest):
    """获取所有课程列表API（按专业分组）"""
    try:
        from accounts.models import Course, Department
        # 确保表存在
        ensure_learning_tables()

        # 按专业分组获取课程
        departments = Department.objects.filter(is_active=True).order_by('name')

        departments_data = []
        for department in departments:
            # 获取该专业的活跃课程
            courses_data = []
            for course in department.courses.filter(is_active=True).order_by('name'):
                try:
                    courses_data.append({
                        'id': course.id,
                        'name': course.name,
                        'code': course.code,
                        'description': course.description,
                        'credits': float(course.credits or 0),
                    })
                except Exception as e:
                    print(f"处理课程 {course.id} 时出错: {e}")
                    continue

            if courses_data:  # 只显示有课程的专业
                departments_data.append({
                    'id': department.id,
                    'name': department.name,
                    'code': department.code,
                    'description': department.description,
                    'courses': courses_data
                })

        return JsonResponse({'departments': departments_data})

    except Exception as e:
        print(f"获取课程列表失败: {str(e)}")
        return JsonResponse({'message': f'获取课程列表失败: {str(e)}'}, status=500)


@csrf_exempt
@require_POST
@login_required
def resources_download(request: HttpRequest, resource_id: int):
    """下载学习资料API"""
    try:
        resource = LearningResource.objects.get(id=resource_id, is_active=True, status='approved')

        # 记录下载
        download_record, created = ResourceDownload.objects.get_or_create(
            resource=resource,
            user=request.user,
            defaults={'downloaded_at': timezone.now()}
        )

        # 如果不是新下载记录，更新下载时间
        if not created:
            download_record.downloaded_at = timezone.now()
            download_record.save()

        # 增加下载次数
        resource.increment_downloads()
        # 将该资源作为背包条目入库（避免重复）
        try:
            existing = WarehouseItem.objects.filter(user=request.user, snapshot__contains=f'"resource_id": {resource.id}').exists()
            if not existing:
                WarehouseItem.objects.create(
                    user=request.user,
                    product=None,
                    order=None,
                    snapshot=json.dumps({
                        'source': 'resources',
                        'resource_id': resource.id,
                        'title': resource.title
                    })
                )
        except Exception as e:
            print(f"创建仓库物品（学习资料）失败: {e}")

        is_link_only = bool(resource.link) and not bool(resource.file)
        open_url = extract_http_url_from_text(resource.link) if resource.link else None

        return JsonResponse({
            'message': '下载记录成功',
            'download_url': resource.get_download_url(),
            'downloads': resource.downloads,
            'is_link_only': is_link_only,
            'open_url': open_url,
            'link_text': resource.link if is_link_only else None,
        })

    except LearningResource.DoesNotExist:
        return JsonResponse({'message': '资料不存在'}, status=404)
    except Exception as e:
        print(f"下载资料失败: {str(e)}")
        return JsonResponse({'message': f'下载失败: {str(e)}'}, status=500)


@csrf_exempt
@require_POST
@login_required
def resources_like(request: HttpRequest, resource_id: int):
    """点赞学习资料API"""
    try:
        resource = LearningResource.objects.get(id=resource_id, is_active=True, status='approved')

        # 检查是否已经点赞
        existing_like = ResourceLike.objects.filter(resource=resource, user=request.user).first()
        existing_dislike = ResourceDislike.objects.filter(resource=resource, user=request.user).first()

        if existing_like:
            # 取消点赞
            existing_like.delete()
            resource.likes -= 1
            action = 'unliked'
        else:
            # 添加点赞
            ResourceLike.objects.create(resource=resource, user=request.user)
            resource.likes += 1
            action = 'liked'

            # 如果之前点过踩，取消点踩
            if existing_dislike:
                existing_dislike.delete()
                resource.dislikes -= 1

        resource.save(update_fields=['likes', 'dislikes'])
        return JsonResponse({
            'action': action,
            'likes': resource.likes,
            'dislikes': resource.dislikes
        })

    except LearningResource.DoesNotExist:
        return JsonResponse({'message': '资料不存在'}, status=404)
    except Exception as e:
        print(f"点赞资料失败: {str(e)}")
        return JsonResponse({'message': f'操作失败: {str(e)}'}, status=500)


@csrf_exempt
@require_POST
@login_required
def resources_dislike(request: HttpRequest, resource_id: int):
    """点踩学习资料API"""
    try:
        resource = LearningResource.objects.get(id=resource_id, is_active=True, status='approved')

        # 检查是否已经点踩
        existing_dislike = ResourceDislike.objects.filter(resource=resource, user=request.user).first()
        existing_like = ResourceLike.objects.filter(resource=resource, user=request.user).first()

        if existing_dislike:
            # 取消点踩
            existing_dislike.delete()
            resource.dislikes -= 1
            action = 'undisliked'
        else:
            # 添加点踩
            ResourceDislike.objects.create(resource=resource, user=request.user)
            resource.dislikes += 1
            action = 'disliked'

            # 如果之前点赞，取消点赞
            if existing_like:
                existing_like.delete()
                resource.likes -= 1

        resource.save(update_fields=['likes', 'dislikes'])
        return JsonResponse({
            'action': action,
            'likes': resource.likes,
            'dislikes': resource.dislikes
        })

    except LearningResource.DoesNotExist:
        return JsonResponse({'message': '资料不存在'}, status=404)
    except Exception as e:
        print(f"点踩资料失败: {str(e)}")
        return JsonResponse({'message': f'操作失败: {str(e)}'}, status=500)


@csrf_exempt
@require_POST
@login_required
def resources_favorite(request: HttpRequest, resource_id: int):
    """收藏学习资料API"""
    try:
        resource = LearningResource.objects.get(id=resource_id, is_active=True, status='approved')

        # 检查是否已经收藏
        existing_favorite = ResourceFavorite.objects.filter(resource=resource, user=request.user).first()

        if existing_favorite:
            # 取消收藏
            existing_favorite.delete()
            resource.favorites -= 1
            action = 'unfavorited'
        else:
            # 添加收藏
            ResourceFavorite.objects.create(resource=resource, user=request.user)
            resource.favorites += 1
            action = 'favorited'

        resource.save(update_fields=['favorites'])
        return JsonResponse({
            'action': action,
            'favorites': resource.favorites
        })

    except LearningResource.DoesNotExist:
        return JsonResponse({'message': '资料不存在'}, status=404)
    except Exception as e:
        print(f"收藏资料失败: {str(e)}")
        return JsonResponse({'message': f'操作失败: {str(e)}'}, status=500)


@csrf_exempt
@require_GET
@login_required
def resources_my_list(request: HttpRequest):
    """获取我的资料列表API（发布的资料）"""
    try:
        # 获取查询参数
        page = int(request.GET.get('page', 1))
        per_page = int(request.GET.get('per_page', 10))

        # 获取用户发布的资料
        queryset = LearningResource.objects.filter(
            author=request.user,
            is_active=True
        ).order_by('-created_at')

        # 分页
        total_count = queryset.count()
        start = (page - 1) * per_page
        end = start + per_page
        resources_page = queryset[start:end]

        # 格式化数据
        resources = []
        for resource in resources_page:
            resources.append({
                'id': resource.id,
                'title': resource.title,
                'course': resource.course.name,
                'course_id': resource.course.id,
                'type': resource.type,
                'type_name': resource.get_type_display(),
                'description': resource.description,
                'status': resource.status,
                'status_name': resource.get_status_display(),
                'downloads': resource.downloads,
                'views': resource.views,
                'rating': float(resource.rating),
                'rating_count': resource.rating_count,
                'likes': resource.likes,
                'dislikes': resource.dislikes,
                'favorites': resource.favorites,
                'created_at': resource.created_at.isoformat(),
                'link': resource.get_download_url(),
                'has_file': bool(resource.file),
                'has_link': bool(resource.link),
            })

        return JsonResponse({
            'resources': resources,
            'pagination': {
                'page': page,
                'per_page': per_page,
                'total_count': total_count,
                'total_pages': (total_count + per_page - 1) // per_page
            }
        })

    except Exception as e:
        print(f"获取我的资料列表失败: {str(e)}")
        return JsonResponse({'message': f'获取资料列表失败: {str(e)}'}, status=500)


@csrf_exempt
@require_GET
@login_required
def resources_my_favorites(request: HttpRequest):
    """获取我的收藏列表API"""
    try:
        # 获取查询参数
        page = int(request.GET.get('page', 1))
        per_page = int(request.GET.get('per_page', 10))

        # 获取用户收藏的资料
        favorites = ResourceFavorite.objects.filter(
            user=request.user
        ).select_related('resource').order_by('-created_at')

        # 分页
        total_count = favorites.count()
        start = (page - 1) * per_page
        end = start + per_page
        favorites_page = favorites[start:end]

        # 格式化数据
        resources = []
        for favorite in favorites_page:
            resource = favorite.resource
            if resource.is_active and resource.status == 'approved':
                resources.append({
                    'id': resource.id,
                    'title': resource.title,
                    'course': resource.course.name,
                    'course_id': resource.course.id,
                    'type': resource.type,
                    'type_name': resource.get_type_display(),
                    'description': resource.description,
                    'author': resource.author.username,
                    'downloads': resource.downloads,
                    'views': resource.views,
                    'rating': float(resource.rating),
                    'rating_count': resource.rating_count,
                    'likes': resource.likes,
                    'dislikes': resource.dislikes,
                    'favorites': resource.favorites,
                    'created_at': resource.created_at.isoformat(),
                    'favorited_at': favorite.created_at.isoformat(),
                    'link': resource.get_download_url(),
                    'has_file': bool(resource.file),
                    'has_link': bool(resource.link),
                })

        return JsonResponse({
            'resources': resources,
            'pagination': {
                'page': page,
                'per_page': per_page,
                'total_count': total_count,
                'total_pages': (total_count + per_page - 1) // per_page
            }
        })

    except Exception as e:
        print(f"获取我的收藏列表失败: {str(e)}")
        return JsonResponse({'message': f'获取收藏列表失败: {str(e)}'}, status=500)


@csrf_exempt
@require_GET
def resources_preview(request: HttpRequest, resource_id: int):
    """预览学习资料API - 返回可直接渲染的预览内容"""
    import base64
    import json
    from docx import Document
    from openpyxl import load_workbook
    
    try:
        # 放宽查询条件，允许查看所有活跃的资料（不只是 approved）
        resource = LearningResource.objects.get(id=resource_id, is_active=True)

        # 增加浏览次数
        resource.increment_views()

        # 初始化返回数据
        result = {
            'success': True,
            'preview_type': 'text',
            'preview_data': None,  # 用于存储 base64 或 HTML 数据
            'preview_html': None,  # 用于存储 HTML 内容
            'file_url': None,
            'title': resource.title,
            'description': resource.description,
            'file_ext': None,
            'page_count': None,
            'message': None,
            'link': None,  # 添加下载链接字段
            'is_link_resource': False  # 标记是否为链接类型的资源
        }
        
        # 处理网盘链接类型的资源
        if resource.link and not resource.file:
            import html as html_module
            escaped_title = html_module.escape(resource.title)
            escaped_desc = html_module.escape(resource.description or '')
            # 提取纯 URL 用于 href
            extracted_url = extract_http_url_from_text(resource.link)
            escaped_link_display = html_module.escape(resource.link)
            escaped_url = extracted_url if extracted_url else ''

            result['success'] = True
            result['is_link_resource'] = True
            result['link'] = resource.link
            result['preview_type'] = 'link'
            result['open_url'] = extracted_url  # 纯净 URL，可直接在浏览器打开
            result['file_url'] = None           # 非文件资源，不设 file_url
            result['message'] = '网盘链接，请点击访问'
            result['preview_html'] = None       # 前端自行渲染 link 类型
            return JsonResponse(result)
        
        if not resource.file:
            result['success'] = False
            result['message'] = '文件不存在'
            return JsonResponse(result)
        
        file_path = resource.file.path
        file_name = resource.file.name
        file_ext = file_name.split('.')[-1].lower()
        file_size = os.path.getsize(file_path)  # 获取文件大小，用于判断是否为空文件
        result['file_ext'] = file_ext
        
        # 获取文件 URL
        result['file_url'] = resource.file.url

        # 根据文件类型处理预览
        if file_ext in ['pdf']:
            result['preview_type'] = 'pdf'
            if file_size == 0:
                result['preview_html'] = '<div class="alert alert-warning"><i class="fas fa-exclamation-triangle me-2"></i>上传的PDF文件是空的，无法预览</div>'
                result['message'] = 'PDF文件为空'
            else:
                result['message'] = 'PDF文件，请使用PDF查看器渲染'
            
        elif file_ext in ['jpg', 'jpeg', 'png', 'gif', 'webp']:
            result['preview_type'] = 'image'
            if file_size == 0:
                result['preview_html'] = '<div class="alert alert-warning"><i class="fas fa-exclamation-triangle me-2"></i>上传的图片文件是空的，无法预览</div>'
                result['message'] = '图片文件为空'
            else:
                try:
                    with open(file_path, 'rb') as f:
                        img_data = base64.b64encode(f.read()).decode('utf-8')
                        result['preview_data'] = f"data:image/{file_ext};base64,{img_data}"
                except Exception as e:
                    result['preview_data'] = None
                    result['preview_html'] = '<div class="alert alert-warning"><i class="fas fa-exclamation-triangle me-2"></i>图片加载失败，请重新上传</div>'
                    result['message'] = f'图片加载失败: {str(e)}'
                
        elif file_ext in ['doc', 'docx']:
            result['preview_type'] = 'word'
            file_size = os.path.getsize(file_path)
            if file_size == 0:
                result['preview_html'] = '<div class="alert alert-warning"><i class="fas fa-exclamation-triangle me-2"></i>上传的文件是空的，无法预览</div>'
                result['message'] = '文件为空'
            elif file_ext == 'doc':
                # .doc 格式不支持直接预览，给出下载提示
                result['preview_html'] = '<div class="alert alert-info"><i class="fas fa-file-word me-2"></i>旧版 Word 文档格式(.doc)，暂不支持在线预览，请下载后查看</div>'
                result['message'] = '暂不支持 .doc 格式预览'
            else:
                try:
                    doc = Document(file_path)
                    html_parts = ['<div class="word-document">']
                    html_parts.append(f'<h2 class="doc-title">{resource.title}</h2>')
                    for para in doc.paragraphs:
                        text = para.text.strip()
                        if not text:
                            continue
                        style_name = str(para.style.name).lower() if para.style else ''
                        if 'heading' in style_name or '标题' in style_name:
                            level = 1
                            if '1' in style_name: level = 1
                            elif '2' in style_name: level = 2
                            elif '3' in style_name: level = 3
                            html_parts.append(f'<h{level}>{text}</h{level}>')
                        else:
                            escaped = (text.replace('&', '&amp;')
                                       .replace('<', '&lt;')
                                       .replace('>', '&gt;')
                                       .replace('"', '&quot;'))
                            html_parts.append(f'<p>{escaped}</p>')
                    for table in doc.tables:
                        html_parts.append('<table class="doc-table">')
                        for row in table.rows:
                            html_parts.append('<tr>')
                            for cell in row.cells:
                                cell_text = cell.text.strip().replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')
                                html_parts.append(f'<td>{cell_text}</td>')
                            html_parts.append('</tr>')
                        html_parts.append('</table>')
                    html_parts.append('</div>')
                    result['preview_html'] = ''.join(html_parts)
                except Exception as e:
                    error_msg = str(e)
                    # 更全面的错误检测
                    invalid_keywords = ['package', 'invalid', 'corrupt', 'bad', 'not a', "can't", 'cannot', 'failed']
                    is_invalid = any(kw in error_msg.lower() for kw in invalid_keywords)
                    
                    if is_invalid or 'Package' in error_msg:
                        result['preview_html'] = '''<div class="alert alert-warning">
                          <i class="fas fa-exclamation-triangle me-2"></i>
                          <strong>文件格式无效或已损坏，无法预览</strong>
                          <p class="mb-0 mt-2">可能的原因：</p>
                          <ul class="mb-0">
                            <li>文件可能不是有效的 Word 文档(.docx格式)</li>
                            <li>文件可能在传输过程中损坏</li>
                            <li>文件可能是用其他软件创建后仅修改了扩展名</li>
                          </ul>
                          <p class="mb-0 mt-2">请尝试：重新保存该文件后再次上传，或使用 Microsoft Word/WPS 重新导出为 .docx 格式。</p>
                        </div>'''
                        result['message'] = '文件格式无效或已损坏'
                    else:
                        result['preview_html'] = f'''<div class="alert alert-danger">
                          <i class="fas fa-times-circle me-2"></i>
                          <strong>预览失败</strong>
                          <p class="mb-0 mt-2">错误信息：{error_msg}</p>
                          <p class="mb-0 mt-2">请尝试下载文件后使用本地软件查看。</p>
                        </div>'''
                        result['message'] = error_msg
                
        elif file_ext in ['xls', 'xlsx']:
            result['preview_type'] = 'excel'
            if file_size == 0:
                result['preview_html'] = '<div class="alert alert-warning"><i class="fas fa-exclamation-triangle me-2"></i>上传的文件是空的，无法预览</div>'
                result['message'] = '文件为空'
            elif file_ext == 'xls':
                # .xls 格式不支持直接预览，给出下载提示
                result['preview_html'] = '<div class="alert alert-info"><i class="fas fa-file-excel me-2"></i>旧版 Excel 格式(.xls)，暂不支持在线预览，请下载后查看</div>'
                result['message'] = '暂不支持 .xls 格式预览'
            else:
                try:
                    wb = load_workbook(file_path, read_only=True)
                    sheet = wb.active
                    html_parts = ['<div class="excel-document">']
                    html_parts.append(f'<h3 class="excel-title">{resource.title}</h3>')
                    html_parts.append('<table class="excel-table">')
                    max_rows = 100
                    row_count = 0
                    for row in sheet.iter_rows(values_only=True):
                        if row_count >= max_rows:
                            break
                        html_parts.append('<tr>')
                        for cell in row:
                            cell_value = str(cell) if cell is not None else ''
                            escaped = cell_value.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')
                            html_parts.append(f'<td>{escaped}</td>')
                        html_parts.append('</tr>')
                        row_count += 1
                    html_parts.append('</table>')
                    if row_count >= max_rows:
                        html_parts.append('<p class="text-muted text-center mt-2">... 更多内容请下载查看 ...</p>')
                    html_parts.append('</div>')
                    result['preview_html'] = ''.join(html_parts)
                    wb.close()
                except Exception as e:
                    error_msg = str(e)
                    # 更全面的错误检测
                    invalid_keywords = ['invalid', 'corrupt', 'bad', 'not a', "can't", 'cannot', 'failed', 'read', 'empty']
                    is_invalid = any(kw in error_msg.lower() for kw in invalid_keywords)
                    
                    if is_invalid:
                        result['preview_html'] = '''<div class="alert alert-warning">
                          <i class="fas fa-exclamation-triangle me-2"></i>
                          <strong>文件格式无效或已损坏，无法预览</strong>
                          <p class="mb-0 mt-2">可能的原因：</p>
                          <ul class="mb-0">
                            <li>文件可能不是有效的 Excel 文档(.xlsx格式)</li>
                            <li>文件可能在传输过程中损坏</li>
                            <li>文件可能是用其他软件创建后仅修改了扩展名</li>
                          </ul>
                          <p class="mb-0 mt-2">请尝试：使用 Microsoft Excel/WPS 重新导出为 .xlsx 格式。</p>
                        </div>'''
                        result['message'] = '文件格式无效或已损坏'
                    else:
                        result['preview_html'] = f'''<div class="alert alert-danger">
                          <i class="fas fa-times-circle me-2"></i>
                          <strong>预览失败</strong>
                          <p class="mb-0 mt-2">错误信息：{error_msg}</p>
                          <p class="mb-0 mt-2">请尝试下载文件后使用本地软件查看。</p>
                        </div>'''
                        result['message'] = error_msg
                
        elif file_ext in ['txt', 'md']:
            result['preview_type'] = 'text'
            try:
                content = None
                for encoding in ['utf-8', 'gbk', 'gb2312', 'latin1']:
                    try:
                        with open(file_path, 'r', encoding=encoding) as f:
                            content = f.read()
                        break
                    except:
                        continue
                if content:
                    if len(content) > 10000:
                        content = content[:10000] + '\n\n... (内容过长，已截断)'
                    escaped = (content.replace('&', '&amp;')
                               .replace('<', '&lt;')
                               .replace('>', '&gt;'))
                    result['preview_html'] = f'<pre class="text-content">{escaped}</pre>'
                else:
                    result['preview_html'] = '<p class="text-muted">无法读取文件内容</p>'
            except Exception as e:
                result['preview_html'] = f'<p class="text-danger">加载失败: {str(e)}</p>'
                result['message'] = str(e)
                
        else:
            result['preview_type'] = 'other'
            result['message'] = f'不支持预览 {file_ext.upper()} 格式的文件'

        return JsonResponse(result)

    except LearningResource.DoesNotExist:
        return JsonResponse({'success': False, 'message': '资料不存在'}, status=404)
    except Exception as e:
        import traceback
        print(f"预览资料失败: {str(e)}")
        print(traceback.format_exc())
        return JsonResponse({'success': False, 'message': f'预览失败: {str(e)}'}, status=500)


@login_required
@csrf_exempt
@require_http_methods(["GET", "PUT", "DELETE"])
def resources_user_detail(request: HttpRequest, resource_id: int):
    """用户资源详情/编辑/删除API"""
    try:
        resource = LearningResource.objects.get(id=resource_id, author=request.user)
    except LearningResource.DoesNotExist:
        return JsonResponse({'success': False, 'message': '资料不存在或无权限'}, status=404)

    if request.method == 'GET':
        download_url = resource.file.url if resource.file else None
        return JsonResponse({
            'success': True,
            'resource': {
                'id': resource.id,
                'title': resource.title,
                'description': resource.description,
                'course_id': resource.course_id,
                'course_name': resource.course.name if resource.course else None,
                'type': resource.type,
                'link': resource.link,
                'file_url': download_url,
                'file_name': resource.file.name if resource.file else None,
                'status': resource.status,
                'downloads': resource.downloads,
                'views': resource.views,
                'rating': float(resource.rating) if resource.rating else 0,
                'rating_count': resource.rating_count,
                'likes': resource.likes,
                'favorites': resource.favorites,
                'is_active': resource.is_active,
                'has_file': bool(resource.file),
                'has_link': bool(resource.link),
                'created_at': resource.created_at.isoformat(),
                'updated_at': resource.updated_at.isoformat(),
            }
        })

    elif request.method == 'PUT':
        import json
        try:
            data = json.loads(request.body)
        except:
            return JsonResponse({'success': False, 'message': '无效的JSON数据'}, status=400)

        if 'title' in data:
            resource.title = data['title'].strip()
        if 'description' in data:
            resource.description = data['description'].strip()
        if 'course_id' in data:
            from accounts.models import Course
            try:
                course = Course.objects.get(id=data['course_id'])
                resource.course = course
            except Course.DoesNotExist:
                return JsonResponse({'success': False, 'message': '课程不存在'}, status=400)
        if 'type' in data:
            resource.type = data['type']
        if 'link' in data:
            resource.link = data['link'].strip()

        if 'file' in request.FILES:
            if resource.file:
                try:
                    os.remove(resource.file.path)
                except:
                    pass
            resource.file = request.FILES['file']

        resource.save()
        return JsonResponse({'success': True, 'message': '资料更新成功'})

    elif request.method == 'DELETE':
        if resource.file:
            try:
                os.remove(resource.file.path)
            except:
                pass
        resource.delete()
        return JsonResponse({'success': True, 'message': '资料删除成功'})


@csrf_exempt
@require_GET
# @login_required  # 暂时去掉登录要求，用于调试
def resources_file_access(request: HttpRequest, resource_id: int):
    """获取学习资料文件访问链接API（用于预览）"""
    try:
        print(f"文件访问API调用: resource_id={resource_id}, user={request.user.username}")

        # 首先检查资源是否存在
        try:
            resource = LearningResource.objects.get(id=resource_id)
            print(f"资源存在: id={resource.id}, title={resource.title}, status={resource.status}, is_active={resource.is_active}")
        except LearningResource.DoesNotExist:
            print(f"资源不存在: id={resource_id}")
            # 列出所有可用的资源ID用于调试
            all_resources = LearningResource.objects.all()
            all_ids = list(all_resources.values_list('id', flat=True))
            active_approved_ids = list(all_resources.filter(is_active=True, status='approved').values_list('id', flat=True))

            print(f"数据库中的所有资源ID: {all_ids}")
            print(f"活跃且已审核的资源ID: {active_approved_ids}")

            debug_info = {
                'requested_id': resource_id,
                'all_resource_ids': all_ids,
                'active_approved_ids': active_approved_ids,
                'total_resources': len(all_ids),
                'active_approved_count': len(active_approved_ids)
            }

            return JsonResponse({
                'message': f'资料不存在 (ID: {resource_id})',
                'debug_info': debug_info
            }, status=404)

        # 暂时允许预览所有资源（包括非活跃和非审核通过的），用于调试
        # if not resource.is_active:
        #     print(f"资源未激活: id={resource.id}, status={resource.status}")
        #     return JsonResponse({'message': '资料未激活'}, status=403)

        print(f"找到资源: id={resource.id}, title={resource.title}, has_file={resource.file is not None}, has_link={resource.link is not None}")

        # 检查用户是否有权限访问（已登录用户都可以预览）
        file_url = None
        file_type = 'unknown'

        if resource.file:
            # 内部文件：返回Django媒体URL
            file_url = resource.file.url
            file_name = resource.file.name
            file_ext = file_name.split('.')[-1].lower() if '.' in file_name else ''
            file_type = file_ext

        elif resource.link:
            # 外部链接：直接返回
            file_url = resource.link
            file_type = 'external'

        if not file_url:
            return JsonResponse({'message': '文件不存在'}, status=404)

        # 构造完整的绝对URL
        if file_url.startswith('/'):
            # 如果是相对URL，使用request构造完整的绝对URL
            full_file_url = request.build_absolute_uri(file_url)
        else:
            full_file_url = file_url

        # 根据文件类型设置预览URL和是否支持预览
        preview_url = full_file_url
        can_preview = True  # 默认支持预览

        if file_type == 'pdf':
            # PDF可以直接预览
            preview_url = full_file_url
        elif file_type in ['jpg', 'jpeg', 'png', 'gif', 'webp', 'bmp', 'svg']:
            # 图片可以直接预览
            preview_url = full_file_url
        elif file_type in ['doc', 'docx', 'xls', 'xlsx', 'ppt', 'pptx']:
            # Office文档直接使用文件URL，让浏览器在新标签页中打开
            preview_url = full_file_url
        else:
            # 其他文件类型不支持预览
            can_preview = False

        return JsonResponse({
            'file_url': file_url,
            'preview_url': preview_url,
            'file_type': file_type,
            'file_name': resource.title,
            'can_preview': can_preview
        })

    except LearningResource.DoesNotExist:
        print(f"资源不存在: resource_id={resource_id}")
        return JsonResponse({'message': f'资料不存在 (ID: {resource_id})'}, status=404)
    except Exception as e:
        print(f"获取文件访问链接失败: resource_id={resource_id}, error={str(e)}")
        import traceback
        print(f"错误堆栈: {traceback.format_exc()}")
        return JsonResponse({'message': f'获取文件链接失败: {str(e)}'}, status=500)


@csrf_exempt
@require_GET
def resources_file_content(request: HttpRequest, resource_id: int):
    """获取学习资料文件内容API（用于预览）"""
    try:
        # 检查资源是否存在
        resource = LearningResource.objects.get(id=resource_id)

        # 暂时允许预览所有资源
        if not resource.file:
            return JsonResponse({'message': '文件不存在'}, status=404)

        # 读取文件内容
        file_path = resource.file.path
        with open(file_path, 'rb') as f:
            file_content = f.read()

        # 根据文件类型设置正确的Content-Type
        content_type = 'application/octet-stream'
        if resource.file.name.endswith('.docx'):
            content_type = 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'
        elif resource.file.name.endswith('.xlsx'):
            content_type = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
        elif resource.file.name.endswith('.pptx'):
            content_type = 'application/vnd.openxmlformats-officedocument.presentationml.presentation'
        elif resource.file.name.endswith('.pdf'):
            content_type = 'application/pdf'

        # 返回文件内容
        from django.http import HttpResponse
        response = HttpResponse(file_content, content_type=content_type)
        response['Content-Disposition'] = f'inline; filename="{resource.title}"'
        return response

    except LearningResource.DoesNotExist:
        return JsonResponse({'message': f'资料不存在 (ID: {resource_id})'}, status=404)
    except Exception as e:
        print(f"获取文件内容失败: resource_id={resource_id}, error={str(e)}")
        import traceback
        traceback.print_exc()
        return JsonResponse({'message': f'获取文件内容失败: {str(e)}'}, status=500)


@csrf_exempt
@require_GET
@login_required
def resources_my(request: HttpRequest):
    """获取我的资料API（发布的资料和收藏的资料）"""
    try:
        # 获取用户发布的资料
        my_resources = LearningResource.objects.filter(
            author=request.user,
            is_active=True
        ).order_by('-created_at')

        # 获取用户收藏的资料
        favorited_resources = LearningResource.objects.filter(
            resource_favorites__user=request.user,
            is_active=True,
            status='approved'
        ).distinct().order_by('-resource_favorites__created_at')

        # 格式化数据
        my_resources_data = []
        for resource in my_resources:
            my_resources_data.append({
                'id': resource.id,
                'title': resource.title,
                'course': resource.course,
                'type': resource.type,
                'type_name': resource.get_type_display(),
                'status': resource.status,
                'downloads': resource.downloads,
                'views': resource.views,
                'rating': float(resource.rating),
                'rating_count': resource.rating_count,
                'likes': resource.likes,
                'dislikes': resource.dislikes,
                'favorites': resource.favorites,
                'created_at': resource.created_at.isoformat(),
                'link': resource.get_download_url(),
                'has_file': bool(resource.file),
                'has_link': bool(resource.link),
            })

        favorited_resources_data = []
        for resource in favorited_resources:
            favorited_resources_data.append({
                'id': resource.id,
                'title': resource.title,
                'course': resource.course,
                'type': resource.type,
                'type_name': resource.get_type_display(),
                'author': resource.author.username,
                'downloads': resource.downloads,
                'views': resource.views,
                'rating': float(resource.rating),
                'rating_count': resource.rating_count,
                'likes': resource.likes,
                'dislikes': resource.dislikes,
                'favorites': resource.favorites,
                'created_at': resource.created_at.isoformat(),
                'link': resource.get_download_url(),
                'has_file': bool(resource.file),
                'has_link': bool(resource.link),
            })

        return JsonResponse({
            'my_resources': my_resources_data,
            'favorited_resources': favorited_resources_data,
            'stats': {
                'my_resources_count': len(my_resources_data),
                'favorited_resources_count': len(favorited_resources_data),
                'total_downloads': sum(r['downloads'] for r in my_resources_data),
                'total_views': sum(r['views'] for r in my_resources_data),
            }
        })

    except Exception as e:
        print(f"获取我的资料失败: {str(e)}")
        return JsonResponse({'message': f'获取资料失败: {str(e)}'}, status=500)


@csrf_exempt
@require_POST
@login_required
def resources_rate(request: HttpRequest, resource_id: int):
    """评分学习资料API"""
    try:
        data = json.loads(request.body.decode('utf-8'))
        rating = data.get('rating')
        comment = data.get('comment', '').strip()

        if not rating or not isinstance(rating, int) or rating < 1 or rating > 5:
            return JsonResponse({'message': '评分必须是1-5之间的整数'}, status=400)

        resource = LearningResource.objects.get(id=resource_id, is_active=True, status='approved')

        # 创建或更新评分
        rating_record, created = ResourceRating.objects.update_or_create(
            resource=resource,
            user=request.user,
            defaults={
                'rating': rating,
                'comment': comment,
                'created_at': timezone.now()
            }
        )

        # 重新计算平均评分
        ratings = ResourceRating.objects.filter(resource=resource)
        total_rating = sum(r.rating for r in ratings)
        resource.rating = total_rating / len(ratings)
        resource.rating_count = len(ratings)
        resource.save(update_fields=['rating', 'rating_count'])

        return JsonResponse({
            'message': '评分成功',
            'rating': float(resource.rating),
            'rating_count': resource.rating_count
        })

    except LearningResource.DoesNotExist:
        return JsonResponse({'message': '资料不存在'}, status=404)
    except Exception as e:
        print(f"评分资料失败: {str(e)}")
        return JsonResponse({'message': f'评分失败: {str(e)}'}, status=500)


@csrf_exempt
@require_POST
@login_required
def resources_report(request: HttpRequest, resource_id: int):
    """举报学习资料API"""
    try:
        data = json.loads(request.body.decode('utf-8'))
        reason = data.get('reason')
        description = data.get('description', '').strip()

        if not reason:
            return JsonResponse({'message': '请选择举报原因'}, status=400)

        resource = LearningResource.objects.get(id=resource_id, is_active=True, status='approved')

        # 创建举报记录
        report = ResourceReport.objects.create(
            resource=resource,
            user=request.user,
            reason=reason,
            description=description
        )

        return JsonResponse({
            'message': '举报成功，我们会尽快处理',
            'report_id': report.id
        })

    except LearningResource.DoesNotExist:
        return JsonResponse({'message': '资料不存在'}, status=404)
    except Exception as e:
        print(f"举报资料失败: {str(e)}")
        return JsonResponse({'message': f'举报失败: {str(e)}'}, status=500)


# ===============================
# 跳蚤市场相关API
# ===============================

@require_GET
@login_required
def flea_market_items_list(request: HttpRequest):
    """获取跳蚤市场商品列表"""
    try:
        page = int(request.GET.get('page', 1))
        per_page = int(request.GET.get('per_page', 12))
        category = request.GET.get('category', '').strip()
        search = request.GET.get('search', '').strip()
        quality = request.GET.get('quality', '').strip()
        price_range = request.GET.get('price_range', '').strip()
        location = request.GET.get('location', '').strip()
        negotiable = request.GET.get('negotiable', '').strip()
        delivery_available = request.GET.get('delivery_available', '').strip()
        sort = request.GET.get('sort', 'newest').strip()

        # 构建查询（使用 select_related 优化性能，避免 N+1 查询）
        items = (
            FleaMarketItem.objects
            .filter(status__in=['active'])
            .select_related('seller', 'seller__profile')
            .only(
                'id', 'title', 'description', 'category', 'price', 'negotiable',
                'quality', 'trade_location', 'delivery_available', 'images',
                'views', 'favorites', 'created_at', 'seller_id',
                'seller__id', 'seller__username',
                'seller__profile__avatar', 'seller__profile__flea_market_rating',
                'seller__profile__flea_market_reviews_count'
            )
        )

        if category:
            items = items.filter(category=category)

        if search:
            items = items.filter(
                models.Q(title__icontains=search) |
                models.Q(description__icontains=search) |
                models.Q(brand__icontains=search) |
                models.Q(model__icontains=search)
            )

        if quality:
            items = items.filter(quality=quality)

        if price_range:
            if price_range == '0-50':
                items = items.filter(price__range=(0, 50))
            elif price_range == '50-100':
                items = items.filter(price__range=(50, 100))
            elif price_range == '100-200':
                items = items.filter(price__range=(100, 200))
            elif price_range == '200-500':
                items = items.filter(price__range=(200, 500))
            elif price_range == '500-1000':
                items = items.filter(price__range=(500, 1000))
            elif price_range == '1000+':
                items = items.filter(price__gte=1000)

        if location:
            items = items.filter(trade_location__icontains=location)

        if negotiable:
            items = items.filter(negotiable=(negotiable == 'true'))

        if delivery_available:
            items = items.filter(delivery_available=(delivery_available == 'true'))

        # 排序
        if sort == 'price_asc':
            items = items.order_by('price')
        elif sort == 'price_desc':
            items = items.order_by('-price')
        elif sort == 'popular':
            items = items.order_by('-favorites', '-views')
        elif sort == 'views':
            items = items.order_by('-views', '-created_at')
        else:  # newest
            items = items.order_by('-created_at')

        # 分页
        paginator = Paginator(items, per_page)
        page_obj = paginator.get_page(page)

        # 获取用户收藏状态（一次查询拿到当前页所有收藏，避免循环查询）
        user_favorites = set()
        if request.user.is_authenticated:
            item_ids = [item.id for item in page_obj.object_list]
            if item_ids:
                user_favorites = set(
                    FleaMarketFavorite.objects.filter(
                        user=request.user,
                        item_id__in=item_ids
                    ).values_list('item_id', flat=True)
                )

        # 构建响应数据
        items_data = []
        for item in page_obj.object_list:
            # 获取商品图片（只返回第一张，减少数据传输）
            images = []
            try:
                if item.images:
                    parsed_images = json.loads(item.images)
                    if isinstance(parsed_images, list) and len(parsed_images) > 0:
                        # 只返回第一张图片
                        images = [parsed_images[0]]
            except:
                pass

            items_data.append({
                'id': item.id,
                'title': item.title,
                'description': item.description[:100] + '...' if len(item.description) > 100 else item.description,
                'category': item.category,
                'category_display': item.get_category_display(),
                'price': float(item.price),
                'negotiable': item.negotiable,
                'quality': item.quality,
                'quality_display': item.get_quality_display(),
                'trade_location': item.trade_location,
                'delivery_available': item.delivery_available,
                'images': images,
                'views': item.views,
                'favorites': item.favorites,
                'created_at': item.created_at.strftime('%Y-%m-%d %H:%M:%S'),
                'seller': {
                    'id': item.seller.id,
                    'username': item.seller.username,
                    'avatar': item.seller.profile.avatar.url if getattr(item.seller, "profile", None) and item.seller.profile.avatar else None,
                    'reputation_level': calculate_reputation_level(
                        getattr(item.seller.profile, "flea_market_rating", 0),
                        getattr(item.seller.profile, "flea_market_reviews_count", 0),
                    ) if getattr(item.seller, "profile", None) else None,
                },
                'is_favorited': item.id in user_favorites,
                'is_mine': item.seller == request.user,
            })

        return JsonResponse({
            'items': items_data,
            'pagination': {
                'page': page_obj.number,
                'total_pages': paginator.num_pages,
                'total_items': paginator.count,
                'has_next': page_obj.has_next(),
                'has_previous': page_obj.has_previous(),
            },
            'current_page': page_obj.number,
            'total_pages': paginator.num_pages,
            'total_items': paginator.count,
        })

    except Exception as e:
        return JsonResponse({'message': f'获取商品列表失败: {str(e)}'}, status=500)


@csrf_exempt
@require_POST
@login_required
def flea_market_create_item(request: HttpRequest):
    """创建跳蚤市场商品"""
    import traceback
    try:
        data = json.loads(request.body.decode('utf-8'))
        
        # 安全地获取字符串字段（防止 null 值导致 strip() 报错）
        title = (data.get('title') or '').strip()
        description = (data.get('description') or '').strip()
        category = (data.get('category') or '').strip()
        
        # price 可能是数字或字符串
        raw_price = data.get('price')
        if raw_price is None:
            price = None
        elif isinstance(raw_price, (int, float)):
            price = float(raw_price)
        else:
            try:
                price = float(str(raw_price).strip())
            except (ValueError, TypeError):
                return JsonResponse({'message': '价格格式错误'}, status=400)
        
        negotiable = data.get('negotiable', False)
        quality = (data.get('quality') or 'good').strip()
        brand = (data.get('brand') or '').strip()
        model = (data.get('model') or '').strip()
        contact_info = (data.get('contact_info') or '').strip()
        trade_location = (data.get('trade_location') or '').strip()
        delivery_available = data.get('delivery_available', False)
        images = data.get('images', [])

        # 验证必填字段
        if not title or not description or not category or not price or not contact_info or not trade_location:
            return JsonResponse({'message': '请填写完整信息'}, status=400)

        if price <= 0:
            return JsonResponse({'message': '价格必须大于0'}, status=400)

        # 敏感词检测
        from .models import SensitiveWord
        sensitive_words = SensitiveWord.objects.filter(is_active=True).values_list('word', flat=True)

        content_to_check = f"{title} {description} {brand} {model}"
        found_sensitive_words = []

        for word in sensitive_words:
            if word and word.lower() in content_to_check.lower():
                found_sensitive_words.append(word)

        if found_sensitive_words:
            return JsonResponse({
                'message': f'内容包含敏感词: {", ".join(found_sensitive_words[:3])}, 请修改后重新发布'
            }, status=400)

        # 处理图片数据
        images_json = images if isinstance(images, str) else (json.dumps(images) if images else None)
        
        # 创建商品
        item = FleaMarketItem.objects.create(
            title=title,
            description=description,
            category=category,
            price=price,
            negotiable=negotiable,
            quality=quality,
            brand=brand,
            model=model,
            contact_info=contact_info,
            trade_location=trade_location,
            delivery_available=delivery_available,
            images=images_json,
            seller=request.user,
            status='active'
        )

        return JsonResponse({
            'message': '商品发布成功',
            'item_id': item.id
        })

    except Exception as e:
        import sys
        exc_type, exc_value, exc_traceback = sys.exc_info()
        tb_list = traceback.format_exception(exc_type, exc_value, exc_traceback)
        print(f"创建跳蚤市场商品失败: {str(e)}")
        print("详细错误信息:")
        for line in tb_list:
            print(repr(line))  # 使用 repr 来安全打印
        return JsonResponse({'message': f'发布失败: {str(e)}'}, status=500)


@require_GET
@login_required
def flea_market_item_detail(request: HttpRequest, item_id: int):
    """获取跳蚤市场商品详情"""
    try:
        item = FleaMarketItem.objects.get(id=item_id, status__in=['active', 'sold'])

        # 增加浏览次数
        item.increment_views()

        # 获取图片列表
        try:
            images = json.loads(item.images) if item.images else []
        except:
            images = []

        # 检查是否已收藏
        is_favorited = False
        if request.user.is_authenticated:
            is_favorited = FleaMarketFavorite.objects.filter(
                user=request.user, item=item
            ).exists()

        # 获取相关商品（同类目）
        related_items = FleaMarketItem.objects.filter(
            category=item.category,
            status='active'
        ).exclude(id=item.id)[:6]

        related_data = []
        for rel_item in related_items:
            try:
                rel_images = json.loads(rel_item.images) if rel_item.images else []
            except:
                rel_images = []

            related_data.append({
                'id': rel_item.id,
                'title': rel_item.title,
                'price': float(rel_item.price),
                'image': rel_images[0] if rel_images else None,
            })

        item_data = {
            'id': item.id,
            'title': item.title,
            'description': item.description,
            'category': item.category,
            'category_name': item.get_category_display(),
            'category_display': item.get_category_display(),
            'price': float(item.price),
            'negotiable': item.negotiable,
            'quality': item.quality,
            'quality_name': item.get_quality_display(),
            'quality_display': item.get_quality_display(),
            'brand': item.brand,
            'model': item.model,
            'contact_info': item.contact_info,
            'trade_location': item.trade_location,
            'delivery_available': item.delivery_available,
            'images': images,
            'views': item.views,
            'favorites': item.favorites,
            'status': item.status,
            'status_name': item.get_status_display(),
            'created_at': item.created_at.strftime('%Y-%m-%d %H:%M:%S'),
            'sold_at': item.sold_at.strftime('%Y-%m-%d %H:%M:%S') if item.sold_at else None,
            'seller': {
                'id': item.seller.id,
                'username': item.seller.username,
                'avatar': item.seller.profile.avatar.url if item.seller.profile.avatar else None,
            },
            'is_favorited': is_favorited,
            'is_mine': item.seller == request.user,
            'related_items': related_data,
        }

        return JsonResponse({'item': item_data})

    except FleaMarketItem.DoesNotExist:
        return JsonResponse({'message': '商品不存在'}, status=404)
    except Exception as e:
        print(f"获取跳蚤市场商品详情失败: {str(e)}")
        return JsonResponse({'message': f'获取商品详情失败: {str(e)}'}, status=500)


@csrf_exempt
@require_POST
@login_required
def flea_market_update_item(request: HttpRequest, item_id: int):
    """更新跳蚤市场商品"""
    try:
        item = FleaMarketItem.objects.get(id=item_id, seller=request.user, status='active')
        data = json.loads(request.body.decode('utf-8'))

        # 更新字段
        for field in ['title', 'description', 'category', 'price', 'negotiable',
                      'quality', 'brand', 'model', 'contact_info', 'trade_location',
                      'delivery_available', 'images']:
            if field in data:
                if field == 'images':
                    setattr(item, field, json.dumps(data[field]) if data[field] else None)
                else:
                    setattr(item, field, data[field])

        item.save()

        return JsonResponse({'message': '商品更新成功'})

    except FleaMarketItem.DoesNotExist:
        return JsonResponse({'message': '商品不存在或无权限修改'}, status=404)
    except Exception as e:
        print(f"更新跳蚤市场商品失败: {str(e)}")
        return JsonResponse({'message': f'更新失败: {str(e)}'}, status=500)


@csrf_exempt
@require_POST
@login_required
def flea_market_delete_item(request: HttpRequest, item_id: int):
    """删除跳蚤市场商品"""
    try:
        item = FleaMarketItem.objects.get(id=item_id, seller=request.user, status='active')
        item.status = 'inactive'
        item.save()

        return JsonResponse({'message': '商品已下架'})

    except FleaMarketItem.DoesNotExist:
        return JsonResponse({'message': '商品不存在或无权限操作'}, status=404)
    except Exception as e:
        print(f"删除跳蚤市场商品失败: {str(e)}")
        return JsonResponse({'message': f'下架失败: {str(e)}'}, status=500)


@csrf_exempt
@require_POST
@login_required
def flea_market_favorite_item(request: HttpRequest, item_id: int):
    """收藏/取消收藏跳蚤市场商品"""
    try:
        item = FleaMarketItem.objects.get(id=item_id, status='active')
        
        print(f"[DEBUG] 用户 {request.user.username} (ID: {request.user.id}) 操作商品 {item_id}")

        favorite, created = FleaMarketFavorite.objects.get_or_create(
            user=request.user,
            item=item
        )
        
        print(f"[DEBUG] get_or_create 结果: created={created}")

        if not created:
            # 已收藏，取消收藏
            print(f"[DEBUG] 删除收藏记录: user={request.user.id}, item={item_id}")
            favorite.delete()
            item.decrement_favorites()
            action = 'unfavorited'
            message = '已取消收藏'
            is_favorited = False
            print(f"[DEBUG] 删除后，检查是否还存在: {FleaMarketFavorite.objects.filter(user=request.user, item=item).exists()}")
        else:
            # 新收藏
            print(f"[DEBUG] 创建收藏记录: user={request.user.id}, item={item_id}")
            item.increment_favorites()
            action = 'favorited'
            message = '已收藏'
            is_favorited = True

        return JsonResponse({
            'message': message,
            'action': action,
            'is_favorited': is_favorited,
            'favorites_count': item.favorites
        })

    except FleaMarketItem.DoesNotExist:
        return JsonResponse({'message': '商品不存在'}, status=404)
    except Exception as e:
        print(f"收藏跳蚤市场商品失败: {str(e)}")
        import traceback
        traceback.print_exc()
        return JsonResponse({'message': f'操作失败: {str(e)}'}, status=500)


@csrf_exempt
@require_POST
@login_required
def flea_market_view_item(request: HttpRequest, item_id: int):
    """浏览跳蚤市场商品（增加浏览次数）"""
    try:
        item = FleaMarketItem.objects.get(id=item_id, status='active')
        item.increment_views()

        return JsonResponse({
            'message': '浏览记录已更新',
            'views': item.views
        })

    except FleaMarketItem.DoesNotExist:
        return JsonResponse({'message': '商品不存在'}, status=404)
    except Exception as e:
        print(f"浏览跳蚤市场商品失败: {str(e)}")
        return JsonResponse({'message': f'操作失败: {str(e)}'}, status=500)


@csrf_exempt
@require_POST
@login_required
def flea_market_create_order(request: HttpRequest):
    """创建跳蚤市场订单"""
    try:
        data = json.loads(request.body.decode('utf-8'))

        item_id = data.get('item_id')
        agreed_price = data.get('agreed_price')
        payment_method = data.get('payment_method', 'cash')
        buyer_contact = (data.get('buyer_contact') or '').strip()
        trade_location = (data.get('trade_location') or '').strip()
        trade_datetime_raw = data.get('trade_datetime')

        if not item_id or not agreed_price or not buyer_contact or not trade_location:
            return JsonResponse({'message': '请填写完整信息'}, status=400)

        item = FleaMarketItem.objects.get(id=item_id, status='active')
        if item.seller == request.user:
            return JsonResponse({'message': '不能购买自己的商品'}, status=400)

        # 约定时间：空字符串/非法格式不写入，避免 DateTimeField 保存失败导致整单 500
        trade_datetime = None
        if trade_datetime_raw not in (None, ''):
            try:
                if isinstance(trade_datetime_raw, str):
                    s = trade_datetime_raw.strip().replace('Z', '+00:00')
                    dt = datetime.fromisoformat(s)
                    if timezone.is_naive(dt):
                        trade_datetime = timezone.make_aware(dt)
                    else:
                        trade_datetime = dt
            except (ValueError, TypeError, OSError):
                trade_datetime = None

        # 创建订单
        order = FleaMarketOrder.objects.create(
            item=item,
            buyer=request.user,
            seller=item.seller,
            quantity=1,
            agreed_price=agreed_price,
            payment_method=payment_method,
            buyer_contact=buyer_contact,
            seller_contact=item.contact_info or '',
            trade_location=trade_location,
            trade_datetime=trade_datetime,
            status='pending'
        )

        # 给卖家发送站内通知（使用系统通知类型）
        try:
            Notification.objects.create(
                recipient=item.seller,
                notification_type='system',
                title='您的跳蚤市场商品有新订单',
                content=(
                    f'商品《{item.title}》收到一条新订单，成交价格约为 {agreed_price} 元，'
                    f'买家联系方式：{buyer_contact}，约定交易地点：{trade_location}。'
                ),
            )
        except Exception as notify_err:
            # 通知失败不影响下单主流程，仅记录日志
            print(f"创建跳蚤市场订单通知失败: {str(notify_err)}")

        return JsonResponse({
            'message': (
                '订单已生成，可在「我的订单」中查看；当前为「待确认」，'
                '卖家在「我的订单 · 作为卖家」中确认后即可约定线下交易。'
            ),
            'order_id': order.id,
            'order_number': order.order_number
        })

    except FleaMarketItem.DoesNotExist:
        return JsonResponse({'message': '商品不存在或已下架'}, status=404)
    except Exception as e:
        print(f"创建跳蚤市场订单失败: {str(e)}")
        return JsonResponse({'message': f'创建订单失败: {str(e)}'}, status=500)


@require_GET
@login_required
def flea_market_order_detail(request: HttpRequest, order_id: int):
    """获取跳蚤市场订单详情"""
    try:
        # 获取订单（买家或卖家）
        order = FleaMarketOrder.objects.filter(
            models.Q(buyer=request.user) | models.Q(seller=request.user),
            id=order_id
        ).first()

        if not order:
            return JsonResponse({'message': '订单不存在或无权限查看'}, status=404)

        # 获取商品图片
        try:
            images = json.loads(order.item.images) if order.item.images else []
        except:
            images = []

        order_data = {
            'id': order.id,
            'order_number': order.order_number,
            'status': order.status,
            'status_name': order.get_status_display(),
            'payment_method': order.payment_method,
            'payment_method_name': order.get_payment_method_display(),
            'quantity': order.quantity,
            'agreed_price': float(order.agreed_price),
            'buyer_contact': order.buyer_contact,
            'seller_contact': order.seller_contact,
            'trade_location': order.trade_location,
            'trade_datetime': order.trade_datetime.strftime('%Y-%m-%d %H:%M:%S') if order.trade_datetime else None,
            'notes': order.notes,
            'created_at': order.created_at.strftime('%Y-%m-%d %H:%M:%S'),
            'updated_at': order.updated_at.strftime('%Y-%m-%d %H:%M:%S'),
            'completed_at': order.completed_at.strftime('%Y-%m-%d %H:%M:%S') if order.completed_at else None,
            'item': {
                'id': order.item.id,
                'title': order.item.title,
                'description': order.item.description,
                'category': order.item.category,
                'category_name': order.item.get_category_display(),
                'price': float(order.item.price),
                'negotiable': order.item.negotiable,
                'quality': order.item.quality,
                'quality_name': order.item.get_quality_display(),
                'images': images,
            },
            'buyer': {
                'id': order.buyer.id,
                'username': order.buyer.username,
                'avatar': order.buyer.profile.avatar.url if order.buyer.profile.avatar else None,
            },
            'seller': {
                'id': order.seller.id,
                'username': order.seller.username,
                'avatar': order.seller.profile.avatar.url if order.seller.profile.avatar else None,
            },
            'is_buyer': order.buyer == request.user,
            'is_seller': order.seller == request.user,
        }

        return JsonResponse({'order': order_data})

    except Exception as e:
        print(f"获取跳蚤市场订单详情失败: {str(e)}")
        return JsonResponse({'message': f'获取订单详情失败: {str(e)}'}, status=500)


@csrf_exempt
@require_POST
@login_required
def flea_market_update_order_status(request: HttpRequest, order_id: int):
    """更新跳蚤市场订单状态"""
    try:
        data = json.loads(request.body.decode('utf-8'))
        new_status = data.get('status')
        notes = data.get('notes', '').strip()

        if not new_status:
            return JsonResponse({'message': '请选择新状态'}, status=400)

        # 获取订单（买家或卖家）
        order = FleaMarketOrder.objects.filter(
            models.Q(buyer=request.user) | models.Q(seller=request.user),
            id=order_id
        ).first()

        if not order:
            return JsonResponse({'message': '订单不存在或无权限操作'}, status=404)

        # 买家重复点击「取消订单」：已是已取消则直接成功（幂等），避免 400 与误报
        if new_status == 'cancelled' and order.status == 'cancelled':
            if order.buyer != request.user:
                return JsonResponse({'message': '只有买家可以取消订单'}, status=403)
            return JsonResponse({
                'message': '订单已取消',
                'status': order.status,
                'status_name': order.get_status_display(),
                'already_cancelled': True,
            })

        # 权限检查
        if new_status == 'confirmed' and order.seller != request.user:
            return JsonResponse({'message': '只有卖家可以确认订单'}, status=403)
        elif new_status == 'cancelled' and order.buyer != request.user:
            return JsonResponse({'message': '只有买家可以取消订单'}, status=403)
        elif new_status == 'completed' and order.seller != request.user:
            return JsonResponse({'message': '只有卖家可以标记完成'}, status=403)

        # 状态流转检查
        if order.status == 'completed':
            return JsonResponse({'message': '订单已完成，无法修改状态'}, status=400)
        elif order.status == 'cancelled':
            return JsonResponse({'message': '订单已取消，无法修改状态'}, status=400)

        # 更新状态
        order.status = new_status
        if notes:
            order.notes = notes

        if new_status == 'completed':
            order.completed_at = timezone.now()
            # 将商品状态改为已售出
            order.item.status = 'sold'
            order.item.sold_at = timezone.now()
            order.item.save()
            # 将商品放入买家仓库（flea market 来源）
            try:
                WarehouseItem.objects.create(
                    user=order.buyer,
                    product=None,
                    order=None,
                    snapshot=json.dumps({
                        'source': 'flea_market',
                        'flea_item_id': order.item.id,
                        'title': order.item.title,
                        'quantity': order.quantity
                    })
                )
            except Exception as e:
                print(f"创建仓库物品（跳蚤市场）失败: {e}")
        elif new_status == 'cancelled':
            pass  # 可以添加退款逻辑

        order.save()

        return JsonResponse({
            'message': '订单状态更新成功',
            'status': order.status,
            'status_name': order.get_status_display()
        })

    except Exception as e:
        print(f"更新跳蚤市场订单状态失败: {str(e)}")
        return JsonResponse({'message': f'更新失败: {str(e)}'}, status=500)


@csrf_exempt
@require_POST
@login_required
def flea_market_create_review(request: HttpRequest, order_id: int):
    """创建跳蚤市场评价"""
    try:
        data = json.loads(request.body.decode('utf-8'))
        rating = data.get('rating')
        content = data.get('content', '').strip()
        is_anonymous = data.get('is_anonymous', False)

        if not rating or rating < 1 or rating > 5:
            return JsonResponse({'message': '请选择有效的评分'}, status=400)

        if not content:
            return JsonResponse({'message': '请填写评价内容'}, status=400)

        # 获取订单
        order = FleaMarketOrder.objects.filter(
            models.Q(buyer=request.user) | models.Q(seller=request.user),
            id=order_id,
            status='completed'
        ).first()

        if not order:
            return JsonResponse({'message': '订单不存在或未完成'}, status=404)

        # 检查是否已评价
        if FleaMarketReview.objects.filter(order=order).exists():
            return JsonResponse({'message': '该订单已评价'}, status=400)

        # 确定评价人和被评价人
        if order.buyer == request.user:
            reviewer = request.user
            reviewed_user = order.seller
        else:
            reviewer = request.user
            reviewed_user = order.buyer

        # 创建评价
        review = FleaMarketReview.objects.create(
            order=order,
            reviewer=reviewer,
            reviewed_user=reviewed_user,
            rating=rating,
            content=content,
            is_anonymous=is_anonymous
        )

        return JsonResponse({
            'message': '评价提交成功',
            'review_id': review.id
        })

    except Exception as e:
        print(f"创建跳蚤市场评价失败: {str(e)}")
        return JsonResponse({'message': f'评价失败: {str(e)}'}, status=500)


@require_GET
@login_required
def flea_market_my_items(request: HttpRequest):
    """获取我的跳蚤市场商品"""
    try:
        page = int(request.GET.get('page', 1))
        per_page = int(request.GET.get('per_page', 10))
        status = request.GET.get('status', '').strip()

        items = FleaMarketItem.objects.filter(seller=request.user)

        if status:
            items = items.filter(status=status)

        items = items.order_by('-created_at')

        # 分页
        paginator = Paginator(items, per_page)
        page_obj = paginator.get_page(page)

        # 构建响应数据
        items_data = []
        for item in page_obj.object_list:
            try:
                images = json.loads(item.images) if item.images else []
            except:
                images = []

            items_data.append({
                'id': item.id,
                'title': item.title,
                'category': item.category,
                'category_name': item.get_category_display(),
                'price': float(item.price),
                'status': item.status,
                'status_name': item.get_status_display(),
                'views': item.views,
                'favorites': item.favorites,
                'created_at': item.created_at.strftime('%Y-%m-%d %H:%M:%S'),
                'images': images[:1],  # 只返回第一张图片
            })

        return JsonResponse({
            'items': items_data,
            'pagination': {
                'page': page_obj.number,
                'total_pages': paginator.num_pages,
                'total_items': paginator.count,
                'has_next': page_obj.has_next(),
                'has_previous': page_obj.has_previous(),
            }
        })

    except Exception as e:
        print(f"获取我的跳蚤市场商品失败: {str(e)}")
        return JsonResponse({'message': f'获取失败: {str(e)}'}, status=500)


@require_GET
@login_required
def flea_market_my_favorites(request: HttpRequest):
    """获取我的收藏商品"""
    try:
        page = int(request.GET.get('page', 1))
        per_page = int(request.GET.get('per_page', 12))

        favorites = FleaMarketFavorite.objects.filter(
            user=request.user
        ).select_related('item').order_by('-created_at')

        # 分页
        paginator = Paginator(favorites, per_page)
        page_obj = paginator.get_page(page)

        # 构建响应数据
        items_data = []
        for favorite in page_obj.object_list:
            item = favorite.item
            try:
                images = json.loads(item.images) if item.images else []
            except:
                images = []

            items_data.append({
                'id': item.id,
                'title': item.title,
                'description': item.description[:100] + '...' if len(item.description) > 100 else item.description,
                'category': item.category,
                'category_name': item.get_category_display(),
                'price': float(item.price),
                'negotiable': item.negotiable,
                'quality': item.quality,
                'quality_name': item.get_quality_display(),
                'trade_location': item.trade_location,
                'images': images[:1],
                'views': item.views,
                'favorites': item.favorites,
                'created_at': item.created_at.strftime('%Y-%m-%d %H:%M:%S'),
                'favorited_at': favorite.created_at.strftime('%Y-%m-%d %H:%M:%S'),
                'seller': {
                    'id': item.seller.id,
                    'username': item.seller.username,
                    'avatar': item.seller.profile.avatar.url if item.seller.profile.avatar else None,
                    'reputation_level': calculate_reputation_level(
                        item.seller.profile.flea_market_rating,
                        item.seller.profile.flea_market_reviews_count
                    ),
                },
            })

        return JsonResponse({
            'items': items_data,
            'pagination': {
                'page': page_obj.number,
                'total_pages': paginator.num_pages,
                'total_items': paginator.count,
                'has_next': page_obj.has_next(),
                'has_previous': page_obj.has_previous(),
            }
        })

    except Exception as e:
        print(f"获取我的收藏商品失败: {str(e)}")
        return JsonResponse({'message': f'获取失败: {str(e)}'}, status=500)


@require_GET
@login_required
def flea_market_my_orders(request: HttpRequest):
    """获取我的订单"""
    try:
        page = int(request.GET.get('page', 1))
        per_page = int(request.GET.get('per_page', 10))
        role = request.GET.get('role', 'buyer').strip()  # buyer 或 seller

        if role == 'seller':
            orders = FleaMarketOrder.objects.filter(seller=request.user)
        else:
            orders = FleaMarketOrder.objects.filter(buyer=request.user)

        # 不展示已取消：买家取消后从列表消失（与「取消即删掉记录」的预期一致）
        orders = orders.exclude(status='cancelled')
        orders = orders.select_related(
            'item', 'buyer', 'seller', 'buyer__profile', 'seller__profile'
        ).order_by('-created_at')

        # 分页
        paginator = Paginator(orders, per_page)
        page_obj = paginator.get_page(page)

        # 构建响应数据
        orders_data = []
        for order in page_obj.object_list:
            try:
                images = json.loads(order.item.images) if order.item.images else []
            except Exception:
                images = []

            try:
                sp = order.seller.profile
                seller_rating = sp.flea_market_rating
                seller_reviews = sp.flea_market_reviews_count
            except Exception:
                seller_rating = 0
                seller_reviews = 0

            orders_data.append({
                'id': order.id,
                'order_number': order.order_number,
                'status': order.status,
                'status_name': order.get_status_display(),
                'agreed_price': float(order.agreed_price),
                'payment_method': order.payment_method,
                'payment_method_display': order.get_payment_method_display(),
                'trade_location': order.trade_location,
                'created_at': order.created_at.strftime('%Y-%m-%d %H:%M:%S'),
                'role': role,
                'buyer_contact': order.buyer_contact,
                'seller_contact': order.seller_contact,
                'item': {
                    'id': order.item.id,
                    'title': order.item.title,
                    'description': order.item.description[:50] + '...' if len(order.item.description) > 50 else order.item.description,
                    'image': images[0] if images else None,
                    'seller_id': order.seller.id,
                    'seller_username': order.seller.username,
                    'seller_reputation_level': calculate_reputation_level(
                        seller_rating, seller_reviews
                    ),
                },
                'other_party': {
                    'id': order.buyer.id if role == 'seller' else order.seller.id,
                    'username': order.buyer.username if role == 'seller' else order.seller.username,
                },
                'has_review': FleaMarketReview.objects.filter(order=order).exists(),
                'has_rated': FleaMarketReview.objects.filter(order=order).exists(),
            })

        resp = JsonResponse({
            'orders': orders_data,
            'pagination': {
                'page': page_obj.number,
                'total_pages': paginator.num_pages,
                'total_items': paginator.count,
                'has_next': page_obj.has_next(),
                'has_previous': page_obj.has_previous(),
            }
        })
        resp['Cache-Control'] = 'no-store, no-cache, must-revalidate, private'
        resp['Pragma'] = 'no-cache'
        return resp

    except Exception as e:
        print(f"获取我的订单失败: {str(e)}")
        return JsonResponse({'message': f'获取失败: {str(e)}'}, status=500)


@require_GET
def flea_market_categories(request: HttpRequest):
    """获取跳蚤市场商品分类"""
    categories = []
    for value, display in FleaMarketItem.CATEGORY_CHOICES:
        categories.append({
            'value': value,
            'name': display,
        })

    return JsonResponse({'categories': categories})


@require_GET
def flea_market_stats(request: HttpRequest):
    """获取跳蚤市场统计信息（支持未登录用户）"""
    try:
        # 全局统计（与数据库真实数据一致）
        global_stats = {
            'total_items': FleaMarketItem.objects.filter(status__in=['active', 'sold']).count(),
            'active_items': FleaMarketItem.objects.filter(status='active').count(),
            'total_transactions': FleaMarketOrder.objects.filter(status='completed').count(),
            'total_favorites': FleaMarketFavorite.objects.count(),
        }

        # 用户统计（未登录用户返回 0）
        if request.user.is_authenticated:
            user_stats = {
                'my_items_count': FleaMarketItem.objects.filter(seller=request.user).count(),
                'my_active_items_count': FleaMarketItem.objects.filter(seller=request.user, status='active').count(),
                'my_sold_items_count': FleaMarketItem.objects.filter(seller=request.user, status='sold').count(),
                'my_favorites_count': FleaMarketFavorite.objects.filter(user=request.user).count(),
                'my_orders_count': FleaMarketOrder.objects.filter(
                    models.Q(buyer=request.user) | models.Q(seller=request.user)
                ).exclude(status='cancelled').count(),
            }
        else:
            user_stats = {
                'my_items_count': 0,
                'my_active_items_count': 0,
                'my_sold_items_count': 0,
                'my_favorites_count': 0,
                'my_orders_count': 0,
            }

        # 同时返回扁平字段，方便前端直接使用
        response_data = {
            'user_stats': user_stats,
            'global_stats': global_stats,
            'total_items': global_stats['total_items'],
            'active_items': global_stats['active_items'],
            'total_transactions': global_stats['total_transactions'],
            'my_items_count': user_stats['my_items_count'],
            'my_active_items': user_stats['my_active_items_count'],
            'my_orders_count': user_stats['my_orders_count'],
        }

        return JsonResponse(response_data)

    except Exception as e:
        print(f"获取跳蚤市场统计失败: {str(e)}")
        return JsonResponse({'message': f'获取统计失败: {str(e)}'}, status=500)


@require_POST
@login_required
def flea_market_upload_image(request: HttpRequest):
    """上传跳蚤市场商品图片"""
    try:
        if 'image' not in request.FILES:
            return JsonResponse({'message': '请选择图片文件'}, status=400)

        image_file = request.FILES['image']

        # 验证文件类型
        allowed_types = ['image/jpeg', 'image/png', 'image/jpg', 'image/gif', 'image/webp']
        if image_file.content_type not in allowed_types:
            return JsonResponse({'message': '只支持JPG、PNG、GIF、WebP格式的图片'}, status=400)

        # 验证文件大小 (5MB)
        if image_file.size > 5 * 1024 * 1024:
            return JsonResponse({'message': '图片大小不能超过5MB'}, status=400)

        # 生成文件名
        import uuid
        import os
        from django.conf import settings

        file_extension = os.path.splitext(image_file.name)[1].lower()
        new_filename = f"{uuid.uuid4().hex}{file_extension}"

        # 保存文件
        upload_dir = os.path.join(settings.MEDIA_ROOT, 'flea_market')
        os.makedirs(upload_dir, exist_ok=True)

        file_path = os.path.join(upload_dir, new_filename)
        with open(file_path, 'wb+') as destination:
            for chunk in image_file.chunks():
                destination.write(chunk)

        # 返回图片URL
        image_url = f"{settings.MEDIA_URL}flea_market/{new_filename}"

        return JsonResponse({
            'message': '图片上传成功',
            'image_url': image_url
        })

    except Exception as e:
        print(f"上传图片失败: {str(e)}")
        return JsonResponse({'message': f'上传失败: {str(e)}'}, status=500)


# ===== 跳蚤市场举报和信誉API =====

@csrf_exempt
@require_POST
@login_required
def flea_market_report_item(request: HttpRequest, item_id: int):
    """举报跳蚤市场商品"""
    try:
        data = json.loads(request.body.decode('utf-8'))
        
        reason = data.get('reason', '').strip()
        description = data.get('description', '').strip()
        
        if not reason:
            return JsonResponse({'message': '请选择举报原因'}, status=400)
        
        # 检查商品是否存在
        try:
            item = FleaMarketItem.objects.get(id=item_id)
        except FleaMarketItem.DoesNotExist:
            return JsonResponse({'message': '商品不存在'}, status=404)
        
        # 不能举报自己的商品
        if item.seller == request.user:
            return JsonResponse({'message': '不能举报自己发布的商品'}, status=400)
        
        # 检查是否已经举报过
        existing_report = FleaMarketReport.objects.filter(
            item=item, reporter=request.user, status='pending'
        ).exists()
        if existing_report:
            return JsonResponse({'message': '您已经举报过该商品，请等待处理'}, status=400)
        
        # 创建举报记录
        report = FleaMarketReport.objects.create(
            item=item,
            reporter=request.user,
            reason=reason,
            description=description
        )
        
        return JsonResponse({
            'message': '举报已提交，我们会尽快处理',
            'report_id': report.id
        })
        
    except json.JSONDecodeError:
        return JsonResponse({'message': '请求数据格式错误'}, status=400)
    except Exception as e:
        print(f"举报商品失败: {str(e)}")
        return JsonResponse({'message': f'举报失败: {str(e)}'}, status=500)


@require_GET
@login_required
def flea_market_my_reports(request: HttpRequest):
    """获取我的举报记录"""
    try:
        page = int(request.GET.get('page', 1))
        per_page = int(request.GET.get('per_page', 10))
        
        reports = FleaMarketReport.objects.filter(reporter=request.user)
        
        # 统计
        stats = {
            'total': reports.count(),
            'pending': reports.filter(status='pending').count(),
            'reviewed': reports.filter(status='reviewed').count(),
            'action_taken': reports.filter(status='action_taken').count(),
        }
        
        # 分页
        total = reports.count()
        reports = reports[(page - 1) * per_page:page * per_page]
        
        data = [{
            'id': r.id,
            'item_id': r.item.id,
            'item_title': r.item.title,
            'reason': r.get_reason_display(),
            'description': r.description,
            'status': r.status,
            'status_display': r.get_status_display(),
            'admin_note': r.admin_note or '',
            'created_at': r.created_at.isoformat(),
            'handled_at': r.handled_at.isoformat() if r.handled_at else None,
        } for r in reports]
        
        return JsonResponse({
            'reports': data,
            'stats': stats,
            'pagination': {
                'page': page,
                'per_page': per_page,
                'total': total,
                'pages': (total + per_page - 1) // per_page
            }
        })
        
    except Exception as e:
        print(f"获取我的举报失败: {str(e)}")
        return JsonResponse({'message': f'获取失败: {str(e)}'}, status=500)


@require_GET
@login_required
def flea_market_pending_reports(request: HttpRequest):
    """获取待处理的举报（仅管理员）"""
    try:
        # 检查是否是管理员
        if not request.user.is_staff and not getattr(request.user, 'profile', None) or request.user.profile.role != 'admin':
            return JsonResponse({'message': '只有管理员可以查看待处理举报'}, status=403)
        
        page = int(request.GET.get('page', 1))
        per_page = int(request.GET.get('per_page', 10))
        
        reports = FleaMarketReport.objects.filter(status='pending')
        
        # 分页
        total = reports.count()
        reports = reports[(page - 1) * per_page:page * per_page]
        
        data = [{
            'id': r.id,
            'item_id': r.item.id,
            'item_title': r.item.title,
            'item_seller': r.item.seller.username,
            'reporter': r.reporter.username,
            'reason': r.get_reason_display(),
            'description': r.description,
            'status': r.status,
            'created_at': r.created_at.isoformat(),
        } for r in reports]
        
        return JsonResponse({
            'reports': data,
            'pagination': {
                'page': page,
                'per_page': per_page,
                'total': total,
                'pages': (total + per_page - 1) // per_page
            }
        })
        
    except Exception as e:
        print(f"获取待处理举报失败: {str(e)}")
        return JsonResponse({'message': f'获取失败: {str(e)}'}, status=500)


@csrf_exempt
@require_POST
@login_required
def flea_market_handle_report(request: HttpRequest, report_id: int):
    """处理举报（仅管理员）"""
    try:
        # 检查是否是管理员
        if not request.user.is_staff and not getattr(request.user, 'profile', None) or request.user.profile.role != 'admin':
            return JsonResponse({'message': '只有管理员可以处理举报'}, status=403)
        
        data = json.loads(request.body.decode('utf-8'))
        action = data.get('action', '')  # 'dismiss', 'warning', 'remove_item'
        admin_note = data.get('note', '').strip()
        
        try:
            report = FleaMarketReport.objects.get(id=report_id)
        except FleaMarketReport.DoesNotExist:
            return JsonResponse({'message': '举报不存在'}, status=404)
        
        if report.status != 'pending':
            return JsonResponse({'message': '该举报已经处理过了'}, status=400)
        
        # 处理举报
        from django.utils import timezone
        report.status = 'reviewed'
        report.admin_note = admin_note
        report.handled_by = request.user
        report.handled_at = timezone.now()
        
        if action == 'dismiss':
            report.status = 'dismissed'
            report.save()
            message = '举报已驳回'
        elif action == 'warning':
            report.status = 'action_taken'
            report.save()
            # 可以添加发送警告通知给卖家的逻辑
            message = '已对卖家发出警告'
        elif action == 'remove_item':
            report.status = 'action_taken'
            report.item.status = 'inactive'
            report.item.save()
            report.save()
            message = '商品已下架'
        else:
            return JsonResponse({'message': '无效的处理操作'}, status=400)
        
        return JsonResponse({'message': message})
        
    except json.JSONDecodeError:
        return JsonResponse({'message': '请求数据格式错误'}, status=400)
    except Exception as e:
        print(f"处理举报失败: {str(e)}")
        return JsonResponse({'message': f'处理失败: {str(e)}'}, status=500)


@require_GET
@login_required
def flea_market_user_reputation(request: HttpRequest, user_id: int):
    """获取用户信誉信息"""
    try:
        try:
            target_user = User.objects.get(id=user_id)
        except User.DoesNotExist:
            return JsonResponse({'message': '用户不存在'}, status=404)
        
        profile = target_user.profile
        
        # 获取评价统计
        reviews = FleaMarketReview.objects.filter(reviewed_user=target_user)
        five_star = reviews.filter(rating=5).count()
        four_star = reviews.filter(rating=4).count()
        three_star = reviews.filter(rating=3).count()
        two_star = reviews.filter(rating=2).count()
        one_star = reviews.filter(rating=1).count()
        
        # 计算好评率
        total_reviews = reviews.count()
        positive_rate = round((five_star + four_star) / total_reviews * 100, 1) if total_reviews > 0 else 0
        
        data = {
            'user_id': target_user.id,
            'username': target_user.username,
            'rating': float(profile.flea_market_rating),
            'reviews_count': profile.flea_market_reviews_count,
            'sales_count': profile.flea_market_sales_count,
            'purchases_count': profile.flea_market_purchases_count,
            'positive_rate': positive_rate,
            'rating_distribution': {
                '5': five_star,
                '4': four_star,
                '3': three_star,
                '2': two_star,
                '1': one_star,
            },
            'level': calculate_reputation_level(profile.flea_market_rating, profile.flea_market_reviews_count),
        }
        
        return JsonResponse(data)
        
    except Exception as e:
        print(f"获取用户信誉失败: {str(e)}")
        return JsonResponse({'message': f'获取失败: {str(e)}'}, status=500)


def calculate_reputation_level(rating, reviews_count):
    """计算信誉等级"""
    if reviews_count == 0:
        return '新手'
    elif rating >= 5:
        return '五星信誉'
    elif rating >= 4.5:
        return '优秀'
    elif rating >= 4:
        return '良好'
    elif rating >= 3.5:
        return '一般'
    elif rating >= 3:
        return '待提高'
    else:
        return '信誉较低'


@require_GET
@login_required
def flea_market_user_reviews(request: HttpRequest, user_id: int):
    """获取用户收到的评价列表"""
    try:
        page = int(request.GET.get('page', 1))
        per_page = int(request.GET.get('per_page', 10))
        
        try:
            target_user = User.objects.get(id=user_id)
        except User.DoesNotExist:
            return JsonResponse({'message': '用户不存在'}, status=404)
        
        reviews = FleaMarketReview.objects.filter(reviewed_user=target_user)
        
        # 分页
        total = reviews.count()
        reviews = reviews[(page - 1) * per_page:page * per_page]
        
        data = [{
            'id': r.id,
            'order_id': r.order.id,
            'reviewer': {
                'id': r.reviewer.id,
                'username': r.reviewer.username,
                'avatar': request.build_absolute_uri(r.reviewer.profile.avatar.url) if r.reviewer.profile.avatar else None,
            } if not r.is_anonymous else {'id': 0, 'username': '匿名用户', 'avatar': None},
            'rating': r.rating,
            'content': r.content,
            'created_at': r.created_at.isoformat(),
        } for r in reviews]
        
        return JsonResponse({
            'reviews': data,
            'pagination': {
                'page': page,
                'per_page': per_page,
                'total': total,
                'pages': (total + per_page - 1) // per_page
            }
        })
        
    except Exception as e:
        print(f"获取用户评价失败: {str(e)}")
        return JsonResponse({'message': f'获取失败: {str(e)}'}, status=500)


# ===== 树木和土壤管理API =====

@csrf_exempt
@require_GET
def trees_list_api(request: HttpRequest):
    """获取所有土壤种植区域"""
    try:
        areas = SoilArea.objects.filter(is_active=True)
        data = []

        for area in areas:
            data.append({
                'id': area.id,
                'name': area.name,
                'location': area.location if area.location else area.name,
                'area_size': float(area.area_size),

                'price': area.price,
                'status': area.status,
                'planted': area.planted_by is not None,
                'planted_by': area.planted_by.username if area.planted_by else None,
                'planted_by_name': area.planted_by.username if area.planted_by else None,
                'named': area.tree_name is not None,
                'tree_name': area.tree_name,
                'is_owner': area.planted_by == getattr(request, 'user', None) if getattr(request, 'user', None) and getattr(request.user, 'is_authenticated', False) else False,
                'description': area.description,
                'planting_deadline': area.planting_deadline.isoformat() if area.planting_deadline else None,
                # 新增坐标字段
                'pos_x': float(area.pos_x) if area.pos_x else None,
                'pos_y': float(area.pos_y) if area.pos_y else None,
                'radius': area.radius,
                'product_type': area.product_type,
            })

        # 获取当前启用的地图
        campus_map = CampusMap.objects.filter(is_active=True).first()
        map_data = None
        if campus_map:
            map_data = {
                'id': campus_map.id,
                'name': campus_map.name,
                'image': request.build_absolute_uri(campus_map.image.url) if campus_map.image else None,
                'width': campus_map.map_width,
                'height': campus_map.map_height,
            }

        return JsonResponse({
            'areas': data,
            'map': map_data
        }, safe=False)
    except Exception as e:
        print(f"获取土壤区域列表失败: {str(e)}")
        import traceback
        traceback.print_exc()
        return JsonResponse({'message': '获取数据失败'}, status=500)


@csrf_exempt
@require_POST
@login_required
def tree_plant_api(request: HttpRequest):
    """购买土壤种植权"""
    try:
        data = json.loads(request.body)
        area_id = data.get('tree_id')
        order_id = data.get('order_id')

        if not area_id:
            return JsonResponse({'message': '缺少区域ID'}, status=400)

        area = SoilArea.objects.get(id=area_id)

        if area.status != 'available':
            return JsonResponse({'message': '该区域不可用'}, status=400)

        if area.planted_by:
            return JsonResponse({'message': '该区域已被种植'}, status=400)

        # 决定扣费金额：如果关联了订单，则使用订单金额（订单负责扣费），否则使用区域价格
        user_profile = request.user.profile
        charge_amount = area.price
        associated_order = None
        if order_id:
            try:
                associated_order = Order.objects.get(id=order_id, buyer=request.user)
                if associated_order.status != 'awaiting_selection':
                    return JsonResponse({'message': '订单状态不允许选择区域'}, status=400)
                charge_amount = associated_order.total_price
            except Order.DoesNotExist:
                return JsonResponse({'message': '关联订单不存在'}, status=404)

        if user_profile.coin < charge_amount:
            return JsonResponse({'message': '虚拟币不足'}, status=400)

        # 扣除虚拟币
        user_profile.coin -= charge_amount
        user_profile.save()

        # 创建交易记录
        CoinTransaction.objects.create(
            user=request.user,
            amount=-charge_amount,
            transaction_type='purchase',
            description=f'购买土壤种植权：{area.name}'
        )

        # 更新区域状态
        from django.utils import timezone
        import datetime

        area.planted_by = request.user
        area.planted_at = timezone.now()
        area.planting_deadline = timezone.now() + datetime.timedelta(days=7)
        area.status = 'planted'
        area.save()

        # 如果有关联订单，标记为已完成并在 notes 中记录区域关联
        if associated_order:
            try:
                notes = {}
                try:
                    notes = json.loads(associated_order.notes) if associated_order.notes else {}
                except:
                    notes = {'raw_notes': associated_order.notes}
                notes['soil_area_id'] = area.id
                associated_order.notes = json.dumps(notes)
                associated_order.status = 'completed'
                associated_order.save()
            except Exception as e:
                print(f"关联订单更新失败: {e}")

        return JsonResponse({
            'message': '种植权购买成功，请在7天内完成种植',
            'area_id': area.id,
            'deadline': area.planting_deadline.isoformat()
        })

    except SoilArea.DoesNotExist:
        return JsonResponse({'message': '区域不存在'}, status=404)
    except json.JSONDecodeError:
        return JsonResponse({'message': '无效的请求数据'}, status=400)
    except Exception as e:
        print(f"购买种植权失败: {str(e)}")
        return JsonResponse({'message': '购买失败'}, status=500)


@csrf_exempt
@require_POST
@login_required
def tree_name_api(request: HttpRequest):
    """为树木命名"""
    try:
        data = json.loads(request.body)
        area_id = data.get('tree_id')
        tree_name = data.get('name', '').strip()

        if not area_id or not tree_name:
            return JsonResponse({'message': '缺少必要参数'}, status=400)

        if len(tree_name) > 50:
            return JsonResponse({'message': '树名过长'}, status=400)

        area = SoilArea.objects.get(id=area_id)

        if area.planted_by != request.user:
            return JsonResponse({'message': '您不是该树的种植人'}, status=403)

        if area.tree_name:
            return JsonResponse({'message': '该树已被命名'}, status=400)

        # 检查用户虚拟币是否足够
        user_profile = request.user.profile
        naming_price = SystemSettings.get_int('plant_naming_price', 100)
        if user_profile.coin < naming_price:
            return JsonResponse({'message': '虚拟币不足'}, status=400)

        # 扣除虚拟币
        user_profile.coin -= naming_price
        user_profile.save()

        # 创建交易记录
        CoinTransaction.objects.create(
            user=request.user,
            amount=-naming_price,
            transaction_type='purchase',
            description=f'树木命名：{tree_name}'
        )

        # 更新区域信息
        from django.utils import timezone
        area.tree_name = tree_name
        area.named_at = timezone.now()
        area.save() 

        return JsonResponse({
            'message': f'树木命名成功！这棵树将被永久命名为"{tree_name}"',
            'tree_name': tree_name
        })

    except SoilArea.DoesNotExist:
        return JsonResponse({'message': '区域不存在'}, status=404)
    except json.JSONDecodeError:
        return JsonResponse({'message': '无效的请求数据'}, status=400)
    except Exception as e:
        print(f"树木命名失败: {str(e)}")
        return JsonResponse({'message': '命名失败'}, status=500)


@require_GET
@login_required
def tree_growth_api(request: HttpRequest, tree_id: int):
    """获取树木生长记录"""
    try:
        area = SoilArea.objects.get(id=tree_id)

        if area.planted_by != request.user:
            return JsonResponse({'message': '您不是该树的种植人'}, status=403)

        # 这里可以返回生长记录，目前先返回基本信息
        growth_data = {
            'tree_name': area.tree_name or f'{area.planned_species or "校园树木"}',
            'planted_at': area.planted_at.isoformat() if area.planted_at else None,
            'status': '健康生长中' if area.status == 'planted' else '待种植',
            'records': [
                {
                    'date': area.planted_at.strftime('%Y-%m-%d') if area.planted_at else '未知',
                    'description': '树苗种植成功' if area.planted_at else '等待种植'
                }
            ]
        }

        return JsonResponse(growth_data)

    except SoilArea.DoesNotExist:
        return JsonResponse({'message': '树木不存在'}, status=404)
    except Exception as e:
        print(f"获取生长记录失败: {str(e)}")
        return JsonResponse({'message': '获取失败'}, status=500)


# ===== 管理员土壤管理API =====

@require_GET
@login_required
def admin_soil_areas_api(request: HttpRequest):
    """管理员获取所有土壤区域"""
    if request.user.profile.role != 'admin':
        return JsonResponse({'message': '权限不足'}, status=403)

    try:
        # 只返回活跃的土壤区域
        areas = SoilArea.objects.filter(is_active=True)
        data = []

        for area in areas:
            data.append({
                'id': area.id,
                'name': area.name,
                'location': area.location,
                'pos_x': float(area.pos_x) if area.pos_x else None,
                'pos_y': float(area.pos_y) if area.pos_y else None,
                'radius': area.radius,
                'area_size': float(area.area_size),
                'status': area.status,
                'price': area.price,
                'description': area.description,
                'planted_by': area.planted_by.username if area.planted_by else None,
                'planted_at': area.planted_at.isoformat() if area.planted_at else None,
                'tree_name': area.tree_name,
                'named_at': area.named_at.isoformat() if area.named_at else None,
                'created_at': area.created_at.isoformat(),
                'is_active': area.is_active,
            })

        return JsonResponse(data, safe=False)
    except Exception as e:
        print(f"获取土壤区域失败: {str(e)}")
        return JsonResponse({'message': '获取数据失败'}, status=500)


# ===== 地图数据API（学生端） =====

@require_GET
def map_soil_data_api(request: HttpRequest):
    """获取地图和土壤区域数据（学生端）"""
    try:
        from .models import CampusBuilding
        
        # 获取活跃的地图配置
        campus_map = CampusMap.objects.filter(is_active=True).first()
        
        # 获取所有土壤区域
        soil_areas = SoilArea.objects.filter(is_active=True)
        
        # 获取所有建筑物
        buildings = CampusBuilding.objects.filter(is_active=True)
        
        data = {
            'success': True,
            'map': {
                'center_lat': float(campus_map.center_lat) if campus_map else 26.0614,
                'center_lng': float(campus_map.center_lng) if campus_map else 119.2097,
                'zoom_level': campus_map.zoom_level if campus_map else 16
            },
            'soil_areas': [
                {
                    'id': area.id,
                    'name': area.name,
                    'pos_x': float(area.pos_x) if area.pos_x else None,
                    'pos_y': float(area.pos_y) if area.pos_y else None,
                    'product_type': area.product_type,
                    'status': area.status,
                    'planted': area.planted_by is not None,
                    'planted_by': area.planted_by.username if area.planted_by else None,
                    'planted_by_name': area.planted_by.get_full_name() or area.planted_by.username if area.planted_by else None,
                    'location': area.location,
                    'area_size': float(area.area_size) if area.area_size else 0,
                    'price': area.price,
                    # 判断当前用户是否是拥有者
                    'is_owner': area.planted_by_id == request.user.id if area.planted_by and request.user.is_authenticated else False
                }
                for area in soil_areas if area.pos_x and area.pos_y
            ],
            'buildings': [
                {
                    'name': building.name,
                    'latitude': float(building.latitude),
                    'longitude': float(building.longitude),
                    'color': building.color,
                    'description': building.description
                }
                for building in buildings
            ]
        }
        
        return JsonResponse(data)
    
    except Exception as e:
        print(f"获取地图数据失败: {str(e)}")
        import traceback
        traceback.print_exc()
        return JsonResponse({'message': '获取数据失败'}, status=500)


# ===== 校园地图管理API =====

@csrf_exempt
@require_http_methods(["GET"])
@login_required
def admin_campus_maps_list_api(request: HttpRequest):
    """获取校园地图列表"""
    if request.user.profile.role != 'admin':
        return JsonResponse({'message': '权限不足'}, status=403)
    
    try:
        maps = CampusMap.objects.all().order_by('-created_at')
        data = []
        
        for campus_map in maps:
            data.append({
                'id': campus_map.id,
                'name': campus_map.name,
                'center_lat': float(campus_map.center_lat),
                'center_lng': float(campus_map.center_lng),
                'zoom_level': campus_map.zoom_level,
                'description': campus_map.description,
                'is_active': campus_map.is_active,
                'created_at': campus_map.created_at.isoformat(),
            })
        
        return JsonResponse(data, safe=False)
    
    except Exception as e:
        print(f"获取校园地图列表失败: {str(e)}")
        import traceback
        traceback.print_exc()
        return JsonResponse({'message': '获取数据失败'}, status=500)


@csrf_exempt
@require_POST
@login_required
def admin_campus_map_create_api(request: HttpRequest):
    """创建校园地图"""
    if request.user.profile.role != 'admin':
        return JsonResponse({'message': '权限不足'}, status=403)
    
    try:
        data = json.loads(request.body)
        
        campus_map = CampusMap.objects.create(
            name=data['name'],
            center_lat=data.get('center_lat', 26.0614),
            center_lng=data.get('center_lng', 119.2097),
            zoom_level=data.get('zoom_level', 16),
            description=data.get('description', ''),
            is_active=data.get('is_active', True)
        )
        
        return JsonResponse({
            'message': '校园地图创建成功',
            'map_id': campus_map.id
        })
    
    except KeyError as e:
        return JsonResponse({'message': f'缺少必要字段: {e}'}, status=400)
    except Exception as e:
        print(f"创建校园地图失败: {str(e)}")
        import traceback
        traceback.print_exc()
        return JsonResponse({'message': f'创建失败: {str(e)}'}, status=500)


@csrf_exempt
@require_http_methods(["PUT", "POST"])
@login_required
def admin_campus_map_update_api(request: HttpRequest, map_id: int):
    """更新校园地图"""
    if request.user.profile.role != 'admin':
        return JsonResponse({'message': '权限不足'}, status=403)
    
    try:
        data = json.loads(request.body)
        campus_map = CampusMap.objects.get(id=map_id)
        
        # 更新字段
        for field in ['name', 'center_lat', 'center_lng', 'zoom_level', 'description', 'is_active']:
            if field in data:
                setattr(campus_map, field, data[field])
        
        campus_map.save()
        
        return JsonResponse({'message': '校园地图更新成功'})
    
    except CampusMap.DoesNotExist:
        return JsonResponse({'message': '地图不存在'}, status=404)
    except Exception as e:
        print(f"更新校园地图失败: {str(e)}")
        return JsonResponse({'message': '更新失败'}, status=500)


@csrf_exempt
@require_POST
@login_required
def admin_campus_map_delete_api(request: HttpRequest, map_id: int):
    """删除校园地图"""
    if request.user.profile.role != 'admin':
        return JsonResponse({'message': '权限不足'}, status=403)
    
    try:
        campus_map = CampusMap.objects.get(id=map_id)
        campus_map.delete()
        return JsonResponse({'message': '校园地图删除成功'})
    
    except CampusMap.DoesNotExist:
        return JsonResponse({'message': '地图不存在'}, status=404)
    except Exception as e:
        print(f"删除校园地图失败: {str(e)}")
        return JsonResponse({'message': '删除失败'}, status=500)


# ===== 建筑物管理API =====

@csrf_exempt
@require_http_methods(["GET"])
@login_required
def admin_buildings_list_api(request: HttpRequest):
    """获取建筑物列表"""
    if request.user.profile.role != 'admin':
        return JsonResponse({'message': '权限不足'}, status=403)
    
    try:
        from .models import CampusBuilding
        buildings = CampusBuilding.objects.all().order_by('type', 'name')
        data = []
        
        for building in buildings:
            data.append({
                'id': building.id,
                'name': building.name,
                'type': building.type,
                'latitude': float(building.latitude),
                'longitude': float(building.longitude),
                'description': building.description,
                'color': building.color,
                'icon': building.icon,
                'is_active': building.is_active,
                'created_at': building.created_at.isoformat(),
            })
        
        return JsonResponse(data, safe=False)
    
    except Exception as e:
        print(f"获取建筑物列表失败: {str(e)}")
        import traceback
        traceback.print_exc()
        return JsonResponse({'message': '获取数据失败'}, status=500)


@csrf_exempt
@require_POST
@login_required
def admin_building_create_api(request: HttpRequest):
    """创建建筑物"""
    if request.user.profile.role != 'admin':
        return JsonResponse({'message': '权限不足'}, status=403)
    
    try:
        from .models import CampusBuilding
        data = json.loads(request.body)
        
        building = CampusBuilding.objects.create(
            name=data['name'],
            type=data.get('type', 'other'),
            latitude=data['latitude'],
            longitude=data['longitude'],
            description=data.get('description', ''),
            color=data.get('color', '#007bff'),
            icon=data.get('icon', 'building'),
            created_by=request.user,
            is_active=True
        )
        
        return JsonResponse({
            'message': '建筑物创建成功',
            'building_id': building.id
        })
    
    except KeyError as e:
        return JsonResponse({'message': f'缺少必要字段: {e}'}, status=400)
    except Exception as e:
        print(f"创建建筑物失败: {str(e)}")
        import traceback
        traceback.print_exc()
        return JsonResponse({'message': f'创建失败: {str(e)}'}, status=500)


@csrf_exempt
@require_http_methods(["PUT", "POST"])
@login_required
def admin_building_update_api(request: HttpRequest, building_id: int):
    """更新建筑物"""
    if request.user.profile.role != 'admin':
        return JsonResponse({'message': '权限不足'}, status=403)
    
    try:
        from .models import CampusBuilding
        data = json.loads(request.body)
        building = CampusBuilding.objects.get(id=building_id)
        
        # 更新字段
        for field in ['name', 'type', 'latitude', 'longitude', 'description', 'color', 'icon']:
            if field in data:
                setattr(building, field, data[field])
        
        building.save()
        
        return JsonResponse({'message': '建筑物更新成功'})
    
    except CampusBuilding.DoesNotExist:
        return JsonResponse({'message': '建筑物不存在'}, status=404)
    except Exception as e:
        print(f"更新建筑物失败: {str(e)}")
        return JsonResponse({'message': '更新失败'}, status=500)


@csrf_exempt
@require_POST
@login_required
def admin_building_delete_api(request: HttpRequest, building_id: int):
    """删除建筑物"""
    if request.user.profile.role != 'admin':
        return JsonResponse({'message': '权限不足'}, status=403)
    
    try:
        from .models import CampusBuilding
        building = CampusBuilding.objects.get(id=building_id)
        building.delete()
        return JsonResponse({'message': '建筑物删除成功'})
    
    except CampusBuilding.DoesNotExist:
        return JsonResponse({'message': '建筑物不存在'}, status=404)
    except Exception as e:
        print(f"删除建筑物失败: {str(e)}")
        return JsonResponse({'message': '删除失败'}, status=500)


# ===== 土壤区域管理API =====

@csrf_exempt
@require_POST
@login_required
def admin_soil_area_create_api(request: HttpRequest):
    """管理员创建土壤区域"""
    if request.user.profile.role != 'admin':
        return JsonResponse({'message': '权限不足'}, status=403)

    try:
        data = json.loads(request.body)

        area = SoilArea.objects.create(
            name=data['name'],
            location=data.get('location', ''),
            area_size=data.get('area_size', 10.0),
            price=data.get('price', 200),
            product_type=data.get('product_type', 'planting_right'),
            description=data.get('description', ''),
            created_by=request.user,
            pos_x=data.get('pos_x'),
            pos_y=data.get('pos_y'),
            radius=data.get('radius', 30),
            status=data.get('status', 'available'),
            is_active=True
        )

        return JsonResponse({
            'message': '土壤区域创建成功',
            'area_id': area.id
        })

    except KeyError as e:
        return JsonResponse({'message': f'缺少必要字段: {e}'}, status=400)
    except Exception as e:
        print(f"创建土壤区域失败: {str(e)}")
        import traceback
        traceback.print_exc()
        return JsonResponse({'message': f'创建失败: {str(e)}'}, status=500)


@require_GET
@login_required
def admin_maps_list_api(request: HttpRequest):
    """获取所有校园地图列表（多校区切换功能）"""
    try:
        # 检查是否为管理员
        if request.user.profile.role != 'admin':
            return JsonResponse({'message': '权限不足'}, status=403)

        maps = CampusMap.objects.all().order_by('-created_at')
        data = []

        for campus_map in maps:
            # 获取该地图下的区域数量
            area_count = SoilArea.objects.filter(map=campus_map).count()
            
            data.append({
                'id': campus_map.id,
                'name': campus_map.name,
                'image': request.build_absolute_uri(campus_map.image.url) if campus_map.image else None,
                'description': campus_map.description,
                'width': campus_map.map_width,
                'height': campus_map.map_height,
                'is_active': campus_map.is_active,
                'area_count': area_count,
                'created_at': campus_map.created_at.isoformat(),
            })

        return JsonResponse(data, safe=False)

    except Exception as e:
        print(f"获取地图列表失败: {str(e)}")
        import traceback
        traceback.print_exc()
        return JsonResponse({'message': '获取数据失败'}, status=500)


@csrf_exempt
@require_POST
@login_required
def admin_soil_area_update_api(request: HttpRequest, area_id: int):
    """管理员更新土壤区域"""
    if request.user.profile.role != 'admin':
        return JsonResponse({'message': '权限不足'}, status=403)

    try:
        data = json.loads(request.body)
        area = SoilArea.objects.get(id=area_id)

        # 更新字段
        for field in ['name', 'location', 'pos_x', 'pos_y', 'radius',
                     'latitude', 'longitude', 'area_size', 'product_type',
                     'planned_species', 'price', 'description', 'status']:
            if field in data:
                setattr(area, field, data[field])

        area.save()

        return JsonResponse({'message': '土壤区域更新成功'})

    except SoilArea.DoesNotExist:
        return JsonResponse({'message': '区域不存在'}, status=404)
    except Exception as e:
        print(f"更新土壤区域失败: {str(e)}")
        return JsonResponse({'message': '更新失败'}, status=500)


@csrf_exempt
@login_required
def admin_soil_area_delete_api(request: HttpRequest, area_id: int):
    """管理员删除土壤区域"""
    print(f"=== 删除土壤区域API被调用 ===")
    print(f"请求方法: {request.method}")
    print(f"区域ID: {area_id}")
    print(f"用户: {request.user.username}")
    print(f"用户角色: {request.user.profile.role}")
    
    if request.method != 'DELETE':
        print(f"❌ 请求方法错误: {request.method}")
        return JsonResponse({'message': '请求方法错误'}, status=405)
    
    if request.user.profile.role != 'admin':
        print(f"❌ 权限不足")
        return JsonResponse({'message': '权限不足'}, status=403)

    try:
        area = SoilArea.objects.get(id=area_id)
        print(f"✅ 找到区域: {area.name}, 状态: {area.status}, 种植者: {area.planted_by}")

        # 管理员可以强制删除任何区域（包括已种植的）
        # 如果有种植者，先清除关联
        if area.planted_by:
            print(f"🔄 清除种植者关联: {area.planted_by.username}")
            area.planted_by = None
            area.status = 'available'
            area.save()
        
        # 软删除：设置为不活跃
        area.is_active = False
        area.save()
        
        print(f"✅ 土壤区域删除成功")
        return JsonResponse({'message': '土壤区域删除成功'})

    except SoilArea.DoesNotExist:
        print(f"❌ 区域不存在: {area_id}")
        return JsonResponse({'message': '区域不存在'}, status=404)
    except Exception as e:
        print(f"❌ 删除土壤区域失败: {str(e)}")
        import traceback
        traceback.print_exc()
        return JsonResponse({'message': f'删除失败: {str(e)}'}, status=500)


# ===== 绿植认养API =====

@csrf_exempt
@require_GET
def adoption_plants_list_api(request: HttpRequest):
    """获取可认养的绿植列表"""
    try:
        plants = AdoptionPlant.objects.filter(is_active=True)
        data = []

        for plant in plants:
            data.append({
                'id': plant.id,
                'name': plant.name,
                'species': plant.species,
                'location': plant.location,
                'difficulty': plant.difficulty,
                'adoption_fee': plant.adoption_fee,
                'description': plant.description,
                'care_instructions': plant.care_instructions,
                'adopted': plant.adopted_by is not None,
                'adopted_by': plant.adopted_by.username if plant.adopted_by else None,
                'latitude': float(plant.latitude) if plant.latitude else None,
                'longitude': float(plant.longitude) if plant.longitude else None,
            })

        return JsonResponse(data, safe=False)
    except Exception as e:
        print(f"获取绿植认养列表失败: {str(e)}")
        return JsonResponse({'message': '获取数据失败'}, status=500)


@csrf_exempt
@require_GET
def shop_items_api(request: HttpRequest):
    """公开：商城商品列表接口（包含商品和土壤区域）"""
    try:
        page = int(request.GET.get('page', 1))
        page_size = int(request.GET.get('page_size', 9))
        category = request.GET.get('category', '')
        search = request.GET.get('search', '')

        # 获取普通商品
        products_query = Product.objects.filter(status='active')

        if category and category != 'soil':
            products_query = products_query.filter(category=category)
        if search:
            products_query = products_query.filter(name__icontains=search)

        # 获取土壤区域（作为商品）：按 tab 严格区分
        # 树木命名权 tab (category=tree) → 仅 product_type=naming_right
        # 土壤种植权 tab (category=soil) → 仅 product_type=planting_right
        soil_areas_query = SoilArea.objects.filter(is_active=True, status='available')

        if search:
            soil_areas_query = soil_areas_query.filter(
                Q(location__icontains=search) | Q(name__icontains=search)
            )

        # 合并数据
        products_data = []

        if category == 'tree':
            # 树木命名权：只显示命名权土壤区域
            for area in soil_areas_query.filter(product_type='naming_right'):
                products_data.append({
                    'id': f'soil_{area.id}',
                    'soil_id': area.id,
                    'name': area.name,
                    'description': f'{area.description or ""}\n面积：{area.area_size}㎡\n类型：命名权',
                    'price': area.price,
                    'category': 'tree',
                    'category_display': '树木命名权',
                    'image': None,
                    'stock': 1,
                    'is_featured': False,
                    'product_type': area.product_type,
                    'tree_name': area.tree_name,
                    'tree_species': area.tree_species,
                    'is_soil_area': True,
                })
            # 普通商品中与树木/命名相关的也加入（若有）
            for product in products_query.filter(Q(category='tree') | Q(name__icontains='命名')):
                products_data.append({
                    'id': product.id,
                    'name': product.name,
                    'description': product.description,
                    'price': product.price,
                    'category': product.category,
                    'category_display': product.get_category_display(),
                    'image': product.image.url if product.image else None,
                    'stock': product.stock,
                    'is_featured': product.is_featured,
                    'is_soil_area': False,
                })
        elif category == 'soil':
            # 土壤种植权：只显示种植权土壤区域
            for area in soil_areas_query.filter(product_type='planting_right'):
                products_data.append({
                    'id': f'soil_{area.id}',
                    'soil_id': area.id,
                    'name': area.name,
                    'description': f'{area.description or ""}\n面积：{area.area_size}㎡\n类型：种植权',
                    'price': area.price,
                    'category': 'soil',
                    'category_display': '土壤种植权',
                    'image': None,
                    'stock': 1,
                    'is_featured': False,
                    'product_type': area.product_type,
                    'tree_name': area.tree_name,
                    'tree_species': area.tree_species,
                    'is_soil_area': True,
                })
        else:
            # 未指定分类：土壤区域按类型分别带 category，普通商品全部加入
            for area in soil_areas_query:
                cat = 'tree' if area.product_type == 'naming_right' else 'soil'
                products_data.append({
                    'id': f'soil_{area.id}',
                    'soil_id': area.id,
                    'name': area.name,
                    'description': f'{area.description or ""}\n面积：{area.area_size}㎡\n类型：{"命名权" if area.product_type == "naming_right" else "种植权"}',
                    'price': area.price,
                    'category': cat,
                    'category_display': '树木命名权' if cat == 'tree' else '土壤种植权',
                    'image': None,
                    'stock': 1,
                    'is_featured': False,
                    'product_type': area.product_type,
                    'tree_name': area.tree_name,
                    'tree_species': area.tree_species,
                    'is_soil_area': True,
                })
            for product in products_query:
                products_data.append({
                    'id': product.id,
                    'name': product.name,
                    'description': product.description,
                    'price': product.price,
                    'category': product.category,
                    'category_display': product.get_category_display(),
                    'image': product.image.url if product.image else None,
                    'stock': product.stock,
                    'is_featured': product.is_featured,
                    'is_soil_area': False,
                })

        # 分页
        paginator = Paginator(products_data, page_size)
        products_page = paginator.get_page(page)

        return JsonResponse({
            'products': list(products_page),
            'pagination': {
                'current_page': products_page.number,
                'total_pages': paginator.num_pages,
                'has_previous': products_page.has_previous(),
                'has_next': products_page.has_next(),
                'total_count': paginator.count
            }
        })
    except Exception as e:
        print(f"获取商城商品列表失败: {str(e)}")
        return JsonResponse({'message': '获取商品失败'}, status=500)


@require_GET
def shop_item_detail_api(request: HttpRequest, product_id: int):
    """获取单个商品详情"""
    try:
        product = Product.objects.get(id=product_id, status='active')
        data = {
            'id': product.id,
            'name': product.name,
            'description': product.description,
            'price': product.price,
            'category': product.category,
            'image': product.image.url if product.image else None,
            'stock': product.stock,
            'is_featured': product.is_featured,
        }
        return JsonResponse(data)
    except Product.DoesNotExist:
        return JsonResponse({'message': '商品不存在'}, status=404)
    except Exception as e:
        print(f"获取商品详情失败: {e}")
        return JsonResponse({'message': '获取失败'}, status=500)


@require_GET
@login_required
def warehouse_items_api(request: HttpRequest):
    """获取当前用户的仓库物品，支持 status 参数 (stored/discarded/all)"""
    try:
        status_param = request.GET.get('status', 'stored')
        qs = WarehouseItem.objects.filter(user=request.user).select_related('product').order_by('-created_at')
        if status_param != 'all':
            qs = qs.filter(status=status_param)
        items = qs
        data = []
        for it in items:
            metadata = {}
            try:
                metadata = json.loads(it.snapshot) if it.snapshot else {}
            except Exception:
                metadata = {}

            quantity = metadata.get('quantity') or metadata.get('qty') or 1
            product_image = None
            try:
                product_image = it.product.image.url if it.product and getattr(it.product, 'image', None) else None
            except Exception:
                product_image = None

            data.append({
                'id': it.id,
                'product': {
                    'id': it.product.id if it.product else None,
                    'name': it.product.name if it.product else None,
                    'price': it.product.price if it.product else None,
                    'category': it.product.category if it.product else None,
                    'image': product_image,
                },
                'quantity': quantity,
                'metadata': metadata,
                'status': it.status,
                'created_at': it.created_at.isoformat()
            })
        response = JsonResponse({'items': data})
        response['Cache-Control'] = 'no-store, no-cache, must-revalidate, max-age=0'
        response['Pragma'] = 'no-cache'
        return response
    except Exception as e:
        print(f"获取仓库物品失败: {e}")
        return JsonResponse({'message': '获取失败'}, status=500)


@csrf_exempt
@require_POST
@login_required
def warehouse_use_api(request: HttpRequest, item_id: int):
    """使用仓库物品（claim soil / adopt plant / name tree）"""
    try:
        data = json.loads(request.body)
        action = data.get('action')
        area_id = data.get('area_id')
        name = data.get('name', '').strip()

        # 获取物品（允许对非 stored 状态执行 restore 操作）
        item = WarehouseItem.objects.get(id=item_id, user=request.user)
        product = item.product
        # 支持删除（软删除，status -> 'discarded'）
        if action == 'discard':
            if item.status == 'discarded':
                return JsonResponse({'message': '该物品已被删除'}, status=200)
            item.status = 'discarded'
            item.save()
            return JsonResponse({'message': '已删除，已移入回收站'})
        # 支持恢复（恢复到 stored）
        if action == 'restore':
            if item.status != 'discarded':
                return JsonResponse({'message': '仅已删除的物品可恢复'}, status=400)
            item.status = 'stored'
            item.save()
            return JsonResponse({'message': '已恢复到背包'})
        # 支持永久删除（只有已删除的才允许永久删除）
        if action == 'permanent':
            try:
                if item.status != 'discarded':
                    return JsonResponse({'message': '只有已删除的物品可永久删除'}, status=400)
                item.delete()
                return JsonResponse({'message': '已永久删除'})
            except Exception as e:
                print(f"永久删除仓库物品失败: {e}")
                return JsonResponse({'message': '删除失败'}, status=500)

        # Soil claim
        if 'soil' in (product.category or '').lower() or '种植' in (product.name or ''):
            if not area_id:
                return JsonResponse({'message': '缺少区域ID'}, status=400)
            area = SoilArea.objects.get(id=area_id)
            if area.status != 'available' or area.planted_by:
                return JsonResponse({'message': '该区域不可认领'}, status=400)
            from django.utils import timezone
            import datetime
            area.planted_by = request.user
            area.planted_at = timezone.now()
            area.planting_deadline = timezone.now() + datetime.timedelta(days=7)
            area.status = 'planted'
            area.save()
            item.status = 'used'
            item.save()
            return JsonResponse({'message': '认领成功', 'area_id': area.id})

        # Plant adopt
        if 'plant' in (product.category or '').lower() or '认养' in (product.name or ''):
            # create AdoptionPlant
            from django.utils import timezone
            import datetime
            plant = AdoptionPlant.objects.create(
                name=product.name,
                species=product.name,
                location='虚拟花园',
                difficulty='简单',
                status='adopted',
                adoption_fee=0,
                description=product.description or '',
                care_instructions='从仓库使用的认养',
                adopted_by=request.user,
                adopted_at=timezone.now(),
                adoption_expires=timezone.now() + datetime.timedelta(days=30),
                is_active=True,
                created_by=request.user
            )
            item.status = 'used'
            item.save()
            return JsonResponse({'message': '认养成功', 'adoption_id': plant.id})

        # Tree naming (using item to name an area or order-note)
        if 'tree' in (product.category or '').lower() or '命名' in (product.name or ''):
            # if area_id provided, name soil area
            if area_id:
                area = SoilArea.objects.get(id=area_id)
                if area.tree_name:
                    return JsonResponse({'message': '该区域已被命名'}, status=400)
                from django.utils import timezone
                area.tree_name = name or product.name
                area.named_at = timezone.now()
                area.save()
                item.status = 'used'
                item.save()
                return JsonResponse({'message': '命名成功', 'area_id': area.id, 'tree_name': area.tree_name})
            else:
                return JsonResponse({'message': '缺少区域ID'}, status=400)

        return JsonResponse({'message': '无法识别的物品类型'}, status=400)
    except WarehouseItem.DoesNotExist:
        return JsonResponse({'message': '仓库物品不存在'}, status=404)
    except SoilArea.DoesNotExist:
        return JsonResponse({'message': '区域不存在'}, status=404)
    except Exception as e:
        print(f"使用仓库物品失败: {e}")
        return JsonResponse({'message': '使用失败'}, status=500)


@csrf_exempt
@require_POST
@login_required
def shop_buy_api(request: HttpRequest):
    """公开：用户购买商品（使用虚拟币下单）"""
    try:
        data = json.loads(request.body)
        product_id = data.get('product_id')
        quantity = int(data.get('quantity', 1))

        if not product_id:
            return JsonResponse({'message': '缺少商品ID'}, status=400)

        product = Product.objects.get(id=product_id)

        if product.status != 'active':
            return JsonResponse({'message': '该商品不可购买'}, status=400)

        if product.stock is not None and product.stock < quantity:
            return JsonResponse({'message': '库存不足'}, status=400)

        user_profile = request.user.profile
        total_price = product.price * quantity

        # 不同商品类型的购买处理：
        # - soil 类型：创建订单，但不立即扣币，等待用户在地图选择具体区域后由 tree_plant_api 完成扣币与关联。
        # - 其他类型：立即扣币并创建订单。
        category = (product.category or '').lower()
        order = None

        if 'soil' in category or '种植' in product.name:
            # 对于土壤种植权：立即扣除虚拟币并创建待选择区域的订单（避免用户重复购买）
            if user_profile.coin < total_price:
                return JsonResponse({'message': '虚拟币不足'}, status=400)

            # 扣除虚拟币并创建交易记录
            user_profile.coin -= total_price
            user_profile.save()
            CoinTransaction.objects.create(
                user=request.user,
                amount=-total_price,
                transaction_type='purchase',
                description=f'购买土壤种植权订单：{product.name} x{quantity}'
            )

            # 创建待选择区域的订单（等待地图选择）
            order = Order.objects.create(
                buyer=request.user,
                product=product,
                quantity=quantity,
                total_price=total_price,
                status='awaiting_selection'
            )

            # 扣减库存（若适用）
            if product.stock is not None:
                product.stock = max(0, product.stock - quantity)
                product.save()

            # 把土壤类商品也放入用户仓库，供用户在“我的仓库”中选择区域后使用
            try:
                WarehouseItem.objects.create(
                    user=request.user,
                    product=product,
                    order=order,
                    snapshot=json.dumps({'source': 'shop_buy', 'quantity': quantity})
                )
            except Exception as e:
                print(f"创建仓库物品失败: {e}")

            return JsonResponse({
                'message': '已生成订单，请选择种植区域以完成购买（已扣除虚拟币）',
                'order_id': order.id,
                'order_number': order.order_number,
                'remaining_coin': user_profile.coin,
                'action': 'select_area'
            })
        else:
            # 普通商品：立即扣币购买
            if user_profile.coin < total_price:
                return JsonResponse({'message': '虚拟币不足'}, status=400)

            # 扣除虚拟币
            user_profile.coin -= total_price
            user_profile.save()

            # 创建交易记录
            CoinTransaction.objects.create(
                user=request.user,
                amount=-total_price,
                transaction_type='purchase',
                description=f'购买商品：{product.name} x{quantity}'
            )

            # 创建订单记录
            order = Order.objects.create(
                buyer=request.user,
                product=product,
                quantity=quantity,
                total_price=total_price,
                status='pending'
            )

            # 扣减库存（若适用）
            if product.stock is not None:
                product.stock = max(0, product.stock - quantity)
                product.save()

            # 创建仓库物品（用户背包），关联订单
            try:
                WarehouseItem.objects.create(
                    user=request.user,
                    product=product,
                    order=order,
                    snapshot=json.dumps({'source': 'shop_buy', 'quantity': quantity})
                )
            except Exception as e:
                print(f"创建仓库物品失败: {e}")

            action = ''
            if 'tree' in category or '命名' in product.name:
                action = 'name_tree'
            # 对于认养类商品，先把物品放入用户仓库，由用户在“我的仓库”中选择使用（认养/放置）
            adoption_id = None
            if 'plant' in category or '绿植' in product.name or '认养' in product.name:
                action = 'store'

            return JsonResponse({
                'message': '购买成功，订单已生成',
                'order_id': order.id,
                'order_number': order.order_number,
                'charged_amount': order.total_price,
                'remaining_coin': user_profile.coin,
                'action': action,
                'product_category': category,
                'adoption_id': adoption_id
            })

    except Product.DoesNotExist:
        return JsonResponse({'message': '商品不存在'}, status=404)
    except json.JSONDecodeError:
        return JsonResponse({'message': '无效的请求数据'}, status=400)
    except Exception as e:
        print(f"购买商品失败: {str(e)}")
        return JsonResponse({'message': '购买失败'}, status=500)


@csrf_exempt
@require_POST
@login_required
def shop_order_name_api(request: HttpRequest, order_id: int):
    """使用订单为指定区域命名（不再扣费）"""
    try:
        data = json.loads(request.body)
        area_id = data.get('area_id')
        name = data.get('name', '').strip()

        if not name:
            return JsonResponse({'message': '缺少名称'}, status=400)

        try:
            order = Order.objects.get(id=order_id, buyer=request.user)
        except Order.DoesNotExist:
            return JsonResponse({'message': '订单不存在'}, status=404)

        # 验证订单是否为命名权类型
        product = order.product
        if not (('tree' in (product.category or '').lower()) or '命名' in (product.name or '')):
            return JsonResponse({'message': '该订单不支持命名操作'}, status=400)

        # 如果提供了 area_id，则把名称写到 SoilArea（针对种植后命名）
        from django.utils import timezone
        if area_id:
            try:
                area = SoilArea.objects.get(id=area_id)
            except SoilArea.DoesNotExist:
                return JsonResponse({'message': '区域不存在'}, status=404)

            if area.tree_name:
                return JsonResponse({'message': '该区域已被命名'}, status=400)

            area.tree_name = name
            area.named_at = timezone.now()
            area.save()

            # 更新订单 notes 并标记完成
            try:
                notes = {}
                try:
                    notes = json.loads(order.notes) if order.notes else {}
                except:
                    notes = {'raw_notes': order.notes}
                notes['named_area_id'] = area.id
                order.notes = json.dumps(notes)
                order.status = 'completed'
                order.processed_at = timezone.now()
                order.save()
                # 将订单结果写入背包（商城订单）
                try:
                    exists = WarehouseItem.objects.filter(user=request.user, snapshot__contains=f'"shop_order_id": {order.id}').exists()
                    if not exists:
                        WarehouseItem.objects.create(
                            user=request.user,
                            product=product,
                            order=order,
                            snapshot=json.dumps({
                                'source': 'shop_order',
                                'shop_order_id': order.id,
                                'order_number': getattr(order, 'order_number', None),
                                'title': product.name if product else None,
                                'quantity': order.quantity,
                                'total_price': float(getattr(order, 'total_price', 0))
                            })
                        )
                except Exception as e:
                    print(f"创建仓库物品（商城订单完成）失败: {e}")
            except Exception:
                pass

            return JsonResponse({'message': f'命名成功：{name}', 'area_id': area.id, 'tree_name': name})

        # 否则视为直接对订单生效的命名（无需 area_id），写入订单 notes 即可
        try:
            notes = {}
            try:
                notes = json.loads(order.notes) if order.notes else {}
            except:
                notes = {'raw_notes': order.notes}
            notes['tree_name'] = name
            order.notes = json.dumps(notes)
            order.status = 'completed'
            order.processed_at = timezone.now()
            order.save()
            # 将订单结果写入背包（商城订单）
            try:
                exists = WarehouseItem.objects.filter(user=request.user, snapshot__contains=f'"shop_order_id": {order.id}').exists()
                if not exists:
                    WarehouseItem.objects.create(
                        user=request.user,
                        product=product,
                        order=order,
                        snapshot=json.dumps({
                            'source': 'shop_order',
                            'shop_order_id': order.id,
                            'order_number': getattr(order, 'order_number', None),
                            'title': product.name if product else None,
                            'quantity': order.quantity,
                            'total_price': float(getattr(order, 'total_price', 0))
                        })
                    )
            except Exception as e:
                print(f"创建仓库物品（商城订单完成）失败: {e}")
        except Exception as e:
            print(f"订单命名更新失败: {e}")

        return JsonResponse({'message': f'命名成功：{name}', 'tree_name': name})

    except json.JSONDecodeError:
        return JsonResponse({'message': '无效的请求数据'}, status=400)
    except SoilArea.DoesNotExist:
        return JsonResponse({'message': '区域不存在'}, status=404)
    except Exception as e:
        print(f"使用订单命名失败: {e}")
        return JsonResponse({'message': '命名失败'}, status=500)


@csrf_exempt
@require_POST
@login_required
def shop_order_claim_soil_api(request: HttpRequest, order_id: int):
    """使用订单关联并认领土壤区域（不再重复扣费）"""
    try:
        data = json.loads(request.body)
        area_id = data.get('area_id')

        if not area_id:
            return JsonResponse({'message': '缺少区域ID'}, status=400)

        try:
            order = Order.objects.get(id=order_id, buyer=request.user)
        except Order.DoesNotExist:
            return JsonResponse({'message': '订单不存在'}, status=404)

        product = order.product
        if not (('soil' in (product.category or '').lower()) or '种植' in (product.name or '')):
            return JsonResponse({'message': '该订单不支持种植权认领'}, status=400)

        area = SoilArea.objects.get(id=area_id)
        if area.status != 'available' or area.planted_by:
            return JsonResponse({'message': '该区域不可认领'}, status=400)

        # 直接标记区域为已种植（因为订单已支付），不重复扣币
        from django.utils import timezone
        import datetime
        area.planted_by = request.user
        area.planted_at = timezone.now()
        area.planting_deadline = timezone.now() + datetime.timedelta(days=7)
        area.status = 'planted'
        area.save()

        # 更新订单并记录关联
        try:
            notes = {}
            try:
                notes = json.loads(order.notes) if order.notes else {}
            except:
                notes = {'raw_notes': order.notes}
            notes['soil_area_id'] = area.id
            order.notes = json.dumps(notes)
            order.status = 'completed'
            order.save()
        except Exception as e:
            print(f"更新订单关联失败: {e}")

        return JsonResponse({'message': '认领成功', 'area_id': area.id, 'deadline': area.planting_deadline.isoformat()})

    except json.JSONDecodeError:
        return JsonResponse({'message': '无效的请求数据'}, status=400)
    except SoilArea.DoesNotExist:
        return JsonResponse({'message': '区域不存在'}, status=404)
    except Exception as e:
        print(f"订单认领土壤失败: {e}")
        return JsonResponse({'message': '认领失败'}, status=500)


@require_GET
@login_required
def shop_orders_api(request: HttpRequest):
    """公开：获取当前用户的商城订单列表"""
    try:
        page = int(request.GET.get('page', 1))
        page_size = int(request.GET.get('page_size', 20))

        orders_query = Order.objects.filter(buyer=request.user).select_related('product').order_by('-created_at')
        paginator = Paginator(orders_query, page_size)
        orders_page = paginator.get_page(page)

        orders_data = []
        for order in orders_page:
            orders_data.append({
                'id': order.id,
                'order_number': order.order_number,
                'product': {
                    'id': order.product.id,
                    'name': order.product.name,
                    'price': order.product.price,
                },
                'quantity': order.quantity,
                'total_price': order.total_price,
                'status': order.status,
                'created_at': order.created_at.isoformat(),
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
        print(f"获取我的订单失败: {str(e)}")
        return JsonResponse({'message': '获取失败'}, status=500)


 


@csrf_exempt
@require_POST
@login_required
def adopt_plant_api(request: HttpRequest):
    """认养绿植"""
    try:
        data = json.loads(request.body)
        plant_id = data.get('plant_id')

        if not plant_id:
            return JsonResponse({'message': '缺少绿植ID'}, status=400)

        plant = AdoptionPlant.objects.get(id=plant_id)

        if not plant.is_active or plant.status != 'available':
            return JsonResponse({'message': '该绿植不可认养'}, status=400)

        if plant.adopted_by:
            return JsonResponse({'message': '该绿植已被认养'}, status=400)

        # 检查用户虚拟币是否足够
        user_profile = request.user.profile
        if user_profile.coin < plant.adoption_fee:
            return JsonResponse({'message': '虚拟币不足'}, status=400)

        # 扣除虚拟币
        user_profile.coin -= plant.adoption_fee
        user_profile.save()

        # 创建交易记录
        CoinTransaction.objects.create(
            user=request.user,
            amount=-plant.adoption_fee,
            transaction_type='purchase',
            description=f'认养绿植：{plant.name}'
        )

        # 更新绿植状态
        from django.utils import timezone
        import datetime

        plant.adopted_by = request.user
        plant.adopted_at = timezone.now()
        plant.adoption_expires = timezone.now() + datetime.timedelta(days=30)  # 30天认养期
        plant.status = 'adopted'
        plant.save()

        return JsonResponse({
            'message': f'绿植认养成功！请按时完成养护任务，认养到期时间：{plant.adoption_expires.strftime("%Y-%m-%d")}',
            'expires_at': plant.adoption_expires.isoformat()
        })

    except AdoptionPlant.DoesNotExist:
        return JsonResponse({'message': '绿植不存在'}, status=404)
    except json.JSONDecodeError:
        return JsonResponse({'message': '无效的请求数据'}, status=400)
    except Exception as e:
        print(f"认养绿植失败: {str(e)}")
        return JsonResponse({'message': '认养失败'}, status=500)


@require_GET
@login_required
def my_adoptions_api(request: HttpRequest):
    """获取我的认养信息"""
    try:
        adoptions = AdoptionPlant.objects.filter(
            adopted_by=request.user,
            status='adopted'
        )

        data = []
        for adoption in adoptions:
            data.append({
                'id': adoption.id,
                'name': adoption.name,
                'species': adoption.species,
                'location': adoption.location,
                'difficulty': adoption.difficulty,
                'status': adoption.status,
                'expires_at': adoption.adoption_expires.isoformat() if adoption.adoption_expires else None,
            })

        return JsonResponse(data, safe=False)
    except Exception as e:
        print(f"获取我的认养信息失败: {str(e)}")
        return JsonResponse({'message': '获取失败'}, status=500)


# ===== 管理员土壤管理API（增强版）=====

@csrf_exempt
@require_POST
@login_required
def admin_soil_area_toggle_api(request: HttpRequest, area_id: int):
    """管理员上架/下架土壤区域"""
    if request.user.profile.role != 'admin':
        return JsonResponse({'message': '权限不足'}, status=403)

    try:
        area = SoilArea.objects.get(id=area_id)
        area.is_active = not area.is_active
        area.save()

        action = '上架' if area.is_active else '下架'
        return JsonResponse({'message': f'土壤区域{action}成功', 'is_active': area.is_active})

    except SoilArea.DoesNotExist:
        return JsonResponse({'message': '区域不存在'}, status=404)
    except Exception as e:
        print(f"切换土壤区域状态失败: {str(e)}")
        return JsonResponse({'message': '操作失败'}, status=500)


# ===== 管理员绿植认养管理API =====

@require_GET
@login_required
def admin_adoption_plants_api(request: HttpRequest):
    """管理员获取所有绿植认养"""
    if request.user.profile.role != 'admin':
        return JsonResponse({'message': '权限不足'}, status=403)

    try:
        plants = AdoptionPlant.objects.all()
        data = []

        for plant in plants:
            data.append({
                'id': plant.id,
                'name': plant.name,
                'species': plant.species,
                'location': plant.location,
                'latitude': float(plant.latitude) if plant.latitude else None,
                'longitude': float(plant.longitude) if plant.longitude else None,
                'difficulty': plant.difficulty,
                'status': plant.status,
                'adoption_fee': plant.adoption_fee,
                'description': plant.description,
                'care_instructions': plant.care_instructions,
                'is_active': plant.is_active,
                'adopted_by': plant.adopted_by.username if plant.adopted_by else None,
                'adopted_at': plant.adopted_at.isoformat() if plant.adopted_at else None,
                'adoption_expires': plant.adoption_expires.isoformat() if plant.adoption_expires else None,
                'created_at': plant.created_at.isoformat(),
            })

        return JsonResponse(data, safe=False)
    except Exception as e:
        print(f"获取绿植认养失败: {str(e)}")
        return JsonResponse({'message': '获取数据失败'}, status=500)


@csrf_exempt
@require_POST
@login_required
def admin_adoption_plant_create_api(request: HttpRequest):
    """管理员创建绿植认养"""
    if request.user.profile.role != 'admin':
        return JsonResponse({'message': '权限不足'}, status=403)

    try:
        data = json.loads(request.body)

        plant = AdoptionPlant.objects.create(
            name=data['name'],
            species=data['species'],
            location=data['location'],
            latitude=data.get('latitude'),
            longitude=data.get('longitude'),
            difficulty=data.get('difficulty', '简单'),
            adoption_fee=data.get('adoption_fee', 50),
            description=data.get('description', ''),
            care_instructions=data.get('care_instructions', ''),
            created_by=request.user,
        )

        return JsonResponse({
            'message': '绿植认养创建成功',
            'plant_id': plant.id
        })

    except KeyError as e:
        return JsonResponse({'message': f'缺少必要字段: {e}'}, status=400)
    except Exception as e:
        print(f"创建绿植认养失败: {str(e)}")
        return JsonResponse({'message': '创建失败'}, status=500)


@csrf_exempt
@require_POST
@login_required
def admin_adoption_plant_update_api(request: HttpRequest, plant_id: int):
    """管理员更新绿植认养"""
    if request.user.profile.role != 'admin':
        return JsonResponse({'message': '权限不足'}, status=403)

    try:
        data = json.loads(request.body)
        plant = AdoptionPlant.objects.get(id=plant_id)

        # 更新字段
        for field in ['name', 'species', 'location', 'latitude', 'longitude', 'difficulty',
                     'adoption_fee', 'description', 'care_instructions']:
            if field in data:
                setattr(plant, field, data[field])

        plant.save()

        return JsonResponse({'message': '绿植认养更新成功'})

    except AdoptionPlant.DoesNotExist:
        return JsonResponse({'message': '绿植不存在'}, status=404)
    except Exception as e:
        print(f"更新绿植认养失败: {str(e)}")
        return JsonResponse({'message': '更新失败'}, status=500)


@require_POST
@login_required
def admin_adoption_plant_delete_api(request: HttpRequest, plant_id: int):
    """管理员删除绿植认养"""
    if request.user.profile.role != 'admin':
        return JsonResponse({'message': '权限不足'}, status=403)

    try:
        plant = AdoptionPlant.objects.get(id=plant_id)

        # 只允许删除未被认养的绿植
        if plant.adopted_by:
            return JsonResponse({'message': '无法删除已被认养的绿植'}, status=400)

        plant.delete()
        return JsonResponse({'message': '绿植认养删除成功'})

    except AdoptionPlant.DoesNotExist:
        return JsonResponse({'message': '绿植不存在'}, status=404)
    except Exception as e:
        print(f"删除绿植认养失败: {str(e)}")
        return JsonResponse({'message': '删除失败'}, status=500)


@csrf_exempt
@require_POST
@login_required
def admin_adoption_plant_toggle_api(request: HttpRequest, plant_id: int):
    """管理员上架/下架绿植认养"""
    if request.user.profile.role != 'admin':
        return JsonResponse({'message': '权限不足'}, status=403)

    try:
        plant = AdoptionPlant.objects.get(id=plant_id)
        plant.is_active = not plant.is_active
        plant.save()

        action = '上架' if plant.is_active else '下架'
        return JsonResponse({'message': f'绿植认养{action}成功', 'is_active': plant.is_active})

    except AdoptionPlant.DoesNotExist:
        return JsonResponse({'message': '绿植不存在'}, status=404)
    except Exception as e:
        print(f"切换绿植认养状态失败: {str(e)}")
        return JsonResponse({'message': '操作失败'}, status=500)


@csrf_exempt
@require_POST
@login_required
def flea_market_create_rating(request: HttpRequest):
    """创建跳蚤市场评价（通用接口）"""
    try:
        data = json.loads(request.body.decode('utf-8'))
        target_id = data.get('target_id')
        target_type = data.get('target_type', 'order')
        rating = data.get('rating')
        comment = data.get('comment', '').strip()

        if not target_id:
            return JsonResponse({'message': '请提供评价目标ID'}, status=400)

        if not rating or rating < 1 or rating > 5:
            return JsonResponse({'message': '请选择有效的评分（1-5星）'}, status=400)

        # 只支持订单评价
        if target_type != 'order':
            return JsonResponse({'message': '暂不支持该类型的评价'}, status=400)

        order_id = int(target_id)

        # 获取订单
        order = FleaMarketOrder.objects.filter(
            models.Q(buyer=request.user) | models.Q(seller=request.user),
            id=order_id,
            status='completed'
        ).first()

        if not order:
            return JsonResponse({'message': '订单不存在或未完成'}, status=404)

        # 检查是否已评价
        if FleaMarketReview.objects.filter(order=order).exists():
            return JsonResponse({'message': '该订单已评价'}, status=400)

        # 确定评价人和被评价人
        if order.buyer == request.user:
            reviewer = request.user
            reviewed_user = order.seller
        else:
            reviewer = request.user
            reviewed_user = order.buyer

        # 创建评价
        review = FleaMarketReview.objects.create(
            order=order,
            reviewer=reviewer,
            reviewed_user=reviewed_user,
            rating=rating,
            content=comment,
            is_anonymous=False
        )

        # 更新被评价人的信誉
        profile = reviewed_user.profile
        all_reviews = FleaMarketReview.objects.filter(reviewed_user=reviewed_user)
        total_rating = sum(r.rating for r in all_reviews)
        profile.flea_market_rating = round(total_rating / all_reviews.count(), 2) if all_reviews.count() > 0 else 0
        profile.flea_market_reviews_count = all_reviews.count()
        profile.save()

        return JsonResponse({
            'message': '评价提交成功',
            'review_id': review.id,
            'average_rating': float(profile.flea_market_rating),
            'reviews_count': profile.flea_market_reviews_count
        })

    except ValueError:
        return JsonResponse({'message': '无效的订单ID'}, status=400)
    except Exception as e:
        print(f"创建跳蚤市场评价失败: {str(e)}")
        return JsonResponse({'message': f'评价失败: {str(e)}'}, status=500)


# ===============================
# 跳蚤市场管理API
# ===============================

@login_required
@never_cache
@require_GET
def admin_flea_market_items_api(request):
    """管理员获取跳蚤市场商品列表API"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)

    try:
        page = int(request.GET.get('page', 1))
        search = request.GET.get('search', '')
        status = request.GET.get('status', '')
        category = request.GET.get('category', '')

        items_query = FleaMarketItem.objects.select_related('seller').all()

        if search:
            items_query = items_query.filter(title__icontains=search)

        if status:
            items_query = items_query.filter(status=status)

        if category:
            items_query = items_query.filter(category=category)

        paginator = Paginator(items_query.order_by('-created_at'), 20)
        items_page = paginator.get_page(page)

        items_data = []
        for item in items_page:
            items_data.append({
                'id': item.id,
                'title': item.title,
                'category': item.category,
                'category_display': item.get_category_display(),
                'price': float(item.price),
                'negotiable': item.negotiable,
                'quality': item.quality,
                'quality_display': item.get_quality_display(),
                'status': item.status,
                'status_display': item.get_status_display(),
                'seller': {
                    'id': item.seller.id,
                    'username': item.seller.username
                },
                'views': item.views,
                'favorites': item.favorites,
                'created_at': item.created_at.isoformat(),
            })

        return JsonResponse({
            'items': items_data,
            'pagination': {
                'current_page': items_page.number,
                'total_pages': paginator.num_pages,
                'has_previous': items_page.has_previous(),
                'has_next': items_page.has_next(),
                'total_count': paginator.count
            }
        })

    except Exception as e:
        return JsonResponse({"message": f"获取商品列表失败: {str(e)}"}, status=500)


@login_required
@require_POST
def admin_flea_market_item_toggle_api(request, item_id):
    """管理员上/下架商品API"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)

    try:
        item = FleaMarketItem.objects.get(id=item_id)

        # 切换状态
        if item.status == 'active':
            item.status = 'inactive'
            action = '下架'
        else:
            item.status = 'active'
            action = '上架'

        item.save()

        log_admin_operation(
            request.user, 'flea_market', 'update',
            f'{action}跳蚤市场商品：{item.title}',
            'flea_market_item', item_id, request
        )

        return JsonResponse({
            "message": f"商品已{action}",
            "status": item.status
        })

    except FleaMarketItem.DoesNotExist:
        return JsonResponse({"message": "商品不存在"}, status=404)
    except Exception as e:
        return JsonResponse({"message": f"操作失败: {str(e)}"}, status=500)


@login_required
@require_POST
def admin_flea_market_item_delete_api(request, item_id):
    """管理员删除商品API"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)

    try:
        item = FleaMarketItem.objects.get(id=item_id)
        item_title = item.title
        item.delete()

        log_admin_operation(
            request.user, 'flea_market', 'delete',
            f"删除跳蚤市场商品：{item_title}",
            'flea_market_item', item_id, request
        )

        return JsonResponse({"message": "商品已删除"})

    except FleaMarketItem.DoesNotExist:
        return JsonResponse({"message": "商品不存在"}, status=404)
    except Exception as e:
        return JsonResponse({"message": f"删除失败: {str(e)}"}, status=500)


@login_required
@require_GET
def admin_flea_market_orders_api(request):
    """管理员获取跳蚤市场订单列表API"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)

    try:
        page = int(request.GET.get('page', 1))
        status = request.GET.get('status', '')

        orders_query = FleaMarketOrder.objects.select_related('buyer', 'seller', 'item').all()

        if status:
            orders_query = orders_query.filter(status=status)

        paginator = Paginator(orders_query.order_by('-created_at'), 20)
        orders_page = paginator.get_page(page)

        orders_data = []
        for order in orders_page:
            orders_data.append({
                'id': order.id,
                'order_number': order.order_number,
                'item': {
                    'id': order.item.id,
                    'title': order.item.title,
                    'price': float(order.item.price)
                },
                'buyer': {
                    'id': order.buyer.id,
                    'username': order.buyer.username
                },
                'seller': {
                    'id': order.seller.id,
                    'username': order.seller.username
                },
                'agreed_price': float(order.agreed_price),
                'payment_method': order.payment_method,
                'status': order.status,
                'status_display': order.get_status_display(),
                'created_at': order.created_at.isoformat(),
                'completed_at': order.completed_at.isoformat() if order.completed_at else None,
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
def admin_flea_market_order_update_status_api(request, order_id):
    """管理员更新订单状态API"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)

    try:
        data = json.loads(request.body.decode('utf-8'))
        new_status = data.get('status')

        if new_status not in ['pending', 'confirmed', 'completed', 'cancelled']:
            return JsonResponse({"message": "无效的状态"}, status=400)

        order = FleaMarketOrder.objects.get(id=order_id)
        order.status = new_status

        if new_status == 'completed':
            order.completed_at = timezone.now()

        order.save()

        log_admin_operation(
            request.user, 'flea_market', 'update',
            f"更新跳蚤市场订单状态：{order.order_number} -> {order.get_status_display()}",
            'flea_market_order', order_id, request
        )

        return JsonResponse({"message": "订单状态已更新"})

    except FleaMarketOrder.DoesNotExist:
        return JsonResponse({"message": "订单不存在"}, status=404)
    except Exception as e:
        return JsonResponse({"message": f"更新失败: {str(e)}"}, status=500)


@login_required
@never_cache
@require_GET
def admin_flea_market_reports_api(request):
    """管理员获取跳蚤市场举报列表API"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)

    try:
        page = int(request.GET.get('page', 1))
        status = request.GET.get('status', '')

        reports_query = FleaMarketReport.objects.select_related('reporter', 'item', 'handled_by').all()

        if status:
            reports_query = reports_query.filter(status=status)

        paginator = Paginator(reports_query.order_by('-created_at'), 20)
        reports_page = paginator.get_page(page)

        reports_data = []
        for report in reports_page:
            reports_data.append({
                'id': report.id,
                'item': {
                    'id': report.item.id,
                    'title': report.item.title
                },
                'reporter': {
                    'id': report.reporter.id,
                    'username': report.reporter.username
                },
                'reason': report.reason,
                'reason_display': report.get_reason_display(),
                'description': report.description,
                'status': report.status,
                'status_display': report.get_status_display(),
                'created_at': report.created_at.isoformat(),
                'handled_at': report.handled_at.isoformat() if report.handled_at else None,
                'handled_by': report.handled_by.username if report.handled_by else None,
                'admin_note': report.admin_note or '',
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
        return JsonResponse({"message": f"获取举报列表失败: {str(e)}"}, status=500)


@login_required
@require_POST
def admin_flea_market_handle_report_api(request, report_id):
    """管理员处理跳蚤市场举报API"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)

    try:
        data = json.loads(request.body.decode('utf-8'))
        action = data.get('action')  # 'dismiss', 'warn', 'ban', 'delete_item'
        note = data.get('note', '')

        report = FleaMarketReport.objects.select_related('item', 'reporter').get(id=report_id)

        if action == 'dismiss':
            report.status = 'dismissed'
            report.admin_note = note
        elif action == 'delete_item':
            # 删除商品
            item_title = report.item.title
            report.item.delete()
            report.status = 'action_taken'
            report.admin_note = f"删除商品：{item_title}。{note}"
        elif action == 'ban':
            # 封禁卖家
            report.item.status = 'inactive'
            report.item.save()
            report.status = 'action_taken'
            report.admin_note = f"下架商品并封禁卖家。{note}"
        else:
            return JsonResponse({"message": "无效的操作"}, status=400)

        report.handled_by = request.user
        report.handled_at = timezone.now()
        report.save()

        log_admin_operation(
            request.user, 'flea_market', 'handle_report',
            f"处理跳蚤市场举报 #{report_id}：{action}",
            'flea_market_report', report_id, request
        )

        return JsonResponse({"message": "举报已处理"})

    except FleaMarketReport.DoesNotExist:
        return JsonResponse({"message": "举报不存在"}, status=404)
    except Exception as e:
        return JsonResponse({"message": f"处理失败: {str(e)}"}, status=500)


@login_required
@require_GET
def admin_flea_market_stats_api(request):
    """管理员获取跳蚤市场统计API"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)

    try:
        from accounts.models import FleaMarketItem, FleaMarketOrder, FleaMarketReport
        
        today = timezone.now().date()

        # 基本统计
        total_items = FleaMarketItem.objects.count()
        active_items = FleaMarketItem.objects.filter(status='active').count()
        sold_items = FleaMarketItem.objects.filter(status='sold').count()

        total_orders = FleaMarketOrder.objects.count()
        pending_orders = FleaMarketOrder.objects.filter(status='pending').count()
        completed_orders = FleaMarketOrder.objects.filter(status='completed').count()

        total_reports = FleaMarketReport.objects.count()
        pending_reports = FleaMarketReport.objects.filter(status='pending').count()

        # 今日统计
        today_orders = FleaMarketOrder.objects.filter(created_at__date=today).count()

        # 总交易额
        total_amount = FleaMarketOrder.objects.filter(status='completed').aggregate(
            total=models.Sum('agreed_price')
        )['total'] or 0

        return JsonResponse({
            'items': {
                'total': total_items,
                'active': active_items,
                'sold': sold_items
            },
            'orders': {
                'total': total_orders,
                'pending': pending_orders,
                'completed': completed_orders,
                'today': today_orders
            },
            'reports': {
                'total': total_reports,
                'pending': pending_reports
            },
            'total_amount': float(total_amount)
        })

    except Exception as e:
        return JsonResponse({"message": f"获取统计失败: {str(e)}"}, status=500)


# ===============================
# 动态圈管理API
# ===============================

@login_required
@never_cache
@require_GET
def admin_feed_posts_api(request):
    """管理员获取动态列表API"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)

    try:
        page = int(request.GET.get('page', 1))
        search = request.GET.get('search', '')
        order = request.GET.get('order', 'latest')

        posts_query = Post.objects.filter(section='dynamic').select_related('author').all()

        if search:
            posts_query = posts_query.filter(content__icontains=search)

        # 置顶始终排在前面，再按热度或时间
        if order == 'hot':
            posts_query = posts_query.order_by('-is_top', '-likes', '-created_at')
        else:
            posts_query = posts_query.order_by('-is_top', '-created_at')

        paginator = Paginator(posts_query, 20)
        posts_page = paginator.get_page(page)

        posts_data = []
        for post in posts_page:
            posts_data.append({
                'id': post.id,
                'content': post.content,
                'author': {
                    'id': post.author.id,
                    'username': post.author.username
                },
                'views': post.views,
                'likes': post.likes,
                'replies': post.replies,
                'is_top': post.is_top,
                'is_essence': post.is_essence,
                'status': post.status,
                'created_at': post.created_at.isoformat(),
            })

        return JsonResponse({
            'posts': posts_data,
            'pagination': {
                'current_page': posts_page.number,
                'total_pages': paginator.num_pages,
                'has_previous': posts_page.has_previous(),
                'has_next': posts_page.has_next(),
                'total_count': paginator.count
            }
        })

    except Exception as e:
        return JsonResponse({"message": f"获取动态列表失败: {str(e)}"}, status=500)


@login_required
@require_POST
def admin_feed_post_delete_api(request, post_id):
    """管理员删除动态API"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)

    try:
        post = Post.objects.get(id=post_id)
        post_content = post.content[:50]
        post.delete()

        log_admin_operation(
            request.user, 'feed', 'delete',
            f"删除动态：{post_content}...",
            'feed_post', post_id, request
        )

        return JsonResponse({"message": "动态已删除"})

    except Post.DoesNotExist:
        return JsonResponse({"message": "动态不存在"}, status=404)
    except Exception as e:
        return JsonResponse({"message": f"删除失败: {str(e)}"}, status=500)


@login_required
@require_POST
def admin_feed_post_top_api(request, post_id):
    """管理员置顶/取消置顶动态API"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)

    try:
        post = Post.objects.get(id=post_id)
        post.is_top = not post.is_top
        post.save()

        action = '置顶' if post.is_top else '取消置顶'

        log_admin_operation(
            request.user, 'feed', 'update',
            f"{action}动态 #{post_id}",
            'feed_post', post_id, request
        )

        return JsonResponse({
            "message": f"已{action}",
            "is_top": post.is_top
        })

    except Post.DoesNotExist:
        return JsonResponse({"message": "动态不存在"}, status=404)
    except Exception as e:
        return JsonResponse({"message": f"操作失败: {str(e)}"}, status=500)


@login_required
@never_cache
@require_GET
def admin_feed_comments_api(request):
    """管理员获取评论列表API"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)

    try:
        page = int(request.GET.get('page', 1))
        search = request.GET.get('search', '')

        comments_query = Comment.objects.filter(post__section='dynamic').select_related('author', 'post').all()

        if search:
            comments_query = comments_query.filter(content__icontains=search)

        paginator = Paginator(comments_query.order_by('-created_at'), 20)
        comments_page = paginator.get_page(page)

        comments_data = []
        for comment in comments_page:
            comments_data.append({
                'id': comment.id,
                'content': comment.content,
                'author': {
                    'id': comment.author.id,
                    'username': comment.author.username
                },
                'post': {
                    'id': comment.post.id,
                    'content': comment.post.content[:30]
                },
                'likes': comment.likes,
                'created_at': comment.created_at.isoformat(),
            })

        return JsonResponse({
            'comments': comments_data,
            'pagination': {
                'current_page': comments_page.number,
                'total_pages': paginator.num_pages,
                'has_previous': comments_page.has_previous(),
                'has_next': comments_page.has_next(),
                'total_count': paginator.count
            }
        })

    except Exception as e:
        return JsonResponse({"message": f"获取评论列表失败: {str(e)}"}, status=500)


@login_required
@require_POST
def admin_feed_comment_delete_api(request, comment_id):
    """管理员删除动态圈评论（仅 post.section=dynamic，与列表一致）"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)

    try:
        with transaction.atomic():
            comment = (
                Comment.objects.select_related('post')
                .filter(id=comment_id, post__section='dynamic')
                .first()
            )
            if not comment:
                return JsonResponse({"message": "评论不存在或不是动态圈评论"}, status=404)
            post = comment.post
            comment.delete()
            # 与学生端 feed 展示一致：回复数统计已通过评论
            post.replies = Comment.objects.filter(post=post, status='approved').count()
            post.save(update_fields=['replies'])

        log_admin_operation(
            request.user, 'feed', 'delete',
            f"删除评论 #{comment_id}",
            'feed_comment', comment_id, request
        )

        return JsonResponse({"message": "评论已删除"})

    except Exception as e:
        return JsonResponse({"message": f"删除失败: {str(e)}"}, status=500)


# ===============================
# 缺失的API函数（补充）
# ===============================

@login_required
@require_GET
def admin_flea_market_item_detail_api(request, item_id):
    """管理员获取跳蚤市场商品详情API"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)

    try:
        item = FleaMarketItem.objects.select_related('seller').get(id=item_id)

        return JsonResponse({
            'id': item.id,
            'title': item.title,
            'description': item.description,
            'category': item.category,
            'category_display': item.get_category_display(),
            'price': float(item.price),
            'negotiable': item.negotiable,
            'quality': item.quality,
            'quality_display': item.get_quality_display(),
            'status': item.status,
            'status_display': item.get_status_display(),
            'contact_qq': item.contact_qq,
            'contact_wechat': item.contact_wechat,
            'views': item.views,
            'favorites': item.favorites,
            'images': [img.image.url for img in item.images.all()],
            'seller': {
                'id': item.seller.id,
                'username': item.seller.username
            },
            'created_at': item.created_at.isoformat(),
        })

    except FleaMarketItem.DoesNotExist:
        return JsonResponse({"message": "商品不存在"}, status=404)
    except Exception as e:
        return JsonResponse({"message": f"获取详情失败: {str(e)}"}, status=500)


@login_required
@require_GET
def admin_flea_market_order_detail_api(request, order_id):
    """管理员获取跳蚤市场订单详情API"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)

    try:
        order = FleaMarketOrder.objects.select_related('buyer', 'seller', 'item').get(id=order_id)

        return JsonResponse({
            'id': order.id,
            'order_number': order.order_number,
            'item': {
                'id': order.item.id,
                'title': order.item.title,
                'price': float(order.item.price)
            },
            'buyer': {
                'id': order.buyer.id,
                'username': order.buyer.username
            },
            'seller': {
                'id': order.seller.id,
                'username': order.seller.username
            },
            'agreed_price': float(order.agreed_price),
            'payment_method': order.payment_method,
            'payment_screenshot': order.payment_screenshot.url if order.payment_screenshot else None,
            'status': order.status,
            'status_display': order.get_status_display(),
            'remark': order.remark,
            'created_at': order.created_at.isoformat(),
            'completed_at': order.completed_at.isoformat() if order.completed_at else None,
        })

    except FleaMarketOrder.DoesNotExist:
        return JsonResponse({"message": "订单不存在"}, status=404)
    except Exception as e:
        return JsonResponse({"message": f"获取详情失败: {str(e)}"}, status=500)


@login_required
@require_GET
def admin_flea_market_reviews_api(request):
    """管理员获取跳蚤市场评价列表API"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)

    try:
        page = int(request.GET.get('page', 1))

        reviews_query = FleaMarketReview.objects.select_related('reviewer', 'order__item').all()
        paginator = Paginator(reviews_query.order_by('-created_at'), 20)
        reviews_page = paginator.get_page(page)

        reviews_data = []
        for review in reviews_page:
            reviews_data.append({
                'id': review.id,
                'rating': review.rating,
                'comment': review.comment,
                'reviewer': {
                    'id': review.reviewer.id,
                    'username': review.reviewer.username
                },
                'item': {
                    'id': review.order.item.id,
                    'title': review.order.item.title
                },
                'created_at': review.created_at.isoformat(),
            })

        return JsonResponse({
            'reviews': reviews_data,
            'pagination': {
                'current_page': reviews_page.number,
                'total_pages': paginator.num_pages,
                'has_previous': reviews_page.has_previous(),
                'has_next': reviews_page.has_next(),
                'total_count': paginator.count
            }
        })

    except Exception as e:
        return JsonResponse({"message": f"获取评价列表失败: {str(e)}"}, status=500)


@login_required
@require_GET
def admin_feed_post_detail_api(request, post_id):
    """管理员获取动态详情API"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)

    try:
        post = Post.objects.select_related('author').get(id=post_id)

        return JsonResponse({
            'id': post.id,
            'content': post.content,
            'images': [img.image.url for img in post.images.all()],
            'author': {
                'id': post.author.id,
                'username': post.author.username
            },
            'views': post.views,
            'likes': post.likes,
            'replies': post.replies,
            'is_top': post.is_top,
            'is_essence': post.is_essence,
            'status': post.status,
            'created_at': post.created_at.isoformat(),
        })

    except Post.DoesNotExist:
        return JsonResponse({"message": "动态不存在"}, status=404)
    except Exception as e:
        return JsonResponse({"message": f"获取详情失败: {str(e)}"}, status=500)


@login_required
@require_POST
def admin_feed_post_essence_api(request, post_id):
    """管理员设置/取消精华动态API"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)

    try:
        post = Post.objects.get(id=post_id)
        post.is_essence = not post.is_essence
        post.save()

        action = '设为精华' if post.is_essence else '取消精华'

        log_admin_operation(
            request.user, 'feed', 'update',
            f"{action}动态 #{post_id}",
            'feed_post', post_id, request
        )

        return JsonResponse({
            "message": f"已{action}",
            "is_essence": post.is_essence
        })

    except Post.DoesNotExist:
        return JsonResponse({"message": "动态不存在"}, status=404)
    except Exception as e:
        return JsonResponse({"message": f"操作失败: {str(e)}"}, status=500)


@login_required
@require_GET
def admin_feed_tags_api(request):
    """管理员获取动态标签列表API"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)

    try:
        from .models import FeedTag
        
        tags = FeedTag.objects.all().order_by('-use_count', 'name')
        
        tags_list = []
        for tag in tags:
            tags_list.append({
                'id': tag.id,
                'name': tag.name,
                'description': tag.description,
                'color': tag.color,
                'icon': tag.icon,
                'is_hot': tag.is_hot,
                'is_active': tag.is_active,
                'use_count': tag.use_count,
                'created_at': tag.created_at.isoformat() if tag.created_at else None,
                'created_by': tag.created_by.username if tag.created_by else None
            })

        return JsonResponse({
            'success': True,
            'tags': tags_list,
            'total_count': len(tags_list)
        })

    except Exception as e:
        return JsonResponse({"success": False, "message": f"获取标签列表失败: {str(e)}"}, status=500)


@login_required
@require_POST
def admin_feed_tag_create_api(request):
    """管理员创建标签API"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)

    try:
        from .models import FeedTag
        data = json.loads(request.body)
        
        name = data.get('name', '').strip()
        if not name:
            return JsonResponse({"success": False, "message": "标签名称不能为空"}, status=400)
        
        # 检查标签是否已存在
        if FeedTag.objects.filter(name=name).exists():
            return JsonResponse({"success": False, "message": "标签已存在"}, status=400)
        
        tag = FeedTag.objects.create(
            name=name,
            description=data.get('description', ''),
            color=data.get('color', '#007bff'),
            icon=data.get('icon', ''),
            is_hot=data.get('is_hot', False),
            created_by=request.user
        )
        
        return JsonResponse({
            "success": True,
            "message": "标签创建成功",
            "tag": {
                'id': tag.id,
                'name': tag.name,
                'color': tag.color
            }
        })

    except Exception as e:
        return JsonResponse({"success": False, "message": f"创建标签失败: {str(e)}"}, status=500)


@login_required
@require_POST
def admin_feed_tag_update_api(request, tag_id):
    """管理员更新标签API"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)

    try:
        from .models import FeedTag
        data = json.loads(request.body)
        
        tag = FeedTag.objects.get(id=tag_id)
        
        if 'name' in data:
            tag.name = data['name'].strip()
        if 'description' in data:
            tag.description = data['description']
        if 'color' in data:
            tag.color = data['color']
        if 'icon' in data:
            tag.icon = data['icon']
        if 'is_hot' in data:
            tag.is_hot = data['is_hot']
        if 'is_active' in data:
            tag.is_active = data['is_active']
        
        tag.save()
        
        return JsonResponse({"success": True, "message": "标签更新成功"})

    except FeedTag.DoesNotExist:
        return JsonResponse({"success": False, "message": "标签不存在"}, status=404)
    except Exception as e:
        return JsonResponse({"success": False, "message": f"更新失败: {str(e)}"}, status=500)


@login_required
@require_POST
def admin_feed_tag_delete_api(request, tag_id):
    """管理员删除动态标签API"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)

    try:
        from .models import FeedTag
        
        tag = FeedTag.objects.get(id=tag_id)
        tag_name = tag.name
        tag.delete()

        log_admin_operation(
            request.user, 'feed', 'delete',
            f"删除标签: {tag_name}",
            'feed_tag', tag_id, request
        )

        return JsonResponse({"success": True, "message": "标签已删除"})

    except FeedTag.DoesNotExist:
        return JsonResponse({"success": False, "message": "标签不存在"}, status=404)
    except Exception as e:
        return JsonResponse({"success": False, "message": f"删除失败: {str(e)}"}, status=500)


@login_required
@require_POST
def admin_feed_tag_toggle_api(request, tag_id):
    """管理员切换标签状态API"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)

    try:
        from .models import FeedTag
        
        tag = FeedTag.objects.get(id=tag_id)
        tag.is_active = not tag.is_active
        tag.save()
        
        status_text = '启用' if tag.is_active else '禁用'
        return JsonResponse({
            "success": True,
            "message": f"标签已{status_text}",
            "is_active": tag.is_active
        })

    except FeedTag.DoesNotExist:
        return JsonResponse({"success": False, "message": "标签不存在"}, status=404)
    except Exception as e:
        return JsonResponse({"success": False, "message": f"操作失败: {str(e)}"}, status=500)


@login_required
@never_cache
@require_GET
def admin_feed_carousel_api(request):
    """管理员获取轮播图列表API"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)

    try:
        from .models import FeedCarousel
        
        carousels = FeedCarousel.objects.all().order_by('order', '-created_at')
        
        carousel_list = []
        for c in carousels:
            carousel_list.append({
                'id': c.id,
                'title': c.title,
                'image': c.image.url if c.image else None,
                'link_type': c.link_type,
                'link_url': c.link_url,
                'link_post_id': c.link_post.id if c.link_post else None,
                'order': c.order,
                'is_active': c.is_active,
                'views': c.views,
                'clicks': c.clicks,
                'created_at': c.created_at.isoformat() if c.created_at else None,
                'created_by': c.created_by.username if c.created_by else None
            })
        
        return JsonResponse({
            'success': True,
            'carousel': carousel_list,
            'total_count': len(carousel_list)
        })

    except Exception as e:
        return JsonResponse({"success": False, "message": f"获取轮播图列表失败: {str(e)}"}, status=500)


@login_required
@require_POST
def admin_feed_carousel_add_api(request):
    """管理员添加轮播图API"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)

    try:
        from .models import FeedCarousel
        
        # 处理文件上传
        if request.FILES.get('image'):
            image = request.FILES['image']
            title = request.POST.get('title', '').strip()
            link_type = request.POST.get('link_type', 'none')
            link_url = request.POST.get('link_url', '').strip()
            link_post_id = request.POST.get('link_post_id')
            order = int(request.POST.get('order', 0))
            
            if not title:
                return JsonResponse({"success": False, "message": "标题不能为空"}, status=400)
            
            carousel = FeedCarousel.objects.create(
                title=title,
                image=image,
                link_type=link_type,
                link_url=link_url,
                link_post_id=link_post_id if link_post_id else None,
                order=order,
                created_by=request.user
            )
            
            return JsonResponse({
                "success": True,
                "message": "轮播图添加成功",
                "carousel": {
                    'id': carousel.id,
                    'title': carousel.title,
                    'image': carousel.image.url if carousel.image else None
                }
            })
        else:
            return JsonResponse({"success": False, "message": "请上传图片"}, status=400)

    except Exception as e:
        return JsonResponse({"success": False, "message": f"添加轮播图失败: {str(e)}"}, status=500)


@login_required
@require_POST
def admin_feed_carousel_delete_api(request, carousel_id):
    """管理员删除轮播图API"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)

    try:
        from .models import FeedCarousel
        
        carousel = FeedCarousel.objects.get(id=carousel_id)
        carousel.delete()
        
        return JsonResponse({"success": True, "message": "轮播图删除成功"})

    except FeedCarousel.DoesNotExist:
        return JsonResponse({"success": False, "message": "轮播图不存在"}, status=404)
    except Exception as e:
        return JsonResponse({"success": False, "message": f"删除轮播图失败: {str(e)}"}, status=500)


@login_required
@require_POST
def admin_feed_carousel_toggle_api(request, carousel_id):
    """管理员切换轮播图状态API"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)

    try:
        from .models import FeedCarousel
        
        carousel = FeedCarousel.objects.get(id=carousel_id)
        carousel.is_active = not carousel.is_active
        carousel.save()
        
        status_text = '启用' if carousel.is_active else '禁用'
        return JsonResponse({
            "success": True,
            "message": f"轮播图已{status_text}",
            "is_active": carousel.is_active
        })

    except FeedCarousel.DoesNotExist:
        return JsonResponse({"success": False, "message": "轮播图不存在"}, status=404)
    except Exception as e:
        return JsonResponse({"success": False, "message": f"操作失败: {str(e)}"}, status=500)


@login_required
@require_GET
def admin_feed_stats_api(request):
    """管理员获取动态圈统计API"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)

    try:
        today = timezone.now().date()

        total_posts = Post.objects.filter(section='dynamic').count()
        today_posts = Post.objects.filter(section='dynamic', created_at__date=today).count()
        total_comments = Comment.objects.filter(post__section='dynamic').count()
        total_users = Post.objects.filter(section='dynamic').values('author').distinct().count()

        return JsonResponse({
            'total_posts': total_posts,
            'today_posts': today_posts,
            'total_comments': total_comments,
            'total_users': total_users
        })

    except Exception as e:
        return JsonResponse({"message": f"获取统计失败: {str(e)}"}, status=500)


# ===============================
# 更多缺失的API函数（补充）
# ===============================

@login_required
@require_POST
def admin_flea_market_report_handle_api(request, report_id):
    """管理员处理跳蚤市场举报API"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)

    try:
        data = json.loads(request.body.decode('utf-8'))
        action = data.get('action')  # dismiss, ban, delete_item（前端曾误传 dismissed，兼容）
        note = data.get('note', '')

        report = FleaMarketReport.objects.select_related('item', 'reporter').get(id=report_id)

        if action in ('dismiss', 'dismissed'):
            report.status = 'dismissed'
            report.admin_note = note
        elif action == 'delete_item':
            # 先保存处理结果再删商品：item 为 CASCADE，删商品会一并删掉举报记录
            item_title = report.item.title
            report.status = 'action_taken'
            report.admin_note = f"删除商品：{item_title}。{note}"
            report.handled_by = request.user
            report.handled_at = timezone.now()
            report.save()
            log_admin_operation(
                request.user, 'flea_market', 'handle_report',
                f"处理跳蚤市场举报 #{report_id}：{action}",
                'flea_market_report', report_id, request
            )
            report.item.delete()
            return JsonResponse({"message": "举报已处理"})
        elif action == 'ban':
            report.item.status = 'inactive'
            report.item.save()
            report.status = 'action_taken'
            report.admin_note = f"下架商品并封禁卖家。{note}"
        else:
            return JsonResponse({"message": "无效的操作"}, status=400)

        report.handled_by = request.user
        report.handled_at = timezone.now()
        report.save()

        log_admin_operation(
            request.user, 'flea_market', 'handle_report',
            f"处理跳蚤市场举报 #{report_id}：{action}",
            'flea_market_report', report_id, request
        )

        return JsonResponse({"message": "举报已处理"})

    except json.JSONDecodeError:
        return JsonResponse({"message": "请求体须为 JSON，且包含 action 字段"}, status=400)
    except FleaMarketReport.DoesNotExist:
        return JsonResponse({"message": "举报不存在"}, status=404)
    except Exception as e:
        return JsonResponse({"message": f"处理失败: {str(e)}"}, status=500)


@login_required
@require_POST
def admin_shop_product_review_api(request, product_id):
    """管理员审核商品API"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)

    try:
        data = json.loads(request.body.decode('utf-8'))
        action = data.get('action')  # approve, reject

        product = Product.objects.get(id=product_id)

        if action == 'approve':
            product.status = 'active'
            product.is_reviewed = True
            message = "商品已上架"
        elif action == 'reject':
            product.status = 'rejected'
            product.is_reviewed = True
            message = "商品已拒绝"
        else:
            return JsonResponse({"message": "无效的操作"}, status=400)

        product.save()

        log_admin_operation(
            request.user, 'shop', 'review_product',
            f"审核商品 #{product_id}：{action}",
            'shop_product', product_id, request
        )

        return JsonResponse({"message": message})

    except Product.DoesNotExist:
        return JsonResponse({"message": "商品不存在"}, status=404)
    except Exception as e:
        return JsonResponse({"message": f"审核失败: {str(e)}"}, status=500)


@login_required
@require_POST
def admin_shop_product_feature_api(request, product_id):
    """管理员设置/取消精选商品API"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)

    try:
        product = Product.objects.get(id=product_id)
        product.is_featured = not product.is_featured
        product.save()

        action = '设为精选' if product.is_featured else '取消精选'

        log_admin_operation(
            request.user, 'shop', 'feature_product',
            f"{action}商品 #{product_id}",
            'shop_product', product_id, request
        )

        return JsonResponse({
            "message": f"已{action}",
            "is_featured": product.is_featured
        })

    except Product.DoesNotExist:
        return JsonResponse({"message": "商品不存在"}, status=404)
    except Exception as e:
        return JsonResponse({"message": f"操作失败: {str(e)}"}, status=500)


@login_required
@require_POST
def admin_shop_order_refund_api(request, order_id):
    """管理员退款订单API"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)

    try:
        order = ShopOrder.objects.get(id=order_id)

        if order.status not in ['paid', 'shipped']:
            return JsonResponse({"message": "该订单状态无法退款"}, status=400)

        # 执行退款逻辑
        order.status = 'refunded'
        order.refund_time = timezone.now()
        order.save()

        # 退还买家虚拟币
        buyer_profile = getattr(order.buyer, 'profile', None)
        if buyer_profile:
            buyer_profile.coin += order.total_amount
            buyer_profile.save()

        log_admin_operation(
            request.user, 'shop', 'refund_order',
            f"退款订单 #{order.order_number}",
            'shop_order', order_id, request
        )

        return JsonResponse({"message": "已退款"})

    except ShopOrder.DoesNotExist:
        return JsonResponse({"message": "订单不存在"}, status=404)
    except Exception as e:
        return JsonResponse({"message": f"退款失败: {str(e)}"}, status=500)


@login_required
@require_POST
def admin_shop_order_cancel_api(request, order_id):
    """管理员取消订单API"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)

    try:
        order = ShopOrder.objects.get(id=order_id)

        if order.status not in ['pending', 'paid']:
            return JsonResponse({"message": "该订单状态无法取消"}, status=400)

        order.status = 'cancelled'
        order.save()

        log_admin_operation(
            request.user, 'shop', 'cancel_order',
            f"取消订单 #{order.order_number}",
            'shop_order', order_id, request
        )

        return JsonResponse({"message": "订单已取消"})

    except ShopOrder.DoesNotExist:
        return JsonResponse({"message": "订单不存在"}, status=404)
    except Exception as e:
        return JsonResponse({"message": f"取消失败: {str(e)}"}, status=500)


@login_required
@require_POST
def admin_shop_order_complete_api(request, order_id):
    """管理员确认完成订单API"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)

    try:
        order = ShopOrder.objects.get(id=order_id)

        if order.status != 'shipped':
            return JsonResponse({"message": "该订单状态无法完成"}, status=400)

        order.status = 'completed'
        order.completed_at = timezone.now()
        order.save()

        # 增加卖家虚拟币
        seller_profile = getattr(order.seller, 'profile', None)
        if seller_profile:
            seller_profile.coin += order.total_amount
            seller_profile.save()

        log_admin_operation(
            request.user, 'shop', 'complete_order',
            f"完成订单 #{order.order_number}",
            'shop_order', order_id, request
        )

        return JsonResponse({"message": "订单已完成"})

    except ShopOrder.DoesNotExist:
        return JsonResponse({"message": "订单不存在"}, status=404)
    except Exception as e:
        return JsonResponse({"message": f"操作失败: {str(e)}"}, status=500)


@login_required
@require_GET
def admin_shop_stats_api(request):
    """管理员获取商城统计API"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)

    try:
        today = timezone.now().date()

        total_products = Product.objects.count()
        active_products = Product.objects.filter(status='active').count()

        total_orders = ShopOrder.objects.count()
        pending_orders = ShopOrder.objects.filter(status='pending').count()
        today_orders = ShopOrder.objects.filter(created_at__date=today).count()

        total_revenue = ShopOrder.objects.filter(status='completed').aggregate(
            total=models.Sum('total_amount')
        )['total'] or 0

        return JsonResponse({
            'products': {
                'total': total_products,
                'active': active_products
            },
            'orders': {
                'total': total_orders,
                'pending': pending_orders,
                'today': today_orders
            },
            'revenue': float(total_revenue)
        })

    except Exception as e:
        return JsonResponse({"message": f"获取统计失败: {str(e)}"}, status=500)


@login_required
@require_POST
def admin_user_create_api(request):
    """管理员创建用户API"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)

    try:
        data = json.loads(request.body.decode('utf-8'))
        username = data.get('username')
        email = data.get('email')
        password = data.get('password')
        role = data.get('role', 'student')

        if not all([username, email, password]):
            return JsonResponse({"message": "用户名、邮箱和密码不能为空"}, status=400)

        if User.objects.filter(username=username).exists():
            return JsonResponse({"message": "用户名已存在"}, status=400)

        if User.objects.filter(email=email).exists():
            return JsonResponse({"message": "邮箱已被注册"}, status=400)

        user = User.objects.create_user(
            username=username,
            email=email,
            password=password
        )

        # 创建用户资料
        Profile.objects.create(
            user=user,
            role=role,
            student_id=data.get('student_id', ''),
            major=data.get('major', ''),
            grade=data.get('grade', '')
        )

        log_admin_operation(
            request.user, 'user', 'create',
            f"创建用户：{username}（{role}）",
            'user', user.id, request
        )

        return JsonResponse({
            "message": "用户创建成功",
            "user_id": user.id
        })

    except Exception as e:
        return JsonResponse({"message": f"创建用户失败: {str(e)}"}, status=500)


@login_required
@require_POST
def admin_user_reset_password_api(request, user_id):
    """管理员重置用户密码API"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)

    try:
        data = json.loads(request.body.decode('utf-8'))
        new_password = data.get('new_password')

        if not new_password:
            return JsonResponse({"message": "新密码不能为空"}, status=400)

        user = User.objects.get(id=user_id)
        user.set_password(new_password)
        user.save()

        log_admin_operation(
            request.user, 'user', 'reset_password',
            f"重置用户 {user.username} 的密码",
            'user', user_id, request
        )

        return JsonResponse({"message": "密码已重置"})

    except User.DoesNotExist:
        return JsonResponse({"message": "用户不存在"}, status=404)
    except Exception as e:
        return JsonResponse({"message": f"重置密码失败: {str(e)}"}, status=500)


# ===============================
# 更多缺失的用户管理API
# ===============================

@login_required
@require_POST
def admin_user_ban_api(request, user_id):
    """管理员封禁用户API"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)

    try:
        data = json.loads(request.body.decode('utf-8'))
        reason = data.get('reason', '')
        days = int(data.get('days', 7))

        user = User.objects.get(id=user_id)

        # 创建处罚记录
        expires_at = timezone.now() + timedelta(days=days)
        ViolationPenalty.objects.create(
            user=user,
            penalty_type='ban',
            reason=reason,
            expires_at=expires_at,
            duration_days=days,
            admin_user=request.user
        )

        # 实际禁用账号
        user.is_active = False
        user.save(update_fields=['is_active'])

        log_admin_operation(
            request.user, 'user', 'ban',
            f"封禁用户 {user.username}，原因：{reason}，时长：{days}天",
            'user', user_id, request
        )

        return JsonResponse({
            "message": f"已封禁用户 {user.username}，时长：{days}天"
        })

    except User.DoesNotExist:
        return JsonResponse({"message": "用户不存在"}, status=404)
    except Exception as e:
        return JsonResponse({"message": f"封禁失败: {str(e)}"}, status=500)


@login_required
@require_POST
def admin_user_unban_api(request, user_id):
    """管理员解封用户API"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)

    try:
        user = User.objects.get(id=user_id)

        now = timezone.now()
        updated = ViolationPenalty.objects.filter(
            user=user, penalty_type='ban', expires_at__gt=now
        ).update(expires_at=now)

        if updated > 0:
            # 恢复账号可用状态
            user.is_active = True
            user.save(update_fields=['is_active'])

            log_admin_operation(
                request.user, 'user', 'unban',
                f"解封用户 {user.username}",
                'user', user_id, request
            )
            return JsonResponse({"message": f"已解封用户 {user.username}"})
        else:
            return JsonResponse({"message": "该用户未被封禁"})

    except User.DoesNotExist:
        return JsonResponse({"message": "用户不存在"}, status=404)
    except Exception as e:
        return JsonResponse({"message": f"解封失败: {str(e)}"}, status=500)


@login_required
@require_GET
def admin_users_export_api(request):
    """管理员导出用户列表API"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)

    try:
        users = User.objects.select_related('profile').all()
        data = []

        for user in users:
            profile = getattr(user, 'profile', None)
            data.append({
                'id': user.id,
                'username': user.username,
                'email': user.email,
                'role': profile.role if profile else 'unknown',
                'coin': profile.coin if profile else 0,
                'is_active': user.is_active,
                'date_joined': user.date_joined.isoformat(),
            })

        return JsonResponse({
            "message": "导出成功",
            "users": data,
            "total_count": len(data)
        })

    except Exception as e:
        return JsonResponse({"message": f"导出失败: {str(e)}"}, status=500)


@login_required
@require_POST
def admin_users_import_api(request):
    """管理员导入用户API"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)

    try:
        # 简化版本：返回待实现信息
        return JsonResponse({"message": "用户导入功能待实现", "status": "pending"})

    except Exception as e:
        return JsonResponse({"message": f"导入失败: {str(e)}"}, status=500)


@login_required
@require_POST
def admin_users_batch_action_api(request):
    """管理员批量操作用户API"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)

    try:
        data = json.loads(request.body.decode('utf-8'))
        user_ids = data.get('user_ids', [])
        action = data.get('action')  # ban, unban, activate, deactivate

        if not user_ids:
            return JsonResponse({"message": "请选择用户"}, status=400)

        if action == 'ban':
            for user_id in user_ids:
                try:
                    user = User.objects.get(id=user_id)
                    ViolationPenalty.objects.create(
                        user=user, penalty_type='ban',
                        reason='批量封禁', expires_at=timezone.now() + timedelta(days=7),
                        created_by=request.user
                    )
                except User.DoesNotExist:
                    pass
        elif action == 'unban':
            now = timezone.now()
            for user_id in user_ids:
                ViolationPenalty.objects.filter(
                    user_id=user_id, penalty_type='ban', expires_at__gt=now
                ).update(expires_at=now)
        elif action == 'activate':
            User.objects.filter(id__in=user_ids).update(is_active=True)
        elif action == 'deactivate':
            User.objects.filter(id__in=user_ids).update(is_active=False)
        else:
            return JsonResponse({"message": "无效的操作"}, status=400)

        log_admin_operation(
            request.user, 'user', 'batch_action',
            f"批量{action}用户，数量：{len(user_ids)}",
            'user', 0, request
        )

        return JsonResponse({"message": f"已批量{action} {len(user_ids)} 个用户"})

    except Exception as e:
        return JsonResponse({"message": f"操作失败: {str(e)}"}, status=500)


@login_required
@require_GET
def admin_user_activity_api(request, user_id):
    """管理员获取用户活动记录API"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)

    try:
        page = int(request.GET.get('page', 1))

        logs = OperationLog.objects.filter(
            user_id=user_id
        ).order_by('-created_at')

        paginator = Paginator(logs, 20)
        logs_page = paginator.get_page(page)

        logs_data = []
        for log in logs_page:
            logs_data.append({
                'id': log.id,
                'action': log.action,
                'module': log.module,
                'description': log.description,
                'ip_address': log.ip_address,
                'created_at': log.created_at.isoformat(),
            })

        return JsonResponse({
            'logs': logs_data,
            'pagination': {
                'current_page': logs_page.number,
                'total_pages': paginator.num_pages,
                'total_count': paginator.count
            }
        })

    except Exception as e:
        return JsonResponse({"message": f"获取活动记录失败: {str(e)}"}, status=500)


# ===============================
# 数据统计API
# ===============================

@login_required
@require_GET
def admin_stats_dashboard_api(request):
    """管理员获取统计仪表盘数据API"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)

    try:
        from accounts.models import Order, Answer, TaskAssignment, LearningResource, LostFound, FleaMarketItem
        
        today = timezone.now().date()

        # 用户统计
        total_users = User.objects.count()
        today_users = User.objects.filter(date_joined__date=today).count()

        # 问答统计
        total_questions = Post.objects.filter(section='qa').count()
        total_tasks = Post.objects.filter(section='job').count()
        today_questions = Post.objects.filter(section='qa', created_at__date=today).count()
        today_tasks = Post.objects.filter(section='job', created_at__date=today).count()
        total_answers = Answer.objects.count()
        
        # 任务完成统计
        completed_tasks = TaskAssignment.objects.filter(status='completed').count()
        total_rewards = TaskAssignment.objects.filter(status='completed').aggregate(
            total=models.Sum('reward_money')
        )['total'] or 0

        # 资源统计
        total_resources = LearningResource.objects.count()
        pending_resources = LearningResource.objects.filter(status='pending').count()

        # 失物招领统计
        total_lostfound = LostFound.objects.count()
        active_lostfound = LostFound.objects.filter(status='active').count()

        # 跳蚤市场统计
        total_fleamarket = FleaMarketItem.objects.count()
        active_fleamarket = FleaMarketItem.objects.filter(status='active').count()

        # 内容审核统计
        pending_posts = Post.objects.filter(status='pending').count()
        pending_comments = Comment.objects.filter(status='pending').count()
        pending_content = pending_posts + pending_comments
        
        # 帖子总数
        total_posts = Post.objects.count()

        # 今日新增内容
        today_posts = Post.objects.filter(created_at__date=today).count()
        today_comments = Comment.objects.filter(created_at__date=today).count()
        today_new = today_posts + today_comments

        # 商城统计
        total_orders = Order.objects.count()
        today_orders = Order.objects.filter(created_at__date=today).count()
        total_revenue = Order.objects.filter(status='completed').aggregate(
            total=models.Sum('total_price')
        )['total'] or 0

        # 违规统计
        pending_reports = ViolationReport.objects.filter(status='pending').count()

        return JsonResponse({
            'users': {'total': total_users, 'today': today_users},
            'total_users': total_users,
            'pending_content': pending_content,
            'today_new': today_posts,
            'active_tasks': today_tasks,
            'qa': {
                'questions': total_questions,
                'jobs': total_tasks,
                'answers': total_answers,
                'today_questions': today_questions,
                'today_tasks': today_tasks,
            },
            'resources': total_resources,
            'lostfound': total_lostfound,
            'fleamarket': total_fleamarket,
            'posts': {'total': total_posts, 'today': today_posts},
            'orders': {'total': total_orders, 'today': today_orders},
            'revenue': float(total_revenue),
            'pending_reports': pending_reports,
            'completed_tasks': completed_tasks,
            'total_rewards': float(total_rewards),
            'pending_resources': pending_resources,
            'active_lostfound': active_lostfound,
            'active_fleamarket': active_fleamarket,
        })

    except Exception as e:
        return JsonResponse({"message": f"获取统计失败: {str(e)}"}, status=500)


@login_required
@require_GET
def admin_stats_users_api(request):
    """管理员获取用户统计API"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)

    try:
        total_users = User.objects.count()
        active_users = User.objects.filter(is_active=True).count()
        admin_users = Profile.objects.filter(role='admin').count()
        student_users = Profile.objects.filter(role='student').count()
        teacher_users = Profile.objects.filter(role='teacher').count()

        return JsonResponse({
            'total': total_users,
            'active': active_users,
            'by_role': {
                'admin': admin_users,
                'student': student_users,
                'teacher': teacher_users
            }
        })

    except Exception as e:
        return JsonResponse({"message": f"获取统计失败: {str(e)}"}, status=500)


@login_required
@require_GET
def admin_stats_content_api(request):
    """管理员获取内容统计API"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)

    try:
        total_posts = Post.objects.count()
        total_comments = Comment.objects.count()
        total_resources = LearningResource.objects.count()
        total_flea_items = FleaMarketItem.objects.count()

        return JsonResponse({
            'posts': total_posts,
            'comments': total_comments,
            'resources': total_resources,
            'flea_items': total_flea_items
        })

    except Exception as e:
        return JsonResponse({"message": f"获取统计失败: {str(e)}"}, status=500)


@login_required
@require_GET
def admin_stats_finance_api(request):
    """管理员获取财务统计API"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)

    try:
        from accounts.models import Order, CoinTransaction
        
        # 商城订单统计
        total_revenue = Order.objects.filter(status='completed').aggregate(
            total=models.Sum('total_price')
        )['total'] or 0

        # 虚拟币流水：支出为负值，收入为正值
        coin_issued = CoinTransaction.objects.filter(amount__gt=0).aggregate(
            total=models.Sum('amount')
        )['total'] or 0
        coin_spent = CoinTransaction.objects.filter(amount__lt=0).aggregate(
            total=models.Sum('amount')
        )['total'] or 0

        return JsonResponse({
            'total_revenue': float(total_revenue),
            'coin_issued': float(coin_issued),
            'coin_spent': float(abs(coin_spent)),
            'coin_net': float(coin_issued + coin_spent),
        })

    except Exception as e:
        return JsonResponse({"message": f"获取统计失败: {str(e)}"}, status=500)


@login_required
@require_GET
def admin_stats_activity_api(request):
    """管理员获取活跃度统计API"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)

    try:
        today = timezone.now().date()
        week_ago = today - timedelta(days=7)

        daily_posts = []
        for i in range(7):
            date = week_ago + timedelta(days=i)
            count = Post.objects.filter(created_at__date=date).count()
            daily_posts.append({'date': date.isoformat(), 'count': count})

        return JsonResponse({
            'daily_posts': daily_posts
        })

    except Exception as e:
        return JsonResponse({"message": f"获取统计失败: {str(e)}"}, status=500)


@login_required
@require_GET
def admin_stats_export_api(request):
    """管理员导出统计数据API"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)

    try:
        return JsonResponse({"message": "统计导出功能待实现", "status": "pending"})

    except Exception as e:
        return JsonResponse({"message": f"导出失败: {str(e)}"}, status=500)


# ===============================
# 操作日志API
# ===============================

@login_required
@require_GET
def admin_operation_logs_api(request):
    """管理员获取操作日志列表API"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)

    try:
        page = int(request.GET.get('page', 1))
        operator_id = request.GET.get('operator')
        module = request.GET.get('module', '')
        action = request.GET.get('action', '')
        date_filter = request.GET.get('date', '')
        start_date = request.GET.get('start_date', '')
        end_date = request.GET.get('end_date', '')

        logs_query = OperationLog.objects.select_related('operator').all()

        if operator_id:
            logs_query = logs_query.filter(operator_id=operator_id)
        if module:
            logs_query = logs_query.filter(module=module)
        if action:
            logs_query = logs_query.filter(action__icontains=action)
        if date_filter:
            logs_query = logs_query.filter(created_at__date=date_filter)
        if start_date:
            logs_query = logs_query.filter(created_at__date__gte=start_date)
        if end_date:
            logs_query = logs_query.filter(created_at__date__lte=end_date)

        paginator = Paginator(logs_query.order_by('-created_at'), 50)
        logs_page = paginator.get_page(page)

        logs = []
        for log in logs_page:
            logs.append({
                'id': log.id,
                'operator_name': log.operator.username,
                'action_type': log.module,
                'action': log.get_action_display(),
                'description': log.description,
                'target_type': log.target_type,
                'target_id': log.target_id,
                'ip_address': log.ip_address or '-',
                'status': 'success',
                'created_at': log.created_at.isoformat(),
            })

        return JsonResponse({
            'logs': logs,
            'pagination': {
                'current_page': logs_page.number,
                'total_pages': paginator.num_pages,
                'has_previous': logs_page.has_previous(),
                'has_next': logs_page.has_next(),
                'total_count': paginator.count,
            }
        })

    except Exception as e:
        return JsonResponse({"message": f"获取日志失败: {str(e)}"}, status=500)


# ===============================
# 地图和商城集成API
# ===============================

@login_required
@require_GET
@login_required
@require_http_methods(["GET"])
def campus_map_api(request):
    """获取校园SVG地图API（返回JSON）"""
    from .models import CampusMap
    
    try:
        # 获取当前激活的地图
        campus_map = CampusMap.objects.filter(is_active=True).first()
        
        if campus_map and campus_map.svg_content:
            return JsonResponse({
                'success': True,
                'svg_content': campus_map.svg_content,
                'name': campus_map.name,
            })
        else:
            return JsonResponse({
                'success': False,
                'message': '暂无校园地图'
            })
    except Exception as e:
        return JsonResponse({
            'success': False,
            'message': str(e)
        }, status=500)




@login_required
@require_http_methods(["GET"])
def map_areas_list(request):
    """获取地图区域列表API"""
    from .models import SoilArea
    
    try:
        areas = SoilArea.objects.filter(is_active=True).select_related('planted_by', 'product')
        
        areas_data = []
        for area in areas:
            area_dict = {
                'id': area.id,
                'name': area.name,
                'location': area.location,
                'pos_x': float(area.pos_x) if area.pos_x else 50,
                'pos_y': float(area.pos_y) if area.pos_y else 50,
                'status': area.status,
                'price': area.price,
                'description': area.description,
                'area_size': float(area.area_size) if area.area_size else 0,
                'radius': area.radius,
            }
            
            # 添加种植者信息
            if area.planted_by:
                area_dict['planted_by'] = {
                    'id': area.planted_by.id,
                    'username': area.planted_by.username,
                }
                area_dict['planted_at'] = area.planted_at.isoformat() if area.planted_at else None
                area_dict['tree_name'] = area.tree_name
            
            # 添加商品信息
            if area.product:
                area_dict['product'] = {
                    'id': area.product.id,
                    'name': area.product.name,
                    'price': area.product.price,
                }
            
            areas_data.append(area_dict)
        
        return JsonResponse({'areas': areas_data})
    
    except Exception as e:
        return JsonResponse({'message': f'获取区域列表失败: {str(e)}'}, status=500)


@login_required
@require_http_methods(["POST"])
@csrf_exempt
def map_area_create(request):
    """创建地图区域API（管理员）"""
    from .models import SoilArea, Product, CampusMap
    
    # 权限检查
    if request.user.profile.role != 'admin':
        return JsonResponse({'message': '权限不足'}, status=403)
    
    try:
        data = json.loads(request.body)
        
        # 获取默认地图
        campus_map = CampusMap.objects.filter(is_active=True).first()
        
        # 创建区域
        area = SoilArea.objects.create(
            name=data.get('name'),
            location=data.get('location'),
            pos_x=data.get('pos_x'),
            pos_y=data.get('pos_y'),
            status=data.get('status', 'available'),
            price=data.get('price', 200),
            description=data.get('description', ''),
            area_size=data.get('area_size', 10),
            radius=data.get('radius', 30),
            product_type=data.get('product_type', 'planting_right'),  # 支持产品类型
            map=campus_map,
            created_by=request.user,
        )
        
        # 如果需要，自动创建商城商品
        if data.get('create_product', True):
            # 确定商品名称：优先使用location，其次name，最后使用默认名称
            product_name = area.location if area.location and area.location != '通过地图管理添加' else (
                area.name if area.name and area.name != '通过地图管理添加' else '土壤种植区域'
            )
            
            product = Product.objects.create(
                name=product_name,
                description=f"位置：{area.location}\n{area.description}",
                price=area.price,
                category='digital',
                stock=1,  # 每个区域只能卖一次
                status='active',
                created_by=request.user,
            )
            
            # 关联商品
            area.product = product
            area.save()
        
        return JsonResponse({
            'message': '区域创建成功',
            'area_id': area.id,
            'product_id': area.product.id if area.product else None,
        })
    
    except Exception as e:
        return JsonResponse({'message': f'创建区域失败: {str(e)}'}, status=500)


@login_required
@require_http_methods(["POST"])
@csrf_exempt
def map_area_update(request, area_id):
    """更新地图区域API（管理员）"""
    from .models import SoilArea
    
    # 权限检查
    if request.user.profile.role != 'admin':
        return JsonResponse({'message': '权限不足'}, status=403)
    
    try:
        area = SoilArea.objects.get(id=area_id)
        data = json.loads(request.body)
        
        # 更新字段
        if 'name' in data:
            area.name = data['name']
        if 'location' in data:
            area.location = data['location']
        if 'pos_x' in data:
            area.pos_x = data['pos_x']
        if 'pos_y' in data:
            area.pos_y = data['pos_y']
        if 'status' in data:
            area.status = data['status']
        if 'price' in data:
            area.price = data['price']
        if 'description' in data:
            area.description = data['description']
        if 'area_size' in data:
            area.area_size = data['area_size']
        if 'radius' in data:
            area.radius = data['radius']
        
        area.save()
        
        # 同步更新关联商品
        if area.product:
            area.product.price = area.price
            area.product.description = f"位置：{area.location}\n{area.description}"
            area.product.save()
        
        return JsonResponse({'message': '区域更新成功'})
    
    except SoilArea.DoesNotExist:
        return JsonResponse({'message': '区域不存在'}, status=404)
    except Exception as e:
        return JsonResponse({'message': f'更新区域失败: {str(e)}'}, status=500)


@login_required
@require_http_methods(["POST", "DELETE"])
@csrf_exempt
def map_area_delete(request, area_id):
    """删除地图区域API（管理员）"""
    from .models import SoilArea
    
    # 权限检查
    if request.user.profile.role != 'admin':
        return JsonResponse({'message': '权限不足'}, status=403)
    
    try:
        area = SoilArea.objects.get(id=area_id)
        
        # 管理员可以强制删除任何区域（包括已种植的）
        # 如果有种植者，先清除关联
        if area.planted_by:
            area.planted_by = None
        
        # 软删除
        area.is_active = False
        area.status = 'available'
        area.save()
        
        # 同时下架关联商品
        if area.product:
            area.product.status = 'inactive'
            area.product.save()
        
        return JsonResponse({'message': '区域删除成功'})
    
    except SoilArea.DoesNotExist:
        return JsonResponse({'message': '区域不存在'}, status=404)
    except Exception as e:
        return JsonResponse({'message': f'删除区域失败: {str(e)}'}, status=500)


@login_required
@require_GET
def get_soil_map_data(request):
    """獲取土壤地圖數據（增強版）"""
    try:
        # 獲取地圖配置
        campus_map = CampusMap.objects.filter(is_active=True).first()
        
        # 獲取所有活躍的土壤區域
        areas = SoilArea.objects.filter(is_active=True).order_by('id')
        
        areas_data = []
        for area in areas:
            # 檢查是否已種植
            is_planted = area.planted_by is not None
            
            # 獲取種植者信息
            planter_info = None
            if is_planted and area.planted_by:
                try:
                    planter_profile = area.planted_by.profile
                    planter_info = {
                        'username': area.planted_by.username,
                        'avatar': planter_profile.avatar.url if planter_profile.avatar else None
                    }
                except:
                    planter_info = {
                        'username': area.planted_by.username,
                        'avatar': None
                    }
            
            areas_data.append({
                'id': area.id,
                'name': area.name,
                'location': area.location,
                'area_size': float(area.area_size),
                'price': area.price,
                'status': area.status,
                'status_display': area.get_status_display(),
                'pos_x': float(area.pos_x) if area.pos_x else None,
                'pos_y': float(area.pos_y) if area.pos_y else None,
                'radius': area.radius if area.radius else 30,
                'planted': is_planted,
                'planter': planter_info,
                'tree_name': area.tree_name,
                'planted_at': area.planted_at.strftime('%Y-%m-%d %H:%M') if area.planted_at else None,
                'description': area.description if hasattr(area, 'description') else ''
            })
        
        # 統計信息
        total_areas = len(areas_data)
        available_areas = len([a for a in areas_data if not a['planted'] and a['status'] == 'available'])
        planted_areas = len([a for a in areas_data if a['planted']])
        reserved_areas = len([a for a in areas_data if a['status'] == 'reserved'])
        
        return JsonResponse({
            'map': {
                'name': campus_map.name if campus_map else '校園地圖',
                'image': campus_map.image.url if campus_map and campus_map.image else None,
                'width': campus_map.map_width if campus_map else 1000,
                'height': campus_map.map_height if campus_map else 800
            },
            'areas': areas_data,
            'stats': {
                'total': total_areas,
                'available': available_areas,
                'planted': planted_areas,
                'reserved': reserved_areas
            }
        })
    except Exception as e:
        print(f'獲取地圖數據失敗: {str(e)}')
        import traceback
        traceback.print_exc()
        return JsonResponse({'message': f'獲取地圖數據失敗: {str(e)}'}, status=500)



# ========== 管理员统计API ==========

@login_required
@require_GET
def get_admin_stats(request):
    """获取管理员面板统计数据"""
    if not request.user.is_staff:
        return JsonResponse({'message': '权限不足'}, status=403)
    
    try:
        return JsonResponse({
            'success': True,
            'data': {
                'users': {
                    'total': User.objects.count(),
                    'students': Profile.objects.filter(role='student').count(),
                    'teachers': Profile.objects.filter(role='teacher').count(),
                    'admins': Profile.objects.filter(role='admin').count()
                },
                'content': {
                    'total_posts': Post.objects.count(),
                    'pending_posts': Post.objects.filter(status='pending').count(),
                    'total_comments': Comment.objects.count(),
                    'total_answers': Answer.objects.count()
                },
                'flea_market': {
                    'total_items': FleaMarketItem.objects.count(),
                    'active_items': FleaMarketItem.objects.filter(status='active').count(),
                    'total_orders': FleaMarketOrder.objects.count(),
                    'total_amount': float(FleaMarketOrder.objects.filter(status='completed').aggregate(total=Sum('agreed_price'))['total'] or 0)
                },
                'resources': {
                    'total': LearningResource.objects.count(),
                    'pending': LearningResource.objects.filter(status='pending').count(),
                    'approved': LearningResource.objects.filter(status='approved').count(),
                    'total_downloads': LearningResource.objects.aggregate(total=Sum('downloads'))['total'] or 0
                },
                'lost_found': {
                    'total_lost': LostFound.objects.filter(type='lost').count(),
                    'total_found': LostFound.objects.filter(type='found').count(),
                    'total_resolved': LostFound.objects.filter(status='resolved').count(),
                    'total_active': LostFound.objects.filter(status='active').count()
                },
                'qa': {
                    'total_questions': Post.objects.filter(section='qa').count(),
                    'total_answers': Answer.objects.count(),
                    'unsolved': Post.objects.filter(section='qa', answers__is_accepted=False).distinct().count(),
                    'solved': Post.objects.filter(section='qa', answers__is_accepted=True).distinct().count()
                },
                'coins': {
                    'total_issued': CoinTransaction.objects.filter(amount__gt=0).aggregate(total=Sum('amount'))['total'] or 0,
                    'total_spent': abs(CoinTransaction.objects.filter(amount__lt=0).aggregate(total=Sum('amount'))['total'] or 0)
                },
                'violations': {
                    'total_reports': ViolationReport.objects.count(),
                    'pending': ViolationReport.objects.filter(status='pending').count(),
                    'resolved': ViolationReport.objects.filter(status='resolved').count()
                },
                'feed': {
                    'total_posts': Post.objects.filter(section='dynamic').count(),
                    'total_comments': Comment.objects.filter(post__section='dynamic').count(),
                    'total_likes': Post.objects.filter(section='dynamic').aggregate(total=Sum('likes'))['total'] or 0
                }
            }
        })
    except Exception as e:
        print(f'统计API错误: {str(e)}')
        import traceback
        traceback.print_exc()
        return JsonResponse({'success': False, 'message': str(e)}, status=500)



# ===============================
# 院系和课程管理API
# ===============================

@login_required
@csrf_exempt
@require_http_methods(["GET", "POST"])
def admin_resource_departments_api(request):
    """院系管理API"""
    if not request.user.is_staff:
        return JsonResponse({'success': False, 'error': '权限不足'}, status=403)

    from django.db.models import Count

    if request.method == "GET":
        try:
            departments = Department.objects.annotate(
                course_count=Count('courses')
            ).values('id', 'name', 'code', 'description', 'course_count')
            return JsonResponse({'success': True, 'departments': list(departments)})
        except Exception as e:
            return JsonResponse({'success': False, 'error': str(e)}, status=500)

    elif request.method == "POST":
        try:
            data = json.loads(request.body)
            name = data.get('name', '').strip()
            if not name:
                return JsonResponse({'success': False, 'error': '院系名称不能为空'}, status=400)

            if Department.objects.filter(name=name).exists():
                return JsonResponse({'success': False, 'error': '该院系已存在'}, status=400)

            department = Department.objects.create(
                name=name,
                code=data.get('code', ''),
                description=data.get('description', '')
            )
            return JsonResponse({'success': True, 'message': '院系创建成功',
                                 'department': {'id': department.id, 'name': department.name}})
        except Exception as e:
            return JsonResponse({'success': False, 'error': str(e)}, status=500)


@login_required
@csrf_exempt
@require_http_methods(["GET", "PUT", "DELETE"])
def admin_resource_department_detail_api(request, dept_id):
    """院系详情API"""
    if not request.user.is_staff:
        return JsonResponse({'success': False, 'error': '权限不足'}, status=403)

    try:
        department = Department.objects.get(id=dept_id)
    except Department.DoesNotExist:
        return JsonResponse({'success': False, 'error': '院系不存在'}, status=404)

    if request.method == "GET":
        return JsonResponse({
            'success': True,
            'id': department.id,
            'name': department.name,
            'code': department.code,
            'description': department.description
        })

    elif request.method == "PUT":
        try:
            data = json.loads(request.body)
            name = data.get('name', '').strip() or department.name
            if Department.objects.filter(name=name).exclude(id=dept_id).exists():
                return JsonResponse({'success': False, 'error': '该院系名称已存在'}, status=400)
            department.name = name
            department.code = data.get('code', department.code)
            department.description = data.get('description', department.description)
            department.save()
            return JsonResponse({'success': True, 'message': '院系更新成功'})
        except Exception as e:
            return JsonResponse({'success': False, 'error': str(e)}, status=500)

    elif request.method == "DELETE":
        try:
            course_count = Course.objects.filter(department=department).count()
            if course_count > 0:
                return JsonResponse(
                    {'success': False, 'error': f'该院系下还有{course_count}门课程，无法删除'},
                    status=400
                )
            department.delete()
            return JsonResponse({'success': True, 'message': '院系删除成功'})
        except Exception as e:
            return JsonResponse({'success': False, 'error': str(e)}, status=500)


@login_required
@csrf_exempt
@require_http_methods(["GET", "POST"])
def admin_resource_courses_api(request):
    """课程管理API"""
    if not request.user.is_staff:
        return JsonResponse({'success': False, 'error': '权限不足'}, status=403)

    from django.db.models import Count

    if request.method == "GET":
        try:
            courses = Course.objects.select_related('department').annotate(
                resource_count=Count('learning_resources')
            ).values('id', 'name', 'code', 'credits', 'description',
                     'department_id', 'department__name', 'resource_count')

            courses_list = [{
                'id': c['id'],
                'name': c['name'],
                'code': c['code'],
                'credit': float(c['credits']) if c['credits'] else 0.0,
                'description': c['description'],
                'department_id': c['department_id'],
                'department_name': c['department__name'],
                'resource_count': c['resource_count']
            } for c in courses]

            return JsonResponse({'success': True, 'courses': courses_list})
        except Exception as e:
            return JsonResponse({'success': False, 'error': str(e)}, status=500)

    elif request.method == "POST":
        try:
            data = json.loads(request.body)
            name = data.get('name', '').strip()
            department_id = data.get('department_id')

            if not name or not department_id:
                return JsonResponse({'success': False, 'error': '课程名称和院系不能为空'}, status=400)

            try:
                department = Department.objects.get(id=department_id)
            except Department.DoesNotExist:
                return JsonResponse({'success': False, 'error': '所选院系不存在'}, status=400)

            if Course.objects.filter(name=name, department=department).exists():
                return JsonResponse({'success': False, 'error': '该课程已存在'}, status=400)

            credits_value = data.get('credit') or data.get('credits') or 0.0
            try:
                credits_value = float(credits_value)
            except (ValueError, TypeError):
                credits_value = 0.0

            course = Course.objects.create(
                name=name,
                department=department,
                code=data.get('code', ''),
                credits=credits_value,
                description=data.get('description', '')
            )
            return JsonResponse({'success': True, 'message': '课程创建成功',
                                 'course': {'id': course.id, 'name': course.name}})
        except Exception as e:
            return JsonResponse({'success': False, 'error': str(e)}, status=500)


@login_required
@csrf_exempt
@require_http_methods(["GET", "PUT", "DELETE"])
def admin_resource_course_detail_api(request, course_id):
    """课程详情API"""
    if not request.user.is_staff:
        return JsonResponse({'success': False, 'error': '权限不足'}, status=403)

    try:
        course = Course.objects.select_related('department').get(id=course_id)
    except Course.DoesNotExist:
        return JsonResponse({'success': False, 'error': '课程不存在'}, status=404)

    if request.method == "GET":
        return JsonResponse({
            'success': True,
            'id': course.id,
            'name': course.name,
            'code': course.code,
            'credit': float(course.credits) if course.credits else 0.0,
            'description': course.description,
            'department_id': course.department.id,
            'department_name': course.department.name
        })

    elif request.method == "PUT":
        try:
            data = json.loads(request.body)
            name = data.get('name', '').strip() or course.name
            department_id = data.get('department_id', course.department_id)

            try:
                department = Department.objects.get(id=department_id)
            except Department.DoesNotExist:
                return JsonResponse({'success': False, 'error': '所选院系不存在'}, status=400)

            if Course.objects.filter(name=name, department=department).exclude(id=course_id).exists():
                return JsonResponse({'success': False, 'error': '该课程名称在该院系下已存在'}, status=400)

            course.name = name
            course.department = department
            course.code = data.get('code', course.code)
            if 'credit' in data or 'credits' in data:
                raw = data.get('credit') or data.get('credits')
                try:
                    course.credits = float(raw) if raw else 0.0
                except (ValueError, TypeError):
                    course.credits = 0.0
            course.description = data.get('description', course.description)
            course.save()
            return JsonResponse({'success': True, 'message': '课程更新成功'})
        except Exception as e:
            return JsonResponse({'success': False, 'error': str(e)}, status=500)

    elif request.method == "DELETE":
        try:
            resource_count = LearningResource.objects.filter(course=course).count()
            if resource_count > 0:
                return JsonResponse(
                    {'success': False, 'error': f'该课程下还有{resource_count}个学习资源，无法删除'},
                    status=400
                )
            course.delete()
            return JsonResponse({'success': True, 'message': '课程删除成功'})
        except Exception as e:
            return JsonResponse({'success': False, 'error': str(e)}, status=500)




# 学生端校园地图视图
@login_required
def student_campus_map_view(request):
    """学生端校园地图页面"""
    return render(request, 'student_campus_map.html')


# ===============================
# 地图配置管理API
# ===============================

@login_required
@require_http_methods(["GET"])
def campus_maps_list(request):
    """获取所有地图配置"""
    try:
        from .models import CampusMap
        maps = CampusMap.objects.all().order_by('-is_active', '-created_at')
        
        maps_data = []
        for m in maps:
            maps_data.append({
                'id': m.id,
                'name': m.name,
                'center_lat': float(m.center_lat),
                'center_lng': float(m.center_lng),
                'zoom_level': m.zoom_level,
                'description': m.description,
                'is_active': m.is_active,
                'created_at': m.created_at.isoformat() if m.created_at else None,
                'updated_at': m.updated_at.isoformat() if m.updated_at else None
            })
        
        return JsonResponse({'success': True, 'maps': maps_data})
    except Exception as e:
        return JsonResponse({'success': False, 'error': str(e)}, status=500)


@login_required
@require_http_methods(["GET"])
def campus_map_detail(request, map_id):
    """获取单个地图配置详情"""
    try:
        from .models import CampusMap
        campus_map = CampusMap.objects.get(id=map_id)
        
        return JsonResponse({
            'id': campus_map.id,
            'name': campus_map.name,
            'center_lat': float(campus_map.center_lat),
            'center_lng': float(campus_map.center_lng),
            'zoom_level': campus_map.zoom_level,
            'description': campus_map.description,
            'is_active': campus_map.is_active,
            'created_at': campus_map.created_at.isoformat() if campus_map.created_at else None
        })
    except CampusMap.DoesNotExist:
        return JsonResponse({'success': False, 'error': '地图不存在'}, status=404)
    except Exception as e:
        return JsonResponse({'success': False, 'error': str(e)}, status=500)


@login_required
@require_http_methods(["POST"])
def campus_map_create_or_update(request):
    """创建或更新地图配置"""
    try:
        from .models import CampusMap
        data = json.loads(request.body)
        
        map_id = data.get('id')
        name = data.get('name', '').strip()
        center_lat = data.get('center_lat')
        center_lng = data.get('center_lng')
        zoom_level = data.get('zoom_level', 16)
        description = data.get('description', '').strip()
        
        if not name:
            return JsonResponse({'success': False, 'message': '地图名称不能为空'}, status=400)
        
        if map_id:
            # 更新现有地图
            campus_map = CampusMap.objects.get(id=map_id)
            campus_map.name = name
            campus_map.center_lat = center_lat
            campus_map.center_lng = center_lng
            campus_map.zoom_level = zoom_level
            campus_map.description = description
            campus_map.save()
            message = '地图配置更新成功'
        else:
            # 创建新地图
            campus_map = CampusMap.objects.create(
                name=name,
                center_lat=center_lat,
                center_lng=center_lng,
                zoom_level=zoom_level,
                description=description,
                is_active=True
            )
            message = '地图配置创建成功'
        
        return JsonResponse({
            'success': True,
            'message': message,
            'map': {
                'id': campus_map.id,
                'name': campus_map.name,
                'center_lat': float(campus_map.center_lat),
                'center_lng': float(campus_map.center_lng),
                'zoom_level': campus_map.zoom_level
            }
        })
    except CampusMap.DoesNotExist:
        return JsonResponse({'success': False, 'message': '地图不存在'}, status=404)
    except Exception as e:
        return JsonResponse({'success': False, 'message': f'操作失败: {str(e)}'}, status=500)


@login_required
@require_http_methods(["POST"])
def campus_map_toggle_status(request, map_id):
    """切换地图启用状态"""
    try:
        from .models import CampusMap
        campus_map = CampusMap.objects.get(id=map_id)
        campus_map.is_active = not campus_map.is_active
        campus_map.save()
        
        status_text = '启用' if campus_map.is_active else '禁用'
        return JsonResponse({
            'success': True,
            'message': f'地图已{status_text}',
            'is_active': campus_map.is_active
        })
    except CampusMap.DoesNotExist:
        return JsonResponse({'success': False, 'message': '地图不存在'}, status=404)
    except Exception as e:
        return JsonResponse({'success': False, 'message': f'操作失败: {str(e)}'}, status=500)


@login_required
@require_http_methods(["DELETE"])
def campus_map_delete(request, map_id):
    """删除地图配置"""
    try:
        from .models import CampusMap
        campus_map = CampusMap.objects.get(id=map_id)
        
        # 删除关联的建筑物和土壤区域
        campus_map.buildings.all().delete()
        campus_map.areas.all().delete()
        
        campus_map.delete()
        
        return JsonResponse({'success': True, 'message': '地图配置已删除'})
    except CampusMap.DoesNotExist:
        return JsonResponse({'success': False, 'message': '地图不存在'}, status=404)
    except Exception as e:
        return JsonResponse({'success': False, 'message': f'删除失败: {str(e)}'}, status=500)


# ===============================
# 绿植故事管理API
# ===============================

@login_required
@require_GET
def admin_plant_stories_api(request):
    """管理员获取绿植故事列表"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)

    try:
        import json
        from .models import Profile, PlantStoryReport, SoilArea, PlantStoryLike, PlantStoryFavorite

        page = int(request.GET.get('page', 1))
        page_size = int(request.GET.get('page_size', 20))

        def plant_is_shared(plant_obj):
            """检查绿植是否已分享"""
            for key in ("is_shared", "shared", "shared_to_public"):
                if key in plant_obj:
                    val = plant_obj.get(key)
                    if isinstance(val, bool) and val:
                        return True
                    if isinstance(val, str) and val.strip().lower() in ("1", "true", "yes", "y"):
                        return True
                    if isinstance(val, int) and val != 0:
                        return True
            return False

        stories = []

        # 首先从 SoilArea 模型获取已分享的故事（与学生端绿色商城保持一致）
        try:
            shared_areas = SoilArea.objects.filter(
                is_active=True,
                status='planted',
                is_shared=True
            ).select_related('planted_by', 'planted_by__profile')

            for area in shared_areas:
                story_text = (area.story_content or "").strip()
                if story_text:
                    user = area.planted_by
                    story_id = f"soil_{area.id}"

                    if user and hasattr(user, 'profile'):
                        profile = user.profile
                        soil_plant_id = f"soil_{area.id}"

                        try:
                            likes_count = PlantStoryLike.objects.filter(owner=user, plant_id=soil_plant_id).count()
                        except Exception:
                            likes_count = 0

                        try:
                            story_images = json.loads(area.story_images) if area.story_images else []
                        except:
                            story_images = []

                        stories.append({
                            'id': story_id,
                            'plant_id': story_id,
                            'owner_id': user.id,
                            'owner_username': user.get_full_name() or user.username,
                            'plant_name': area.tree_name or area.name or "未命名区域",
                            'story_title': area.tree_name or area.name or "未命名区域",
                            'story_content': story_text,
                            'story_images': story_images,
                            'likes': likes_count,
                            'created_at': area.planted_at.strftime('%Y-%m-%d') if area.planted_at else '',
                            'updated_at': area.planted_at.strftime('%Y-%m-%d') if area.planted_at else '',
                            'is_shared': True,
                            'is_soil_area': True
                        })
        except Exception as e:
            print(f"处理 SoilArea 故事数据时出错: {str(e)}")

        # 然后从 profile.owned_plants JSON 获取故事
        profiles = Profile.objects.select_related('user').exclude(
            owned_plants='[]'
        ).exclude(owned_plants='')

        for profile in profiles:
            try:
                plants = json.loads(profile.owned_plants)
                for plant in plants:
                    story_text = (plant.get('story') or plant.get('story_content') or '').strip()
                    if plant_is_shared(plant) and story_text:
                        plant_id_str = str(plant.get('id'))

                        try:
                            likes_count = PlantStoryLike.objects.filter(owner=profile.user, plant_id=plant_id_str).count()
                        except Exception:
                            likes_count = len(plant.get('liked_by', []))

                        stories.append({
                            'id': plant.get('id'),
                            'plant_id': plant.get('id'),
                            'owner_id': profile.user.id,
                            'owner_username': profile.user.username,
                            'plant_name': plant.get('name', '未命名'),
                            'story_title': plant.get('story_title', '') or plant.get('name', '未命名'),
                            'story_content': story_text,
                            'story_images': plant.get('story_images', []),
                            'likes': likes_count,
                            'created_at': plant.get('planted_at', '') or plant.get('plant_date', ''),
                            'updated_at': plant.get('story_updated_at', '') or plant.get('planted_at', ''),
                            'is_shared': True,
                            'is_soil_area': False
                        })
            except Exception as e:
                print(f"处理用户 {profile.user.username} 的绿植数据时出错: {str(e)}")
                continue

        stories.sort(key=lambda x: x.get('updated_at', ''), reverse=True)

        paginator = Paginator(stories, page_size)
        page_obj = paginator.get_page(page)
        paginated_stories = list(page_obj)

        return JsonResponse({
            'success': True,
            'stories': paginated_stories,
            'total_count': paginator.count,
            'pagination': {
                'current_page': page_obj.number,
                'total_pages': paginator.num_pages,
                'has_previous': page_obj.has_previous(),
                'has_next': page_obj.has_next(),
                'total_count': paginator.count
            },
            'pending_reports_count': PlantStoryReport.objects.filter(status='pending').count(),
        })

    except Exception as e:
        return JsonResponse({'success': False, 'message': f'获取故事列表失败: {str(e)}'}, status=500)


@login_required
@require_GET
def admin_plant_story_detail_api(request, owner_id, plant_id):
    """管理员获取绿植故事详情"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)
    
    try:
        from .models import Profile, PlantStoryComment, PlantStoryLike, SoilArea
        import json
        
        if plant_id.startswith('soil_'):
            try:
                soil_id = int(plant_id.replace('soil_', ''))
                soil = SoilArea.objects.select_related('planted_by').get(id=soil_id)
                owner = soil.planted_by
                
                if not owner:
                    return JsonResponse({'success': False, 'message': '故事未绑定用户'}, status=404)
                
                soil_plant_id = f"soil_{soil_id}"
                
                comments = PlantStoryComment.objects.filter(
                    owner=owner,
                    plant_id=soil_plant_id
                ).order_by('-created_at')
                
                comments_list = [{
                    'id': c.id,
                    'user': c.user.username,
                    'content': c.content,
                    'created_at': c.created_at.isoformat()
                } for c in comments]
                
                likes_count = PlantStoryLike.objects.filter(
                    owner=owner,
                    plant_id=soil_plant_id
                ).count()
                
                try:
                    story_images = json.loads(soil.story_images) if soil.story_images else []
                except:
                    story_images = []
                
                return JsonResponse({
                    'success': True,
                    'story': {
                        'plant_id': soil_plant_id,
                        'owner_id': owner.id,
                        'owner_username': owner.get_full_name() or owner.username,
                        'plant_name': soil.tree_name or soil.name or "未命名区域",
                        'story_title': soil.tree_name or soil.name or "未命名区域",
                        'story_content': soil.story_content or '',
                        'story_images': story_images,
                        'likes': likes_count,
                        'comments': comments_list,
                        'created_at': soil.planted_at.strftime('%Y-%m-%d') if soil.planted_at else '',
                        'updated_at': soil.planted_at.strftime('%Y-%m-%d') if soil.planted_at else '',
                        'is_soil_area': True
                    }
                })
            except SoilArea.DoesNotExist:
                return JsonResponse({'success': False, 'message': 'SoilArea故事不存在'}, status=404)
        
        owner = User.objects.get(id=owner_id)
        profile = owner.profile
        plants = json.loads(profile.owned_plants)
        
        plant = None
        for p in plants:
            if p.get('id') == plant_id:
                plant = p
                break
        
        if not plant:
            return JsonResponse({'success': False, 'message': '故事不存在'}, status=404)
        
        comments = PlantStoryComment.objects.filter(
            owner_id=owner_id,
            plant_id=plant_id
        ).order_by('-created_at')
        
        comments_list = [{
            'id': c.id,
            'user': c.user.username,
            'content': c.content,
            'created_at': c.created_at.isoformat()
        } for c in comments]
        
        likes_count = PlantStoryLike.objects.filter(
            owner_id=owner_id,
            plant_id=plant_id
        ).count()
        
        return JsonResponse({
            'success': True,
            'story': {
                'plant_id': plant.get('id'),
                'owner_id': owner_id,
                'owner_username': owner.username,
                'plant_name': plant.get('name', '未命名'),
                'story_title': plant.get('story_title', ''),
                'story_content': plant.get('story_content', ''),
                'story_images': plant.get('story_images', []),
                'likes': likes_count,
                'comments': comments_list,
                'created_at': plant.get('planted_at', ''),
                'updated_at': plant.get('story_updated_at', ''),
                'is_soil_area': False
            }
        })
    
    except User.DoesNotExist:
        return JsonResponse({'success': False, 'message': '用户不存在'}, status=404)
    except Exception as e:
        return JsonResponse({'success': False, 'message': f'获取故事详情失败: {str(e)}'}, status=500)


@login_required
@require_POST
def admin_plant_story_delete_api(request, owner_id, plant_id):
    """管理员删除绿植故事"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)
    
    try:
        from .models import Profile, SoilArea
        import json
        
        if plant_id.startswith('soil_'):
            try:
                soil_id = int(plant_id.replace('soil_', ''))
                soil = SoilArea.objects.get(id=soil_id, planted_by_id=owner_id)
                soil.story_content = ''
                soil.story_images = '[]'
                soil.save()
                
                log_admin_operation(
                    request.user, 'plant', 'delete',
                    f"删除土壤区域故事 (ID: {soil_id})",
                    'plant_story', plant_id, request
                )
                
                return JsonResponse({'success': True, 'message': 'SoilArea故事已删除'})
            except SoilArea.DoesNotExist:
                return JsonResponse({'success': False, 'message': 'SoilArea故事不存在'}, status=404)
        
        owner = User.objects.get(id=owner_id)
        profile = owner.profile
        plants = json.loads(profile.owned_plants)
        
        updated = False
        for plant in plants:
            if plant.get('id') == plant_id:
                plant['story_title'] = ''
                plant['story_content'] = ''
                plant['story_images'] = []
                updated = True
                break
        
        if updated:
            profile.owned_plants = json.dumps(plants)
            profile.save()
            
            log_admin_operation(
                request.user, 'plant', 'delete',
                f"删除用户 {owner.username} 的绿植故事",
                'plant_story', plant_id, request
            )
            
            return JsonResponse({'success': True, 'message': '故事已删除'})
        else:
            return JsonResponse({'success': False, 'message': '故事不存在'}, status=404)
    
    except User.DoesNotExist:
        return JsonResponse({'success': False, 'message': '用户不存在'}, status=404)
    except Exception as e:
        return JsonResponse({'success': False, 'message': f'删除失败: {str(e)}'}, status=500)


@login_required
@require_GET
@never_cache
def admin_plant_story_reports_api(request):
    """管理员获取绿植故事举报列表"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)
    
    try:
        from .models import PlantStoryReport, Profile
        
        status_filter = request.GET.get('status', 'pending')
        
        if status_filter == 'all':
            qs = PlantStoryReport.objects.all()
        else:
            qs = PlantStoryReport.objects.filter(status=status_filter)
        
        reports = list(
            qs.select_related('reporter', 'story_owner', 'handled_by').order_by('-created_at')
        )
        
        owner_ids = {r.story_owner_id for r in reports}
        plants_by_owner = {}
        for prof in Profile.objects.filter(user_id__in=owner_ids):
            try:
                plants_by_owner[prof.user_id] = json.loads(prof.owned_plants or '[]')
            except Exception:
                plants_by_owner[prof.user_id] = []
        
        def story_title_for(owner_id, plant_id):
            for pl in plants_by_owner.get(owner_id, []):
                if str(pl.get('id')) == str(plant_id):
                    return pl.get('story_title') or pl.get('name', '未命名')
            return '（绿植或故事已不存在）'
        
        pending_total = PlantStoryReport.objects.filter(status='pending').count()
        
        reports_list = []
        for r in reports:
            reports_list.append({
                'id': r.id,
                'reporter': r.reporter.username,
                'reporter_username': r.reporter.username,
                'story_owner': r.story_owner.username,
                'plant_id': r.plant_id,
                'story_title': story_title_for(r.story_owner_id, r.plant_id),
                'reason': r.reason,
                'reason_display': r.get_reason_display(),
                'description': r.description,
                'status': r.status,
                'status_display': r.get_status_display(),
                'admin_note': r.admin_note,
                'handled_by': r.handled_by.username if r.handled_by else None,
                'created_at': r.created_at.isoformat(),
                'handled_at': r.handled_at.isoformat() if r.handled_at else None
            })
        
        return JsonResponse({
            'success': True,
            'reports': reports_list,
            'total_count': len(reports_list),
            'pending_total': pending_total,
        })
    
    except Exception as e:
        return JsonResponse({'success': False, 'message': f'获取举报列表失败: {str(e)}'}, status=500)


@login_required
@require_POST
def admin_plant_story_report_handle_api(request, report_id):
    """管理员处理绿植故事举报"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)
    
    try:
        from .models import PlantStoryReport
        from django.utils import timezone
        
        data = json.loads(request.body)
        action = data.get('action')  # 'approve' 或 'dismiss'
        admin_note = data.get('admin_note', '')
        
        report = PlantStoryReport.objects.get(id=report_id)
        
        if action == 'approve':
            # 批准举报，删除故事
            admin_plant_story_delete_api(request, report.story_owner.id, report.plant_id)
            report.status = 'action_taken'
        elif action == 'dismiss':
            # 驳回举报
            report.status = 'dismissed'
        else:
            return JsonResponse({'success': False, 'message': '无效的操作'}, status=400)
        
        report.admin_note = admin_note
        report.handled_by = request.user
        report.handled_at = timezone.now()
        report.save()
        
        # 记录操作日志
        log_admin_operation(
            request.user, 'plant', action,
            f"处理绿植故事举报 #{report_id}",
            'plant_story_report', report_id, request
        )
        
        return JsonResponse({'success': True, 'message': '举报已处理'})
    
    except PlantStoryReport.DoesNotExist:
        return JsonResponse({'success': False, 'message': '举报不存在'}, status=404)
    except Exception as e:
        return JsonResponse({'success': False, 'message': f'处理失败: {str(e)}'}, status=500)


@login_required
@require_GET
def admin_plant_story_stats_api(request):
    """管理员获取绿植故事统计"""
    if not request.user.is_staff:
        return JsonResponse({"message": "权限不足"}, status=403)
    
    try:
        from .models import Profile, PlantStoryReport, PlantStoryLike, PlantStoryComment
        import json
        
        # 统计故事总数
        total_stories = 0
        profiles = Profile.objects.exclude(owned_plants='[]').exclude(owned_plants='')
        for profile in profiles:
            try:
                plants = json.loads(profile.owned_plants)
                for plant in plants:
                    if plant.get('story_title') or plant.get('story_content'):
                        total_stories += 1
            except:
                continue
        
        # 统计举报
        total_reports = PlantStoryReport.objects.count()
        pending_reports = PlantStoryReport.objects.filter(status='pending').count()
        
        # 统计互动
        total_likes = PlantStoryLike.objects.count()
        total_comments = PlantStoryComment.objects.count()
        
        return JsonResponse({
            'success': True,
            'stats': {
                'total_stories': total_stories,
                'total_reports': total_reports,
                'pending_reports': pending_reports,
                'total_likes': total_likes,
                'total_comments': total_comments
            }
        })
    
    except Exception as e:
        return JsonResponse({'success': False, 'message': f'获取统计失败: {str(e)}'}, status=500)


# ==================== 每日签到API ====================

@csrf_exempt
@login_required
@require_GET
def checkin_status_api(request):
    """获取签到状态"""
    import logging
    logger = logging.getLogger(__name__)
    try:
        profile = request.user.profile
        # 使用本地日期而不是 UTC 日期
        today = timezone.localdate()
        
        # 检查今天是否已签到
        checked_in_today = profile.last_checkin_date == today if profile.last_checkin_date else False
        
        logger.info(f"签到状态检查 - 用户: {request.user.username}, 今天: {today}, 上次签到: {profile.last_checkin_date}, 已签到: {checked_in_today}")
        
        # 仅保存 last_checkin_date 时无法还原完整连续天数；仅作展示用（且原 while 逻辑会死循环）
        consecutive_days = 0
        if profile.last_checkin_date:
            if profile.last_checkin_date == today:
                consecutive_days = 1
            elif profile.last_checkin_date == today - timedelta(days=1):
                consecutive_days = 1
        
        return JsonResponse({
            'success': True,
            'checked_in_today': checked_in_today,
            'consecutive_days': consecutive_days,
            'last_checkin_date': profile.last_checkin_date.isoformat() if profile.last_checkin_date else None,
            'total_coins': profile.coin
        })
    except Exception as e:
        logger.error(f"签到状态获取失败: {str(e)}")
        return JsonResponse({'success': False, 'message': f'获取签到状态失败: {str(e)}'}, status=500)


@csrf_exempt
@login_required
@require_POST
def daily_checkin_api(request):
    """每日签到"""
    import logging
    logger = logging.getLogger(__name__)
    try:
        profile = request.user.profile
        # 使用本地日期而不是 UTC 日期
        today = timezone.localdate()
        
        logger.info(f"签到请求 - 用户: {request.user.username}, 今天: {today}, 上次签到: {profile.last_checkin_date}")
        
        # 检查今天是否已签到
        if profile.last_checkin_date == today:
            logger.info(f"签到失败 - 今日已签到")
            return JsonResponse({
                'success': False,
                'message': '今日已签到，请明天再来！'
            }, status=400)
        
        # 签到奖励：与系统设置一致（默认与「每日登录奖励」同源，连续奖励可单独配置）
        checkin_base = SystemSettings.get_int(
            'daily_checkin_reward',
            SystemSettings.get_int('daily_login_reward', 10),
        )
        streak_bonus = SystemSettings.get_int('daily_checkin_streak_bonus', 0)
        reward = max(0, checkin_base)
        if profile.last_checkin_date:
            yesterday = today - timedelta(days=1)
            if profile.last_checkin_date == yesterday:
                reward += max(0, streak_bonus)

        # 更新签到信息
        profile.last_checkin_date = today
        profile.coin += reward
        profile.active_today += 1  # 签到也增加今日活跃
        profile.save()

        return JsonResponse({
            'success': True,
            'message': f'签到成功！获得 {reward} 金币',
            'coins_earned': reward,
            'total_coins': profile.coin,
            'coin': profile.coin,
        })
    except Exception as e:
        return JsonResponse({'success': False, 'message': f'签到失败: {str(e)}'}, status=500)