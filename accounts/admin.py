from django.contrib import admin
from django.utils.html import format_html

from .models import (
    Profile, PlantStoryLike, CampusMap, SoilArea, AdoptionPlant,
    FleaMarketItem, FleaMarketOrder, FleaMarketFavorite, FleaMarketReview,
    LearningResource, Course, Department, Post, Comment, Answer,
    CoinTransaction, ViolationReport, ViolationPenalty, SystemSettings
)


@admin.register(Profile)
class ProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "role", "student_id", "teacher_id", "coin", "level")
    search_fields = ("user__username", "user__first_name", "user__last_name", "student_id", "teacher_id")
    list_filter = ("role",)

    fieldsets = (
        ('基本信息', {
            'fields': ('user', 'role')
        }),
        ('学号/教师编号', {
            'fields': ('student_id', 'teacher_id'),
            'description': '学生需填写学号，教师需填写教师编号'
        }),
        ('账户信息', {
            'fields': ('coin', 'level')
        }),
        ('个人资料', {
            'fields': ('avatar', 'bio', 'phone', 'default_contact'),
            'classes': ('collapse',)
        }),
        ('学生特定信息', {
            'fields': ('department', 'major', 'grade', 'class_number'),
            'classes': ('collapse',)
        }),
        ('跳蚤市场信誉', {
            'fields': ('flea_market_rating', 'flea_market_reviews_count', 'flea_market_sales_count', 'flea_market_purchases_count'),
            'classes': ('collapse',)
        }),
    )


@admin.register(PlantStoryLike)
class PlantStoryLikeAdmin(admin.ModelAdmin):
    list_display = ('user', 'owner', 'plant_id', 'created_at')
    search_fields = ('user__username', 'owner__username', 'plant_id')
    list_filter = ('created_at',)


@admin.register(CampusMap)
class CampusMapAdmin(admin.ModelAdmin):
    """校园地图管理"""
    list_display = ('name', 'map_width', 'map_height', 'is_active', 'created_at')
    list_filter = ('is_active', 'created_at')
    search_fields = ('name', 'description')
    readonly_fields = ('created_at', 'updated_at')
    
    fieldsets = (
        ('基本信息', {
            'fields': ('name', 'description', 'image')
        }),
        ('地图尺寸', {
            'fields': ('map_width', 'map_height')
        }),
        ('状态', {
            'fields': ('is_active',)
        }),
        ('时间信息', {
            'fields': ('created_at', 'updated_at'),
            'classes': ('collapse',)
        }),
    )


@admin.register(SoilArea)
class SoilAreaAdmin(admin.ModelAdmin):
    """土壤区域管理"""
    list_display = ('name', 'location', 'area_size', 'status', 'price', 'planted_by', 'is_active')
    list_filter = ('status', 'is_active', 'created_at')
    search_fields = ('name', 'location', 'tree_name')
    readonly_fields = ('created_at', 'updated_at', 'planted_at', 'named_at')
    
    fieldsets = (
        ('基本信息', {
            'fields': ('name', 'location', 'area_size', 'price', 'description')
        }),
        ('地图位置', {
            'fields': ('map', 'pos_x', 'pos_y', 'radius'),
            'description': '在地图上的坐标位置（百分比）'
        }),
        ('状态信息', {
            'fields': ('status', 'is_active')
        }),
        ('种植信息', {
            'fields': ('planted_by', 'planted_at', 'planting_deadline', 'tree_name', 'named_at'),
            'classes': ('collapse',)
        }),
        ('关联信息', {
            'fields': ('product', 'created_by'),
            'classes': ('collapse',)
        }),
        ('时间信息', {
            'fields': ('created_at', 'updated_at'),
            'classes': ('collapse',)
        }),
    )
    
    def get_form(self, request, obj=None, **kwargs):
        """自定义表单，设置默认值并让字段可选"""
        form = super().get_form(request, obj, **kwargs)
        if not obj:  # 新建时
            # 从系统设置读取默认值
            default_price = SystemSettings.get_int('soil_default_price', 200)
            default_radius = SystemSettings.get_int('soil_default_radius', 30)
            default_area_size = SystemSettings.get_float('soil_default_area_size', 10.0)
            
            if 'created_by' in form.base_fields:
                form.base_fields['created_by'].initial = request.user
                form.base_fields['created_by'].required = False
            if 'area_size' in form.base_fields:
                form.base_fields['area_size'].initial = default_area_size
                form.base_fields['area_size'].required = False
            if 'price' in form.base_fields:
                form.base_fields['price'].initial = default_price
                form.base_fields['price'].required = False
            if 'radius' in form.base_fields:
                form.base_fields['radius'].initial = default_radius
                form.base_fields['radius'].required = False
        return form
    
    def save_model(self, request, obj, form, change):
        """保存时确保有默认值"""
        if not change:  # 新建时
            # 从系统设置读取默认值
            default_price = SystemSettings.get_int('soil_default_price', 200)
            default_radius = SystemSettings.get_int('soil_default_radius', 30)
            default_area_size = SystemSettings.get_float('soil_default_area_size', 10.0)
            
            if not obj.created_by:
                obj.created_by = request.user
            if not obj.area_size:
                obj.area_size = default_area_size
            if not obj.price:
                obj.price = default_price
            if not obj.radius:
                obj.radius = default_radius
        super().save_model(request, obj, form, change)


