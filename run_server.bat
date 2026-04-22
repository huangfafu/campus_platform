@echo off
echo ========================================
echo   Django 开发服务器启动脚本
echo ========================================
echo.
echo 选择启动模式:
echo [1] 标准模式 (自动重载，可能遇到资源问题)
echo [2] 无重载模式 (稳定，修改代码需手动重启)
echo [3] 优化模式 (推荐，减少监控文件)
echo.
set /p choice=请输入选项 (1/2/3): 

if "%choice%"=="1" (
    echo.
    echo 启动标准模式...
    python manage.py runserver
) else if "%choice%"=="2" (
    echo.
    echo 启动无重载模式...
    python manage.py runserver --noreload
) else if "%choice%"=="3" (
    echo.
    echo 启动优化模式...
    set DJANGO_SETTINGS_MODULE=campus_platform.settings
    python manage.py runserver --noreload
    echo.
    echo 提示: 修改 Python 代码后请手动重启服务器
    echo 提示: 修改模板文件 (HTML) 会自动生效，无需重启
) else (
    echo.
    echo 无效选项，使用默认模式...
    python manage.py runserver --noreload
)

pause

