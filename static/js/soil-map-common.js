/**
 * 校园土壤地图通用渲染模块
 * 用于管理员端和学生端共享地图数据和渲染逻辑
 * 支持 Leaflet 地图和高德地图两种模式
 */
class SoilMapRenderer {
    constructor(containerId, isAdmin = false, mapType = 'leaflet') {
        this.container = document.getElementById(containerId);
        this.isAdmin = isAdmin; // 是否为管理员端（控制编辑权限）
        this.mapType = mapType; // 'leaflet' 或 'amap'
        this.editable = false; // 是否可编辑（仅管理员端）
        this.mapData = {
            buildings: [],
            soil_areas: [],
            plants: []
        };
        this.map = null; // 地图实例
        this.markers = {
            buildings: [],
            soils: [],
            plants: []
        };
        this.selectedMarker = null; // 当前选中的标记
        this.drawingMode = null; // 'building' 或 'soil'
        
        if (!this.container) {
            console.error(`地图容器 #${containerId} 不存在`);
            return;
        }
        
        this.initMap();
    }
    
    /**
     * 设置可编辑模式（仅管理员）
     */
    setEditable(editable) {
        if (!this.isAdmin) {
            console.warn('只有管理员可以设置编辑模式');
            return;
        }
        this.editable = editable;
        
        if (editable && this.mapType === 'leaflet') {
            this.enableDrawing();
        } else {
            this.disableDrawing();
        }
    }
    
    /**
     * 启用绘制模式
     */
    enableDrawing() {
        if (!this.map || this.mapType !== 'leaflet') return;
        
        this.map.on('click', (e) => {
            if (this.drawingMode) {
                this.onMapClick(e);
            }
        });
    }
    
    /**
     * 禁用绘制模式
     */
    disableDrawing() {
        if (!this.map || this.mapType !== 'leaflet') return;
        
        this.map.off('click');
        this.drawingMode = null;
    }
    
    /**
     * 设置绘制模式
     */
    setDrawingMode(mode) {
        if (!this.editable) {
            console.warn('地图未处于编辑模式');
            return;
        }
        this.drawingMode = mode; // 'building', 'soil', null
    }
    
    /**
     * 地图点击事件处理
     */
    onMapClick(e) {
        const lat = e.latlng.lat;
        const lng = e.latlng.lng;
        
        if (this.drawingMode === 'building') {
            this.addBuildingAtPosition(lat, lng);
        } else if (this.drawingMode === 'soil') {
            this.addSoilAtPosition(lat, lng);
        }
    }
    
    /**
     * 在指定位置添加建筑物
     */
    addBuildingAtPosition(lat, lng) {
        if (typeof window.onAddBuilding === 'function') {
            window.onAddBuilding(lat, lng);
        }
    }
    
    /**
     * 在指定位置添加土壤区域
     */
    addSoilAtPosition(lat, lng) {
        if (typeof window.onAddSoil === 'function') {
            window.onAddSoil(lat, lng);
        }
    }

    /**
     * 初始化地图
     */
    initMap() {
        if (this.mapType === 'amap') {
            this.initAmapMap();
        } else {
            this.initLeafletMap();
        }
    }
    
