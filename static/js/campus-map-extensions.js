/**
 * 🗺️ 校园地图扩展功能模块
 * 
 * 模块化设计，不影响原有业务逻辑
 * 功能包括：
 * - 地图拖拽调整位置
 * - 多校区地图切换
 * - 实时定位
 * - 区域拖拽编辑
 */

const CampusMapExtensions = (function() {
  'use strict';

  // ==================== 私有变量 ====================
  let _config = {};
  let _state = {
    isDragging: false,
    dragTarget: null,
    dragOffset: { x: 0, y: 0 },
    currentMapId: null,
    isEditMode: false,
    watchId: null
  };

  // ==================== 私有工具函数 ====================
  
  /**
   * 创建DOM元素
   */
  function _createElement(tag, className = '', attributes = {}) {
    const element = document.createElement(tag);
    if (className) element.className = className;
    Object.entries(attributes).forEach(([key, value]) => {
      element.setAttribute(key, value);
    });
    return element;
  }

  /**
   * 发送API请求
   */
  async function _apiRequest(url, options = {}) {
    const defaultOptions = {
      headers: {
        'Content-Type': 'application/json',
        'X-CSRFToken': _getCookie('csrftoken')
      }
    };
    const response = await fetch(url, { ...defaultOptions, ...options });
    return response.json();
  }

  /**
   * 发送API请求并返回完整响应
   */
  async function _apiRequestFull(url, options = {}) {
    const defaultOptions = {
      headers: {
        'Content-Type': 'application/json',
        'X-CSRFToken': _getCookie('csrftoken')
      }
    };
    return await fetch(url, { ...defaultOptions, ...options });
  }

  /**
   * 获取Cookie
   */
  function _getCookie(name) {
    const matches = document.cookie.match(new RegExp("(^| )" + name + "=([^;]+)"));
    return matches ? decodeURIComponent(matches[2]) : "";
  }

  /**
   * 显示通知
   */
  function _showNotification(message, type = 'success') {
    if (typeof window.showNotification === 'function') {
      window.showNotification(message, type);
    } else {
      alert(message);
    }
  }

  // ==================== 功能1: 地图拖拽调整位置 ====================
  
  const DraggableMarker = {
    init(markerSelector, onPositionChange) {
      const markers = document.querySelectorAll(markerSelector);
      
      markers.forEach(marker => {
        // 添加可拖拽样式
        marker.style.cursor = 'grab';
        
        // 鼠标按下开始拖拽
        marker.addEventListener('mousedown', (e) => {
          if (!_state.isEditMode) return;
          
          e.preventDefault();
          _state.isDragging = true;
          _state.dragTarget = marker;
          
          // 计算偏移量
          const rect = marker.getBoundingClientRect();
          const parentRect = marker.parentElement.getBoundingClientRect();
          
          _state.dragOffset = {
            x: e.clientX - rect.left,
            y: e.clientY - rect.top
          };
          
          marker.style.cursor = 'grabbing';
          marker.style.zIndex = '100';
        });
      });

      // 全局鼠标移动事件
      document.addEventListener('mousemove', (e) => {
        if (!_state.isDragging || !_state.dragTarget) return;
        
        const parent = _state.dragTarget.parentElement;
        const parentRect = parent.getBoundingClientRect();
        
        // 计算新位置（百分比）
        let newX = ((e.clientX - parentRect.left - _state.dragOffset.x) / parentRect.width * 100);
        let newY = ((e.clientY - parentRect.top - _state.dragOffset.y) / parentRect.height * 100);
        
        // 边界限制
        newX = Math.max(0, Math.min(100, newX));
        newY = Math.max(0, Math.min(100, newY));
        
        // 更新标记位置
        _state.dragTarget.style.left = `${newX}%`;
        _state.dragTarget.style.top = `${newY}%`;
      });

      // 全局鼠标释放事件
      document.addEventListener('mouseup', async () => {
        if (!_state.isDragging || !_state.dragTarget) return;
        
        const marker = _state.dragTarget;
        marker.style.cursor = 'grab';
        marker.style.zIndex = '10';
        
        // 获取区域ID和新位置
        const areaId = marker.dataset.areaId;
        const newX = marker.style.left.replace('%', '');
        const newY = marker.style.top.replace('%', '');
        
        // 保存到服务器
        if (areaId && onPositionChange) {
          try {
            await onPositionChange(areaId, parseFloat(newX), parseFloat(newY));
            _showNotification('位置已更新', 'success');
          } catch (error) {
            _showNotification('位置更新失败', 'error');
            // 恢复原位置
            marker.style.left = marker.dataset.originalX + '%';
            marker.style.top = marker.dataset.originalY + '%';
          }
        }
        
        _state.isDragging = false;
        _state.dragTarget = null;
      });
    },

    enableEditMode() {
      _state.isEditMode = true;
      const markers = document.querySelectorAll('.map-marker');
      markers.forEach(marker => {
        marker.dataset.originalX = marker.style.left.replace('%', '');
        marker.dataset.originalY = marker.style.top.replace('%', '');
        marker.style.cursor = 'grab';
        marker.classList.add('draggable');
      });
    },

    disableEditMode() {
      _state.isEditMode = false;
      const markers = document.querySelectorAll('.map-marker');
      markers.forEach(marker => {
        marker.style.cursor = 'pointer';
        marker.classList.remove('draggable');
      });
    }
  };

  // ==================== 功能2: 多校区地图切换 ====================
  
  const MultiMapSwitcher = {
    maps: [],
    currentMap: null,

    async init(containerSelector) {
      try {
        // 获取所有地图列表
        this.maps = await _apiRequest('/api/admin/maps/', { method: 'GET' });
        
        if (this.maps.length <= 1) {
          console.log('只有一张地图，无需切换功能');
          return null;
        }

        // 创建切换控件
        return this._createSwitcher(containerSelector);
      } catch (error) {
        console.error('加载地图列表失败:', error);
        return null;
      }
    },

    _createSwitcher(containerSelector) {
      const container = document.querySelector(containerSelector);
      if (!container) return null;

      // 创建切换下拉菜单
      const switcher = _createElement('div', 'map-switcher dropdown');
      switcher.innerHTML = `
        <button class="btn btn-outline-primary btn-sm dropdown-toggle" type="button" data-bs-toggle="dropdown">
          <i class="fas fa-map me-1"></i>
          <span class="current-map-name">选择地图</span>
        </button>
        <ul class="dropdown-menu">
          ${this.maps.map(map => `
            <li>
              <a class="dropdown-item" href="#" data-map-id="${map.id}">
                <i class="fas fa-map-marked-alt me-2"></i>
                ${map.name}
              </a>
            </li>
          `).join('')}
        </ul>
      `;

      // 绑定切换事件
      switcher.querySelectorAll('.dropdown-item').forEach(item => {
        item.addEventListener('click', (e) => {
          e.preventDefault();
          const mapId = parseInt(item.dataset.mapId);
          this.switchToMap(mapId);
        });
      });

      container.appendChild(switcher);
      return switcher;
    },

    async switchToMap(mapId) {
      const mapData = this.maps.find(m => m.id === mapId);
      if (!mapData) return;

      _state.currentMapId = mapId;

      // 更新显示
      const mapImage = document.getElementById('campus-map');
      const mapNameEl = document.querySelector('.current-map-name');
      
      if (mapImage) {
        mapImage.src = mapData.image;
        mapImage.alt = mapData.name;
      }
      if (mapNameEl) {
        mapNameEl.textContent = mapData.name;
      }

      // 加载该地图的区域
      await this._loadMapAreas(mapId);

      _showNotification(`已切换到: ${mapData.name}`, 'info');
    },

    async _loadMapAreas(mapId) {
      try {
        const areas = await _apiRequest(`/api/admin/soil/areas/?map_id=${mapId}`);
        
        // 清除现有标记
        document.querySelectorAll('.map-marker').forEach(m => m.remove());
        
        // 添加新标记
        const mapWrapper = document.getElementById('map-wrapper');
        if (!mapWrapper) return;

        areas.forEach(area => {
          const marker = _createElement('div', `map-marker ${area.status}`, {
            'data-area-id': area.id,
            'data-status': area.status,
            'data-name': area.name,
            'data-price': area.price,
            'data-location': area.location,
            style: `left: ${area.pos_x}%; top: ${area.pos_y}%;`
          });
          
          // 根据状态添加图标
          const iconMap = {
            'available': 'fa-plus',
            'planted': 'fa-leaf',
            'reserved': 'fa-clock',
            'maintenance': 'fa-tools'
          };
          
          marker.innerHTML = `<i class="fas ${iconMap[area.status] || 'fa-map-marker'} text-white"></i>`;
          
          // 重新绑定点击事件
          marker.onclick = (e) => {
            if (typeof window.showAreaPopup === 'function') {
              window.showAreaPopup(e, area.id);
            }
          };
          
          mapWrapper.appendChild(marker);
        });

        // 重新初始化拖拽功能
        DraggableMarker.init('.map-marker');

      } catch (error) {
        console.error('加载区域失败:', error);
        _showNotification('加载区域失败', 'error');
      }
    }
  };

  // ==================== 功能3: 实时定位 ====================
  
  const Geolocation = {
    marker: null,
    accuracyCircle: null,

    init() {
      // 检查浏览器支持
      if (!navigator.geolocation) {
        console.warn('浏览器不支持地理定位');
        return false;
      }
      return true;
    },

    /**
     * 获取当前位置
     */
    getCurrentPosition(options = {}) {
      return new Promise((resolve, reject) => {
        navigator.geolocation.getCurrentPosition(
          resolve,
          reject,
          {
            enableHighAccuracy: true,
            timeout: 10000,
            maximumAge: 60000,
            ...options
          }
        );
      });
    },

    /**
     * 持续监听位置变化
     */
    watchPosition(callback, errorCallback) {
      if (!this.init()) return null;

      _state.watchId = navigator.geolocation.watchPosition(
        (position) => {
          const location = {
            latitude: position.coords.latitude,
            longitude: position.coords.longitude,
            accuracy: position.coords.accuracy,
            timestamp: new Date(position.timestamp)
          };
          
          this._updateMarker(location);
          
          if (callback) callback(location);
        },
        (error) => {
          console.error('定位错误:', error.message);
          if (errorCallback) errorCallback(error);
        },
        {
          enableHighAccuracy: true,
          timeout: 10000,
          maximumAge: 30000
        }
      );

      return _state.watchId;
    },

    /**
     * 停止监听
     */
    clearWatch() {
      if (_state.watchId !== null) {
        navigator.geolocation.clearWatch(_state.watchId);
        _state.watchId = null;
      }
    },

    /**
     * 在地图上显示当前位置标记
     */
    showOnMap(latitude, longitude, accuracy = null) {
      const mapWrapper = document.getElementById('map-wrapper');
      if (!mapWrapper) return;

      // 创建精度圈
      if (this.accuracyCircle) {
        this.accuracyCircle.remove();
      }

      if (accuracy) {
        this.accuracyCircle = _createElement('div', 'location-accuracy');
        this.accuracyCircle.style.cssText = `
          position: absolute;
          left: 50%;
          top: 50%;
          width: ${accuracy * 2}px;
          height: ${accuracy * 2}px;
          transform: translate(-50%, -50%);
          border: 2px solid rgba(52, 152, 219, 0.5);
          border-radius: 50%;
          pointer-events: none;
          z-index: 5;
        `;
        mapWrapper.appendChild(this.accuracyCircle);
      }

      // 创建位置标记
      if (this.marker) {
        this.marker.remove();
      }

      this.marker = _createElement('div', 'location-marker');
      this.marker.innerHTML = '<i class="fas fa-crosshairs text-white"></i>';
      this.marker.style.cssText = `
        position: absolute;
        width: 30px;
        height: 30px;
        background: linear-gradient(135deg, #3498db, #2980b9);
        border-radius: 50%;
        transform: translate(-50%, -50%);
        display: flex;
        align-items: center;
        justify-content: center;
        box-shadow: 0 4px 15px rgba(52, 152, 219, 0.5);
        z-index: 15;
        animation: pulse-blue 2s infinite;
      `;

      // 假设地图中心为参考点（实际需要根据地图校准）
      this.marker.style.left = '50%';
      this.marker.style.top = '50%';

      mapWrapper.appendChild(this.marker);

      // 添加脉冲动画
      if (!document.getElementById('pulse-blue-style')) {
        const style = document.createElement('style');
        style.id = 'pulse-blue-style';
        style.textContent = `
          @keyframes pulse-blue {
            0% { box-shadow: 0 0 0 0 rgba(52, 152, 219, 0.4); }
            70% { box-shadow: 0 0 0 20px rgba(52, 152, 219, 0); }
            100% { box-shadow: 0 0 0 0 rgba(52, 152, 219, 0); }
          }
        `;
        document.head.appendChild(style);
      }
    },

    _updateMarker(location) {
      // 实际项目中需要将经纬度转换为地图上的百分比坐标
      // 这里假设已经完成了坐标转换
      console.log('当前位置:', location);
    },

    /**
     * 显示定位按钮
     */
    createLocateButton(containerSelector) {
      const container = document.querySelector(containerSelector);
      if (!container) return;

      const btn = _createElement('button', 'btn btn-outline-primary btn-sm locate-btn me-2');
      btn.innerHTML = '<i class="fas fa-crosshairs me-1"></i>定位';
      btn.onclick = async () => {
        try {
          _showNotification('正在获取位置...', 'info');
          const position = await this.getCurrentPosition();
          this.showOnMap(position.coords.latitude, position.coords.longitude, position.coords.accuracy);
          _showNotification('定位成功', 'success');
        } catch (error) {
          _showNotification('定位失败: ' + error.message, 'error');
        }
      };

      container.insertBefore(btn, container.firstChild);
      return btn;
    }
  };

  // ==================== 功能4: 区域形状编辑 ====================
  
  const AreaShapeEditor = {
    activeArea: null,
    shapeControls: null,

    /**
     * 初始化编辑器
     */
    init() {
      this._createShapeControls();
    },

    /**
     * 创建形状控制面板
     */
    _createShapeControls() {
      const panel = _createElement('div', 'shape-editor-panel card mt-3');
      panel.id = 'shape-editor-panel';
      panel.style.display = 'none';
      panel.innerHTML = `
        <div class="card-body">
          <h6 class="card-title">
            <i class="fas fa-shapes me-2"></i>区域形状编辑
          </h6>
          <div class="mb-3">
            <label class="form-label">形状类型</label>
            <select class="form-select" id="shape-type">
              <option value="circle">圆形</option>
              <option value="rect">矩形</option>
              <option value="polygon">多边形</option>
            </select>
          </div>
          <div class="mb-3">
            <label class="form-label">大小（半径/尺寸）</label>
            <input type="range" class="form-range" id="shape-size" min="20" max="100" value="30">
            <div class="d-flex justify-content-between">
              <small class="text-muted">小</small>
              <small class="text-muted" id="size-value">30px</small>
              <small class="text-muted">大</small>
            </div>
          </div>
          <div class="d-flex gap-2">
            <button class="btn btn-outline-primary btn-sm flex-grow-1" id="save-shape">
              <i class="fas fa-save me-1"></i>保存
            </button>
            <button class="btn btn-outline-secondary btn-sm" id="cancel-shape">
              <i class="fas fa-times me-1"></i>取消
            </button>
          </div>
        </div>
      `;

      // 绑定事件
      panel.querySelector('#shape-size').addEventListener('input', (e) => {
        document.getElementById('size-value').textContent = e.target.value + 'px';
        this._updatePreview(parseInt(e.target.value));
      });

      panel.querySelector('#save-shape').addEventListener('click', () => this._saveShape());
      panel.querySelector('#cancel-shape').addEventListener('click', () => this.hide());

      // 添加到页面
      const mapContainer = document.querySelector('.map-container');
      if (mapContainer) {
        mapContainer.parentElement.appendChild(panel);
      }
    },

    /**
     * 显示编辑器
     */
    show(areaId, currentShape = 'circle', currentSize = 30) {
      this.activeArea = areaId;
      
      const panel = document.getElementById('shape-editor-panel');
      if (!panel) return;

      document.getElementById('shape-type').value = currentShape;
      document.getElementById('shape-size').value = currentSize;
      document.getElementById('size-value').textContent = currentSize + 'px';
      
      panel.style.display = 'block';
      this._updatePreview(currentSize);
    },

    /**
     * 隐藏编辑器
     */
    hide() {
      this.activeArea = null;
      const panel = document.getElementById('shape-editor-panel');
      if (panel) {
        panel.style.display = 'none';
      }
    },

    /**
     * 更新预览
     */
    _updatePreview(size) {
      if (!this.activeArea) return;
      
      const marker = document.querySelector(`.map-marker[data-area-id="${this.activeArea}"]`);
      if (marker) {
        marker.style.width = size + 'px';
        marker.style.height = size + 'px';
        
        // 更新radius字段
        if (marker.dataset.radius !== undefined) {
          marker.dataset.radius = size;
        }
      }
    },

    /**
     * 保存形状设置
     */
    async _saveShape() {
      if (!this.activeArea) return;

      const shapeType = document.getElementById('shape-type').value;
      const size = parseInt(document.getElementById('shape-size').value);

      try {
        await _apiRequest(`/api/admin/soil/areas/${this.activeArea}/update/`, {
          method: 'POST',
          body: JSON.stringify({ shape_type: shapeType, radius: size })
        });
        
        _showNotification('形状已更新', 'success');
        this.hide();
      } catch (error) {
        _showNotification('保存失败', 'error');
      }
    }
  };

  // ==================== 功能5: 地图搜索定位 ====================
  
  const MapSearch = {
    async init(containerSelector) {
      // 创建搜索框
      const container = document.querySelector(containerSelector);
      if (!container) return;

      const searchGroup = _createElement('div', 'input-group mb-3');
      searchGroup.style.maxWidth = '300px';
      searchGroup.innerHTML = `
        <input type="text" class="form-control" id="map-area-search" placeholder="搜索区域...">
        <button class="btn btn-outline-secondary" type="button" id="map-search-btn">
          <i class="fas fa-search"></i>
        </button>
      `;

      container.insertBefore(searchGroup, container.firstChild);

      // 绑定搜索事件
      searchGroup.querySelector('#map-search-btn').addEventListener('click', () => this.search());
      searchGroup.querySelector('#map-area-search').addEventListener('keypress', (e) => {
        if (e.key === 'Enter') this.search();
      });
    },

    async search() {
      const keyword = document.getElementById('map-area-search').value.trim().toLowerCase();
      if (!keyword) return;

      // 高亮匹配的标记
      const markers = document.querySelectorAll('.map-marker');
      let found = false;

      markers.forEach(marker => {
        const name = marker.dataset.name?.toLowerCase() || '';
        const location = marker.dataset.location?.toLowerCase() || '';

        if (name.includes(keyword) || location.includes(keyword)) {
          marker.style.transform = 'translate(-50%, -50%) scale(1.5)';
          marker.style.zIndex = '100';
          marker.style.boxShadow = '0 0 20px rgba(255, 193, 7, 0.8)';
          found = true;

          // 3秒后恢复
          setTimeout(() => {
            marker.style.transform = '';
            marker.style.zIndex = '';
            marker.style.boxShadow = '';
          }, 3000);
        }
      });

      if (!found) {
        _showNotification('未找到匹配的区域', 'info');
      } else {
        _showNotification('已找到匹配区域', 'success');
      }
    }
  };

  // ==================== 公共API ====================

  return {
    /**
     * 初始化所有扩展功能
     */
    init(options = {}) {
      _config = {
        enableDrag: options.enableDrag !== false,
        enableMultiMap: options.enableMultiMap !== false,
        enableGeolocation: options.enableGeolocation !== false,
        enableShapeEditor: options.enableShapeEditor !== false,
        enableSearch: options.enableSearch !== false,
        ...options
      };

      console.log('🗺️ 地图扩展功能初始化...');

      // 初始化各项功能
      if (_config.enableDrag) {
        DraggableMarker.init('.map-marker', options.onPositionChange);
      }

      if (_config.enableSearch) {
        MapSearch.init(options.searchContainer);
      }

      if (_config.enableGeolocation) {
        Geolocation.createLocateButton(options.buttonContainer);
      }

      if (_config.enableShapeEditor) {
        AreaShapeEditor.init();
      }

      // 多地图切换（异步）
      if (_config.enableMultiMap) {
        MultiMapSwitcher.init(options.switcherContainer);
      }

      console.log('✅ 地图扩展功能初始化完成');
    },

    /**
     * 启用拖拽编辑模式
     */
    enableDragMode(onPositionChange) {
      DraggableMarker.enableEditMode();
      // 重新绑定拖拽事件
      DraggableMarker.init('.map-marker', onPositionChange);
    },

    /**
     * 禁用拖拽编辑模式
     */
    disableDragMode() {
      DraggableMarker.disableEditMode();
    },

    /**
     * 切换到指定地图
     */
    async switchMap(mapId) {
      return await MultiMapSwitcher.switchToMap(mapId);
    },

    /**
     * 获取当前位置
     */
    async getLocation() {
      return await Geolocation.getCurrentPosition();
    },

    /**
     * 开始监听位置变化
     */
    watchLocation(callback, errorCallback) {
      return Geolocation.watchPosition(callback, errorCallback);
    },

    /**
     * 停止监听位置
     */
    stopWatchLocation() {
      Geolocation.clearWatch();
    },

    /**
     * 显示形状编辑器
     */
    showShapeEditor(areaId, currentShape, currentSize) {
      AreaShapeEditor.show(areaId, currentShape, currentSize);
    },

    /**
     * 搜索区域
     */
    searchAreas(keyword) {
      return MapSearch.search(keyword);
    }
  };
})();

// 导出到全局（兼容旧代码）
window.CampusMapExtensions = CampusMapExtensions;
