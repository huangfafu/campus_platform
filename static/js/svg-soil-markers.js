// 在管理员端SVG地图上显示土壤区域标记的脚本
// 添加到 admin_dashboard.html 的地图管理部分

// 在地图初始化完成后调用
function renderSoilAreasOnSVG(soilAreas) {
    const svgMap = document.getElementById('visualEditorMapImage');
    if (!svgMap) {
        console.error('SVG地图元素未找到');
        return;
    }
    
    // 获取SVG的实际尺寸
    const svgRect = svgMap.getBoundingClientRect();
    const svgWidth = svgRect.width;
    const svgHeight = svgRect.height;
    
    console.log(`📐 SVG尺寸: ${svgWidth} x ${svgHeight}`);
    console.log(`📦 要渲染的土壤区域数量: ${soilAreas.length}`);
    
    // 创建一个SVG overlay来显示标记
    let overlay = document.getElementById('soil-markers-overlay');
    if (!overlay) {
        overlay = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
        overlay.id = 'soil-markers-overlay';
        overlay.style.position = 'absolute';
        overlay.style.top = '0';
        overlay.style.left = '0';
        overlay.style.width = '100%';
        overlay.style.height = '100%';
        overlay.style.pointerEvents = 'none';
        overlay.setAttribute('viewBox', `0 0 ${svgWidth} ${svgHeight}`);
        
        // 将overlay添加到SVG地图的父容器
        svgMap.parentElement.style.position = 'relative';
        svgMap.parentElement.appendChild(overlay);
    } else {
        // 清空现有标记
        overlay.innerHTML = '';
    }
    
    let renderedCount = 0;
    
    // 渲染每个土壤区域
    soilAreas.forEach(area => {
        // 使用 pos_x 和 pos_y（百分比坐标）
        if (area.pos_x && area.pos_y) {
            const x = (area.pos_x / 100) * svgWidth;
            const y = (area.pos_y / 100) * svgHeight;
            
            // 创建标记组
            const g = document.createElementNS('http://www.w3.org/2000/svg', 'g');
            g.setAttribute('class', 'soil-marker');
            g.setAttribute('data-id', area.id);
            g.style.pointerEvents = 'auto';
            g.style.cursor = 'pointer';
            
            // 根据状态选择颜色
            const color = area.status === 'available' ? '#4caf50' : '#ffc107';
            const strokeColor = area.status === 'available' ? '#2e7d32' : '#f57c00';
            
            // 创建圆形
            const circle = document.createElementNS('http://www.w3.org/2000/svg', 'circle');
            circle.setAttribute('cx', x);
            circle.setAttribute('cy', y);
            circle.setAttribute('r', 15);
            circle.setAttribute('fill', color);
            circle.setAttribute('stroke', strokeColor);
            circle.setAttribute('stroke-width', 3);
            circle.setAttribute('opacity', 0.9);
            
            // 创建文字标签
            const text = document.createElementNS('http://www.w3.org/2000/svg', 'text');
            text.setAttribute('x', x);
            text.setAttribute('y', y + 5);
            text.setAttribute('text-anchor', 'middle');
            text.setAttribute('fill', '#fff');
            text.setAttribute('font-size', '18');
            text.textContent = '🌱';
            
            g.appendChild(circle);
            g.appendChild(text);
            
            // 添加点击事件
            g.addEventListener('click', (e) => {
                e.stopPropagation();
                showSoilAreaDetail(area);
            });
            
            // 添加悬停提示
            const title = document.createElementNS('http://www.w3.org/2000/svg', 'title');
            title.textContent = `${area.name} - ${area.status === 'available' ? '可购买' : '已售出'}`;
            g.appendChild(title);
            
            overlay.appendChild(g);
            renderedCount++;
        }
    });
    
    console.log(`✅ 已在SVG地图上渲染 ${renderedCount} 个土壤区域标记`);
}

// 显示土壤区域详情
function showSoilAreaDetail(area) {
    const statusText = area.status === 'available' ? '可购买' : '已售出';
    const typeText = area.product_type === 'planting_right' ? '种植权' : '命名权';
    
    alert(`
土壤区域详情

名称：${area.name}
位置：${area.location}
类型：${typeText}
状态：${statusText}
价格：${area.price} 虚拟币
面积：${area.area_size} 平方米
${area.description ? '描述：' + area.description : ''}
    `.trim());
}

// 导出函数供全局使用
window.renderSoilAreasOnSVG = renderSoilAreasOnSVG;