    /**
     * 初始化 Leaflet 地图
     */
    initLeafletMap() {
        // 创建地图实例
        this.map = L.map(this.container).setView([26.0614, 119.2097], 16);
        
        // 添加 OpenStreetMap 图层
        L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
            attribution: '© OpenStreetMap contributors',
            maxZoom: 19
        }).addTo(this.map);
        
        // 加载地图数据
        this.loadMapData();
    }
    
    /**
     * 初始化高德地图
     */
    initAmapMap() {
        if (typeof AMap === 'undefined') {
            console.error('高德地图 API 未加载');
            return;
        }
        
        this.map = new AMap.Map(this.container, {
            zoom: 16,
            center: [119.2097, 26.0614],
            mapStyle: 'amap://styles/normal'
        });
        
        // 加载地图数据
        this.loadMapData();
    }

    /**
     * 从后端接口加载地图数据
     */
    async loadMapData() {
        try {
            // 根据是否为管理员选择不同的API
            const apiUrl = this.isAdmin ? '/api/admin/campus/data/' : '/api/campus/data/';
            const response = await fetch(apiUrl);
            const res = await response.json();
            
            if (res.success) {
                this.mapData.buildings = res.buildings || [];
                this.mapData.soil_areas = res.soil_areas || [];
                
                console.log(`✅ 地图数据加载成功: ${this.mapData.buildings.length} 个建筑物/道路, ${this.mapData.soil_areas.length} 个土壤区域`);
                
                // 渲染所有数据
                this.renderBuildings();
                this.renderSoilAreas();
            } else {
                console.error('加载地图数据失败:', res.message);
                this.showError('加载地图数据失败：' + res.message);
            }
        } catch (error) {
            console.error('加载地图数据出错:', error);
            this.showError('加载地图数据出错，请刷新页面重试');
        }
    }

    /**
     * 渲染建筑物标记
     */
    renderBuildings() {
        // 清除旧标记
        this.clearMarkers('buildings');
        
        this.mapData.buildings.forEach(building => {
            // 道路类型需要特殊处理
            if (building.type === 'road') {
                if (this.mapType === 'leaflet') {
                    this.renderLeafletRoad(building);
                } else if (this.mapType === 'amap') {
                    this.renderAmapRoad(building);
                }
            } else {
                if (this.mapType === 'leaflet') {
                    this.renderLeafletBuilding(building);
                } else if (this.mapType === 'amap') {
                    this.renderAmapBuilding(building);
                }
            }
        });
    }
    
    /**
     * 渲染 Leaflet 道路
     */
    renderLeafletRoad(road) {
        // 道路需要起点和终点坐标
        if (!road.end_latitude || !road.end_longitude) {
            console.warn(`道路 ${road.name} 缺少终点坐标`);
            return;
        }
        
        const latlngs = [
            [road.latitude, road.longitude],
            [road.end_latitude, road.end_longitude]
        ];
        
        const polyline = L.polyline(latlngs, {
            color: road.color || '#888',
            weight: 4,
            opacity: 0.7
        }).addTo(this.map);
        
        // 绑定弹窗
        polyline.bindPopup(this.createRoadPopup(road));
        
        // 管理员端添加编辑功能
        if (this.isAdmin && this.editable) {
            polyline.on('click', () => {
                this.onBuildingClick(road);
            });
        }
        
        polyline._buildingData = road;
        this.markers.buildings.push(polyline);
    }
    
    /**
     * 渲染高德地图道路
     */
    renderAmapRoad(road) {
        // 道路需要起点和终点坐标
        if (!road.end_latitude || !road.end_longitude) {
            console.warn(`道路 ${road.name} 缺少终点坐标`);
            return;
        }
        
        const path = [
            [road.longitude, road.latitude],
            [road.end_longitude, road.end_latitude]
        ];
        
        const polyline = new AMap.Polyline({
            path: path,
            strokeColor: road.color || '#888',
            strokeWeight: 4,
            strokeOpacity: 0.7
        });
        
        polyline.setMap(this.map);
        
        // 绑定信息窗口
        const infoWindow = new AMap.InfoWindow({
            content: this.createRoadPopup(road)
        });
        
        polyline.on('click', (e) => {
            infoWindow.open(this.map, e.lnglat);
            if (this.isAdmin && this.editable) {
                this.onBuildingClick(road);
            }
        });
        
        polyline._buildingData = road;
        this.markers.buildings.push(polyline);
    }
    
    /**
     * 渲染 Leaflet 建筑物标记
     */
    renderLeafletBuilding(building) {
        const marker = L.circleMarker([building.latitude, building.longitude], {
            radius: 8,
            fillColor: building.color || '#007bff',
            color: '#fff',
            weight: 2,
            opacity: 1,
            fillOpacity: 0.8
        }).addTo(this.map);
        
        // 绑定弹窗
        marker.bindPopup(this.createBuildingPopup(building));
        
        // 管理员端添加编辑功能
        if (this.isAdmin && this.editable) {
            marker.on('click', () => {
                this.onBuildingClick(building);
            });
            
            // 可拖拽
            marker.dragging = new L.Handler.MarkerDrag(marker);
            marker.dragging.enable();
            marker.on('dragend', (e) => {
                const newPos = e.target.getLatLng();
                this.updateBuildingPosition(building.id, newPos.lat, newPos.lng);
            });
        }
        
        marker._buildingData = building;
        this.markers.buildings.push(marker);
    }
    
    /**
     * 渲染高德地图建筑物标记
     */
    renderAmapBuilding(building) {
        const marker = new AMap.CircleMarker({
            center: [building.longitude, building.latitude],
            radius: 8,
            fillColor: building.color || '#007bff',
            strokeColor: '#fff',
            strokeWeight: 2,
            fillOpacity: 0.8
        });
        
        marker.setMap(this.map);
        
        // 绑定信息窗口
        const infoWindow = new AMap.InfoWindow({
            content: this.createBuildingPopup(building)
        });
        
        marker.on('click', () => {
            infoWindow.open(this.map, marker.getCenter());
            if (this.isAdmin && this.editable) {
                this.onBuildingClick(building);
            }
        });
        
        marker._buildingData = building;
        this.markers.buildings.push(marker);
    }

    /**
     * 渲染土壤区域标记
     */
    renderSoilAreas() {
        // 清除旧标记
        this.clearMarkers('soils');
        
        this.mapData.soil_areas.forEach(area => {
            if (this.mapType === 'leaflet') {
                this.renderLeafletSoil(area);
            } else if (this.mapType === 'amap') {
                this.renderAmapSoil(area);
            }
        });
    }
    
    /**
     * 渲染 Leaflet 土壤区域标记
     */
    renderLeafletSoil(area) {
        // 优先使用 latitude/longitude，如果没有则从 pos_x/pos_y 转换
        let lat, lng;
        if (area.latitude && area.longitude) {
            lat = area.latitude;
            lng = area.longitude;
        } else if (area.pos_x && area.pos_y) {
            // 根据 pos_x 和 pos_y 计算实际经纬度
            lng = 119.2097 + (area.pos_x - 50) * 0.0001;
            lat = 26.0614 + (50 - area.pos_y) * 0.0001;  // Y轴反向
        } else {
            console.warn(`土壤区域 ${area.name} 缺少坐标信息`);
            return;
        }
        
        const marker = L.circleMarker([lat, lng], {
            radius: 10,
            fillColor: this.getSoilStatusColor(area.status),
            color: '#fff',
            weight: 2,
            opacity: 1,
            fillOpacity: 0.7
        }).addTo(this.map);
        
        // 绑定弹窗
        marker.bindPopup(this.createSoilPopup(area));
        
        // 管理员端添加编辑功能
        if (this.isAdmin && this.editable) {
            marker.on('click', () => {
                this.onSoilClick(area);
            });
            
            // 可拖拽
            marker.dragging = new L.Handler.MarkerDrag(marker);
            marker.dragging.enable();
            marker.on('dragend', (e) => {
                const newPos = e.target.getLatLng();
                this.updateSoilPosition(area.id, newPos.lat, newPos.lng);
            });
        }
        
        marker._soilData = area;
        this.markers.soils.push(marker);
    }
    
    /**
     * 渲染高德地图土壤区域标记
     */
    renderAmapSoil(area) {
        // 优先使用 latitude/longitude，如果没有则从 pos_x/pos_y 转换
        let lat, lng;
        if (area.latitude && area.longitude) {
            lat = area.latitude;
            lng = area.longitude;
        } else if (area.pos_x && area.pos_y) {
            lng = 119.2097 + (area.pos_x - 50) * 0.0001;
            lat = 26.0614 + (50 - area.pos_y) * 0.0001;  // Y轴反向
        } else {
            console.warn(`土壤区域 ${area.name} 缺少坐标信息`);
            return;
        }
        
        const marker = new AMap.CircleMarker({
            center: [lng, lat],
            radius: 10,
            fillColor: this.getSoilStatusColor(area.status),
            strokeColor: '#fff',
            strokeWeight: 2,
            fillOpacity: 0.7
        });
        
        marker.setMap(this.map);
        
        // 绑定信息窗口
        const infoWindow = new AMap.InfoWindow({
            content: this.createSoilPopup(area)
        });
        
        marker.on('click', () => {
            infoWindow.open(this.map, marker.getCenter());
            if (this.isAdmin && this.editable) {
                this.onSoilClick(area);
            }
        });
        
        marker._soilData = area;
        this.markers.soils.push(marker);
    }
    
    /**
     * 清除指定类型的标记
     */
    clearMarkers(type) {
        if (this.mapType === 'leaflet') {
            this.markers[type].forEach(marker => this.map.removeLayer(marker));
        } else if (this.mapType === 'amap') {
            this.markers[type].forEach(marker => marker.setMap(null));
        }
        this.markers[type] = [];
    }
    
    /**
     * 更新建筑物位置
     */
    async updateBuildingPosition(buildingId, lat, lng) {
        try {
            const response = await fetch(`/api/admin/buildings/${buildingId}/position/`, {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                    'X-CSRFToken': this.getCsrfToken()
                },
                body: JSON.stringify({ latitude: lat, longitude: lng })
            });
            
            const data = await response.json();
            if (data.success) {
                console.log('建筑物位置更新成功');
            } else {
                console.error('更新失败:', data.message);
                this.refresh();
            }
        } catch (error) {
            console.error('更新建筑物位置失败:', error);
            this.refresh();
        }
    }
    
    /**
     * 更新土壤区域位置
     */
    async updateSoilPosition(areaId, lat, lng) {
        try {
            const response = await fetch(`/api/admin/soil-areas/${areaId}/position/`, {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                    'X-CSRFToken': this.getCsrfToken()
                },
                body: JSON.stringify({ latitude: lat, longitude: lng })
            });
            
            const data = await response.json();
            if (data.success) {
                console.log('土壤区域位置更新成功');
            } else {
                console.error('更新失败:', data.message);
                this.refresh();
            }
        } catch (error) {
            console.error('更新土壤区域位置失败:', error);
            this.refresh();
        }
    }
    
    /**
     * 获取 CSRF Token
     */
    getCsrfToken() {
        const token = document.querySelector('[name=csrfmiddlewaretoken]');
        return token ? token.value : '';
    }

    /**
     * 创建建筑物弹窗内容
     */
    createBuildingPopup(building) {
        return `
            <div style="min-width: 200px;">
                <h6 style="margin: 0 0 10px 0; color: ${building.color || '#007bff'};">
                    <i class="fas fa-building"></i> ${building.name}
                </h6>
                <p style="margin: 0; font-size: 0.85em; color: #666;">
                    类型: ${this.getBuildingTypeName(building.type)}
                </p>
                ${this.isAdmin && this.editable ? `
                    <div class="mt-2">
                        <button class="btn btn-sm btn-primary w-100 mb-1" onclick="editBuilding(${building.id})">
                            <i class="fas fa-edit"></i> 编辑
                        </button>
                        <button class="btn btn-sm btn-danger w-100" onclick="deleteBuilding(${building.id})">
                            <i class="fas fa-trash"></i> 删除
                        </button>
                    </div>
                ` : ''}
            </div>
        `;
    }

    /**
     * 创建道路弹窗内容
     */
    createRoadPopup(road) {
        return `
            <div style="min-width: 200px;">
                <h6 style="margin: 0 0 10px 0; color: ${road.color || '#888'};">
                    <i class="fas fa-road"></i> ${road.name}
                </h6>
                <p style="margin: 0; font-size: 0.85em; color: #666;">
                    类型: 道路
                </p>
                ${this.isAdmin && this.editable ? `
                    <div class="mt-2">
                        <button class="btn btn-sm btn-primary w-100 mb-1" onclick="editBuilding(${road.id})">
                            <i class="fas fa-edit"></i> 编辑
                        </button>
                        <button class="btn btn-sm btn-danger w-100" onclick="deleteBuilding(${road.id})">
                            <i class="fas fa-trash"></i> 删除
                        </button>
                    </div>
                ` : ''}
            </div>
        `;
    }

    /**
     * 创建土壤区域弹窗内容
     */
    createSoilPopup(area) {
        const statusText = this.getSoilStatusText(area.status);
        const typeText = area.product_type === 'planting_right' ? '种植权' : '命名权';
        
        return `
            <div style="min-width: 250px;">
                <h6 style="margin: 0 0 10px 0; color: #28a745;">
                    <i class="fas fa-seedling"></i> ${area.name}
                </h6>
                <p style="margin: 0 0 5px 0; font-size: 0.85em;">
                    <strong>类型:</strong> ${typeText}
                </p>
                <p style="margin: 0 0 5px 0; font-size: 0.85em;">
                    <strong>状态:</strong> <span class="badge bg-${this.getSoilStatusBadgeColor(area.status)}">${statusText}</span>
                </p>
                <p style="margin: 0 0 5px 0; font-size: 0.85em;">
                    <strong>价格:</strong> ${area.price} 虚拟币
                </p>
                ${this.isAdmin && this.editable ? `
                    <div class="mt-2">
                        <button class="btn btn-sm btn-primary w-100 mb-1" onclick="editSoilArea(${area.id})">
                            <i class="fas fa-edit"></i> 编辑
                        </button>
                        <button class="btn btn-sm btn-danger w-100" onclick="deleteSoilArea(${area.id})">
                            <i class="fas fa-trash"></i> 删除
                        </button>
                    </div>
                ` : `
                    ${area.status === 'available' ? `
                        <button class="btn btn-sm btn-success mt-2 w-100" onclick="purchaseSoilArea(${area.id})">
                            <i class="fas fa-shopping-cart"></i> 购买 (${area.price} 虚拟币)
                        </button>
                    ` : ''}
                `}
            </div>
        `;
    }

    /**
     * 获取建筑类型名称
     */
    getBuildingTypeName(type) {
        const types = {
            'teaching': '教学楼',
            'library': '图书馆',
            'dormitory': '宿舍楼',
            'canteen': '食堂',
            'gym': '体育馆',
            'lab': '实验楼',
            'office': '办公楼',
            'road': '道路',
            'other': '其他'
        };
        return types[type] || type;
    }

    /**
     * 获取土壤状态文本
     */
    getSoilStatusText(status) {
        const statuses = {
            'available': '可购买',
            'planted': '已售出',
            'reserved': '已预订',
            'maintenance': '维护中'
        };
        return statuses[status] || status;
    }

    /**
     * 获取土壤状态颜色
     */
    getSoilStatusColor(status) {
        const colors = {
            'available': '#28a745',
            'planted': '#ffc107',
            'reserved': '#17a2b8',
            'maintenance': '#6c757d'
        };
        return colors[status] || '#6c757d';
    }

    /**
     * 获取土壤状态徽章颜色
     */
    getSoilStatusBadgeColor(status) {
        const colors = {
            'available': 'success',
            'planted': 'warning',
            'reserved': 'info',
            'maintenance': 'secondary'
        };
        return colors[status] || 'secondary';
    }

    /**
     * 显示错误信息
     */
    showError(message) {
        if (typeof alert !== 'undefined') {
            alert(message);
        } else {
            console.error(message);
        }
    }

    /**
     * 重置地图视图
     */
    resetView() {
        if (this.map) {
            if (this.mapType === 'leaflet') {
                this.map.setView([26.0614, 119.2097], 16);
            } else if (this.mapType === 'amap') {
                this.map.setZoomAndCenter(16, [119.2097, 26.0614]);
            }
        }
    }

    /**
     * 刷新地图数据
     */
    refresh() {
        this.loadMapData();
    }

    /**
     * 建筑物点击事件（管理员端可重写）
     */
    onBuildingClick(building) {
        console.log('Building clicked:', building);
        if (typeof window.onBuildingSelected === 'function') {
            window.onBuildingSelected(building);
        }
    }

    /**
     * 土壤区域点击事件（管理员端可重写）
     */
    onSoilClick(area) {
        console.log('Soil area clicked:', area);
        if (typeof window.onSoilSelected === 'function') {
            window.onSoilSelected(area);
        }
    }
    
    /**
     * 删除建筑物
     */
    async deleteBuilding(buildingId) {
        if (!confirm('确定要删除这个建筑物吗？')) return;
        
        try {
            const response = await fetch(`/api/admin/buildings/${buildingId}/delete/`, {
                method: 'POST',
                headers: {
                    'X-CSRFToken': this.getCsrfToken()
                }
            });
            
            const data = await response.json();
            if (data.success) {
                this.refresh();
            } else {
                alert('删除失败: ' + data.message);
            }
        } catch (error) {
            console.error('删除建筑物失败:', error);
            alert('删除失败，请重试');
        }
    }
    
    /**
     * 删除土壤区域
     */
    async deleteSoilArea(areaId) {
        if (!confirm('确定要删除这个土壤区域吗？')) return;
        
        try {
            const response = await fetch(`/api/admin/soil-areas/${areaId}/delete/`, {
                method: 'POST',
                headers: {
                    'X-CSRFToken': this.getCsrfToken()
                }
            });
            
            const data = await response.json();
            if (data.success) {
                this.refresh();
            } else {
                alert('删除失败: ' + data.message);
            }
        } catch (error) {
            console.error('删除土壤区域失败:', error);
            alert('删除失败，请重试');
        }
    }
}

// 导出供全局使用
if (typeof window !== 'undefined') {
    window.SoilMapRenderer = SoilMapRenderer;
}

