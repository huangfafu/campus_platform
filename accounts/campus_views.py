"""
校园地图和土壤区域管理API
"""
import json
import os
import time
from datetime import datetime

from django.db.models import Q
from django.http import JsonResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods
from django.conf import settings
from django.contrib.auth.models import User

from .models import SoilArea, CampusMap, CampusBuilding


# ===============================
# 校园地图配置API
# ===============================

@csrf_exempt
@never_cache
def admin_campus_maps_list_api(request):
    """获取/创建校园地图配置"""
    if request.method == "GET":
        try:
            # 管理端需列出全部地图（含已禁用），否则禁用后记录从列表消失、无法再次启用
            maps = CampusMap.objects.all().order_by('-created_at')
            data = []
            for m in maps:
                data.append({
                    'id': m.id,
                    'name': m.name,
                    'center_lat': float(m.center_lat),
                    'center_lng': float(m.center_lng),
                    'zoom_level': m.zoom_level,
                    'description': m.description,
                    'is_active': m.is_active,
                    'created_at': m.created_at.strftime('%Y-%m-%d %H:%M:%S')
                })
            return JsonResponse({'success': True, 'maps': data})
        except Exception as e:
            return JsonResponse({'success': False, 'message': str(e)}, status=500)
    
    elif request.method == "POST":
        try:
            data = json.loads(request.body)
            campus_map = CampusMap.objects.create(
                name=data.get('name', '校园地图'),
                center_lat=data.get('center_lat', 26.0614),
                center_lng=data.get('center_lng', 119.2097),
                zoom_level=data.get('zoom_level', 16),
                description=data.get('description', ''),
                is_active=data.get('is_active', True)
            )
            return JsonResponse({
                'success': True,
                'message': '地图配置已保存',
                'map': {
                    'id': campus_map.id,
                    'name': campus_map.name,
                    'center_lat': float(campus_map.center_lat),
                    'center_lng': float(campus_map.center_lng),
                    'zoom_level': campus_map.zoom_level
                }
            })
        except Exception as e:
            return JsonResponse({'success': False, 'message': str(e)}, status=500)


# ===============================
# 校园边界管理API
# ===============================

