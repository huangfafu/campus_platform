/**
 * 学生端绿色商城 - Leaflet真实地图实现
 * 使用说明：
 * 1. 在shop_center.html的<head>中确保已引入Leaflet库
 * 2. 在页面加载完成后调用 initLeafletMap()
 */

let campusLeafletMap = null;
let campusMarkers = [];
let allSoilAreas = [];

/**
 * 初始化Leaflet地图
 * @param {string} containerId - 地图容器的ID，默认为'campus-map'
 */
async function initLeafletMap(containerId = 'campus-map') {
  const container = document.getElementById(containerId);
  if (!container) {
    console.error('地图容器不存在:', containerId);
    return;
  }
  
  // 清空容器
  container.innerHTML = '';
  
  // 如果地图已存在，先移除
  if (campusLeafletMap) {
    campusLeafletMap.remove();
    campusLeafletMap = null;
  }
  
  try {
    // 获取地图配置和土壤区域数据
    const response = await fetch('/api/map/soil/data/');
    const data = await response.json();
    
    allSoilAreas = data.areas || [];
    const mapConfig = data.map || {};
    
    // 创建Leaflet地图
    const centerLat = mapConfig.center_lat || 26.0614;
    const centerLng = mapConfig.center_lng || 119.2097;
    const zoomLevel = mapConfig.zoom_level || 16;
    
    campusLeafletMap = L.map(containerId).setView([centerLat, centerLng], zoomLevel);
    
    // 添加OpenStreetMap瓦片图层
    L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
      attribution: '© OpenStreetMap contributors',
      maxZoom: 19,
      minZoom: 13
    }).addTo(campusLeafletMap);
    
    // 添加建筑物标记
    if (data.buildings && data.buildings.length > 0) {
      addBuildingMarkers(data.buildings);
    }
    
    // 添加土壤区域标记
    addSoilAreaMarkers(allSoilAreas);
    
    // 添加控制面板和图例
    addMapControls();
    addMapLegend();
    
    console.log('地图初始化成功，共加载', allSoilAreas.length, '个土壤区域');
    
  } catch (error) {
    console.error('加载地图数据失败:', error);
    container.innerHTML = '<div class="alert alert-danger">地图加载失败，请刷新页面重试</div>';
  }
}

/**
 * 添加建筑物标记
 */
function addBuildingMarkers(buildings) {
  buildings.forEach(building => {
    if (!building.latitude || !building.longitude) return;
    
    const buildingIcon = L.divIcon({
      className: 'building-marker',
      html: `<div style="background:${building.color || '#007bff'}; width:30px; height:30px; border-radius:50%; border:3px solid white; box-shadow:0 2px 8px rgba(0,0,0,0.3); display:flex; align-items:center; justify-content:center;">
               <i class="fas fa-building" style="color:white; font-size:14px;"></i>
             </div>`,
      iconSize: [30, 30],
      iconAnchor: [15, 15]
    });
    
    L.marker([building.latitude, building.longitude], { icon: buildingIcon })
      .bindPopup(`<b>${building.name}</b><br>${building.description || ''}`)
      .addTo(campusLeafletMap);
  });
}

/**
 * 添加土壤区域标记
 */
