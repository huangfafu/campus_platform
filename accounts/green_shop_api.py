"""
绿色商城API视图
支持土壤区域的查询、购买和故事编辑
支持建筑物和地图的管理（管理员）
"""
from django.http import JsonResponse
from django.views.decorators.http import require_http_methods
from django.views.decorators.csrf import csrf_exempt
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404
from django.utils import timezone
from accounts.models import SoilArea, CampusMap, Order, Profile, CampusBuilding, SystemSettings
import json


@require_http_methods(["GET"])
def soil_areas_list(request):
    """获取所有土壤区域列表（学生端）"""
    areas = SoilArea.objects.filter(is_active=True).select_related('map', 'planted_by')
    
    areas_data = []
    for area in areas:
        # 将 pos_x/pos_y 转换为 latitude/longitude
        latitude = None
        longitude = None
        if area.pos_x is not None and area.pos_y is not None:
            longitude = 119.2097 + (float(area.pos_x) - 50) * 0.0001
            latitude = 26.0614 + (50 - float(area.pos_y)) * 0.0001
        
        areas_data.append({
            'id': area.id,
            'name': area.name,
            'location': area.location,
            'area_size': float(area.area_size),
            'status': area.status,
            'price': area.price,
            'description': area.description,
            'product_type': area.product_type,
            'pos_x': float(area.pos_x) if area.pos_x else None,
            'pos_y': float(area.pos_y) if area.pos_y else None,
            'latitude': latitude,  # 添加地理坐标
            'longitude': longitude,  # 添加地理坐标
            'radius': area.radius,
            'tree_name': area.tree_name,
            'tree_species': area.tree_species,
            'original_tree_name': area.original_tree_name,
            'planted_by': area.planted_by.id if area.planted_by else None,
            'planted_by_name': area.planted_by.username if area.planted_by else None,
            'planted_at': area.planted_at.isoformat() if area.planted_at else None,
            'story_title': area.story_title,
            'story_content': area.story_content,
            'story_images': json.loads(area.story_images) if area.story_images else [],
            'story_updated_at': area.story_updated_at.isoformat() if area.story_updated_at else None,
            'map_id': area.map.id if area.map else None,
            'map_image': area.map.image.url if area.map and area.map.image else None,
        })
    
    return JsonResponse({
        'success': True,
        'areas': areas_data,
        'total': len(areas_data)
    })


@require_http_methods(["GET"])
def soil_area_detail(request, area_id):
    """获取单个土壤区域详情"""
    area = get_object_or_404(SoilArea, id=area_id, is_active=True)
    
    return JsonResponse({
        'success': True,
        'area': {
            'id': area.id,
            'name': area.name,
            'location': area.location,
            'area_size': float(area.area_size),
            'status': area.status,
            'price': area.price,
            'description': area.description,
            'product_type': area.product_type,
            'pos_x': float(area.pos_x) if area.pos_x else None,
            'pos_y': float(area.pos_y) if area.pos_y else None,
            'tree_name': area.tree_name,
            'tree_species': area.tree_species,
            'original_tree_name': area.original_tree_name,
            'planted_by': area.planted_by.id if area.planted_by else None,
            'planted_by_name': area.planted_by.username if area.planted_by else None,
            'story_title': area.story_title,
            'story_content': area.story_content,
            'story_images': json.loads(area.story_images) if area.story_images else [],
        }
    })


@login_required
@require_http_methods(["POST"])
def purchase_soil_area(request, area_id):
    """购买土壤区域"""
    area = get_object_or_404(SoilArea, id=area_id, is_active=True)
    
    # 检查是否已售出
    if area.status != 'available':
        return JsonResponse({'success': False, 'error': '该区域已被购买'}, status=400)
    
    # 检查用户虚拟币余额
    profile = request.user.profile
    if profile.coin < area.price:
        return JsonResponse({'success': False, 'error': '虚拟币余额不足'}, status=400)
    
    # 扣除虚拟币
    profile.coin -= area.price
    profile.save()
    
    # 更新区域状态
    area.status = 'planted'
    area.planted_by = request.user
    area.planted_at = timezone.now()
    area.save()
    
    # 创建订单记录（如果有关联商品）
    if area.product:
        order = Order.objects.create(
            buyer=request.user,
            product=area.product,
            quantity=1,
            total_price=area.price,
            status='completed'
        )
    
    return JsonResponse({
        'success': True,
        'message': '购买成功',
        'remaining_coins': profile.coin
    })


