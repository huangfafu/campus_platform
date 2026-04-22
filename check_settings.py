import os
import sys
import django

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'campus_platform.settings')
django.setup()

from accounts.models import SystemSettings

settings = SystemSettings.objects.filter(
    key__in=['student_initial_coin', 'teacher_initial_coin', 'user_initial_coin', 'teacher_certification_reward', 'daily_login_reward']
)

print("Current SystemSettings:")
for s in settings:
    print(f"  {s.key}: value='{s.value}', is_active={s.is_active}")

# Also test the get_int method
print("\nget_int results:")
print(f"  student_initial_coin: {SystemSettings.get_int('student_initial_coin', 'NOT_FOUND')}")
print(f"  teacher_initial_coin: {SystemSettings.get_int('teacher_initial_coin', 'NOT_FOUND')}")
print(f"  user_initial_coin: {SystemSettings.get_int('user_initial_coin', 'NOT_FOUND')}")
print(f"  daily_login_reward: {SystemSettings.get_int('daily_login_reward', 'NOT_FOUND')}")
