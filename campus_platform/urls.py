from django.contrib import admin
from django.urls import path, include
from django.views.generic import TemplateView
from django.conf import settings
from django.conf.urls.static import static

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
    path("shop/", TemplateView.as_view(template_name="shop_center.html"), name="shop"),
    path("secondhand/", TemplateView.as_view(template_name="secondhand.html"), name="secondhand"),
    path("profile/", TemplateView.as_view(template_name="profile.html"), name="profile"),
    path("my/", TemplateView.as_view(template_name="my.html"), name="my"),
    path("debug/", TemplateView.as_view(template_name="debug_issues.html"), name="debug"),
    path("debug-follow/", TemplateView.as_view(template_name="debug_follow_ui.html"), name="debug_follow"),
    path("test-answer/", TemplateView.as_view(template_name="test_answer_ui.html"), name="test_answer"),
    path("answer-preview/", TemplateView.as_view(template_name="answer_style_preview.html"), name="answer_preview"),
    path("test-answer-style/", TemplateView.as_view(template_name="test_answer_display_style.html"), name="test_answer_style"),
    path("test-answer-toggle/", TemplateView.as_view(template_name="test_answer_form_toggle.html"), name="test_answer_toggle"),
    path("button-demo/", TemplateView.as_view(template_name="button_toggle_demo.html"), name="button_demo"),
    path("collapsed-demo/", TemplateView.as_view(template_name="collapsed_answers_demo.html"), name="collapsed_demo"),
    path("button-position-demo/", TemplateView.as_view(template_name="answer_button_position_demo.html"), name="button_position_demo"),
    path("answers-visibility-demo/", TemplateView.as_view(template_name="answers_visibility_demo.html"), name="answers_visibility_demo"),
    path("final-collapsed-demo/", TemplateView.as_view(template_name="final_answers_collapsed_demo.html"), name="final_collapsed_demo"),
    path("filter-buttons-demo/", TemplateView.as_view(template_name="filter_buttons_demo.html"), name="filter_buttons_demo"),
    path("admin/dashboard/", TemplateView.as_view(template_name="admin_dashboard.html"), name="admin_dashboard"),
]

# 媒体文件URL配置（开发环境）
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)

