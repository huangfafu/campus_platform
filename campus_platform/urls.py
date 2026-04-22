from django.contrib import admin
from django.urls import path, include
from django.views.generic import TemplateView
from django.conf import settings
from django.conf.urls.static import static
from django.http import FileResponse, HttpResponse
from django.views.static import serve
from django.utils.encoding import smart_str
import os
from accounts import views as accounts_views


def safe_media_serve(request, media_path, document_root=None):
    """
    安全地服务媒体文件，对PDF文件设置X-Frame-Options为SAMEORIGIN以便在iframe中预览
    """
    # 安全检查：防止路径遍历攻击
    safe_path = os.path.normpath(media_path)
    if safe_path.startswith('..') or '/' in media_path and safe_path.startswith('..'):
        return HttpResponse("非法路径", status=403)

    # 构建完整文件路径
    if document_root:
        full_path = os.path.join(document_root, safe_path)
    else:
        full_path = safe_path

    # 检查文件是否存在
    if not os.path.exists(full_path) or not os.path.isfile(full_path):
        return HttpResponse("文件不存在", status=404)

    # 根据文件类型设置X-Frame-Options
    file_ext = os.path.splitext(media_path)[1].lower()
    if file_ext == '.pdf':
        # PDF允许在同源iframe中显示
        response = FileResponse(open(full_path, 'rb'), content_type='application/pdf')
        response['X-Frame-Options'] = 'SAMEORIGIN'
    else:
        # 其他文件保持DENY以保证安全
        response = FileResponse(open(full_path, 'rb'), content_type='application/octet-stream')
        response['X-Frame-Options'] = 'DENY'

    # 设置文件名字（用于下载时显示正确的文件名）
    filename = os.path.basename(full_path)
    response['Content-Disposition'] = f'inline; filename="{smart_str(filename)}"'
    return response


urlpatterns = [
    path("django-admin/", admin.site.urls),  # Django管理后台移到django-admin/
    path("api/", include("accounts.urls")),
    path("", TemplateView.as_view(template_name="login.html"), name="login_page"),
    path("register/", TemplateView.as_view(template_name="register.html"), name="register_page"),
    path(
        "student/dashboard/",
        TemplateView.as_view(template_name="student_dashboard.html"),
        name="student_dashboard",
    ),
    path("circle/", TemplateView.as_view(template_name="dynamic_circle.html"), name="circle"),
    path("qa/", TemplateView.as_view(template_name="qa_center.html"), name="qa"),
    path("lostfound/", TemplateView.as_view(template_name="lost_found.html"), name="lost_found"),
    path("resources/", TemplateView.as_view(template_name="resources_center.html"), name="resources"),
    path("resources/my/", TemplateView.as_view(template_name="resources_my.html"), name="resources_my"),
    path("shop/", TemplateView.as_view(template_name="shop_center.html"), name="shop"),
    path("green-shop/", TemplateView.as_view(template_name="green_shop_new.html"), name="green_shop"),
    path("green-shop/story/<int:area_id>/edit/", accounts_views.edit_soil_story_page, name="edit_soil_story"),
    path("admin/soil-areas/add/", TemplateView.as_view(template_name="admin_add_soil_area.html"), name="admin_add_soil_area"),
    path("secondhand/", TemplateView.as_view(template_name="secondhand.html"), name="secondhand"),
    path("profile/", TemplateView.as_view(template_name="profile.html"), name="profile"),
    path("my/", TemplateView.as_view(template_name="my.html"), name="my"),
    # 管理员可视化控制面板（正式功能）
    path("admin/dashboard/", TemplateView.as_view(template_name="admin_dashboard.html"), name="admin_dashboard"),
 
    # 绿色商城API
    path("", include("accounts.green_shop_urls")),
]

# 静态文件和媒体文件URL配置（开发环境）
if settings.DEBUG:
    urlpatterns += static(settings.STATIC_URL, document_root=settings.STATICFILES_DIRS[0])
    # 使用自定义视图服务媒体文件，对PDF设置SAMEORIGIN以便在iframe中预览
    urlpatterns += [
        path(f'{settings.MEDIA_URL.lstrip("/")}<path:media_path>', safe_media_serve, {'document_root': settings.MEDIA_ROOT}, name='safe_media'),
    ]

