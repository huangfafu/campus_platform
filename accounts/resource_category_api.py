"""
学习资源分类管理API（已废弃）

此文件中的所有视图函数已被 accounts/views.py 中的同名函数取代，
并通过 accounts/urls.py 路由注册。本文件保留仅作历史参考，
不应再添加新功能或在 URL 配置中引用此模块。
"""
from django.http import JsonResponse
from django.views.decorators.http import require_http_methods
from django.views.decorators.csrf import csrf_exempt
from django.db.models import Count
import json

from .models import Department, Course, LearningResource


@csrf_exempt
@require_http_methods(["GET", "POST"])
def admin_resource_departments_api(request):
    """院系管理API - 列表和创建"""
    
    # GET - 获取院系列表
    if request.method == "GET":
        try:
            departments = Department.objects.annotate(
                course_count=Count('course')
            ).values('id', 'name', 'code', 'description', 'course_count')
            
            return JsonResponse({
                'success': True,
                'departments': list(departments)
            })
        except Exception as e:
            return JsonResponse({
                'success': False,
                'error': str(e)
            }, status=500)
    
    # POST - 创建院系
    elif request.method == "POST":
        try:
            data = json.loads(request.body)
            name = data.get('name', '').strip()
            code = data.get('code', '').strip()
            description = data.get('description', '').strip()
            
            if not name:
                return JsonResponse({
                    'success': False,
                    'error': '院系名称不能为空'
                }, status=400)
            
            # 检查是否已存在
            if Department.objects.filter(name=name).exists():
                return JsonResponse({
                    'success': False,
                    'error': '该院系已存在'
                }, status=400)
            
            department = Department.objects.create(
                name=name,
                code=code,
                description=description
            )
            
            return JsonResponse({
                'success': True,
                'message': '院系创建成功',
                'department': {
                    'id': department.id,
                    'name': department.name,
                    'code': department.code,
                    'description': department.description
                }
            })
        except Exception as e:
            return JsonResponse({
                'success': False,
                'error': str(e)
            }, status=500)


@csrf_exempt
@require_http_methods(["GET", "PUT", "DELETE"])
def admin_resource_department_detail_api(request, dept_id):
    """院系详情API - 获取、更新、删除"""
    
    try:
        department = Department.objects.get(id=dept_id)
    except Department.DoesNotExist:
        return JsonResponse({
            'success': False,
            'error': '院系不存在'
        }, status=404)
    
    # GET - 获取院系详情
    if request.method == "GET":
        return JsonResponse({
            'success': True,
            'id': department.id,
            'name': department.name,
            'code': department.code,
            'description': department.description
        })
    
    # PUT - 更新院系
    elif request.method == "PUT":
        try:
            data = json.loads(request.body)
            name = data.get('name', '').strip()
            code = data.get('code', '').strip()
            description = data.get('description', '').strip()
            
            if not name:
                return JsonResponse({
                    'success': False,
                    'error': '院系名称不能为空'
                }, status=400)
            
            # 检查名称是否与其他院系重复
            if Department.objects.filter(name=name).exclude(id=dept_id).exists():
                return JsonResponse({
                    'success': False,
                    'error': '该院系名称已存在'
                }, status=400)
            
            department.name = name
            department.code = code
            department.description = description
            department.save()
            
            return JsonResponse({
                'success': True,
                'message': '院系更新成功'
            })
        except Exception as e:
            return JsonResponse({
                'success': False,
                'error': str(e)
            }, status=500)
    
    # DELETE - 删除院系
    elif request.method == "DELETE":
        try:
            # 检查是否有关联的课程
            course_count = Course.objects.filter(department=department).count()
            if course_count > 0:
                return JsonResponse({
                    'success': False,
                    'error': f'该院系下还有{course_count}门课程，无法删除'
                }, status=400)
            
            department.delete()
            
            return JsonResponse({
                'success': True,
                'message': '院系删除成功'
            })
        except Exception as e:
            return JsonResponse({
                'success': False,
                'error': str(e)
            }, status=500)


