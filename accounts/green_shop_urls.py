"""
绿色商城URL配置
"""
from django.urls import path
from accounts import green_shop_api

urlpatterns = [
    # 土壤区域API（学生端）
    path('api/soil-areas/', green_shop_api.soil_areas_list, name='soil_areas_list'),
    path('api/soil-areas/<int:area_id>/', green_shop_api.soil_area_detail, name='soil_area_detail'),
    path('api/soil-areas/<int:area_id>/purchase/', green_shop_api.purchase_soil_area, name='purchase_soil_area'),
    path('api/soil-areas/<int:area_id>/story/', green_shop_api.edit_soil_story, name='edit_soil_story'),
    
    # 地图数据API（通用）
    path('api/campus-maps/', green_shop_api.campus_maps_list, name='campus_maps_list'),
    path('api/campus/data/', green_shop_api.admin_campus_data, name='campus_data'),  # 学生端地图数据
    path('api/admin/campus/data/', green_shop_api.admin_campus_data, name='admin_campus_data'),
    path('api/admin/campus-data/', green_shop_api.admin_campus_data, name='admin_campus_data_alt'),
    
    # 管理员 - 建筑物管理
    path('api/admin/buildings/', green_shop_api.admin_add_building, name='admin_add_building'),
    path('api/admin/buildings/<int:building_id>/', green_shop_api.admin_update_building, name='admin_update_building'),
    path('api/admin/buildings/<int:building_id>/position/', green_shop_api.admin_update_building_position, name='admin_update_building_position'),
    path('api/admin/buildings/<int:building_id>/delete/', green_shop_api.admin_delete_building, name='admin_delete_building'),
    
    # 管理员 - 土壤区域管理
    path('api/admin/soil-areas/', green_shop_api.admin_add_soil_area, name='admin_add_soil_area'),
    path('api/admin/soil-areas/<int:area_id>/', green_shop_api.admin_update_soil_area, name='admin_update_soil_area'),
    path('api/admin/soil-areas/<int:area_id>/position/', green_shop_api.admin_update_soil_position, name='admin_update_soil_position'),
    path('api/admin/soil-areas/<int:area_id>/delete/', green_shop_api.admin_delete_soil_area, name='admin_delete_soil_area'),
]