function addSoilAreaMarkers(areas) {
  campusMarkers = [];
  
  areas.forEach((area) => {
    // 检查是否有坐标
    if (!area.pos_x || !area.pos_y) {
      console.warn('土壤区域缺少坐标:', area.name);
      return;
    }
    
    const lat = parseFloat(area.pos_x);
    const lng = parseFloat(area.pos_y);
    
    const isAvailable = !area.planted && area.status === 'available';
    const isNamingRight = area.product_type === 'naming_right';
    
    // 设置颜色和图标
    let bgColor = '#9e9e9e';
    let borderColor = '#616161';
    let emoji = '✓';
    
    if (isAvailable) {
      if (isNamingRight) {
        bgColor = '#ff9800';
        borderColor = '#f57c00';
        emoji = '🌳';
      } else {
        bgColor = '#4caf50';
        borderColor = '#2e7d32';
        emoji = '🌱';
      }
    }
    
    // 创建自定义图标
    const customIcon = L.divIcon({
      className: 'soil-marker',
      html: `<div class="soil-marker-inner" data-area-id="${area.id}" data-product-type="${area.product_type}" data-status="${area.status}" 
                  style="width:48px; height:48px; border-radius:50%; background:${bgColor}; border:3px solid ${borderColor}; 
                  cursor:pointer; display:flex; align-items:center; justify-content:center; color:white; font-size:20px; 
                  box-shadow:0 4px 12px rgba(0,0,0,0.2); transition:all 0.3s ease;">
               ${emoji}
             </div>`,
      iconSize: [48, 48],
      iconAnchor: [24, 24]
    });
    
    // 创建标记
    const marker = L.marker([lat, lng], { icon: customIcon })
      .bindPopup(createPopupContent(area, isAvailable))
      .addTo(campusLeafletMap);
    
    // 添加悬停效果
    marker.on('mouseover', function() {
      const el = this.getElement();
      if (el) {
        const inner = el.querySelector('.soil-marker-inner');
        if (inner) {
          inner.style.transform = 'scale(1.2)';
          inner.style.zIndex = '1000';
        }
      }
    });
    
    marker.on('mouseout', function() {
      const el = this.getElement();
      if (el) {
        const inner = el.querySelector('.soil-marker-inner');
        if (inner) {
          inner.style.transform = 'scale(1)';
          inner.style.zIndex = '500';
        }
      }
    });
    
    // 点击事件
    marker.on('click', function() {
      if (typeof showEnhancedAreaDetail === 'function') {
        showEnhancedAreaDetail(area.id);
      }
    });
    
    campusMarkers.push({
      marker: marker,
      area: area,
      productType: area.product_type,
      status: area.status
    });
  });
}

/**
 * 创建弹窗内容
 */
function createPopupContent(area, isAvailable) {
  return `
    <div style="min-width:200px;">
      <h6 style="margin:0 0 8px 0; color:#333;">${area.name || '土壤区域'}</h6>
      <p style="margin:0 0 4px 0; font-size:12px; color:#666;">
        <i class="fas fa-map-marker-alt"></i> ${area.location || '未设置位置'}
      </p>
      <p style="margin:0 0 4px 0; font-size:12px; color:#666;">
        <i class="fas fa-ruler-combined"></i> 面积: ${area.area_size || '-'} ㎡
      </p>
      <p style="margin:0 0 8px 0; font-size:12px; color:#666;">
        <i class="fas fa-coins"></i> 价格: ${area.price || '-'} 虚拟币
      </p>
      ${isAvailable ? 
        `<button class="btn btn-sm btn-success w-100" onclick="showEnhancedAreaDetail(${area.id})">查看详情</button>` : 
        '<span class="badge bg-secondary">已售出</span>'
      }
    </div>
  `;
}

/**
 * 添加地图控制面板
 */
function addMapControls() {
  const controlHtml = `
    <div style="background:rgba(255,255,255,0.95); padding:12px; border-radius:12px; box-shadow:0 2px 12px rgba(0,0,0,0.1); min-width:180px;">
      <h6 style="margin:0 0 10px 0; font-size:13px; font-weight:600; color:#333;">
        <i class="fas fa-filter me-1"></i>筛选显示
      </h6>
      <div style="display:flex; flex-direction:column; gap:6px;">
        <button onclick="filterMapMarkers('all')" class="btn btn-sm btn-outline-secondary w-100" style="font-size:11px; padding:4px 8px;">
          <i class="fas fa-globe me-1"></i>全部显示
        </button>
        <button onclick="filterMapMarkers('planting_right')" class="btn btn-sm btn-outline-success w-100" style="font-size:11px; padding:4px 8px;">
          <i class="fas fa-seedling me-1"></i>种植权
        </button>
        <button onclick="filterMapMarkers('naming_right')" class="btn btn-sm btn-outline-warning w-100" style="font-size:11px; padding:4px 8px;">
          <i class="fas fa-tree me-1"></i>命名权
        </button>
        <button onclick="filterMapMarkers('available')" class="btn btn-sm btn-outline-info w-100" style="font-size:11px; padding:4px 8px;">
          <i class="fas fa-check-circle me-1"></i>可购买
        </button>
      </div>
    </div>
  `;
  
  const control = L.control({ position: 'topright' });
  control.onAdd = function() {
    const div = L.DomUtil.create('div', 'map-control-panel');
    div.innerHTML = controlHtml;
    L.DomEvent.disableClickPropagation(div);
    return div;
  };
  control.addTo(campusLeafletMap);
}

