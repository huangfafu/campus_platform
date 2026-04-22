/**
 * 校园地图管理 JavaScript
 * 完整实现校园地图、建筑物、土壤区域的统一管理
 */

// 全局变量（使用不同的命名避免冲突）
let campusEditorMap = null;
let campusMapBoundaryLayer = null;
let campusBuildingsLayer = null;
let campusSoilAreasLayer = null;
let campusDrawMode = null;
let campusTempPolygonPoints = [];
let campusTempPolyline = null;
let campusAllBuildings = [];
let campusAllSoilAreas = [];

// 获取CSRF Token
function getCsrfToken() {
    return document.querySelector('[name=csrfmiddlewaretoken]')?.value || '';
}

// ===============================
// 初始化地图编辑器
// ===============================
function initCampusEditorMap() {
    const mapContainer = document.getElementById('campusManagementMap');
    if (!mapContainer) return;
    
    // 如果地图已存在，先移除
    if (campusEditorMap) {
        try {
            campusEditorMap.remove();
            campusEditorMap = null;
        } catch (e) {
            console.warn('移除旧地图失败:', e);
        }
    }

    const centerLat = 26.0614;
    const centerLng = 119.2097;
    const zoom = 16;

    campusEditorMap = L.map('campusManagementMap').setView([centerLat, centerLng], zoom);

    // 使用高德地图瓦片服务（国内访问更稳定）
    L.tileLayer('https://webrd0{s}.is.autonavi.com/appmaptile?lang=zh_cn&size=1&scale=1&style=8&x={x}&y={y}&z={z}', {
        subdomains: ['1', '2', '3', '4'],
        attribution: '© 高德地图',
        maxZoom: 19
    }).addTo(campusEditorMap);

    campusMapBoundaryLayer = L.layerGroup().addTo(campusEditorMap);
    campusBuildingsLayer = L.layerGroup().addTo(campusEditorMap);
    campusSoilAreasLayer = L.layerGroup().addTo(campusEditorMap);

    loadCampusMapData();
}

// ===============================
// 绘制校园边界（简化为矩形）
// ===============================
window.startDrawCampusBoundary = function() {
    if (!campusEditorMap) return;
    
    // 直接使用矩形模式
    startDrawRectangleBoundary();
};

// 绘制矩形边界（简化版）
function startDrawRectangleBoundary() {
    campusDrawMode = 'rectangle';
    campusTempPolygonPoints = [];
    
    alert('请点击地图选择矩形的第一个角（例如：西北角）');
    
    campusEditorMap.once('click', (e1) => {
        const point1 = [e1.latlng.lat, e1.latlng.lng];
        campusTempPolygonPoints.push(point1);
        
        // 添加第一个点的标记
        const marker1 = L.circleMarker(point1, {
            radius: 8,
            color: 'red',
            fillColor: 'red',
            fillOpacity: 0.8
        }).addTo(campusEditorMap);
        
        alert('请点击地图选择矩形的对角点（例如：东南角）');
        
        campusEditorMap.once('click', (e2) => {
            const point2 = [e2.latlng.lat, e2.latlng.lng];
            
            // 计算矩形的四个角
            const bounds = [
                [Math.max(point1[0], point2[0]), Math.min(point1[1], point2[1])], // 西北
                [Math.max(point1[0], point2[0]), Math.max(point1[1], point2[1])], // 东北
                [Math.min(point1[0], point2[0]), Math.max(point1[1], point2[1])], // 东南
                [Math.min(point1[0], point2[0]), Math.min(point1[1], point2[1])]  // 西南
            ];
            
            // 移除临时标记
            campusEditorMap.removeLayer(marker1);
            
            // 清空边界层
            campusMapBoundaryLayer.clearLayers();
            
            // 绘制矩形
            const rectangle = L.polygon(bounds, {
                color: '#28a745',
                fillColor: '#90EE90',
                fillOpacity: 0.3,
                weight: 3
            }).addTo(campusMapBoundaryLayer);
            
            rectangle.bindPopup('校园边界（矩形）').openPopup();
            
            // 保存边界
            saveCampusBoundaryToServer(bounds);
            
            campusDrawMode = null;
            campusTempPolygonPoints = [];
            alert('校园边界已保存！');
        });
    });
}

