import json
from django.contrib.auth.models import User
from django.contrib.auth import authenticate
from accounts.models import Profile

results = {}

# 1) 重置 admin 密码为 Admin123456!
try:
    u = User.objects.get(username='admin')
    u.set_password('Admin123456!')
    u.save()
    results['admin_reset'] = 'ok'
except Exception as e:
    results['admin_reset'] = str(e)

# 2) 测试 admin 登录
try:
    au = authenticate(username='admin', password='Admin123456!')
    results['admin_auth'] = True if au else False
    if au:
        results['admin_is_active'] = au.is_active
        results['admin_is_staff'] = au.is_staff
    else:
        uu = User.objects.get(username='admin')
        results['admin_is_active'] = uu.is_active
        results['admin_is_staff'] = uu.is_staff
except Exception as e:
    results['admin_auth_error'] = str(e)

# 3) 确保存在 student1 用户并测试登录
created_student = False
try:
    us = User.objects.get(username='student1')
except User.DoesNotExist:
    us = User.objects.create_user('student1', 'student1@example.com', 'Student123!')
    created_student = True
    Profile.objects.get_or_create(user=us, defaults={'role':'student', 'coin':100})
results['student_created'] = created_student
stu = authenticate(username='student1', password='Student123!')
results['student_auth'] = True if stu else False

# 4) 确保存在 teacher1 用户并测试登录
created_teacher = False
try:
    ut = User.objects.get(username='teacher1')
except User.DoesNotExist:
    ut = User.objects.create_user('teacher1', 'teacher1@example.com', 'Teacher123!')
    created_teacher = True
    Profile.objects.get_or_create(user=ut, defaults={'role':'teacher', 'coin':500, 'teacher_id':'T2024002'})
results['teacher_created'] = created_teacher
tte = authenticate(username='teacher1', password='Teacher123!')
results['teacher_auth'] = True if tte else False

print(json.dumps(results, ensure_ascii=True))