@csrf_exempt
def admin_campus_boundary_api(request):
    """保存/获取校园边界"""
    if request.method == "GET":
        try:
            boundary_file = os.path.join(settings.MEDIA_ROOT, 'campus_boundary.json')
            if os.path.exists(boundary_file):
                with open(boundary_file, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    return JsonResponse({'success': True, 'points': data.get('boundary', [])})
            return JsonResponse({'success': True, 'points': []})
        except Exception as e:
            return JsonResponse({'success': False, 'message': str(e)}, status=500)
    
    elif request.method == "POST":
        try:
            data = json.loads(request.body)
            points = data.get('points', [])
            
            boundary_file = os.path.join(settings.MEDIA_ROOT, 'campus_boundary.json')
            os.makedirs(os.path.dirname(boundary_file), exist_ok=True)
            
            with open(boundary_file, 'w', encoding='utf-8') as f:
                json.dump({'boundary': points, 'updated_at': datetime.now().isoformat()}, f)
            
            return JsonResponse({'success': True, 'message': '校园边界已保存'})
        except Exception as e:
            return JsonResponse({'success': False, 'message': str(e)}, status=500)


# ===============================
# 建筑物管理API
# ===============================

@csrf_exempt
def admin_campus_buildings_api(request):
    """建筑物管理API - 列表/创建/更新/删除"""
    
    if request.method == "GET":
        try:
            buildings = CampusBuilding.objects.filter(is_active=True).order_by('-created_at')
            data = []
            for b in buildings:
                building_data = {
                    'id': b.id,
                    'name': b.name,
                    'type': b.type,
                    'type_display': b.get_type_display(),
                    'latitude': float(b.latitude),
                    'longitude': float(b.longitude),
                    'description': b.description,
                    'color': b.color,
                    'icon': b.icon,
                    'created_at': b.created_at.strftime('%Y-%m-%d %H:%M:%S')
                }
                # 添加道路数据，并提取 end_latitude 和 end_longitude 到顶层
                if b.road_data:
                    building_data['road_data'] = b.road_data
                    if 'end_latitude' in b.road_data:
                        building_data['end_latitude'] = b.road_data['end_latitude']
                    if 'end_longitude' in b.road_data:
                        building_data['end_longitude'] = b.road_data['end_longitude']
                data.append(building_data)
            return JsonResponse({'success': True, 'data': data})
        except Exception as e:
            return JsonResponse({'success': False, 'message': str(e)}, status=500)
    
    elif request.method == "POST":
        try:
            if not request.body:
                return JsonResponse({'success': False, 'message': 'Request body is empty'}, status=400)
            
            data = json.loads(request.body)
            
            # 处理道路数据
            road_data = None
            if data.get('type') == 'road':
                end_lat = data.get('end_latitude')
                end_lng = data.get('end_longitude')
                # 只有当终点坐标都存在且有效时才保存 road_data
                if end_lat is not None and end_lng is not None:
                    road_data = {
                        'end_latitude': float(end_lat),
                        'end_longitude': float(end_lng)
                    }
            
            building = CampusBuilding.objects.create(
                name=data.get('name'),
                type=data.get('type', 'other'),
                latitude=data.get('latitude'),
                longitude=data.get('longitude'),
                description=data.get('description', ''),
                color=data.get('color', '#007bff'),
                icon=data.get('icon', 'building'),
                road_data=road_data
            )
            
            # 构建返回的建筑物数据
            building_response = {
                'id': building.id,
                'name': building.name,
                'type': building.type,
                'type_display': building.get_type_display(),
                'latitude': float(building.latitude),
                'longitude': float(building.longitude),
                'description': building.description,
                'color': building.color
            }
            
            # 如果有 road_data，添加到响应中
            if road_data:
                building_response['road_data'] = road_data
                building_response['end_latitude'] = road_data['end_latitude']
                building_response['end_longitude'] = road_data['end_longitude']
            
            return JsonResponse({
                'success': True,
                'message': '建筑物已添加' if data.get('type') != 'road' else '道路已添加',
                'building': building_response
            })
        except json.JSONDecodeError as e:
            return JsonResponse({'success': False, 'message': f'JSON解析错误: {str(e)}'}, status=400)
        except Exception as e:
            return JsonResponse({'success': False, 'message': str(e)}, status=500)
    
    elif request.method == "PUT":
        try:
            data = json.loads(request.body)
            building_id = data.get('id')
            
            building = CampusBuilding.objects.get(id=building_id)
            
            # 更新字段（如果提供）
            if 'name' in data:
                building.name = data['name']
            if 'type' in data:
                building.type = data['type']
            if 'description' in data:
                building.description = data['description']
            if 'color' in data:
                building.color = data['color']
            if 'latitude' in data:
                building.latitude = data['latitude']
            if 'longitude' in data:
                building.longitude = data['longitude']
            
            building.save()
            
            return JsonResponse({'success': True, 'message': '建筑物已更新'})
        except CampusBuilding.DoesNotExist:
            return JsonResponse({'success': False, 'message': '建筑物不存在'}, status=404)
        except Exception as e:
            return JsonResponse({'success': False, 'message': str(e)}, status=500)
    
    elif request.method == "DELETE":
        try:
            data = json.loads(request.body)
            building_id = data.get('id')
            
            building = CampusBuilding.objects.get(id=building_id)
            building.is_active = False
            building.save()
            
            return JsonResponse({'success': True, 'message': '删除成功'})
        except CampusBuilding.DoesNotExist:
            return JsonResponse({'success': False, 'message': '建筑物不存在'}, status=404)
        except Exception as e:
            return JsonResponse({'success': False, 'message': str(e)}, status=500)


# ===============================
# 土壤区域管理API
# ===============================

@csrf_exempt
def admin_soil_areas_api(request):
    """土壤区域管理API - 列表/创建/更新/删除"""
    
    if request.method == "GET":
        try:
            areas = SoilArea.objects.filter(is_active=True).order_by('-created_at')
            data = []
            for area in areas:
                data.append({
                    'id': area.id,
                    'name': area.name,
                    'location': area.location,
                    'pos_x': float(area.pos_x) if area.pos_x else 0,
                    'pos_y': float(area.pos_y) if area.pos_y else 0,
                    'area_size': float(area.area_size) if area.area_size else 0,
                    'price': area.price,
                    'product_type': area.product_type,
                    'product_type_display': area.get_product_type_display(),
                    'status': area.status,
                    'status_display': area.get_status_display(),
                    'description': area.description,
                    'tree_name': area.tree_name,
                    'tree_species': area.tree_species,
                    'planted_by': area.planted_by.username if area.planted_by else None,
                    'created_at': area.created_at.strftime('%Y-%m-%d %H:%M:%S')
                })
            return JsonResponse({'success': True, 'data': data})
        except Exception as e:
            return JsonResponse({'success': False, 'message': str(e)}, status=500)
    
    elif request.method == "POST":
        try:
            data = json.loads(request.body)
            
            area = SoilArea.objects.create(
                name=data.get('name'),
                location=data.get('location', ''),
                pos_x=data.get('pos_x'),
                pos_y=data.get('pos_y'),
                area_size=data.get('area_size', 0),
                price=data.get('price', 200),
                product_type=data.get('product_type', 'planting_right'),
                status=data.get('status', 'available'),
                description=data.get('description', ''),
                tree_name=data.get('tree_name', ''),
                tree_species=data.get('tree_species', ''),
                radius=data.get('radius', 30)
            )
            
            return JsonResponse({
                'success': True,
                'message': '土壤区域已添加',
                'area': {
                    'id': area.id,
                    'name': area.name,
                    'pos_x': float(area.pos_x),
                    'pos_y': float(area.pos_y),
                    'price': area.price,
                    'product_type': area.product_type,
                    'status': area.status,
                    'radius': area.radius
                }
            })
        except Exception as e:
            return JsonResponse({'success': False, 'message': str(e)}, status=500)
    
    elif request.method == "PUT":
        try:
            data = json.loads(request.body)
            area_id = data.get('id')
            
            area = SoilArea.objects.get(id=area_id)
            area.name = data.get('name', area.name)
            area.location = data.get('location', area.location)
            area.area_size = data.get('area_size', area.area_size)
            area.price = data.get('price', area.price)
            area.product_type = data.get('product_type', area.product_type)
            area.status = data.get('status', area.status)
            area.description = data.get('description', area.description)
            area.tree_name = data.get('tree_name', area.tree_name)
            area.tree_species = data.get('tree_species', area.tree_species)
            area.save()
            
            return JsonResponse({'success': True, 'message': '土壤区域已更新'})
        except SoilArea.DoesNotExist:
            return JsonResponse({'success': False, 'message': '土壤区域不存在'}, status=404)
        except Exception as e:
            return JsonResponse({'success': False, 'message': str(e)}, status=500)
    
    elif request.method == "DELETE":
        try:
            data = json.loads(request.body)
            area_id = data.get('id')
            
            area = SoilArea.objects.get(id=area_id)
            area.is_active = False
            area.save()
            
            return JsonResponse({'success': True, 'message': '土壤区域已删除'})
        except SoilArea.DoesNotExist:
            return JsonResponse({'success': False, 'message': '土壤区域不存在'}, status=404)
        except Exception as e:
            return JsonResponse({'success': False, 'message': str(e)}, status=500)


# ===============================
# 综合数据API
# ===============================

@csrf_exempt
@require_http_methods(["DELETE"])
def admin_soil_area_delete_api(request, area_id):
    """删除单个土壤区域（支持URL参数）"""
    try:
        area = SoilArea.objects.get(id=area_id)
        
        # 检查是否已种植
        if area.status == 'planted':
            # 已种植的区域也允许删除，但需要清除相关数据
            area.planted_by = None
            area.planted_at = None
            area.tree_name = ''
            area.tree_species = ''
        
        # 软删除
        area.is_active = False
        area.save()
        
        return JsonResponse({'success': True, 'message': '土壤区域已删除'})
    except SoilArea.DoesNotExist:
        return JsonResponse({'success': False, 'message': '土壤区域不存在'}, status=404)
    except Exception as e:
        return JsonResponse({'success': False, 'message': str(e)}, status=500)


@csrf_exempt
def admin_campus_data_api(request):
    """获取校园地图完整数据（边界+建筑物+土壤区域）"""
    try:
        # 获取边界
        boundary = []
        boundary_file = os.path.join(settings.MEDIA_ROOT, 'campus_boundary.json')
        if os.path.exists(boundary_file):
            with open(boundary_file, 'r', encoding='utf-8') as f:
                boundary = json.load(f).get('boundary', [])
        
        # 获取当前启用的地图ID（可选参数）
        raw_map_id = request.GET.get('map_id')
        active_map_id = None
        if raw_map_id is not None and str(raw_map_id).strip() != '':
            try:
                active_map_id = int(raw_map_id)
            except (TypeError, ValueError):
                active_map_id = None
        
        # 获取建筑物（CampusBuilding 外键字段名为 campus_map，对应 campus_map_id）
        buildings = []
        buildings_qs = CampusBuilding.objects.filter(is_active=True)
        # 指定地图时：包含该地图下的建筑 + 未关联地图的历史数据（campus_map 为空）
        if active_map_id is not None:
            buildings_qs = buildings_qs.filter(
                Q(campus_map_id=active_map_id) | Q(campus_map__isnull=True)
            )
        for b in buildings_qs:
            building_data = {
                'id': b.id,
                'name': b.name,
                'type': b.type,
                'latitude': float(b.latitude),
                'longitude': float(b.longitude),
                'color': b.color,
                'map_id': b.campus_map_id,
            }
            # 添加道路数据，并提取到顶层
            if b.road_data:
                building_data['road_data'] = b.road_data
                if 'end_latitude' in b.road_data:
                    building_data['end_latitude'] = b.road_data['end_latitude']
                if 'end_longitude' in b.road_data:
                    building_data['end_longitude'] = b.road_data['end_longitude']
            buildings.append(building_data)
        
        # 获取土壤区域
        soil_areas = []
        soil_qs = SoilArea.objects.filter(is_active=True)
        if active_map_id is not None:
            soil_qs = soil_qs.filter(
                Q(map_id=active_map_id) | Q(map__isnull=True)
            )
        for area in soil_qs:
            soil_areas.append({
                'id': area.id,
                'name': area.name,
                'pos_x': float(area.pos_x) if area.pos_x else 0,
                'pos_y': float(area.pos_y) if area.pos_y else 0,
                'status': area.status,
                'product_type': area.product_type,
                'price': area.price,
                'map_id': area.map_id
            })
        
        return JsonResponse({
            'success': True,
            'boundary': boundary,
            'buildings': buildings,
            'soil_areas': soil_areas
        })
    except Exception as e:
        return JsonResponse({'success': False, 'message': str(e)}, status=500)