/**
 * 添加图例
 */
function addMapLegend() {
  const legendHtml = `
    <div style="background:rgba(255,255,255,0.95); padding:12px 16px; border-radius:12px; box-shadow:0 2px 12px rgba(0,0,0,0.1);">
      <h6 style="margin:0 0 10px 0; font-size:13px; font-weight:600; color:#333;">
        <i class="fas fa-info-circle me-1"></i>图例说明
      </h6>
      <div style="display:flex; flex-direction:column; gap:8px;">
        <div style="display:flex; align-items:center; gap:8px;">
          <div style="width:20px; height:20px; border-radius:50%; background:#4caf50; border:2px solid #2e7d32; display:flex; align-items:center; justify-content:center; font-size:10px;">🌱</div>
          <span style="font-size:11px; color:#666;">种植权（可购买）</span>
        </div>
        <div style="display:flex; align-items:center; gap:8px;">
          <div style="width:20px; height:20px; border-radius:50%; background:#ff9800; border:2px solid #f57c00; display:flex; align-items:center; justify-content:center; font-size:10px;">🌳</div>
          <span style="font-size:11px; color:#666;">命名权（可购买）</span>
        </div>
        <div style="display:flex; align-items:center; gap:8px;">
          <div style="width:20px; height:20px; border-radius:50%; background:#9e9e9e; border:2px solid #616161; display:flex; align-items:center; justify-content:center; font-size:10px;">✓</div>
          <span style="font-size:11px; color:#666;">已售出</span>
        </div>
      </div>
      <div style="margin-top:10px; padding-top:10px; border-top:1px solid #eee;">
        <small style="font-size:10px; color:#999;">
          <i class="fas fa-hand-pointer me-1"></i>点击标记查看详情
        </small>
      </div>
    </div>
  `;
  
  const legend = L.control({ position: 'bottomleft' });
  legend.onAdd = function() {
    const div = L.DomUtil.create('div', 'map-legend');
    div.innerHTML = legendHtml;
    L.DomEvent.disableClickPropagation(div);
    return div;
  };
  legend.addTo(campusLeafletMap);
}

/**
 * 筛选地图标记
 */
function filterMapMarkers(filterType) {
  campusMarkers.forEach(item => {
    const { marker, area, productType, status } = item;
    let shouldShow = false;
    
    switch(filterType) {
      case 'all':
        shouldShow = true;
        break;
      case 'planting_right':
        shouldShow = productType === 'planting_right';
        break;
      case 'naming_right':
        shouldShow = productType === 'naming_right';
        break;
      case 'available':
        shouldShow = !area.planted && status === 'available';
        break;
    }
    
    if (shouldShow) {
      if (!campusLeafletMap.hasLayer(marker)) {
        marker.addTo(campusLeafletMap);
      }
    } else {
      if (campusLeafletMap.hasLayer(marker)) {
        campusLeafletMap.removeLayer(marker);
      }
    }
  });
}

/**
 * 高亮地图标记
 */
function highlightMapMarker(areaId, highlight) {
  const markerItem = campusMarkers.find(item => item.area.id === areaId);
  if (markerItem) {
    const markerElement = markerItem.marker.getElement();
    if (markerElement) {
      const inner = markerElement.querySelector('.soil-marker-inner');
      if (inner) {
        if (highlight) {
          inner.style.transform = 'scale(1.3)';
          inner.style.zIndex = '1000';
          inner.style.boxShadow = '0 6px 20px rgba(0,0,0,0.4)';
          // 地图移动到该标记
          campusLeafletMap.setView([markerItem.marker.getLatLng().lat, markerItem.marker.getLatLng().lng], 18, {
            animate: true,
            duration: 0.5
          });
        } else {
          inner.style.transform = 'scale(1)';
          inner.style.zIndex = '500';
          inner.style.boxShadow = '0 4px 12px rgba(0,0,0,0.2)';
        }
      }
    }
  }
}

// 页面加载完成后自动初始化地图
document.addEventListener('DOMContentLoaded', function() {
  // 检查是否在绿色商城页面
  if (window.location.pathname === '/shop/' || window.location.pathname === '/shop') {
    // 延迟初始化，确保DOM完全加载
    setTimeout(() => {
      initLeafletMap();
    }, 500);
  }
});

console.log('Leaflet地图脚本已加载');