@csrf_exempt
@require_http_methods(["GET", "POST"])
def admin_resource_courses_api(request):
    """课程管理API - 列表和创建"""
    
    # GET - 获取课程列表
    if request.method == "GET":
        try:
            courses = Course.objects.select_related('department').annotate(
                resource_count=Count('learningresource')
            ).values(
                'id', 'name', 'code', 'credit', 'description',
                'department_id', 'department__name', 'resource_count'
            )
            
            # 格式化数据
            courses_list = []
            for course in courses:
                courses_list.append({
                    'id': course['id'],
                    'name': course['name'],
                    'code': course['code'],
                    'credit': course['credit'],
                    'description': course['description'],
                    'department_id': course['department_id'],
                    'department_name': course['department__name'],
                    'resource_count': course['resource_count']
                })
            
            return JsonResponse({
                'success': True,
                'courses': courses_list
            })
        except Exception as e:
            return JsonResponse({
                'success': False,
                'error': str(e)
            }, status=500)
    
    # POST - 创建课程
    elif request.method == "POST":
        try:
            data = json.loads(request.body)
            name = data.get('name', '').strip()
            department_id = data.get('department_id')
            code = data.get('code', '').strip()
            credit = data.get('credit')
            description = data.get('description', '').strip()
            
            if not name:
                return JsonResponse({
                    'success': False,
                    'error': '课程名称不能为空'
                }, status=400)
            
            if not department_id:
                return JsonResponse({
                    'success': False,
                    'error': '请选择所属院系'
                }, status=400)
            
            # 检查院系是否存在
            try:
                department = Department.objects.get(id=department_id)
            except Department.DoesNotExist:
                return JsonResponse({
                    'success': False,
                    'error': '所选院系不存在'
                }, status=400)
            
            # 检查课程是否已存在
            if Course.objects.filter(name=name, department=department).exists():
                return JsonResponse({
                    'success': False,
                    'error': '该课程已存在'
                }, status=400)
            
            course = Course.objects.create(
                name=name,
                department=department,
                code=code,
                credit=credit,
                description=description
            )
            
            return JsonResponse({
                'success': True,
                'message': '课程创建成功',
                'course': {
                    'id': course.id,
                    'name': course.name,
                    'code': course.code,
                    'credit': course.credit,
                    'description': course.description,
                    'department_id': course.department.id,
                    'department_name': course.department.name
                }
            })
        except Exception as e:
            return JsonResponse({
                'success': False,
                'error': str(e)
            }, status=500)


@csrf_exempt
@require_http_methods(["GET", "PUT", "DELETE"])
def admin_resource_course_detail_api(request, course_id):
    """课程详情API - 获取、更新、删除"""
    
    try:
        course = Course.objects.select_related('department').get(id=course_id)
    except Course.DoesNotExist:
        return JsonResponse({
            'success': False,
            'error': '课程不存在'
        }, status=404)
    
    # GET - 获取课程详情
    if request.method == "GET":
        return JsonResponse({
            'success': True,
            'id': course.id,
            'name': course.name,
            'code': course.code,
            'credit': course.credit,
            'description': course.description,
            'department_id': course.department.id,
            'department_name': course.department.name
        })
    
    # PUT - 更新课程
    elif request.method == "PUT":
        try:
            data = json.loads(request.body)
            name = data.get('name', '').strip()
            department_id = data.get('department_id')
            code = data.get('code', '').strip()
            credit = data.get('credit')
            description = data.get('description', '').strip()
            
            if not name:
                return JsonResponse({
                    'success': False,
                    'error': '课程名称不能为空'
                }, status=400)
            
            if not department_id:
                return JsonResponse({
                    'success': False,
                    'error': '请选择所属院系'
                }, status=400)
            
            # 检查院系是否存在
            try:
                department = Department.objects.get(id=department_id)
            except Department.DoesNotExist:
                return JsonResponse({
                    'success': False,
                    'error': '所选院系不存在'
                }, status=400)
            
            # 检查名称是否与其他课程重复
            if Course.objects.filter(name=name, department=department).exclude(id=course_id).exists():
                return JsonResponse({
                    'success': False,
                    'error': '该课程名称已存在'
                }, status=400)
            
            course.name = name
            course.department = department
            course.code = code
            course.credit = credit
            course.description = description
            course.save()
            
            return JsonResponse({
                'success': True,
                'message': '课程更新成功'
            })
        except Exception as e:
            return JsonResponse({
                'success': False,
                'error': str(e)
            }, status=500)
    
    # DELETE - 删除课程
    elif request.method == "DELETE":
        try:
            # 检查是否有关联的资源
            resource_count = LearningResource.objects.filter(course=course).count()
            if resource_count > 0:
                return JsonResponse({
                    'success': False,
                    'error': f'该课程下还有{resource_count}个学习资源，无法删除'
                }, status=400)
            
            course.delete()
            
            return JsonResponse({
                'success': True,
                'message': '课程删除成功'
            })
        except Exception as e:
            return JsonResponse({
                'success': False,
                'error': str(e)
            }, status=500)

