/**
 * 校园地图管理 - 简化版
 * 直接在页面内管理，不使用模态框
 */

(function() {
    'use strict';
    
    // 使用独立的命名空间避免冲突
    window.CampusMapManager = {
        map: null,
        boundaryLayer: null,
        buildingsLayer: null,
        soilAreasLayer: null,
        drawMode: null,
        tempPoints: [],
        tempPolyline: null,
        buildings: [],
        soilAreas: []
    };
    
    const CMM = window.CampusMapManager;
    
    // 获取CSRF Token
    function getCsrfToken() {
        return document.querySelector('[name=csrfmiddlewaretoken]')?.value || '';
    }
    
    // 初始化地图
    window.initCampusMap = function() {
        const container = document.getElementById('campusMapContainer');
        if (!container) {
            console.error('找不到地图容器 #campusMapContainer');
            return;
        }
        
        if (CMM.map) {
            CMM.map.remove();
        }
        
        CMM.map = L.map('campusMapContainer').setView([26.0614, 119.2097], 16);
        
        L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
            attribution: '© OpenStreetMap',
            maxZoom: 19
        }).addTo(CMM.map);
        
        CMM.boundaryLayer = L.layerGroup().addTo(CMM.map);
        CMM.buildingsLayer = L.layerGroup().addTo(CMM.map);
        CMM.soilAreasLayer = L.layerGroup().addTo(CMM.map);
        
        loadCampusData();
    };
    
    // 加载校园数据
    async function loadCampusData() {
        try {
            const response = await fetch('/api/admin/campus/data/');
            if (!response.ok) {
                console.error('加载失败:', response.status);
                return;
            }
            
            const result = await response.json();
            console.log('📦 加载的数据:', result);
            
            CMM.boundaryLayer.clearLayers();
            CMM.buildingsLayer.clearLayers();
            CMM.soilAreasLayer.clearLayers();
            
            // 加载边界
            if (result.boundary && result.boundary.length > 0) {
                L.polygon(result.boundary, {
                    color: '#28a745',
                    fillColor: '#90EE90',
                    fillOpacity: 0.3,
                    weight: 3
                }).addTo(CMM.boundaryLayer).bindPopup('校园边界');
            }
            
            // 加载建筑物
            if (result.buildings && Array.isArray(result.buildings)) {
                CMM.buildings = result.buildings;
                result.buildings.forEach(b => {
                    const marker = L.marker([b.latitude, b.longitude], {
                        icon: L.divIcon({
                            className: 'building-marker',
                            html: `<div style="background:#007bff; width:36px; height:36px; border-radius:8px; border:3px solid white; box-shadow:0 2px 8px rgba(0,0,0,0.3); display:flex; align-items:center; justify-content:center; color:white; font-size:16px;"><i class="bi bi-building"></i></div>`,
                            iconSize: [36, 36],
                            iconAnchor: [18, 18]
                        })
                    }).addTo(CMM.buildingsLayer);
                    
                    marker.bindPopup(`<b>${b.name}</b><br><small>${b.type}</small>`);
                });
                updateBuildingsList();
            }
            
            // 加载土壤区域
            if (result.soil_areas && Array.isArray(result.soil_areas)) {
                CMM.soilAreas = result.soil_areas;
                result.soil_areas.forEach(s => {
                    const color = s.product_type === 'naming_right' ? '#ff9800' : '#4caf50';
                    const icon = s.product_type === 'naming_right' ? '🌳' : '🌱';
                    
                    const marker = L.marker([s.pos_x, s.pos_y], {
                        icon: L.divIcon({
                            className: 'soil-marker',
                            html: `<div style="background:${color}; width:40px; height:40px; border-radius:50%; border:3px solid white; box-shadow:0 2px 8px rgba(0,0,0,0.3); display:flex; align-items:center; justify-content:center; font-size:20px;">${icon}</div>`,
                            iconSize: [40, 40],
                            iconAnchor: [20, 20]
                        })
                    }).addTo(CMM.soilAreasLayer);
                    
                    marker.bindPopup(`<b>${s.name}</b><br><small>${s.product_type === 'naming_right' ? '命名权' : '种植权'} - ${s.price}币</small>`);
                });
                updateSoilAreasList();
            }
            
        } catch (error) {
            console.error('加载校园数据失败:', error);
        }
    }
    
    // 绘制校园边界
    window.startDrawBoundary = function() {
        if (!CMM.map) return;
        
        CMM.drawMode = 'boundary';
        CMM.tempPoints = [];
        
        if (CMM.tempPolyline) {
            CMM.map.removeLayer(CMM.tempPolyline);
            CMM.tempPolyline = null;
        }
        
        alert('点击地图绘制校园边界，双击完成');
        
        CMM.map.off('click');
        CMM.map.off('dblclick');
        CMM.map.on('click', onBoundaryClick);
        CMM.map.on('dblclick', onBoundaryDblClick);
    };
    
    function onBoundaryClick(e) {
        CMM.tempPoints.push([e.latlng.lat, e.latlng.lng]);
        
        L.circleMarker([e.latlng.lat, e.latlng.lng], {
            radius: 5,
            color: 'red'
        }).addTo(CMM.map);
        
        if (CMM.tempPoints.length > 1) {
            if (CMM.tempPolyline) CMM.map.removeLayer(CMM.tempPolyline);
            CMM.tempPolyline = L.polyline(CMM.tempPoints, {
                color: 'blue',
                dashArray: '5, 5'
            }).addTo(CMM.map);
        }
    }
    
    function onBoundaryDblClick() {
        if (CMM.tempPoints.length < 3) {
            alert('至少需要3个点');
            return;
        }
        
        CMM.map.off('click', onBoundaryClick);
        CMM.map.off('dblclick', onBoundaryDblClick);
        
        if (CMM.tempPolyline) CMM.map.removeLayer(CMM.tempPolyline);
        
        CMM.map.eachLayer(layer => {
            if (layer instanceof L.CircleMarker) {
                CMM.map.removeLayer(layer);
            }
        });
        
        CMM.boundaryLayer.clearLayers();
        
        L.polygon(CMM.tempPoints, {
            color: '#28a745',
            fillColor: '#90EE90',
            fillOpacity: 0.3,
            weight: 3
        }).addTo(CMM.boundaryLayer).bindPopup('校园边界');
        
        saveBoundary(CMM.tempPoints);
        
        CMM.drawMode = null;
        CMM.tempPoints = [];
        alert('校园边界已保存！');
    }
    
    // 添加建筑物
    window.startAddBuilding = function() {
        if (!CMM.map) return;
        
        const name = prompt('请输入建筑物名称：');
        if (!name) return;
        
        alert('点击地图选择位置');
        
        CMM.map.once('click', async (e) => {
            const building = {
                name: name,
                type: 'other',
                latitude: e.latlng.lat,
                longitude: e.latlng.lng,
                description: '',
                color: '#007bff'
            };
            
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
                    alert('建筑物添加成功');
                    loadCampusData();
                } else {
                    const error = await response.json();
                    alert('添加失败：' + (error.message || '未知错误'));
                }
            } catch (error) {
                console.error('保存失败:', error);
                alert('操作失败');
            }
        });
    };
    
    // 添加土壤区域
    window.startAddSoilArea = function() {
        if (!CMM.map) return;
        
        const name = prompt('请输入土壤区域名称：');
        if (!name) return;
        
        alert('点击地图选择位置');
        
        CMM.map.once('click', async (e) => {
            const area = {
                name: name,
                location: '',
                pos_x: e.latlng.lat,
                pos_y: e.latlng.lng,
                area_size: 10,
                price: 200,
                product_type: 'planting_right',
                status: 'available',
                description: ''
            };
            
            try {
                const response = await fetch('/api/admin/soil/areas/', {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json',
                        'X-CSRFToken': getCsrfToken()
                    },
                    body: JSON.stringify(area)
                });
                
                if (response.ok) {
                    alert('土壤区域添加成功');
                    loadCampusData();
                } else {
                    const error = await response.json();
                    alert('添加失败：' + (error.message || '未知错误'));
                }
            } catch (error) {
                console.error('保存失败:', error);
                alert('操作失败');
            }
        });
    };
    
    // 保存边界
    async function saveBoundary(points) {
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
    
    // 更新列表
    function updateBuildingsList() {
        const list = document.getElementById('campusBuildingsList');
        if (!list) return;
        
        list.innerHTML = '';
        
        if (CMM.buildings.length === 0) {
            list.innerHTML = '<div class="text-muted small p-2">暂无建筑物</div>';
            return;
        }
        
        CMM.buildings.forEach(b => {
            const item = document.createElement('div');
            item.className = 'list-group-item list-group-item-action';
            item.innerHTML = `<i class="bi bi-building"></i> ${b.name}`;
            item.onclick = () => CMM.map.setView([b.latitude, b.longitude], 18);
            list.appendChild(item);
        });
    }
    
    function updateSoilAreasList() {
        const list = document.getElementById('campusSoilAreasList');
        if (!list) return;
        
        list.innerHTML = '';
        
        if (CMM.soilAreas.length === 0) {
            list.innerHTML = '<div class="text-muted small p-2">暂无土壤区域</div>';
            return;
        }
        
        CMM.soilAreas.forEach(s => {
            const item = document.createElement('div');
            item.className = 'list-group-item list-group-item-action';
            item.innerHTML = `<i class="bi bi-tree"></i> ${s.name}`;
            item.onclick = () => CMM.map.setView([s.pos_x, s.pos_y], 18);
            list.appendChild(item);
        });
    }
    
    // 清除绘制
    window.clearDrawing = function() {
        if (CMM.tempPolyline) {
            CMM.map.removeLayer(CMM.tempPolyline);
            CMM.tempPolyline = null;
        }
        CMM.tempPoints = [];
        CMM.drawMode = null;
        CMM.map.off('click');
        CMM.map.off('dblclick');
        alert('已清除');
    };
    
    // 重置视图
    window.resetMapView = function() {
        if (CMM.map) {
            CMM.map.setView([26.0614, 119.2097], 16);
        }
    };
    
    console.log('✅ 校园地图管理器已加载');
    
})();