// 绘制多边形边界（原有功能）
function startDrawPolygonBoundary() {
    campusDrawMode = 'polygon';
    campusTempPolygonPoints = [];
    
    if (campusTempPolyline) {
        campusEditorMap.removeLayer(campusTempPolyline);
        campusTempPolyline = null;
    }
    
    alert('点击地图绘制校园边界，双击完成绘制');
    
    campusEditorMap.off('click');
    campusEditorMap.off('dblclick');
    campusEditorMap.on('click', onCampusPolygonClick);
    campusEditorMap.on('dblclick', onCampusPolygonDblClick);
}

function onCampusPolygonClick(e) {
    campusTempPolygonPoints.push([e.latlng.lat, e.latlng.lng]);
    
    L.circleMarker([e.latlng.lat, e.latlng.lng], {
        radius: 5,
        color: 'red'
    }).addTo(campusEditorMap);
    
    if (campusTempPolygonPoints.length > 1) {
        if (campusTempPolyline) campusEditorMap.removeLayer(campusTempPolyline);
        campusTempPolyline = L.polyline(campusTempPolygonPoints, {
            color: 'blue',
            dashArray: '5, 5'
        }).addTo(campusEditorMap);
    }
}

function onCampusPolygonDblClick() {
    if (campusTempPolygonPoints.length < 3) {
        alert('至少需要3个点才能形成多边形');
        return;
    }
    
    campusEditorMap.off('click', onCampusPolygonClick);
    campusEditorMap.off('dblclick', onCampusPolygonDblClick);
    
    if (campusTempPolyline) campusEditorMap.removeLayer(campusTempPolyline);
    
    campusEditorMap.eachLayer(layer => {
        if (layer instanceof L.CircleMarker) {
            campusEditorMap.removeLayer(layer);
        }
    });
    
    campusMapBoundaryLayer.clearLayers();
    
    const polygon = L.polygon(campusTempPolygonPoints, {
        color: '#28a745',
        fillColor: '#90EE90',
        fillOpacity: 0.3,
        weight: 3
    }).addTo(campusMapBoundaryLayer);
    
    polygon.bindPopup('校园边界').openPopup();
    
    saveCampusBoundaryToServer(campusTempPolygonPoints);
    
    campusDrawMode = null;
    campusTempPolygonPoints = [];
    alert('校园边界已保存！');
}

// ===============================
// 添加建筑物
// ===============================
window.startAddBuilding = function() {
    if (!campusEditorMap) return;
    
    const name = prompt('请输入建筑物名称：');
    if (!name) return;
    
    const type = prompt('请输入建筑类型（teaching/library/dormitory/canteen/gym/lab/office/other）：', 'other');
    
    alert('点击地图选择建筑物位置');
    
    campusEditorMap.once('click', async (e) => {
        const building = {
            name: name,
            type: type || 'other',
            latitude: e.latlng.lat,
            longitude: e.latlng.lng,
            description: '',
            color: '#007bff'
        };
        
        await saveCampusBuilding(building);
        loadCampusMapData();
    });
};

// 在地图上添加建筑物（使用模态框）
window.startAddBuildingOnMap = function() {
    if (!campusEditorMap) {
        alert('请先切换到地图视图标签页');
        return;
    }
    
    alert('请在地图上点击选择建筑物位置');
    
    campusEditorMap.once('click', (e) => {
        // 设置坐标到表单
        document.getElementById('buildingLat').value = e.latlng.lat.toFixed(6);
        document.getElementById('buildingLng').value = e.latlng.lng.toFixed(6);
        
        // 在地图上添加临时标记
        const tempMarker = L.marker([e.latlng.lat, e.latlng.lng], {
            icon: L.divIcon({
                className: 'temp-marker',
                html: '<div style="background:#ff0000; width:30px; height:30px; border-radius:50%; border:3px solid white; box-shadow:0 2px 8px rgba(0,0,0,0.5); animation: pulse 1s infinite;"></div>',
                iconSize: [30, 30],
                iconAnchor: [15, 15]
            })
        }).addTo(campusEditorMap);
        
        // 保存临时标记引用，以便保存后移除
        window.tempBuildingMarker = tempMarker;
        
        // 显示建筑物添加模态框
        if (typeof showAddBuildingModal === 'function') {
            showAddBuildingModal();
        }
    });
};

