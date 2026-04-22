/**
 * 统一校园地图系统
 * 学生端和管理员端使用相同的SVG地图，只是权限不同
 */

class UnifiedCampusMap {
    constructor(containerId, options = {}) {
        this.container = document.getElementById(containerId);
        this.isAdmin = options.isAdmin || false;
        this.editable = options.editable || false;
        
        this.svgElement = null;
        this.soilMarkers = [];
        this.buildingMarkers = [];
        this.selectedElement = null;
        
        // 地图配置
        this.config = {
            svgUrl: '/static/campus_map_sample.svg', // SVG地图文件路径
            centerLat: 26.0614,
            centerLng: 119.2097,
            scale: 10000
        };
        
        this.init();
    }
    
    async init() {
        if (!this.container) {
            console.error('地图容器未找到');
            return;
        }
        
        // 加载SVG地图
        await this.loadSVGMap();
        
        // 加载数据
        await this.loadData();
        
        // 如果是管理员且可编辑，启用编辑功能
        if (this.isAdmin && this.editable) {
            this.enableEditing();
        }
        
        console.log('✅ 统一校园地图初始化完成');
    }
    
    /**
     * 加载SVG地图
     */
    async loadSVGMap() {
        try {
            const response = await fetch(this.config.svgUrl);
            const svgText = await response.text();
            
            this.container.innerHTML = svgText;
            this.svgElement = this.container.querySelector('svg');
            
            if (this.svgElement) {
                // 设置SVG样式
                this.svgElement.style.width = '100%';
                this.svgElement.style.height = '100%';
                this.svgElement.style.display = 'block';
                
                console.log('✅ SVG地图加载成功');
            }
        } catch (error) {
            console.error('❌ 加载SVG地图失败:', error);
        }
    }
    
    /**
     * 加载数据
     */
    async loadData() {
        try {
            const response = await fetch('/api/admin/campus/data/');
            const data = await response.json();
            
            if (data.success) {
                this.renderBuildings(data.buildings || []);
                this.renderSoilAreas(data.soil_areas || []);
                console.log('✅ 地图数据加载成功');
            }
        } catch (error) {
            console.error('❌ 加载数据失败:', error);
        }
    }
    
    /**
     * 渲染建筑物
     */
    renderBuildings(buildings) {
        if (!this.svgElement) return;
        
        buildings.forEach(building => {
            this.addBuildingMarker(building);
        });
    }
    
    /**
     * 渲染土壤区域
     */
    renderSoilAreas(areas) {
        if (!this.svgElement) return;
        
        // 清除旧标记
        this.soilMarkers.forEach(marker => marker.remove());
        this.soilMarkers = [];
        
        areas.forEach(area => {
            this.addSoilMarker(area);
        });
        
        console.log(`✅ 已渲染 ${areas.length} 个土壤区域`);
    }
    
    /**
     * 添加建筑物标记
     */
    addBuildingMarker(building) {
        // 这里需要根据实际SVG结构来定位建筑物
        // 如果SVG中已经有建筑物元素，可以直接使用
        // 如果没有，需要动态创建
        
        const g = document.createElementNS('http://www.w3.org/2000/svg', 'g');
        g.setAttribute('class', 'building-marker');
        g.setAttribute('data-id', building.id);
        g.setAttribute('data-type', 'building');
        
        // 根据建筑物的经纬度计算SVG坐标
        const pos = this.latLngToSVG(building.latitude, building.longitude);
        
        // 创建建筑物图形（这里用矩形示例）
        const rect = document.createElementNS('http://www.w3.org/2000/svg', 'rect');
        rect.setAttribute('x', pos.x - 40);
        rect.setAttribute('y', pos.y - 40);
        rect.setAttribute('width', 80);
        rect.setAttribute('height', 80);
        rect.setAttribute('fill', building.color || '#ff9800');
        rect.setAttribute('stroke', '#fff');
        rect.setAttribute('stroke-width', 3);
        rect.setAttribute('rx', 5);
        
        // 添加文字
        const text = document.createElementNS('http://www.w3.org/2000/svg', 'text');
        text.setAttribute('x', pos.x);
        text.setAttribute('y', pos.y + 5);
        text.setAttribute('text-anchor', 'middle');
        text.setAttribute('fill', '#fff');
        text.setAttribute('font-size', '14');
        text.setAttribute('font-weight', 'bold');
        text.textContent = building.name;
        
        g.appendChild(rect);
        g.appendChild(text);
        
        // 添加交互
        g.style.cursor = 'pointer';
        g.addEventListener('click', (e) => {
            e.stopPropagation();
            this.onBuildingClick(building);
        });
        
        this.svgElement.appendChild(g);
        this.buildingMarkers.push(g);
    }
    
