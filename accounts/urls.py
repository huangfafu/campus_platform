from django.urls import path

from . import views
from . import campus_views

urlpatterns = [
    path("register/", views.register_api, name="register_api"),
    path("login/", views.login_api, name="login_api"),
    path("profile/", views.profile_api, name="profile_api"),
    path("profile/update/", views.update_profile_api, name="update_profile_api"),
    path("profile/avatar/", views.upload_avatar_api, name="upload_avatar_api"),
    path("carousel/", views.carousel_api, name="carousel_api"),
    path("my/plants/", views.my_plants_api, name="my_plants_api"),
    path("my/plants/update/", views.update_plant_api, name="update_plant_api"),
    path("my/plants/delete/", views.delete_plant_api, name="delete_plant_api"),
    path("my/plants/upload-image/", views.upload_plant_image_api, name="upload_plant_image_api"),
    path("my/soil/", views.my_soil_api, name="my_soil_api"),
    path("campus/map/", views.campus_map_api, name="campus_map_api"),
    path("plant-stories/", views.plant_stories_api, name="plant_stories_api"),
    path("plant-stories/like/", views.plant_story_like, name="plant_story_like"),
    path("plant-stories/reward/", views.reward_story_api, name="reward_story_api"),
    path("plant-stories/favorite/", views.plant_story_favorite, name="plant_story_favorite"),
    path("plant-stories/favorites/my/", views.plant_story_my_favorites, name="plant_story_my_favorites"),
    path("plant-stories/<str:story_id>/comments/", views.plant_story_comments, name="plant_story_comments"),
    path("plant-stories/<str:story_id>/comment/", views.plant_story_comment_create, name="plant_story_comment_create"),

    # 每日签到API
    path("checkin/", views.daily_checkin_api, name="daily_checkin_api"),
    path("checkin/status/", views.checkin_status_api, name="checkin_status_api"),

    # QA相关API
    path("qa/posts/", views.qa_posts_list, name="qa_posts_list"),
    path("qa/posts/create/", views.qa_create_post, name="qa_create_post"),
    path("qa/tags/hot/", views.qa_hot_tags, name="qa_hot_tags"),
    path("qa/answerer/rank/", views.qa_answerer_rank, name="qa_answerer_rank"),
    path("qa/task/publisher/rank/", views.qa_task_publisher_rank, name="qa_task_publisher_rank"),

    # 问答答案相关API
    path("qa/questions/<int:question_id>/answers/", views.qa_answers_list, name="qa_answers_list"),
    path("qa/questions/<int:question_id>/answer/", views.qa_answer_create, name="qa_answer_create"),
    path("qa/questions/<int:question_id>/delete/", views.qa_question_delete, name="qa_question_delete"),
    path("qa/answers/<int:answer_id>/like/", views.qa_answer_like, name="qa_answer_like"),
    path("qa/answers/<int:answer_id>/accept/", views.qa_answer_accept, name="qa_answer_accept"),

    # 兼职任务相关API
    path("qa/tasks/<int:task_id>/assign/", views.qa_task_assign, name="qa_task_assign"),
    path("qa/tasks/<int:task_id>/assignments/", views.qa_task_assignments, name="qa_task_assignments"),
    path("qa/tasks/<int:task_id>/update/", views.qa_task_update, name="qa_task_update"),
    path("qa/tasks/<int:task_id>/delete/", views.qa_task_delete, name="qa_task_delete"),
    path("qa/tasks/<int:task_id>/republish/", views.qa_task_republish, name="qa_task_republish"),
    path("qa/tasks/assignments/<int:assignment_id>/complete/", views.qa_task_complete, name="qa_task_complete_new"),
    path("qa/tasks/assignments/<int:assignment_id>/cancel/", views.qa_task_cancel, name="qa_task_cancel"),
    path("qa/my/tasks/", views.qa_my_tasks, name="qa_my_tasks"),
    path("qa/my/posts/", views.qa_my_posts, name="qa_my_posts"),

    # 通知相关API
    path("notifications/", views.qa_notifications, name="qa_notifications"),
    path("notifications/all/", views.qa_notifications_all, name="qa_notifications_all"),
    path("notifications/<int:notification_id>/read/", views.qa_notification_mark_read, name="qa_notification_mark_read"),
    path("notifications/mark-all-read/", views.qa_notification_mark_all_read, name="qa_notification_mark_all_read"),
    path("qa/tasks/accept/", views.qa_accept_task, name="qa_accept_task"),
    path("qa/tasks/complete/", views.qa_complete_task, name="qa_complete_task"),
    path("qa/tasks/abandon/", views.qa_abandon_task, name="qa_abandon_task"),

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

    # ===============================
    # 问答/兼职管理API（新增）
    # ===============================
    path("admin/qa/questions/", views.admin_qa_questions_api, name="admin_qa_questions_api"),
    path("admin/qa/questions/<int:question_id>/delete/", views.admin_qa_question_delete_api, name="admin_qa_question_delete_api"),
    path("admin/qa/questions/<int:question_id>/detail/", views.admin_qa_question_detail_api, name="admin_qa_question_detail_api"),
    path("admin/qa/questions/<int:question_id>/", views.admin_qa_question_detail_api, name="admin_qa_question_detail_api_legacy"),
    path("admin/qa/answers/", views.admin_qa_answers_api, name="admin_qa_answers_api"),
    path("admin/qa/answers/<int:answer_id>/delete/", views.admin_qa_answer_delete_api, name="admin_qa_answer_delete_api"),
    path("admin/qa/tasks/", views.admin_qa_tasks_api, name="admin_qa_tasks_api"),
    path("admin/qa/tasks/<int:task_id>/disable/", views.admin_qa_task_disable_api, name="admin_qa_task_disable_api"),
    path("admin/qa/tasks/<int:task_id>/enable/", views.admin_qa_task_enable_api, name="admin_qa_task_enable_api"),
    path("admin/qa/tasks/<int:task_id>/delete/", views.admin_qa_task_delete_api, name="admin_qa_task_delete_api"),
    path("admin/qa/tasks/<int:task_id>/detail/", views.admin_qa_task_detail_api, name="admin_qa_task_detail_api"),
    path("admin/qa/tasks/<int:task_id>/", views.admin_qa_task_detail_api, name="admin_qa_task_detail_api_legacy"),
    path("admin/qa/stats/", views.admin_qa_stats_api, name="admin_qa_stats_api"),

    # ===============================
    # 失物招领管理API（新增）
    # ===============================
    path("admin/lostfound/items/", views.admin_lostfound_items_api, name="admin_lostfound_items_api"),
    path("admin/lostfound/items/<int:item_id>/update-status/", views.admin_lostfound_update_status_api, name="admin_lostfound_update_status_api"),
    path("admin/lostfound/items/<int:item_id>/delete/", views.admin_lostfound_delete_api, name="admin_lostfound_delete_api"),
    path("admin/lostfound/items/<int:item_id>/", views.admin_lostfound_item_detail_api, name="admin_lostfound_item_detail_api"),
    path("admin/lostfound/stats/", views.admin_lostfound_stats_api, name="admin_lostfound_stats_api"),

    # ===============================
    # 学习资源管理API（新增）
    # ===============================
    path("admin/resources/", views.admin_resources_api, name="admin_resources_api"),
    path("admin/resources/reports/", views.admin_resource_reports_api, name="admin_resource_reports_api"),
    path("admin/resources/reports/<int:report_id>/handle/", views.admin_resource_report_handle_api, name="admin_resource_report_handle_api"),
    path("admin/resources/<int:resource_id>/", views.admin_resource_detail_api, name="admin_resource_detail_api"),
    path("admin/resources/<int:resource_id>/approve/", views.admin_resource_approve_api, name="admin_resource_approve_api"),
    path("admin/resources/<int:resource_id>/reject/", views.admin_resource_reject_api, name="admin_resource_reject_api"),
    path("admin/resources/<int:resource_id>/delete/", views.admin_resource_delete_api, name="admin_resource_delete_api"),
    path("admin/resources/categories/", views.admin_resource_categories_api, name="admin_resource_categories_api"),
    path("admin/resources/departments/", views.admin_resource_departments_api, name="admin_resource_departments_api"),
    path("admin/resources/departments/<int:dept_id>/", views.admin_resource_department_detail_api, name="admin_resource_department_detail_api"),
    path("admin/resources/courses/", views.admin_resource_courses_api, name="admin_resource_courses_api"),
    path("admin/resources/courses/<int:course_id>/", views.admin_resource_course_detail_api, name="admin_resource_course_detail_api"),
    path("admin/resources/stats/", views.admin_resources_stats_api, name="admin_resources_stats_api"),

    # ===============================
    # 违规举报管理扩展API（新增）
    # ===============================
    path("admin/violations/reports/pending/", views.admin_violation_reports_pending_api, name="admin_violation_reports_pending_api"),
    path("admin/violations/reports/<int:report_id>/handle/", views.admin_violation_report_handle_api, name="admin_violation_report_handle_api"),
    path("admin/violations/blacklist/", views.admin_violation_blacklist_api, name="admin_violation_blacklist_api"),
    path("admin/violations/blacklist/add/", views.admin_violation_blacklist_add_api, name="admin_violation_blacklist_add_api"),
    path("admin/violations/blacklist/<int:user_id>/remove/", views.admin_violation_blacklist_remove_api, name="admin_violation_blacklist_remove_api"),
    path("admin/violations/penalties/", views.admin_violation_penalties_api, name="admin_violation_penalties_api"),
    path("admin/violations/stats/", views.admin_violation_stats_api, name="admin_violation_stats_api"),

    # ===============================
    # 跳蚤市场管理API（新增）
    # ===============================
    path("admin/flea-market/items/", views.admin_flea_market_items_api, name="admin_flea_market_items_api"),
    path("admin/flea-market/items/<int:item_id>/", views.admin_flea_market_item_detail_api, name="admin_flea_market_item_detail_api"),
    path("admin/flea-market/items/<int:item_id>/toggle/", views.admin_flea_market_item_toggle_api, name="admin_flea_market_item_toggle_api"),
    path("admin/flea-market/items/<int:item_id>/delete/", views.admin_flea_market_item_delete_api, name="admin_flea_market_item_delete_api"),
    path("admin/flea-market/orders/", views.admin_flea_market_orders_api, name="admin_flea_market_orders_api"),
    path("admin/flea-market/orders/<int:order_id>/", views.admin_flea_market_order_detail_api, name="admin_flea_market_order_detail_api"),
    path("admin/flea-market/orders/<int:order_id>/update-status/", views.admin_flea_market_order_update_status_api, name="admin_flea_market_order_update_status_api"),
    path("admin/flea-market/reviews/", views.admin_flea_market_reviews_api, name="admin_flea_market_reviews_api"),
    path("admin/flea-market/reports/", views.admin_flea_market_reports_api, name="admin_flea_market_reports_api"),
    path("admin/flea-market/reports/<int:report_id>/handle/", views.admin_flea_market_report_handle_api, name="admin_flea_market_report_handle_api"),
    path("admin/flea-market/stats/", views.admin_flea_market_stats_api, name="admin_flea_market_stats_api"),

    # ===============================
    # 动态圈管理API（新增）
    # ===============================
    path("admin/feed/posts/", views.admin_feed_posts_api, name="admin_feed_posts_api"),
    path("admin/feed/posts/<int:post_id>/", views.admin_feed_post_detail_api, name="admin_feed_post_detail_api"),
    path("admin/feed/posts/<int:post_id>/delete/", views.admin_feed_post_delete_api, name="admin_feed_post_delete_api"),
    path("admin/feed/posts/<int:post_id>/top/", views.admin_feed_post_top_api, name="admin_feed_post_top_api"),
    path("admin/feed/posts/<int:post_id>/essence/", views.admin_feed_post_essence_api, name="admin_feed_post_essence_api"),
    path("admin/feed/comments/", views.admin_feed_comments_api, name="admin_feed_comments_api"),
    path("admin/feed/comments/<int:comment_id>/delete/", views.admin_feed_comment_delete_api, name="admin_feed_comment_delete_api"),
    path("admin/feed/tags/", views.admin_feed_tags_api, name="admin_feed_tags_api"),
    path("admin/feed/tags/create/", views.admin_feed_tag_create_api, name="admin_feed_tag_create_api"),
    path("admin/feed/tags/<int:tag_id>/update/", views.admin_feed_tag_update_api, name="admin_feed_tag_update_api"),
    path("admin/feed/tags/<int:tag_id>/delete/", views.admin_feed_tag_delete_api, name="admin_feed_tag_delete_api"),
    path("admin/feed/tags/<int:tag_id>/toggle/", views.admin_feed_tag_toggle_api, name="admin_feed_tag_toggle_api"),
    path("admin/feed/carousel/", views.admin_feed_carousel_api, name="admin_feed_carousel_api"),
    path("admin/feed/carousel/add/", views.admin_feed_carousel_add_api, name="admin_feed_carousel_add_api"),
    path("admin/feed/carousel/<int:carousel_id>/delete/", views.admin_feed_carousel_delete_api, name="admin_feed_carousel_delete_api"),
    path("admin/feed/carousel/<int:carousel_id>/toggle/", views.admin_feed_carousel_toggle_api, name="admin_feed_carousel_toggle_api"),
    path("admin/feed/stats/", views.admin_feed_stats_api, name="admin_feed_stats_api"),

    # ===============================
    # 商城管理扩展API（新增）
    # ===============================
    path("admin/shop/products/<int:product_id>/review/", views.admin_shop_product_review_api, name="admin_shop_product_review_api"),
    path("admin/shop/products/<int:product_id>/feature/", views.admin_shop_product_feature_api, name="admin_shop_product_feature_api"),
    path("admin/shop/orders/<int:order_id>/refund/", views.admin_shop_order_refund_api, name="admin_shop_order_refund_api"),
    path("admin/shop/orders/<int:order_id>/cancel/", views.admin_shop_order_cancel_api, name="admin_shop_order_cancel_api"),
    path("admin/shop/orders/<int:order_id>/complete/", views.admin_shop_order_complete_api, name="admin_shop_order_complete_api"),
    path("admin/shop/stats/", views.admin_shop_stats_api, name="admin_shop_stats_api"),

    # ===============================
    # 用户管理扩展API（新增）
    # ===============================
    path("admin/users/create/", views.admin_user_create_api, name="admin_user_create_api"),
    path("admin/users/<int:user_id>/reset-password/", views.admin_user_reset_password_api, name="admin_user_reset_password_api"),
    path("admin/users/<int:user_id>/ban/", views.admin_user_ban_api, name="admin_user_ban_api"),
    path("admin/users/<int:user_id>/unban/", views.admin_user_unban_api, name="admin_user_unban_api"),
    path("admin/users/export/", views.admin_users_export_api, name="admin_users_export_api"),
    path("admin/users/import/", views.admin_users_import_api, name="admin_users_import_api"),
    path("admin/users/batch-action/", views.admin_users_batch_action_api, name="admin_users_batch_action_api"),
    path("admin/users/<int:user_id>/activity/", views.admin_user_activity_api, name="admin_user_activity_api"),

    # ===============================
    # 数据统计API（新增）
    # ===============================
    path("admin/stats/dashboard/", views.admin_stats_dashboard_api, name="admin_stats_dashboard_api"),
    path("admin/stats/users/", views.admin_stats_users_api, name="admin_stats_users_api"),
    path("admin/stats/content/", views.admin_stats_content_api, name="admin_stats_content_api"),
    path("admin/stats/finance/", views.admin_stats_finance_api, name="admin_stats_finance_api"),
    path("admin/stats/activity/", views.admin_stats_activity_api, name="admin_stats_activity_api"),
    path("admin/stats/export/", views.admin_stats_export_api, name="admin_stats_export_api"),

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

    # 失物招领相关API
    path("lostfound/", views.lostfound_list, name="lostfound_list"),
    path("lostfound/create/", views.lostfound_create, name="lostfound_create"),
    path("lostfound/stats/", views.lostfound_stats, name="lostfound_stats"),
    path("lostfound/update_status/", views.lostfound_update_status, name="lostfound_update_status"),
    path("lostfound/recent_resolved/", views.lostfound_recent_resolved, name="lostfound_recent_resolved"),
    path("lostfound/finder_contact/", views.lostfound_finder_contact, name="lostfound_finder_contact"),

    # 树木和土壤管理API
    path("trees/", views.trees_list_api, name="trees_list_api"),
    path("trees/plant/", views.tree_plant_api, name="tree_plant_api"),
    path("trees/name/", views.tree_name_api, name="tree_name_api"),
    path("trees/<int:tree_id>/growth/", views.tree_growth_api, name="tree_growth_api"),

    # 绿植认养API
    path("adoption/plants/", views.adoption_plants_list_api, name="adoption_plants_list_api"),
    path("adoption/adopt/", views.adopt_plant_api, name="adopt_plant_api"),
    path("adoption/my/", views.my_adoptions_api, name="my_adoptions_api"),
    # 公开商城商品列表（前端 /api/shop/items/ 调用）
    path("shop/items/", views.shop_items_api, name="shop_items_api"),
    path("shop/items/<int:product_id>/", views.shop_item_detail_api, name="shop_item_detail_api"),
    path("warehouse/items/", views.warehouse_items_api, name="warehouse_items_api"),
    path("warehouse/items/<int:item_id>/use/", views.warehouse_use_api, name="warehouse_use_api"),
    # 公开商城购买与订单接口
    path("shop/buy/", views.shop_buy_api, name="shop_buy_api"),
    path("shop/orders/", views.shop_orders_api, name="shop_orders_api"),
    path("shop/orders/<int:order_id>/name/", views.shop_order_name_api, name="shop_order_name_api"),
    path("shop/orders/<int:order_id>/claim-soil/", views.shop_order_claim_soil_api, name="shop_order_claim_soil_api"),

    # 管理员土壤管理API
    # 地图数据API（学生端）
    path("map/soil/data/", views.map_soil_data_api, name="map_soil_data_api"),
    
    # 校园地图配置管理（新版）
    path("admin/campus/maps/<int:map_id>/", views.campus_map_detail, name="campus_map_detail"),
    path("admin/campus/maps/create/", views.campus_map_create_or_update, name="campus_map_create"),
    path("admin/campus/maps/<int:map_id>/update/", views.campus_map_create_or_update, name="campus_map_update"),
    path("admin/campus/maps/<int:map_id>/toggle/", views.campus_map_toggle_status, name="campus_map_toggle"),
    path("admin/campus/maps/<int:map_id>/delete/", views.campus_map_delete, name="campus_map_delete"),

    # 土壤区域管理（操作接口，用于指定土壤区域的修改/删除/切换状态）
    path("admin/soil/areas/create/", views.admin_soil_area_create_api, name="admin_soil_area_create_api"),
    path("admin/soil/areas/<int:area_id>/update/", views.admin_soil_area_update_api, name="admin_soil_area_update_api"),
    path("admin/soil/areas/<int:area_id>/delete/", views.admin_soil_area_delete_api, name="admin_soil_area_delete_api"),
    path("admin/soil/areas/<int:area_id>/toggle/", views.admin_soil_area_toggle_api, name="admin_soil_area_toggle_api"),
    
    # 校园地图管理的土壤区域删除（新增，支持URL参数）
    path("admin/soil-areas/<int:area_id>/delete/", campus_views.admin_soil_area_delete_api, name="admin_soil_area_delete_by_id"),
    # 管理员地图管理API
    path("admin/maps/", views.admin_maps_list_api, name="admin_maps_list_api"),

    # 管理员绿植认养管理API
    path("admin/adoption/plants/", views.admin_adoption_plants_api, name="admin_adoption_plants_api"),
    path("admin/adoption/plants/create/", views.admin_adoption_plant_create_api, name="admin_adoption_plant_create_api"),
    path("admin/adoption/plants/<int:plant_id>/update/", views.admin_adoption_plant_update_api, name="admin_adoption_plant_update_api"),
    path("admin/adoption/plants/<int:plant_id>/delete/", views.admin_adoption_plant_delete_api, name="admin_adoption_plant_delete_api"),
    path("admin/adoption/plants/<int:plant_id>/toggle/", views.admin_adoption_plant_toggle_api, name="admin_adoption_plant_toggle_api"),

    # 学习资料相关API
    path("resources/", views.resources_list, name="resources_list"),
    path("resources/my/list/", views.resources_my_list, name="resources_my_list"),
    path("resources/my/favorites/", views.resources_my_favorites, name="resources_my_favorites"),
    path("resources/my/", views.resources_my, name="resources_my"),
    path("resources/create/", views.resources_create, name="resources_create"),
    path("resources/upload/", views.resources_upload, name="resources_upload"),
    path("resources/courses/", views.resources_courses, name="resources_courses"),
    path("resources/<int:resource_id>/download/", views.resources_download, name="resources_download"),
    path("resources/<int:resource_id>/preview/", views.resources_preview, name="resources_preview"),
    path("resources/<int:resource_id>/file/", views.resources_file_access, name="resources_file_access"),
    path("resources/<int:resource_id>/content/", views.resources_file_content, name="resources_file_content"),
    path("resources/<int:resource_id>/like/", views.resources_like, name="resources_like"),
    path("resources/<int:resource_id>/dislike/", views.resources_dislike, name="resources_dislike"),
    path("resources/<int:resource_id>/favorite/", views.resources_favorite, name="resources_favorite"),
    path("resources/<int:resource_id>/rate/", views.resources_rate, name="resources_rate"),
    path("resources/<int:resource_id>/report/", views.resources_report, name="resources_report"),
    path("resources/<int:resource_id>/manage/", views.resources_user_detail, name="resources_user_detail"),

    # 专业管理（管理员）
    path("departments/", views.departments_list, name="departments_list"),
    path("departments/create/", views.departments_create, name="departments_create"),
    path("departments/<int:department_id>/update/", views.departments_update, name="departments_update"),
    path("departments/<int:department_id>/delete/", views.departments_delete, name="departments_delete"),

    # 课程管理（管理员）
    path("courses/", views.courses_list, name="courses_list"),
    path("courses/create/", views.courses_create, name="courses_create"),
    path("courses/<int:course_id>/update/", views.courses_update, name="courses_update"),
    path("courses/<int:course_id>/delete/", views.courses_delete, name="courses_delete"),

    # 跳蚤市场相关API
    path("flea-market/items/", views.flea_market_items_list, name="flea_market_items_list"),
    path("flea-market/items/create/", views.flea_market_create_item, name="flea_market_create_item"),
    path("flea-market/items/<int:item_id>/", views.flea_market_item_detail, name="flea_market_item_detail"),
    path("flea-market/items/<int:item_id>/update/", views.flea_market_update_item, name="flea_market_update_item"),
    path("flea-market/items/<int:item_id>/delete/", views.flea_market_delete_item, name="flea_market_delete_item"),
    path("flea-market/items/<int:item_id>/favorite/", views.flea_market_favorite_item, name="flea_market_favorite_item"),
    path("flea-market/items/<int:item_id>/view/", views.flea_market_view_item, name="flea_market_view_item"),
    path("flea-market/orders/create/", views.flea_market_create_order, name="flea_market_create_order"),
    path("flea-market/orders/<int:order_id>/", views.flea_market_order_detail, name="flea_market_order_detail"),
    path("flea-market/orders/<int:order_id>/status/", views.flea_market_update_order_status, name="flea_market_update_order_status"),
    path("flea-market/orders/<int:order_id>/review/", views.flea_market_create_review, name="flea_market_create_review"),
    path("flea-market/my/items/", views.flea_market_my_items, name="flea_market_my_items"),
    path("flea-market/my/favorites/", views.flea_market_my_favorites, name="flea_market_my_favorites"),
    path("flea-market/my/orders/", views.flea_market_my_orders, name="flea_market_my_orders"),
    path("flea-market/categories/", views.flea_market_categories, name="flea_market_categories"),
    path("flea-market/stats/", views.flea_market_stats, name="flea_market_stats"),
    path("flea-market/upload-image/", views.flea_market_upload_image, name="flea_market_upload_image"),
    
    # 商品举报
    path("flea-market/items/<int:item_id>/report/", views.flea_market_report_item, name="flea_market_report_item"),
    path("flea-market/reports/my/", views.flea_market_my_reports, name="flea_market_my_reports"),
    path("flea-market/reports/pending/", views.flea_market_pending_reports, name="flea_market_pending_reports"),
    path("flea-market/reports/<int:report_id>/handle/", views.flea_market_handle_report, name="flea_market_handle_report"),
    
    # 用户信誉和评价
    path("flea-market/user/<int:user_id>/reputation/", views.flea_market_user_reputation, name="flea_market_user_reputation"),
    path("flea-market/user/<int:user_id>/reviews/", views.flea_market_user_reviews, name="flea_market_user_reviews"),
    path("flea-market/rate/", views.flea_market_create_rating, name="flea_market_create_rating"),
    
    # ===============================
    # 地图和商城集成API
    # ===============================
    path("map/areas/", views.map_areas_list, name="map_areas_list"),
    path("map/areas/create/", views.map_area_create, name="map_area_create"),
    path("map/areas/<int:area_id>/update/", views.map_area_update, name="map_area_update"),
    path("map/areas/<int:area_id>/delete/", views.map_area_delete, name="map_area_delete"),
    # 管理员统计数据API
    path("admin/stats/", views.get_admin_stats, name="get_admin_stats"),
    
    # ===============================
    # 校园地图和绿植管理API（完善版）
    # ===============================
    
    # 校园地图配置
    path("admin/campus/maps/", campus_views.admin_campus_maps_list_api, name="admin_campus_maps_list_api"),
    
    # 校园边界管理
    path("admin/campus/boundary/", campus_views.admin_campus_boundary_api, name="admin_campus_boundary_api"),
    
    # 建筑物管理（支持GET/POST/PUT/DELETE）
    path("admin/campus/buildings/", campus_views.admin_campus_buildings_api, name="admin_campus_buildings_api"),
    path("admin/campus/buildings/<int:building_id>/", campus_views.admin_campus_buildings_api, name="admin_campus_building_detail_api"),
    
    # 土壤区域管理（支持GET/POST/PUT/DELETE）
    path("admin/soil/areas/", campus_views.admin_soil_areas_api, name="admin_soil_areas_api"),
    path("admin/soil/areas/<int:area_id>/", campus_views.admin_soil_areas_api, name="admin_soil_area_detail_api"),
    
    # 综合数据API（学生端和管理端通用）
    path("admin/campus/data/", campus_views.admin_campus_data_api, name="admin_campus_data_api"),
    
    # 学生端校园地图
    path("campus/map/student/", views.student_campus_map_view, name="student_campus_map"),
    
    # ===============================
    # 绿植故事管理API
    # ===============================
    path("admin/plant-stories/", views.admin_plant_stories_api, name="admin_plant_stories_api"),
    path("admin/plant-stories/<int:owner_id>/<str:plant_id>/", views.admin_plant_story_detail_api, name="admin_plant_story_detail_api"),
    path("admin/plant-stories/<int:owner_id>/<str:plant_id>/delete/", views.admin_plant_story_delete_api, name="admin_plant_story_delete_api"),
    path("admin/plant-stories/reports/", views.admin_plant_story_reports_api, name="admin_plant_story_reports_api"),
    path("admin/plant-stories/reports/<int:report_id>/handle/", views.admin_plant_story_report_handle_api, name="admin_plant_story_report_handle_api"),
    path("admin/plant-stories/stats/", views.admin_plant_story_stats_api, name="admin_plant_story_stats_api"),
]