@login_required
@require_http_methods(["GET", "POST"])
@csrf_exempt
def edit_soil_story(request, area_id):
    """编辑土壤区域故事"""
    area = get_object_or_404(SoilArea, id=area_id, is_active=True)
    
    # 检查权限
    if area.planted_by != request.user:
        return JsonResponse({'success': False, 'error': '无权编辑此故事'}, status=403)
    
    if request.method == 'GET':
        return JsonResponse({
            'success': True,
            'area': {
                'id': area.id,
                'name': area.name,
                'location': area.location,
                'product_type': area.product_type,
                'tree_name': area.tree_name,
                'tree_species': area.tree_species,
                'original_tree_name': area.original_tree_name,
                'story_title': area.story_title,
                'story_content': area.story_content,
                'images': json.loads(area.story_images) if area.story_images else [],
            }
        })
    
    elif request.method == 'POST':
        data = json.loads(request.body)
        
        # 统一保存故事相关内容（同时支持命名权和种植权）
        area.tree_name = data.get('tree_name', area.tree_name or '')
        area.tree_species = data.get('tree_species', area.tree_species or '')
        area.story_title = data.get('title', '')
        area.story_content = data.get('content', '')
        area.story_images = json.dumps(data.get('images', []))
        
        # 支持分享到故事墙（分享时必须有内容）
        if 'is_shared' in data:
            has_content = area.story_title or area.story_content
            area.is_shared = has_content and data['is_shared']
        
        area.story_updated_at = timezone.now()
        area.save()
        
        return JsonResponse({
            'success': True,
            'message': '保存成功',
            'is_shared': area.is_shared
        })


@login_required
@require_http_methods(["POST"])
def admin_add_soil_area(request):
    """管理员添加土壤区域"""
    if not request.user.profile.role == 'admin':
        return JsonResponse({'success': False, 'error': '无权限'}, status=403)
    
    data = json.loads(request.body)
    
    # 获取或创建默认地图
    campus_map = CampusMap.objects.filter(is_active=True).first()
    if not campus_map:
        campus_map = CampusMap.objects.create(
            name='校园地图',
            description='默认校园地图',
            is_active=True
        )
    
    # 从系统设置读取土壤默认价格和半径
    soil_default_price = SystemSettings.get_int('soil_default_price', 200)
    soil_default_radius = SystemSettings.get_int('soil_default_radius', 30)
    
    # 创建土壤区域
    area = SoilArea.objects.create(
        name=data.get('name'),
        location=data.get('location'),
        area_size=data.get('area_size', 10),
        price=data.get('price', soil_default_price),
        description=data.get('description', ''),
        product_type=data.get('product_type', 'planting_right'),
        pos_x=data.get('pos_x'),
        pos_y=data.get('pos_y'),
        radius=data.get('radius', soil_default_radius),
        map=campus_map,
        tree_name=data.get('tree_name'),
        tree_species=data.get('tree_species'),
        status='available',
        is_active=True,
        created_by=request.user
    )
    
    return JsonResponse({
        'success': True,
        'message': '添加成功',
        'area_id': area.id
    })


@login_required
@require_http_methods(["POST"])
def admin_update_soil_position(request, area_id):
    """管理员更新土壤区域位置"""
    if not request.user.profile.role == 'admin':
        return JsonResponse({'success': False, 'error': '无权限'}, status=403)
    
    area = get_object_or_404(SoilArea, id=area_id)
    data = json.loads(request.body)
    
    area.pos_x = data.get('pos_x')
    area.pos_y = data.get('pos_y')
    area.save()
    
    return JsonResponse({
        'success': True,
        'message': '位置更新成功'
    })


@require_http_methods(["GET"])
def campus_maps_list(request):
    """获取校园地图列表"""
    maps = CampusMap.objects.filter(is_active=True)
    
    maps_data = []
    for m in maps:
        maps_data.append({
            'id': m.id,
            'name': m.name,
            'description': m.description,
            'image': m.image.url if m.image else None,
            'map_width': m.map_width,
            'map_height': m.map_height,
        })
    
    return JsonResponse({
        'success': True,
        'maps': maps_data
    })


# ===============================
# 管理员端API
# ===============================

def check_admin_permission(user):
    """检查管理员权限"""
    if not user.is_authenticated:
        return False
    try:
        return user.profile.role == 'admin'
    except:
        return False