async function saveCampusBuilding(building) {
    try {
        const response = await fetch('/api/admin/campus/buildings/', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                'X-CSRFToken': getCsrfToken()
            },
            body: JSON.stringify(building)
        });
        
        if (response.ok) {
            const result = await response.json();
            alert('建筑物添加成功');
            return result;
        } else {
            const error = await response.json();
            alert('添加失败：' + (error.message || '未知错误'));
        }
    } catch (error) {
        console.error('保存建筑物失败:', error);
        alert('操作失败，请重试');
    }
}

// ===============================
// 添加土壤区域
// ===============================
window.startAddSoilArea = function() {
    if (!campusEditorMap) return;
    
    const name = prompt('请输入土壤区域名称：');
    if (!name) return;
    
    const productType = confirm('是否为命名权商品？\n确定=命名权，取消=种植权') ? 'naming_right' : 'planting_right';
    
    alert('点击地图选择土壤区域位置');
    
    campusEditorMap.once('click', async (e) => {
        const area = {
            name: name,
            location: '',
            latitude: e.latlng.lat,  // 使用 latitude 而不是 pos_x
            longitude: e.latlng.lng, // 使用 longitude 而不是 pos_y
            area_size: 10,
            price: 200,
            product_type: productType,
            status: 'available',
            description: ''
        };
        
        await saveCampusSoilArea(area);
        loadCampusMapData();
    });
};

// 在地图上添加土壤区域（使用模态框）
window.startAddSoilAreaOnMap = function() {
    if (!campusEditorMap) {
        alert('请先切换到地图视图标签页');
        return;
    }
    
    alert('请在地图上点击选择土壤区域位置');
    
    campusEditorMap.once('click', (e) => {
        // 设置坐标到表单
        document.getElementById('soilAreaLatitude').value = e.latlng.lat.toFixed(6);
        document.getElementById('soilAreaLongitude').value = e.latlng.lng.toFixed(6);
        
        // 在地图上添加临时标记
        const tempMarker = L.marker([e.latlng.lat, e.latlng.lng], {
            icon: L.divIcon({
                className: 'temp-marker',
                html: '<div style="background:#28a745; width:30px; height:30px; border-radius:50%; border:3px solid white; box-shadow:0 2px 8px rgba(0,0,0,0.5); animation: pulse 1s infinite;">🌱</div>',
                iconSize: [30, 30],
                iconAnchor: [15, 15]
            })
        }).addTo(campusEditorMap);
        
        // 保存临时标记引用
        window.tempSoilMarker = tempMarker;
        
        // 显示土壤区域添加模态框
        if (typeof showAddSoilAreaModal === 'function') {
            showAddSoilAreaModal();
        }
    });
};

async function saveCampusSoilArea(area) {
    try {
        const response = await fetch('/api/admin/soil-areas/', {  // 修复：使用 soil-areas 而不是 soil/areas
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                'X-CSRFToken': getCsrfToken()
            },
            body: JSON.stringify(area)
        });
        
        if (response.ok) {
            alert('土壤区域添加成功');
        } else {
            const error = await response.json();
            alert('添加失败：' + (error.message || '未知错误'));
        }
    } catch (error) {
        console.error('保存土壤区域失败:', error);
        alert('操作失败，请重试');
    }
}

