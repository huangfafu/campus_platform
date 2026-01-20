@echo off
cd /d "E:\person\college\graudaldesign"
set DJANGO_SETTINGS_MODULE=campus_platform.settings
python scripts/create_integration_sample_data.py
pause