@require_http_methods(["GET"])
def admin_campus_data(request):
    """获取校园地图完整数据（建筑物+土壤区域）- 管理员和学生端通用"""
    # 获取建筑物数据
    buildings = CampusBuilding.objects.filter(is_active=True)
    buildings_data = []
    for building in buildings:
        building_info = {
            'id': building.id,
            'name': building.name,
            'type': building.type,
            'latitude': float(building.latitude),
            'longitude': float(building.longitude),
            'color': building.color or '#007bff',
            'description': building.description or '',
        }
        
        # 如果是道路类型，添加终点坐标
        if building.type == 'road' and building.road_data:
            building_info['end_latitude'] = building.road_data.get('end_latitude')
            building_info['end_longitude'] = building.road_data.get('end_longitude')
        
        buildings_data.append(building_info)
    
    # 获取土壤区域数据
    areas = SoilArea.objects.filter(is_active=True).select_related('planted_by')
    areas_data = []
    for area in areas:
        # 将 pos_x/pos_y (SVG坐标) 转换为 latitude/longitude (地理坐标)
        latitude = None
        longitude = None
        if area.pos_x is not None and area.pos_y is not None:
            longitude = 119.2097 + (float(area.pos_x) - 50) * 0.0001
            latitude = 26.0614 + (50 - float(area.pos_y)) * 0.0001  # Y轴反向
        
        areas_data.append({
            'id': area.id,
            'name': area.name,
            'location': area.location,
            'area_size': float(area.area_size),
            'status': area.status,
            'price': area.price,
            'description': area.description,
            'product_type': area.product_type,
            'pos_x': float(area.pos_x) if area.pos_x else None,
            'pos_y': float(area.pos_y) if area.pos_y else None,
            'latitude': latitude,
            'longitude': longitude,
            'radius': area.radius,
            'tree_name': area.tree_name,
            'tree_species': area.tree_species,
            'original_tree_name': area.original_tree_name,
            'planted_by': area.planted_by.id if area.planted_by else None,
            'planted_by_name': area.planted_by.username if area.planted_by else None,
        })
    
    return JsonResponse({
        'success': True,
        'buildings': buildings_data,
        'soil_areas': areas_data
    })


@login_required
@require_http_methods(["POST"])
def admin_add_building(request):
    """管理员添加建筑物"""
    if not check_admin_permission(request.user):
        return JsonResponse({'success': False, 'message': '无权限'}, status=403)
    
    data = json.loads(request.body)
    
    # 支持道路类型：需要额外的 end_latitude 和 end_longitude
    building = CampusBuilding.objects.create(
        name=data.get('name'),
        type=data.get('type', 'other'),
        latitude=data.get('latitude'),
        longitude=data.get('longitude'),
        color=data.get('color', '#007bff'),
        description=data.get('description', ''),
        is_active=True,
        created_by=request.user
    )
    
    # 如果是道路类型，将终点坐标保存在 description 中（临时方案）
    if data.get('type') == 'road' and 'end_latitude' in data and 'end_longitude' in data:
        import json as json_lib
        building.description = json_lib.dumps({
            'end_latitude': data['end_latitude'],
            'end_longitude': data['end_longitude'],
            'description': data.get('description', '')
        })
        building.save()
    
    return JsonResponse({
        'success': True,
        'message': '添加成功',
        'building_id': building.id
    })


@login_required
@require_http_methods(["POST"])
def admin_update_building(request, building_id):
    """管理员更新建筑物信息"""
    if not check_admin_permission(request.user):
        return JsonResponse({'success': False, 'message': '无权限'}, status=403)
    
    building = get_object_or_404(CampusBuilding, id=building_id)
    data = json.loads(request.body)
    
    if 'name' in data:
        building.name = data['name']
    if 'type' in data:
        building.type = data['type']
    if 'color' in data:
        building.color = data['color']
    if 'description' in data:
        building.description = data['description']
    
    building.save()
    
    return JsonResponse({
        'success': True,
        'message': '更新成功'
    })


@login_required
@require_http_methods(["POST"])
def admin_update_building_position(request, building_id):
    """管理员更新建筑物位置"""
    if not check_admin_permission(request.user):
        return JsonResponse({'success': False, 'message': '无权限'}, status=403)
    
    building = get_object_or_404(CampusBuilding, id=building_id)
    data = json.loads(request.body)
    
    building.latitude = data.get('latitude')
    building.longitude = data.get('longitude')
    building.save()
    
    return JsonResponse({
        'success': True,
        'message': '位置更新成功'
    })


@login_required
@require_http_methods(["POST", "DELETE"])
def admin_delete_building(request, building_id):
    """管理员删除建筑物"""
    if not check_admin_permission(request.user):
        return JsonResponse({'success': False, 'message': '无权限'}, status=403)
    
    building = get_object_or_404(CampusBuilding, id=building_id)
    building.is_active = False
    building.save()
    
    return JsonResponse({
        'success': True,
        'message': '删除成功'
    })