// ===============================
// 保存边界到服务器
// ===============================
async function saveCampusBoundaryToServer(points) {
    try {
        const response = await fetch('/api/admin/campus/boundary/', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                'X-CSRFToken': getCsrfToken()
            },
            body: JSON.stringify({ points: points })
        });
        
        if (response.ok) {
            console.log('边界保存成功');
        }
    } catch (error) {
        console.error('保存边界失败:', error);
    }
}

// ===============================
// 加载地图数据
// ===============================
async function loadCampusMapData() {
    try {
        campusMapBoundaryLayer.clearLayers();
        campusBuildingsLayer.clearLayers();
        campusSoilAreasLayer.clearLayers();
        
        const response = await fetch('/api/admin/campus/data/');
        if (!response.ok) return;
        
        const result = await response.json();
        console.log('📦 加载的数据:', result);
        
        // 加载边界
        if (result.boundary && result.boundary.length > 0) {
            L.polygon(result.boundary, {
                color: '#28a745',
                fillColor: '#90EE90',
                fillOpacity: 0.3,
                weight: 3
            }).addTo(campusMapBoundaryLayer).bindPopup('校园边界');
        }
        
        // 加载建筑物
        if (result.buildings && Array.isArray(result.buildings)) {
            campusAllBuildings = result.buildings;
            result.buildings.forEach(b => {
                const marker = L.marker([b.latitude, b.longitude], {
                    icon: L.divIcon({
                        className: 'building-marker',
                        html: `<div style="background:${b.color || '#007bff'}; width:36px; height:36px; border-radius:8px; border:3px solid white; box-shadow:0 2px 8px rgba(0,0,0,0.3); display:flex; align-items:center; justify-content:center; color:white; font-size:16px;">
                                <i class="bi bi-building"></i>
                               </div>`,
                        iconSize: [36, 36],
                        iconAnchor: [18, 18]
                    })
                }).addTo(campusBuildingsLayer);
                
                marker.bindPopup(`<b>${b.name}</b><br><small>${b.type}</small>`);
            });
            updateCampusBuildingsList();
        }
        
        // 加载土壤区域
        if (result.soil_areas && Array.isArray(result.soil_areas)) {
            campusAllSoilAreas = result.soil_areas;
            let renderedCount = 0;
            
            result.soil_areas.forEach(s => {
                // 使用 pos_x 和 pos_y（SVG 百分比坐标 0-100）
                if (!s.pos_x || !s.pos_y) {
                    console.warn(`⚠️ 土壤区域 ${s.name} 缺少坐标，跳过`);
                    return;
                }
                
                // 将 pos_x/pos_y 转换为 Leaflet 地理坐标
                // pos_x/pos_y 范围是 0-100，中心是 50
                const longitude = 119.2097 + (parseFloat(s.pos_x) - 50) * 0.0001;
                const latitude = 26.0614 + (50 - parseFloat(s.pos_y)) * 0.0001;  // Y轴反向
                
                // 根据状态选择颜色
                const isAvailable = s.status === 'available';
                const color = isAvailable ? '#4caf50' : '#ffc107';
                const icon = s.product_type === 'naming_right' ? '🌳' : '🌱';
                
                const marker = L.marker([latitude, longitude], {
                    icon: L.divIcon({
                        className: 'soil-marker',
                        html: `<div style="background:${color}; width:40px; height:40px; border-radius:50%; border:3px solid white; box-shadow:0 2px 8px rgba(0,0,0,0.3); display:flex; align-items:center; justify-content:center; font-size:20px;">
                                ${icon}
                               </div>`,
                        iconSize: [40, 40],
                        iconAnchor: [20, 20]
                    })
                }).addTo(campusSoilAreasLayer);
                
                const statusText = isAvailable ? '可购买' : '已售出';
                const typeText = s.product_type === 'naming_right' ? '命名权' : '种植权';
                marker.bindPopup(`<b>${s.name}</b><br><small>${typeText} - ${statusText} - ${s.price}币</small>`);
                
                renderedCount++;
            });
            
            console.log(`✅ 已加载 ${renderedCount} 个土壤区域标记`);
            updateCampusSoilAreasList();
            
            // 更新统计数据
            const totalSoil = result.soil_areas.length;
            const availableSoil = result.soil_areas.filter(s => s.status === 'available').length;
            const totalSoilEl = document.getElementById('totalSoilAreasCount');
            const availableSoilEl = document.getElementById('availableSoilCount');
            if (totalSoilEl) totalSoilEl.textContent = totalSoil;
            if (availableSoilEl) availableSoilEl.textContent = availableSoil;
        }
        
    } catch (error) {
        console.error('加载地图数据失败:', error);
    }
}

