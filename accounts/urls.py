from django.urls import path

from . import views

urlpatterns = [
    path("register/", views.register_api, name="register_api"),
    path("login/", views.login_api, name="login_api"),
    path("profile/", views.profile_api, name="profile_api"),
    path("profile/update/", views.update_profile_api, name="update_profile_api"),
    path("profile/avatar/", views.upload_avatar_api, name="upload_avatar_api"),
    path("carousel/", views.carousel_api, name="carousel_api"),
    path("my/plants/", views.my_plants_api, name="my_plants_api"),
    path("my/plants/update/", views.update_plant_api, name="update_plant_api"),
    path("my/soil/", views.my_soil_api, name="my_soil_api"),
    path("plant-stories/", views.plant_stories_api, name="plant_stories_api"),

    # QA相关API
    path("qa/posts/", views.qa_posts_list, name="qa_posts_list"),
    path("qa/posts/create/", views.qa_create_post, name="qa_create_post"),
    path("qa/tags/hot/", views.qa_hot_tags, name="qa_hot_tags"),
    path("qa/answerer/rank/", views.qa_answerer_rank, name="qa_answerer_rank"),

    # 问答答案相关API
    path("qa/questions/<int:question_id>/answers/", views.qa_answers_list, name="qa_answers_list"),
    path("qa/questions/<int:question_id>/answer/", views.qa_answer_create, name="qa_answer_create"),
    path("qa/answers/<int:answer_id>/like/", views.qa_answer_like, name="qa_answer_like"),
    path("qa/answers/<int:answer_id>/accept/", views.qa_answer_accept, name="qa_answer_accept"),

    # 兼职任务相关API
    path("qa/tasks/<int:task_id>/assign/", views.qa_task_assign, name="qa_task_assign"),
    path("qa/tasks/<int:task_id>/assignments/", views.qa_task_assignments, name="qa_task_assignments"),
    path("qa/tasks/<int:task_id>/update/", views.qa_task_update, name="qa_task_update"),
    path("qa/tasks/<int:task_id>/delete/", views.qa_task_delete, name="qa_task_delete"),
    path("qa/tasks/assignments/<int:assignment_id>/complete/", views.qa_task_complete, name="qa_task_complete_new"),
    path("qa/tasks/assignments/<int:assignment_id>/cancel/", views.qa_task_cancel, name="qa_task_cancel"),
    path("qa/my/tasks/", views.qa_my_tasks, name="qa_my_tasks"),
    path("qa/my/posts/", views.qa_my_posts, name="qa_my_posts"),
    path("qa/tasks/accept/", views.qa_accept_task, name="qa_accept_task"),
    path("qa/tasks/complete/", views.qa_complete_task, name="qa_complete_task"),

    # 管理员API
    path("admin/dashboard/", views.admin_dashboard_api, name="admin_dashboard_api"),
    path("admin/users/", views.admin_users_api, name="admin_users_api"),
    path("admin/users/<int:user_id>/", views.admin_user_detail_api, name="admin_user_detail_api"),
    path("admin/users/<int:user_id>/edit/", views.admin_user_edit_api, name="admin_user_edit_api"),
    path("admin/users/<int:user_id>/toggle-status/", views.admin_toggle_user_status, name="admin_toggle_user_status"),
    path("admin/users/<int:user_id>/coin-adjust/", views.admin_coin_adjust_api, name="admin_coin_adjust_api"),
    path("admin/coin/batch-reward/", views.admin_batch_coin_reward_api, name="admin_batch_coin_reward_api"),
    path("admin/coin/transactions/", views.admin_coin_transactions_api, name="admin_coin_transactions_api"),
    path("admin/violations/reports/", views.admin_violation_reports_api, name="admin_violation_reports_api"),
    path("admin/violations/penalty/", views.admin_penalty_create_api, name="admin_penalty_create_api"),
    path("admin/teachers/verifications/", views.admin_teacher_verifications_api, name="admin_teacher_verifications_api"),
    path("admin/teachers/verifications/<int:verification_id>/review/", views.admin_teacher_verification_review_api, name="admin_teacher_verification_review_api"),
    path("admin/content/stats/", views.admin_content_stats_api, name="admin_content_stats_api"),
    path("admin/settings/", views.admin_settings_api, name="admin_settings_api"),

    # 商城管理API
    path("admin/shop/products/", views.admin_shop_products_api, name="admin_shop_products_api"),
    path("admin/shop/products/create/", views.admin_shop_product_create_api, name="admin_shop_product_create_api"),
    path("admin/shop/products/<int:product_id>/update/", views.admin_shop_product_update_api, name="admin_shop_product_update_api"),
    path("admin/shop/products/<int:product_id>/delete/", views.admin_shop_product_delete_api, name="admin_shop_product_delete_api"),
    path("admin/shop/orders/", views.admin_shop_orders_api, name="admin_shop_orders_api"),
    path("admin/shop/orders/<int:order_id>/process/", views.admin_shop_order_process_api, name="admin_shop_order_process_api"),

    # 内容审核API
    path("admin/content/pending/", views.admin_content_pending_api, name="admin_content_pending_api"),
    path("admin/content/review/", views.admin_content_review_api, name="admin_content_review_api"),
    path("admin/content/audit-records/", views.admin_content_audit_records_api, name="admin_content_audit_records_api"),

    # 敏感词管理API
    path("admin/sensitive-words/", views.admin_sensitive_words_api, name="admin_sensitive_words_api"),
    path("admin/sensitive-words/create/", views.admin_sensitive_word_create_api, name="admin_sensitive_word_create_api"),
    path("admin/sensitive-words/<int:word_id>/update/", views.admin_sensitive_word_update_api, name="admin_sensitive_word_update_api"),
    path("admin/sensitive-words/<int:word_id>/delete/", views.admin_sensitive_word_delete_api, name="admin_sensitive_word_delete_api"),

    # 获取敏感词列表（前端检查用）
    path("sensitive-words/", views.get_sensitive_words_api, name="get_sensitive_words_api"),

    # 操作日志API
    path("admin/operation-logs/", views.admin_operation_logs_api, name="admin_operation_logs_api"),
    # Feed (动态圈) API
    path("feed/", views.feed_list, name="feed_list"),
    path("feed/create/", views.feed_create, name="feed_create"),
    path("feed/tags/hot/", views.feed_hot_tags, name="feed_hot_tags"),
    path("feed/rank/", views.feed_rank, name="feed_rank"),
    path("feed/<int:post_id>/like/", views.feed_like, name="feed_like"),
    path("feed/<int:post_id>/comments/", views.feed_comments_list, name="feed_comments_list"),
    path("feed/<int:post_id>/comment/", views.feed_comment_create, name="feed_comment_create"),
    path("feed/comment/<int:comment_id>/like/", views.feed_comment_like, name="feed_comment_like"),

    # 关注功能API
    path("follow/<int:user_id>/", views.follow_user, name="follow_user"),
    path("unfollow/<int:user_id>/", views.unfollow_user, name="unfollow_user"),
    path("follow/<int:user_id>/status/", views.follow_status, name="follow_status"),
    path("following/", views.following_list, name="following_list"),
    path("followers/", views.followers_list, name="followers_list"),
]
