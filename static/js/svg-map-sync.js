/**
 * SVG地图与Leaflet地图数据同步脚本
 * 用于管理员端SVG地图，实现与学生端Leaflet地图的数据互通
 */

class SVGMapSync {
    constructor(svgElementId) {
        this.svgElement = document.getElementById(svgElementId);
        this.soilMarkers = [];
        this.buildingMarkers = [];
        
        // SVG地图的实际尺寸（根据你的SVG调整）
        this.svgWidth = 1400;
        this.svgHeight = 800;
        
        // 校园中心点经纬度（用于坐标转换）
        this.centerLat = 26.0614;
        this.centerLng = 119.2097;
        
        // 缩放比例（根据实际情况调整）
        this.scale = 10000; // 1个经纬度单位 = scale 像素
        
        this.init();
    }
    
    init() {
        if (!this.svgElement) {
            console.error('SVG元素未找到');
            return;
        }
        
        console.log('SVG地图同步初始化...');
        this.loadData();
    }
    
    /**
     * 加载数据（与Leaflet地图使用相同的API）
     */
    async loadData() {
        try {
            const response = await fetch('/api/admin/campus/data/');
            const data = await response.json();
            
            if (data.success) {
                this.renderBuildings(data.buildings || []);
                this.renderSoilAreas(data.soil_areas || []);
                console.log('✅ SVG地图数据加载成功');
            }
        } catch (error) {
            console.error('❌ 加载数据失败:', error);
        }
    }
    
    /**
     * 渲染建筑物到SVG地图
     */
    renderBuildings(buildings) {
        buildings.forEach(building => {
            const svgPos = this.latLngToSVG(building.latitude, building.longitude);
            this.addBuildingMarker(building, svgPos.x, svgPos.y);
        });
    }
    
    /**
     * 渲染土壤区域到SVG地图
     */
    renderSoilAreas(areas) {
        // 清除旧标记
        this.soilMarkers.forEach(marker => marker.remove());
        this.soilMarkers = [];
        
        areas.forEach(area => {
            // 如果有经纬度，转换为SVG坐标
            if (area.latitude && area.longitude) {
                const svgPos = this.latLngToSVG(area.latitude, area.longitude);
                this.addSoilMarker(area, svgPos.x, svgPos.y);
            }
            // 如果只有SVG坐标（旧数据），直接使用
            else if (area.pos_x && area.pos_y) {
                // pos_x, pos_y 是百分比，转换为实际像素
                const x = (area.pos_x / 100) * this.svgWidth;
                const y = (area.pos_y / 100) * this.svgHeight;
                this.addSoilMarker(area, x, y);
            }
        });
        
        console.log(`✅ 已渲染 ${areas.length} 个土壤区域`);
    }
    
    /**
     * 添加建筑物标记到SVG
     */
    addBuildingMarker(building, x, y) {
        const g = document.createElementNS('http://www.w3.org/2000/svg', 'g');
        g.setAttribute('class', 'building-marker');
        g.setAttribute('data-id', building.id);
        
        // 创建矩形
        const rect = document.createElementNS('http://www.w3.org/2000/svg', 'rect');
        rect.setAttribute('x', x - 30);
        rect.setAttribute('y', y - 30);
        rect.setAttribute('width', 60);
        rect.setAttribute('height', 60);
        rect.setAttribute('fill', building.color || '#007bff');
        rect.setAttribute('stroke', '#fff');
        rect.setAttribute('stroke-width', 2);
        rect.setAttribute('rx', 5);
        
        // 创建文字
        const text = document.createElementNS('http://www.w3.org/2000/svg', 'text');
        text.setAttribute('x', x);
        text.setAttribute('y', y + 5);
        text.setAttribute('text-anchor', 'middle');
        text.setAttribute('fill', '#fff');
        text.setAttribute('font-size', '12');
        text.textContent = building.name;
        
        g.appendChild(rect);
        g.appendChild(text);
        
        // 添加点击事件
        g.style.cursor = 'pointer';
        g.addEventListener('click', () => this.onBuildingClick(building));
        
        this.svgElement.appendChild(g);
        this.buildingMarkers.push(g);
    }
    