@login_required
@require_http_methods(["GET", "POST"])
def admin_add_soil_area(request):
    """管理员土壤区域管理（GET获取列表，POST添加新区域）"""
    if not check_admin_permission(request.user):
        return JsonResponse({'success': False, 'message': '无权限'}, status=403)
    
    if request.method == 'GET':
        # 返回土壤区域列表
        areas = SoilArea.objects.filter(is_active=True).select_related('planted_by')
        areas_data = []
        for area in areas:
            # 将 pos_x/pos_y 转换为 latitude/longitude
            latitude = None
            longitude = None
            if area.pos_x is not None and area.pos_y is not None:
                longitude = 119.2097 + (float(area.pos_x) - 50) * 0.0001
                latitude = 26.0614 + (50 - float(area.pos_y)) * 0.0001
            
            areas_data.append({
                'id': area.id,
                'name': area.name,
                'location': area.location,
                'area_size': float(area.area_size),
                'status': area.status,
                'price': area.price,
                'description': area.description,
                'product_type': area.product_type,
                'pos_x': float(area.pos_x) if area.pos_x else None,
                'pos_y': float(area.pos_y) if area.pos_y else None,
                'latitude': latitude,
                'longitude': longitude,
                'radius': area.radius,
                'tree_name': area.tree_name,
                'tree_species': area.tree_species,
                'original_tree_name': area.original_tree_name,
                'planted_by': area.planted_by.id if area.planted_by else None,
                'planted_by_name': area.planted_by.username if area.planted_by else None,
            })
        
        return JsonResponse({
            'success': True,
            'areas': areas_data,
            'total': len(areas_data)
        })
    
    elif request.method == 'POST':
        data = json.loads(request.body)
        
        # 获取或创建默认地图
        campus_map = CampusMap.objects.filter(is_active=True).first()
        if not campus_map:
            campus_map = CampusMap.objects.create(
                name='校园地图',
                description='默认校园地图',
                is_active=True
            )
        
        # 优先使用 pos_x/pos_y，如果没有则从 latitude/longitude 转换
        pos_x = data.get('pos_x')
        pos_y = data.get('pos_y')
        
        if pos_x is None or pos_y is None:
            # 如果没有 pos_x/pos_y，尝试从 latitude/longitude 转换
            if 'latitude' in data and 'longitude' in data:
                lat = float(data['latitude'])
                lng = float(data['longitude'])
                pos_x = (lng - 119.2097) / 0.0001 + 50
                pos_y = 50 - (lat - 26.0614) / 0.0001  # Y轴反向
        
        # 创建土壤区域
        area = SoilArea.objects.create(
            name=data.get('name'),
            location=data.get('location', ''),
            area_size=data.get('area_size', 10),
            price=data.get('price', 200),
            description=data.get('description', ''),
            product_type=data.get('product_type', 'planting_right'),
            pos_x=pos_x,
            pos_y=pos_y,
            radius=data.get('radius', 30),
            map=campus_map,
            tree_name=data.get('tree_name'),
            tree_species=data.get('tree_species'),
            status='available',
            is_active=True,
            created_by=request.user
        )
        
        return JsonResponse({
            'success': True,
            'message': '添加成功',
            'area_id': area.id
        })


@login_required
@require_http_methods(["POST"])
def admin_update_soil_area(request, area_id):
    """管理员更新土壤区域信息"""
    if not check_admin_permission(request.user):
        return JsonResponse({'success': False, 'message': '无权限'}, status=403)
    
    area = get_object_or_404(SoilArea, id=area_id)
    data = json.loads(request.body)
    
    if 'name' in data:
        area.name = data['name']
    if 'location' in data:
        area.location = data['location']
    if 'area_size' in data:
        area.area_size = data['area_size']
    if 'price' in data:
        area.price = data['price']
    if 'description' in data:
        area.description = data['description']
    if 'product_type' in data:
        area.product_type = data['product_type']
    if 'status' in data:
        area.status = data['status']
    
    area.save()
    
    return JsonResponse({
        'success': True,
        'message': '更新成功'
    })


@login_required
@require_http_methods(["POST"])
def admin_update_soil_position(request, area_id):
    """管理员更新土壤区域位置"""
    if not check_admin_permission(request.user):
        return JsonResponse({'success': False, 'message': '无权限'}, status=403)
    
    area = get_object_or_404(SoilArea, id=area_id)
    data = json.loads(request.body)
    
    # 将经纬度转换为 pos_x, pos_y
    if 'latitude' in data and 'longitude' in data:
        lat = float(data['latitude'])
        lng = float(data['longitude'])
        area.pos_x = (lng - 119.2097) / 0.0001 + 50
        area.pos_y = 50 - (lat - 26.0614) / 0.0001  # Y轴反向
    
    area.save()
    
    return JsonResponse({
        'success': True,
        'message': '位置更新成功'
    })


@login_required
@require_http_methods(["POST", "DELETE"])
def admin_delete_soil_area(request, area_id):
    """管理员删除土壤区域"""
    if not check_admin_permission(request.user):
        return JsonResponse({'success': False, 'message': '无权限'}, status=403)
    
    area = get_object_or_404(SoilArea, id=area_id)
    
    # 检查是否已被购买
    if area.status == 'planted':
        return JsonResponse({
            'success': False,
            'message': '该区域已被购买，无法删除'
        }, status=400)
    
    area.is_active = False
    area.save()
    
    return JsonResponse({
        'success': True,
        'message': '删除成功'
    })