@admin.register(AdoptionPlant)
class AdoptionPlantAdmin(admin.ModelAdmin):
    """绿植认养管理"""
    list_display = ('name', 'species', 'location', 'difficulty', 'status', 'adoption_fee', 'adopted_by')
    list_filter = ('status', 'difficulty', 'is_active')
    search_fields = ('name', 'species', 'location')
    readonly_fields = ('created_at', 'updated_at', 'adopted_at')


@admin.register(FleaMarketItem)
class FleaMarketItemAdmin(admin.ModelAdmin):
    """跳蚤市场商品管理"""
    list_display = ('title', 'category', 'price', 'quality', 'seller', 'status', 'views', 'favorites')
    list_filter = ('status', 'category', 'quality', 'created_at')
    search_fields = ('title', 'description', 'seller__username')
    readonly_fields = ('created_at', 'updated_at', 'sold_at', 'views', 'favorites')


@admin.register(FleaMarketOrder)
class FleaMarketOrderAdmin(admin.ModelAdmin):
    """跳蚤市场订单管理"""
    list_display = ('order_number', 'item', 'buyer', 'seller', 'agreed_price', 'status', 'created_at')
    list_filter = ('status', 'payment_method', 'created_at')
    search_fields = ('order_number', 'buyer__username', 'seller__username')
    readonly_fields = ('order_number', 'created_at', 'updated_at', 'completed_at')


@admin.register(Department)
class DepartmentAdmin(admin.ModelAdmin):
    """专业管理"""
    list_display = ('name', 'code', 'is_active', 'created_at')
    list_filter = ('is_active',)
    search_fields = ('name', 'code')


@admin.register(Course)
class CourseAdmin(admin.ModelAdmin):
    """课程管理"""
    list_display = ('name', 'code', 'department', 'credits', 'is_active')
    list_filter = ('department', 'is_active')
    search_fields = ('name', 'code')


@admin.register(LearningResource)
class LearningResourceAdmin(admin.ModelAdmin):
    """学习资料管理"""
    list_display = ('title', 'course', 'type', 'author', 'status', 'downloads', 'rating')
    list_filter = ('status', 'type', 'created_at')
    search_fields = ('title', 'description', 'author__username')
    readonly_fields = ('created_at', 'updated_at', 'downloads', 'views', 'rating', 'rating_count')


@admin.register(Post)
class PostAdmin(admin.ModelAdmin):
    """帖子管理"""
    list_display = ('title', 'section', 'author', 'status', 'views', 'likes', 'created_at')
    list_filter = ('section', 'status', 'is_top', 'is_essence')
    search_fields = ('title', 'content', 'author__username')
    readonly_fields = ('created_at', 'updated_at', 'views', 'likes', 'replies')


@admin.register(Comment)
class CommentAdmin(admin.ModelAdmin):
    """评论管理"""
    list_display = ('content_preview', 'author', 'post', 'status', 'likes', 'created_at')
    list_filter = ('status', 'created_at')
    search_fields = ('content', 'author__username')
    
    def content_preview(self, obj):
        return obj.content[:50] + '...' if len(obj.content) > 50 else obj.content
    content_preview.short_description = '评论内容'


@admin.register(Answer)
class AnswerAdmin(admin.ModelAdmin):
    """问答答案管理"""
    list_display = ('content_preview', 'author', 'question', 'status', 'likes', 'is_accepted')
    list_filter = ('status', 'is_accepted', 'created_at')
    search_fields = ('content', 'author__username')
    
    def content_preview(self, obj):
        return obj.content[:50] + '...' if len(obj.content) > 50 else obj.content
    content_preview.short_description = '答案内容'


@admin.register(CoinTransaction)
class CoinTransactionAdmin(admin.ModelAdmin):
    """虚拟币交易管理"""
    list_display = ('user', 'amount', 'transaction_type', 'description', 'created_at')
    list_filter = ('transaction_type', 'created_at')
    search_fields = ('user__username', 'description')
    readonly_fields = ('created_at',)


@admin.register(ViolationReport)
class ViolationReportAdmin(admin.ModelAdmin):
    """违规举报管理"""
    list_display = ('reporter', 'reported_user', 'violation_type', 'status', 'created_at')
    list_filter = ('status', 'violation_type', 'created_at')
    search_fields = ('reporter__username', 'reported_user__username', 'description')


@admin.register(ViolationPenalty)
class ViolationPenaltyAdmin(admin.ModelAdmin):
    """违规处罚管理"""
    list_display = ('user', 'penalty_type', 'coin_amount', 'duration_days', 'admin_user', 'created_at')
    list_filter = ('penalty_type', 'created_at')
    search_fields = ('user__username', 'reason')


@admin.register(SystemSettings)
class SystemSettingsAdmin(admin.ModelAdmin):
    """系统设置管理"""
    list_display = ('key', 'value', 'description', 'updated_at')
    search_fields = ('key', 'description')
    list_filter = ('updated_at',)
    readonly_fields = ('created_at', 'updated_at')
    
    fieldsets = (
        ('基本信息', {
            'fields': ('key', 'value', 'description')
        }),
        ('时间信息', {
            'fields': ('created_at', 'updated_at'),
            'classes': ('collapse',)
        }),
    )