    /**
     * 添加土壤区域标记到SVG
     */
    addSoilMarker(area, x, y) {
        const g = document.createElementNS('http://www.w3.org/2000/svg', 'g');
        g.setAttribute('class', 'soil-marker');
        g.setAttribute('data-id', area.id);
        
        // 根据状态选择颜色
        const color = area.status === 'available' ? '#28a745' : '#ffc107';
        
        // 创建圆形
        const circle = document.createElementNS('http://www.w3.org/2000/svg', 'circle');
        circle.setAttribute('cx', x);
        circle.setAttribute('cy', y);
        circle.setAttribute('r', 15);
        circle.setAttribute('fill', color);
        circle.setAttribute('stroke', '#fff');
        circle.setAttribute('stroke-width', 2);
        circle.setAttribute('opacity', 0.8);
        
        // 创建图标（树苗）
        const text = document.createElementNS('http://www.w3.org/2000/svg', 'text');
        text.setAttribute('x', x);
        text.setAttribute('y', y + 5);
        text.setAttribute('text-anchor', 'middle');
        text.setAttribute('fill', '#fff');
        text.setAttribute('font-size', '16');
        text.textContent = '🌱';
        
        g.appendChild(circle);
        g.appendChild(text);
        
        // 添加点击事件
        g.style.cursor = 'pointer';
        g.addEventListener('click', () => this.onSoilClick(area));
        
        this.svgElement.appendChild(g);
        this.soilMarkers.push(g);
    }
    
    /**
     * 经纬度转SVG坐标
     */
    latLngToSVG(lat, lng) {
        // 计算相对于中心点的偏移
        const deltaLat = lat - this.centerLat;
        const deltaLng = lng - this.centerLng;
        
        // 转换为SVG坐标（注意Y轴方向相反）
        const x = this.svgWidth / 2 + (deltaLng * this.scale);
        const y = this.svgHeight / 2 - (deltaLat * this.scale);
        
        return { x, y };
    }
    
    /**
     * SVG坐标转经纬度
     */
    svgToLatLng(x, y) {
        const deltaLng = (x - this.svgWidth / 2) / this.scale;
        const deltaLat = -(y - this.svgHeight / 2) / this.scale;
        
        return {
            latitude: this.centerLat + deltaLat,
            longitude: this.centerLng + deltaLng
        };
    }
    
    /**
     * 在SVG地图上添加新的土壤区域
     */
    async addSoilAreaAtPosition(x, y, data) {
        // 转换为经纬度
        const latLng = this.svgToLatLng(x, y);
        
        // 转换为百分比坐标（用于兼容旧系统）
        const pos_x = (x / this.svgWidth) * 100;
        const pos_y = (y / this.svgHeight) * 100;
        
        // 合并数据
        const areaData = {
            ...data,
            latitude: latLng.latitude,
            longitude: latLng.longitude,
            pos_x: pos_x,
            pos_y: pos_y
        };
        
        try {
            const response = await fetch('/api/admin/soil-areas/', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                    'X-CSRFToken': this.getCsrfToken()
                },
                body: JSON.stringify(areaData)
            });
            
            const result = await response.json();
            if (result.success) {
                console.log('✅ 土壤区域添加成功');
                this.loadData(); // 重新加载数据
                return result;
            } else {
                console.error('❌ 添加失败:', result.message);
                return null;
            }
        } catch (error) {
            console.error('❌ 添加土壤区域失败:', error);
            return null;
        }
    }
    
    /**
     * 建筑物点击事件
     */
    onBuildingClick(building) {
        console.log('点击建筑物:', building);
        if (typeof window.onBuildingSelected === 'function') {
            window.onBuildingSelected(building);
        }
    }
    
    /**
     * 土壤区域点击事件
     */
    onSoilClick(area) {
        console.log('点击土壤区域:', area);
        if (typeof window.onSoilAreaSelected === 'function') {
            window.onSoilAreaSelected(area);
        }
    }
    
    /**
     * 获取CSRF Token
     */
    getCsrfToken() {
        const token = document.querySelector('[name=csrfmiddlewaretoken]');
        return token ? token.value : '';
    }
    
    /**
     * 刷新数据
     */
    refresh() {
        this.loadData();
    }
}

// 导出供全局使用
if (typeof window !== 'undefined') {
    window.SVGMapSync = SVGMapSync;
}