    /**
     * 添加土壤区域标记
     */
    addSoilMarker(area) {
        const g = document.createElementNS('http://www.w3.org/2000/svg', 'g');
        g.setAttribute('class', 'soil-marker');
        g.setAttribute('data-id', area.id);
        g.setAttribute('data-type', 'soil');
        
        // 计算位置
        let pos;
        if (area.latitude && area.longitude) {
            pos = this.latLngToSVG(area.latitude, area.longitude);
        } else if (area.pos_x && area.pos_y) {
            // 使用百分比坐标
            const svgBox = this.svgElement.getBBox();
            pos = {
                x: (area.pos_x / 100) * svgBox.width,
                y: (area.pos_y / 100) * svgBox.height
            };
        } else {
            return; // 没有坐标信息
        }
        
        // 根据状态选择颜色
        const color = area.status === 'available' ? '#4caf50' : '#ffc107';
        const strokeColor = area.status === 'available' ? '#2e7d32' : '#f57c00';
        
        // 创建圆形标记
        const circle = document.createElementNS('http://www.w3.org/2000/svg', 'circle');
        circle.setAttribute('cx', pos.x);
        circle.setAttribute('cy', pos.y);
        circle.setAttribute('r', 20);
        circle.setAttribute('fill', color);
        circle.setAttribute('stroke', strokeColor);
        circle.setAttribute('stroke-width', 3);
        circle.setAttribute('opacity', 0.9);
        
        // 添加图标
        const icon = document.createElementNS('http://www.w3.org/2000/svg', 'text');
        icon.setAttribute('x', pos.x);
        icon.setAttribute('y', pos.y + 6);
        icon.setAttribute('text-anchor', 'middle');
        icon.setAttribute('fill', '#fff');
        icon.setAttribute('font-size', '20');
        icon.textContent = '🌱';
        
        g.appendChild(circle);
        g.appendChild(icon);
        
        // 添加交互
        g.style.cursor = 'pointer';
        g.addEventListener('click', (e) => {
            e.stopPropagation();
            this.onSoilClick(area);
        });
        
        // 如果可编辑，添加拖拽功能
        if (this.isAdmin && this.editable) {
            this.makeDraggable(g, area);
        }
        
        this.svgElement.appendChild(g);
        this.soilMarkers.push(g);
    }
    
    /**
     * 启用编辑功能
     */
    enableEditing() {
        if (!this.svgElement) return;
        
        // 添加点击事件，在空白处添加新标记
        this.svgElement.addEventListener('click', (e) => {
            if (e.target === this.svgElement || e.target.tagName === 'svg') {
                const rect = this.svgElement.getBoundingClientRect();
                const x = e.clientX - rect.left;
                const y = e.clientY - rect.top;
                
                this.onMapClick(x, y);
            }
        });
        
        console.log('✅ 编辑模式已启用');
    }
    
    /**
     * 使元素可拖拽
     */
    makeDraggable(element, data) {
        let isDragging = false;
        let startX, startY;
        
        element.addEventListener('mousedown', (e) => {
            isDragging = true;
            startX = e.clientX;
            startY = e.clientY;
            e.stopPropagation();
        });
        
        document.addEventListener('mousemove', (e) => {
            if (!isDragging) return;
            
            const dx = e.clientX - startX;
            const dy = e.clientY - startY;
            
            const circle = element.querySelector('circle');
            const icon = element.querySelector('text');
            
            const newX = parseFloat(circle.getAttribute('cx')) + dx;
            const newY = parseFloat(circle.getAttribute('cy')) + dy;
            
            circle.setAttribute('cx', newX);
            circle.setAttribute('cy', newY);
            icon.setAttribute('x', newX);
            icon.setAttribute('y', newY + 6);
            
            startX = e.clientX;
            startY = e.clientY;
        });
        
        document.addEventListener('mouseup', async () => {
            if (isDragging) {
                isDragging = false;
                
                // 保存新位置
                const circle = element.querySelector('circle');
                const x = parseFloat(circle.getAttribute('cx'));
                const y = parseFloat(circle.getAttribute('cy'));
                
                await this.updateSoilPosition(data.id, x, y);
            }
        });
    }
    
    /**
     * 经纬度转SVG坐标
     */
    latLngToSVG(lat, lng) {
        const svgBox = this.svgElement.getBBox();
        const deltaLat = lat - this.config.centerLat;
        const deltaLng = lng - this.config.centerLng;
        
        const x = svgBox.width / 2 + (deltaLng * this.config.scale);
        const y = svgBox.height / 2 - (deltaLat * this.config.scale);
        
        return { x, y };
    }
    
    /**
     * SVG坐标转经纬度
     */
    svgToLatLng(x, y) {
        const svgBox = this.svgElement.getBBox();
        const deltaLng = (x - svgBox.width / 2) / this.config.scale;
        const deltaLat = -(y - svgBox.height / 2) / this.config.scale;
        
        return {
            latitude: this.config.centerLat + deltaLat,
            longitude: this.config.centerLng + deltaLng
        };
    }
    
    /**
     * 地图点击事件
     */
    onMapClick(x, y) {
        if (typeof window.onMapClickAdd === 'function') {
            window.onMapClickAdd(x, y);
        }
    }
    
    /**
     * 建筑物点击事件
     */
    onBuildingClick(building) {
        if (typeof window.onBuildingSelected === 'function') {
            window.onBuildingSelected(building);
        }
    }
    
    /**
     * 土壤区域点击事件
     */
    onSoilClick(area) {
        if (this.isAdmin) {
            if (typeof window.onSoilAreaSelected === 'function') {
                window.onSoilAreaSelected(area);
            }
        } else {
            // 学生端显示购买信息
            if (typeof window.showSoilDetail === 'function') {
                window.showSoilDetail(area);
            }
        }
    }
    
    /**
     * 更新土壤区域位置
     */
    async updateSoilPosition(areaId, x, y) {
        const latLng = this.svgToLatLng(x, y);
        
        try {
            const response = await fetch(`/api/admin/soil-areas/${areaId}/position/`, {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                    'X-CSRFToken': this.getCsrfToken()
                },
                body: JSON.stringify(latLng)
            });
            
            const result = await response.json();
            if (result.success) {
                console.log('✅ 位置更新成功');
            }
        } catch (error) {
            console.error('❌ 更新位置失败:', error);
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
    window.UnifiedCampusMap = UnifiedCampusMap;
}