// ===============================
// 更新侧边栏列表
// ===============================
function updateCampusBuildingsList() {
    const list = document.getElementById('buildingsList');
    if (!list) return;
    
    list.innerHTML = '';
    
    if (campusAllBuildings.length === 0) {
        list.innerHTML = '<div class="text-muted small p-2">暂无建筑物</div>';
        return;
    }
    
    campusAllBuildings.forEach(b => {
        const item = document.createElement('a');
        item.className = 'list-group-item list-group-item-action';
        item.innerHTML = `<i class="bi bi-building"></i> ${b.name}`;
        item.onclick = () => {
            campusEditorMap.setView([b.latitude, b.longitude], 18);
        };
        list.appendChild(item);
    });
}

function updateCampusSoilAreasList() {
    const list = document.getElementById('soilAreasList');
    if (!list) return;
    
    list.innerHTML = '';
    
    if (campusAllSoilAreas.length === 0) {
        list.innerHTML = '<div class="text-muted small p-2">暂无土壤区域</div>';
        return;
    }
    
    campusAllSoilAreas.forEach(s => {
        // 检查是否有坐标
        if (!s.pos_x || !s.pos_y) {
            return; // 跳过没有坐标的区域
        }
        
        // 将 pos_x/pos_y 转换为地理坐标
        const longitude = 119.2097 + (parseFloat(s.pos_x) - 50) * 0.0001;
        const latitude = 26.0614 + (50 - parseFloat(s.pos_y)) * 0.0001;
        
        const item = document.createElement('a');
        item.className = 'list-group-item list-group-item-action';
        const statusIcon = s.status === 'available' ? '🟢' : '🟡';
        item.innerHTML = `${statusIcon} <i class="bi bi-tree"></i> ${s.name}`;
        item.onclick = () => {
            campusEditorMap.setView([latitude, longitude], 18);
        };
        list.appendChild(item);
    });
}

// ===============================
// 其他工具函数
// ===============================
window.clearCurrentDrawing = function() {
    if (campusTempPolyline) {
        campusEditorMap.removeLayer(campusTempPolyline);
        campusTempPolyline = null;
    }
    campusTempPolygonPoints = [];
    campusDrawMode = null;
    
    campusEditorMap.off('click');
    campusEditorMap.off('dblclick');
    
    alert('已清除当前绘制');
};

window.resetMapView = function() {
    if (campusEditorMap) {
        campusEditorMap.setView([26.0614, 119.2097], 16);
    }
};

// ===============================
// 显示校园地图管理模态框
// ===============================
window.showCampusMapManagement = function() {
    const modalEl = document.getElementById('campusMapModal');
    if (!modalEl) {
        alert('模态框元素不存在');
        return;
    }
    
    const modal = new bootstrap.Modal(modalEl);
    
    modalEl.addEventListener('shown.bs.modal', function() {
        if (campusEditorMap) {
            campusEditorMap.remove();
        }
        initCampusEditorMap();
        setTimeout(() => {
            if (campusEditorMap) {
                campusEditorMap.invalidateSize();
            }
        }, 100);
    }, { once: true });
    
    modal.show();
};

// ===============================
// 页面加载完成后初始化
// ===============================
document.addEventListener('DOMContentLoaded', function() {
    console.log('✅ 校园地图管理脚本已加载');
});
