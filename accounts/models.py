import json

from django.db import models
from django.contrib.auth.models import User
from django.utils import timezone


class Profile(models.Model):
    ROLE_CHOICES = [
        ("student", "学生"),
        ("teacher", "教师"),
        ("admin", "管理员"),
    ]

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="profile")
    role = models.CharField(max_length=20, choices=ROLE_CHOICES)

    # 用户资料字段
    avatar = models.ImageField(upload_to="avatars/", null=True, blank=True, verbose_name="头像")
    phone = models.CharField(max_length=20, null=True, blank=True, verbose_name="联系电话")
    bio = models.TextField(null=True, blank=True, verbose_name="个人简介")
    default_contact = models.TextField(blank=True, verbose_name="默认联系方式", help_text="用户在接单时默认填写的联系方式")

    # 统计字段
    coin = models.IntegerField(default=0, verbose_name="虚拟币")
    level = models.IntegerField(default=1, verbose_name="等级")
    posts_count = models.IntegerField(default=0, verbose_name="发帖数")
    active_today = models.IntegerField(default=0, verbose_name="今日活跃")
    last_checkin_date = models.DateField(null=True, blank=True, verbose_name="最后签到日期", help_text="用于判断是否已签到")
    last_login_reward_date = models.DateField(null=True, blank=True, verbose_name="最后登录奖励日期", help_text="用于判断是否已发放每日登录奖励")

    # 教师编号（仅教师需要）
    teacher_id = models.CharField(max_length=20, null=True, blank=True, unique=True, verbose_name="教师编号")

    # 学号（仅学生需要）
    student_id = models.CharField(max_length=20, null=True, blank=True, unique=True, verbose_name="学号")

    # 拥有的绿植（用TextField存储JSON字符串）
    owned_plants = models.TextField(default="[]", verbose_name="拥有的绿植", help_text="存储用户拥有的绿植信息（JSON格式）")

    # 拥有的土壤（用TextField存储JSON字符串）
    owned_soil = models.TextField(default="[]", verbose_name="拥有的土壤", help_text="存储用户拥有的土壤信息（JSON格式）")
    
    # 管理员的上级管理员（用于构建管理员层级）
    managed_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL,
                                   related_name='managed_admins', verbose_name="上级管理员")
    
    # 跳蚤市场信誉字段
    flea_market_rating = models.DecimalField(max_digits=3, decimal_places=2, default=0, verbose_name="信誉评分")
    flea_market_reviews_count = models.IntegerField(default=0, verbose_name="评价次数")
    flea_market_sales_count = models.IntegerField(default=0, verbose_name="成功卖出数")
    flea_market_purchases_count = models.IntegerField(default=0, verbose_name="成功购买数")
    
    def __str__(self) -> str:
        return f"{self.user.username} ({self.get_role_display()})"


class CoinTransaction(models.Model):
    """虚拟币交易记录"""
    TRANSACTION_TYPES = [
        ('reward', '奖励'),
        ('penalty', '处罚'),
        ('post', '发帖消费'),
        ('answer', '回答奖励'),
        ('task', '任务奖励'),
        ('purchase', '购买消费'),
        ('admin_adjust', '管理员调整'),
        ('batch_reward', '批量奖励'),
    ]

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='coin_transactions')
    amount = models.IntegerField(verbose_name="交易金额")
    transaction_type = models.CharField(max_length=20, choices=TRANSACTION_TYPES, verbose_name="交易类型")
    description = models.CharField(max_length=200, verbose_name="交易描述")
    created_at = models.DateTimeField(default=timezone.now, verbose_name="交易时间")
    admin_user = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL,
                                   related_name='admin_transactions', verbose_name="操作管理员")

    def __str__(self):
        return f"{self.user.username} - {self.get_transaction_type_display()} {self.amount}币"

    class Meta:
        ordering = ['-created_at']
        verbose_name = "虚拟币交易"
        verbose_name_plural = "虚拟币交易记录"


class ViolationReport(models.Model):
    """违规举报记录"""
    STATUS_CHOICES = [
        ('pending', '待处理'),
        ('investigating', '调查中'),
        ('resolved', '已处理'),
        ('dismissed', '已驳回'),
    ]

    VIOLATION_TYPES = [
        ('spam', '垃圾广告'),
        ('harassment', '骚扰行为'),
        ('inappropriate', '不当内容'),
        ('copyright', '版权侵权'),
        ('fraud', '诈骗行为'),
        ('other', '其他违规'),
    ]

    reporter = models.ForeignKey(User, on_delete=models.CASCADE, related_name='reports_made', verbose_name="举报人")
    reported_user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='reports_received', verbose_name="被举报人")
    violation_type = models.CharField(max_length=20, choices=VIOLATION_TYPES, verbose_name="违规类型")
    description = models.TextField(verbose_name="举报描述")
    evidence = models.TextField(blank=True, verbose_name="证据描述")
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending', verbose_name="处理状态")
    created_at = models.DateTimeField(default=timezone.now, verbose_name="举报时间")
    resolved_at = models.DateTimeField(null=True, blank=True, verbose_name="处理时间")
    resolved_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL,
                                    related_name='resolved_reports', verbose_name="处理管理员")
    resolution_note = models.TextField(blank=True, verbose_name="处理备注")

    def __str__(self):
        return f"举报 {self.reported_user.username} - {self.get_violation_type_display()}"

    class Meta:
        ordering = ['-created_at']
        verbose_name = "违规举报"
        verbose_name_plural = "违规举报记录"


class ViolationPenalty(models.Model):
    """违规处罚记录"""
    PENALTY_TYPES = [
        ('warning', '警告'),
        ('coin_deduct', '扣除虚拟币'),
        ('mute', '禁言'),
        ('ban', '封禁账号'),
        ('delete_content', '删除内容'),
    ]

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='penalties', verbose_name="处罚用户")
    penalty_type = models.CharField(max_length=20, choices=PENALTY_TYPES, verbose_name="处罚类型")
    reason = models.TextField(verbose_name="处罚原因")
    coin_amount = models.IntegerField(default=0, verbose_name="扣除虚拟币数量")
    duration_days = models.IntegerField(default=0, verbose_name="处罚时长(天)")
    created_at = models.DateTimeField(default=timezone.now, verbose_name="处罚时间")
    expires_at = models.DateTimeField(null=True, blank=True, verbose_name="到期时间")
    admin_user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='issued_penalties', verbose_name="执行管理员")
    related_report = models.ForeignKey(ViolationReport, null=True, blank=True, on_delete=models.SET_NULL, verbose_name="相关举报")

    def __str__(self):
        return f"{self.user.username} - {self.get_penalty_type_display()}"

    class Meta:
        ordering = ['-created_at']
        verbose_name = "违规处罚"
        verbose_name_plural = "违规处罚记录"


class TeacherVerification(models.Model):
    """教师认证审核"""
    STATUS_CHOICES = [
        ('pending', '待审核'),
        ('approved', '已通过'),
        ('rejected', '已拒绝'),
        ('needs_info', '需要补充信息'),
    ]

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='teacher_verification')
    teacher_id = models.CharField(max_length=20, verbose_name="教师工号")
    department = models.CharField(max_length=100, verbose_name="所属部门")
    position = models.CharField(max_length=50, verbose_name="职位")
    verification_documents = models.TextField(blank=True, verbose_name="证明材料")
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending', verbose_name="审核状态")
    submitted_at = models.DateTimeField(default=timezone.now, verbose_name="提交时间")
    reviewed_at = models.DateTimeField(null=True, blank=True, verbose_name="审核时间")
    reviewed_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL,
                                    related_name='reviewed_verifications', verbose_name="审核管理员")
    review_notes = models.TextField(blank=True, verbose_name="审核备注")

    def __str__(self):
        return f"{self.user.username} - {self.teacher_id} ({self.get_status_display()})"

    class Meta:
        ordering = ['-submitted_at']
        verbose_name = "教师认证"
        verbose_name_plural = "教师认证审核"


# ===============================
# 商城相关模型
# ===============================

class Product(models.Model):
    """商品模型"""
    CATEGORY_CHOICES = [
        ('digital', '数字商品'),
        ('physical', '实体商品'),
        ('service', '服务'),
        ('other', '其他'),
    ]

    STATUS_CHOICES = [
        ('active', '上架中'),
        ('inactive', '已下架'),
        ('pending', '待审核'),
    ]

    name = models.CharField(max_length=200, verbose_name="商品名称")
    description = models.TextField(verbose_name="商品描述")
    price = models.IntegerField(verbose_name="价格（虚拟币）")
    category = models.CharField(max_length=20, choices=CATEGORY_CHOICES, default='other', verbose_name="商品分类")
    image = models.ImageField(upload_to="products/", null=True, blank=True, verbose_name="商品图片")
    stock = models.IntegerField(default=1, verbose_name="库存数量")
    is_featured = models.BooleanField(default=False, verbose_name="是否推荐")
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending', verbose_name="商品状态")

    # 创建者信息
    created_by = models.ForeignKey(User, on_delete=models.CASCADE, related_name='created_products', verbose_name="创建者")
    created_at = models.DateTimeField(default=timezone.now, verbose_name="创建时间")
    updated_at = models.DateTimeField(auto_now=True, verbose_name="更新时间")

    # 审核信息
    reviewed_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL,
                                    related_name='reviewed_products', verbose_name="审核管理员")
    reviewed_at = models.DateTimeField(null=True, blank=True, verbose_name="审核时间")
    review_notes = models.TextField(blank=True, verbose_name="审核备注")

    def __str__(self):
        return f"{self.name} ({self.get_category_display()})"

    class Meta:
        ordering = ['-created_at']
        verbose_name = "商品"
        verbose_name_plural = "商品列表"


class Order(models.Model):
    """订单模型"""
    STATUS_CHOICES = [
        ('pending', '待处理'),
        ('processing', '处理中'),
        ('completed', '已完成'),
        ('cancelled', '已取消'),
        ('refunded', '已退款'),
    ]

    order_number = models.CharField(max_length=50, unique=True, verbose_name="订单号")
    buyer = models.ForeignKey(User, on_delete=models.CASCADE, related_name='orders', verbose_name="买家")
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name='orders', verbose_name="商品")
    quantity = models.IntegerField(default=1, verbose_name="购买数量")
    total_price = models.IntegerField(verbose_name="总价（虚拟币）")
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending', verbose_name="订单状态")

    # 订单信息
    contact_info = models.TextField(blank=True, verbose_name="联系方式")
    delivery_address = models.TextField(blank=True, verbose_name="收货地址")
    notes = models.TextField(blank=True, verbose_name="备注信息")

    created_at = models.DateTimeField(default=timezone.now, verbose_name="下单时间")
    updated_at = models.DateTimeField(auto_now=True, verbose_name="更新时间")

    # 处理信息
    processed_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL,
                                     related_name='processed_orders', verbose_name="处理管理员")
    processed_at = models.DateTimeField(null=True, blank=True, verbose_name="处理时间")
    processing_notes = models.TextField(blank=True, verbose_name="处理备注")

    def save(self, *args, **kwargs):
        if not self.order_number:
            # 生成订单号：ORD + 年月日时分秒微秒 + 用户ID后4位（防止同秒并发重复）
            timestamp = timezone.now().strftime('%Y%m%d%H%M%S%f')
            user_suffix = str(self.buyer.id).zfill(4)[-4:]
            self.order_number = f"ORD{timestamp}{user_suffix}"
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.order_number} - {self.buyer.username}"

    class Meta:
        ordering = ['-created_at']
        verbose_name = "订单"
        verbose_name_plural = "订单记录"


# ===============================
# 内容审核相关模型
# ===============================

class Post(models.Model):
    """帖子/内容模型"""
    SECTION_CHOICES = [
        ('dynamic', '动态圈'),
        ('qa', '问答中心'),
        ('resource', '资源中心'),
        ('lost_found', '失物招领'),
        ('job', '兼职中心'),
    ]

    STATUS_CHOICES = [
        ('pending', '待审核'),
        ('approved', '已通过'),
        ('rejected', '已驳回'),
    ]

    title = models.CharField(max_length=200, verbose_name="标题")
    content = models.TextField(verbose_name="内容")
    section = models.CharField(max_length=20, choices=SECTION_CHOICES, verbose_name="所属板块")
    author = models.ForeignKey(User, on_delete=models.CASCADE, related_name='posts', verbose_name="作者")

    # 图片字段（用于动态圈等）
    image = models.ImageField(upload_to='posts/', null=True, blank=True, verbose_name="图片")

    # 统计信息
    views = models.IntegerField(default=0, verbose_name="浏览量")
    likes = models.IntegerField(default=0, verbose_name="点赞数")
    replies = models.IntegerField(default=0, verbose_name="回复数")

    # 审核信息
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending', verbose_name="审核状态")
    reviewed_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL,
                                    related_name='reviewed_posts', verbose_name="审核管理员")
    reviewed_at = models.DateTimeField(null=True, blank=True, verbose_name="审核时间")
    review_notes = models.TextField(blank=True, verbose_name="审核备注")

    # 其他信息
    tags = models.CharField(max_length=500, blank=True, verbose_name="标签")
    reward_money = models.DecimalField(max_digits=8, decimal_places=2, default=0, verbose_name="悬赏金额(元)", help_text="人民币金额")
    is_top = models.BooleanField(default=False, verbose_name="置顶")
    is_essence = models.BooleanField(default=False, verbose_name="精华")

    # 兼职任务特定字段
    task_limit = models.IntegerField(default=1, verbose_name="任务人数限制", help_text="最多允许多少人接单")
    deadline_hours = models.IntegerField(default=6, verbose_name="完成时限(小时)", help_text="从接单开始计算的完成时限")
    contact_info = models.TextField(blank=True, verbose_name="联系方式", help_text="发布者的联系方式，仅对接单者可见")
    job_admin_disabled = models.BooleanField(
        default=False,
        verbose_name="管理员下架兼职",
        help_text="为真时学生端任务列表不展示；与删除不同，可重新上架",
    )
    publisher_disabled = models.BooleanField(
        default=False,
        verbose_name="发布者下架兼职",
        help_text="发布者手动下架任务，任务不在广场展示，但可在我的发布中查看",
    )

    created_at = models.DateTimeField(default=timezone.now, verbose_name="发布时间")
    updated_at = models.DateTimeField(auto_now=True, verbose_name="更新时间")

    def __str__(self):
        return f"{self.title} ({self.author.username})"

    class Meta:
        ordering = ['-created_at']
        verbose_name = "帖子"
        verbose_name_plural = "帖子管理"


class Comment(models.Model):
    """评论模型"""
    STATUS_CHOICES = [
        ('pending', '待审核'),
        ('approved', '已通过'),
        ('rejected', '已驳回'),
    ]

    content = models.TextField(verbose_name="评论内容")
    author = models.ForeignKey(User, on_delete=models.CASCADE, related_name='comments', verbose_name="评论者")
    post = models.ForeignKey(Post, on_delete=models.CASCADE, related_name='comments', verbose_name="所属帖子")

    # 审核信息
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending', verbose_name="审核状态")
    reviewed_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL,
                                    related_name='reviewed_comments', verbose_name="审核管理员")
    reviewed_at = models.DateTimeField(null=True, blank=True, verbose_name="审核时间")
    review_notes = models.TextField(blank=True, verbose_name="审核备注")

    # 回复信息
    parent_comment = models.ForeignKey('self', null=True, blank=True, on_delete=models.CASCADE,
                                       related_name='replies', verbose_name="父评论")

    created_at = models.DateTimeField(default=timezone.now, verbose_name="评论时间")
    updated_at = models.DateTimeField(auto_now=True, verbose_name="更新时间")

    def __str__(self):
        return f"评论：{self.content[:50]}... ({self.author.username})"

    class Meta:
        ordering = ['created_at']
        verbose_name = "评论"
        verbose_name_plural = "评论管理"

    # 点赞数
    likes = models.IntegerField(default=0, verbose_name="点赞数")


class PostLike(models.Model):
    """帖子点赞记录"""
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='post_likes', verbose_name="点赞用户")
    post = models.ForeignKey(Post, on_delete=models.CASCADE, related_name='user_likes', verbose_name="点赞帖子")
    created_at = models.DateTimeField(default=timezone.now, verbose_name="点赞时间")

    class Meta:
        ordering = ['-created_at']
        verbose_name = "帖子点赞"
        verbose_name_plural = "帖子点赞记录"

    def __str__(self):
        return f"{self.user.username} 点赞 {self.post.title}"


class CommentLike(models.Model):
    """评论点赞记录"""
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='comment_likes', verbose_name="点赞用户")
    comment = models.ForeignKey(Comment, on_delete=models.CASCADE, related_name='user_likes', verbose_name="点赞评论")
    created_at = models.DateTimeField(default=timezone.now, verbose_name="点赞时间")

    class Meta:
        ordering = ['-created_at']
        verbose_name = "评论点赞"
        verbose_name_plural = "评论点赞记录"

    def __str__(self):
        return f"{self.user.username} 点赞评论 {self.comment.id}"


class PlantStoryLike(models.Model):
    """绿植故事点赞记录（将来用于替代在 Profile.owned_plants 中的 liked_by 列表）"""
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='plant_story_likes', verbose_name="点赞用户")
    owner = models.ForeignKey(User, on_delete=models.CASCADE, related_name='received_plant_story_likes', verbose_name="被点赞的故事所属用户")
    plant_id = models.CharField(max_length=64, verbose_name="绿植 ID（用于与 profile.owned_plants 中的 id 对应）")
    created_at = models.DateTimeField(default=timezone.now, verbose_name="点赞时间")

    class Meta:
        unique_together = ('user', 'owner', 'plant_id')
        ordering = ['-created_at']
        verbose_name = "绿植故事点赞"
        verbose_name_plural = "绿植故事点赞记录"

    def __str__(self):
        return f"{self.user.username} 点赞 绿植 {self.plant_id} (属 {self.owner.username})"


class PlantStoryFavorite(models.Model):
    """绿植故事收藏记录"""
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='plant_story_favorites', verbose_name="收藏用户")
    owner = models.ForeignKey(User, on_delete=models.CASCADE, related_name='received_plant_story_favorites', verbose_name="被收藏的故事所属用户")
    plant_id = models.CharField(max_length=64, verbose_name="绿植 ID")
    created_at = models.DateTimeField(default=timezone.now, verbose_name="收藏时间")

    class Meta:
        unique_together = ('user', 'owner', 'plant_id')
        ordering = ['-created_at']
        verbose_name = "绿植故事收藏"
        verbose_name_plural = "绿植故事收藏记录"

    def __str__(self):
        return f"{self.user.username} 收藏 绿植 {self.plant_id} (属 {self.owner.username})"


class PlantStoryComment(models.Model):
    """绿植故事评论"""
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='plant_story_comments', verbose_name="评论用户")
    owner = models.ForeignKey(User, on_delete=models.CASCADE, related_name='received_plant_story_comments', verbose_name="被评论的故事所属用户")
    plant_id = models.CharField(max_length=64, verbose_name="绿植 ID")
    content = models.TextField(verbose_name="评论内容")
    created_at = models.DateTimeField(default=timezone.now, verbose_name="评论时间")
    updated_at = models.DateTimeField(default=timezone.now, verbose_name="更新时间")

    class Meta:
        ordering = ['created_at']
        verbose_name = "绿植故事评论"
        verbose_name_plural = "绿植故事评论"

    def __str__(self):
        return f"{self.user.username} 评论 绿植 {self.plant_id}: {self.content[:20]}..."


class ContentAuditRecord(models.Model):
    """内容审核记录"""
    CONTENT_TYPE_CHOICES = [
        ('post', '帖子'),
        ('comment', '评论'),
        ('product', '商品'),
    ]

    ACTION_CHOICES = [
        ('approve', '通过'),
        ('reject', '驳回'),
        ('delete', '删除'),
    ]

    content_type = models.CharField(max_length=20, choices=CONTENT_TYPE_CHOICES, verbose_name="内容类型")
    content_id = models.IntegerField(verbose_name="内容ID")
    content_title = models.CharField(max_length=200, verbose_name="内容标题")
    content_author = models.ForeignKey(User, on_delete=models.CASCADE, related_name='content_audit_records', verbose_name="内容作者")

    action = models.CharField(max_length=20, choices=ACTION_CHOICES, verbose_name="审核操作")
    reason = models.TextField(verbose_name="审核理由")
    violation_type = models.CharField(max_length=50, blank=True, verbose_name="违规类型")

    auditor = models.ForeignKey(User, on_delete=models.CASCADE, related_name='audit_records', verbose_name="审核管理员")
    audited_at = models.DateTimeField(default=timezone.now, verbose_name="审核时间")

    def __str__(self):
        return f"{self.get_content_type_display()}审核：{self.content_title}"

    class Meta:
        ordering = ['-audited_at']
        verbose_name = "审核记录"
        verbose_name_plural = "内容审核记录"


# ===============================
# 敏感词管理模型
# ===============================

class SensitiveWord(models.Model):
    """敏感词库"""
    CATEGORY_CHOICES = [
        ('political', '政治敏感'),
        ('advertisement', '广告敏感'),
        ('inappropriate', '不当内容'),
        ('other', '其他'),
    ]

    LEVEL_CHOICES = [
        ('high', '高'),
        ('medium', '中'),
        ('low', '低'),
    ]

    word = models.CharField(max_length=100, unique=True, verbose_name="敏感词")
    category = models.CharField(max_length=20, choices=CATEGORY_CHOICES, default='other', verbose_name="分类")
    level = models.CharField(max_length=20, choices=LEVEL_CHOICES, default='medium', verbose_name="级别")
    description = models.CharField(max_length=200, blank=True, verbose_name="描述说明")

    is_active = models.BooleanField(default=True, verbose_name="是否启用")
    created_by = models.ForeignKey(User, on_delete=models.CASCADE, related_name='created_sensitive_words', verbose_name="创建者")
    created_at = models.DateTimeField(default=timezone.now, verbose_name="创建时间")

    # 统计信息
    trigger_count = models.IntegerField(default=0, verbose_name="触发次数")
    last_triggered = models.DateTimeField(null=True, blank=True, verbose_name="最后触发时间")

    def __str__(self):
        return f"{self.word} ({self.get_level_display()})"

    class Meta:
        ordering = ['-created_at']
        verbose_name = "敏感词"
        verbose_name_plural = "敏感词管理"


# ===============================
# 操作日志模型
# ===============================

class OperationLog(models.Model):
    """管理员操作日志"""
    MODULE_CHOICES = [
        ('user', '用户管理'),
        ('content', '内容管理'),
        ('shop', '商城管理'),
        ('system', '系统设置'),
        ('violation', '违规管理'),
        ('teacher', '教师管理'),
    ]

    ACTION_CHOICES = [
        ('create', '创建'),
        ('update', '更新'),
        ('delete', '删除'),
        ('approve', '通过'),
        ('reject', '驳回'),
        ('ban', '封禁'),
        ('unban', '解封'),
        ('adjust', '调整'),
        ('login', '登录'),
        ('logout', '登出'),
    ]

    operator = models.ForeignKey(User, on_delete=models.CASCADE, related_name='operation_logs', verbose_name="操作人")
    module = models.CharField(max_length=20, choices=MODULE_CHOICES, verbose_name="操作模块")
    action = models.CharField(max_length=20, choices=ACTION_CHOICES, verbose_name="操作类型")

    description = models.TextField(verbose_name="操作描述")
    target_type = models.CharField(max_length=50, blank=True, verbose_name="目标类型")
    target_id = models.IntegerField(null=True, blank=True, verbose_name="目标ID")

    ip_address = models.GenericIPAddressField(verbose_name="IP地址")
    user_agent = models.TextField(blank=True, verbose_name="用户代理")

    created_at = models.DateTimeField(default=timezone.now, verbose_name="操作时间")

    def __str__(self):
        return f"{self.operator.username} - {self.get_module_display()} - {self.get_action_display()}"

    class Meta:
        ordering = ['-created_at']
        verbose_name = "操作日志"
        verbose_name_plural = "管理员操作日志"


class UserFollow(models.Model):
    """用户关注关系"""
    follower = models.ForeignKey(User, on_delete=models.CASCADE, related_name='following', verbose_name="关注者")
    followed = models.ForeignKey(User, on_delete=models.CASCADE, related_name='followers', verbose_name="被关注者")
    created_at = models.DateTimeField(default=timezone.now, verbose_name="关注时间")

    class Meta:
        unique_together = ('follower', 'followed')  # 确保不能重复关注
        ordering = ['-created_at']
        verbose_name = "用户关注"
        verbose_name_plural = "用户关注关系"

    def __str__(self):
        return f"{self.follower.username} 关注 {self.followed.username}"


# ===============================
# 问答/兼职板块相关模型
# ===============================

class Answer(models.Model):
    """问答答案模型"""
    STATUS_CHOICES = [
        ('pending', '待审核'),
        ('approved', '已通过'),
        ('rejected', '已驳回'),
    ]

    content = models.TextField(verbose_name="答案内容")
    author = models.ForeignKey(User, on_delete=models.CASCADE, related_name='answers', verbose_name="回答者")
    question = models.ForeignKey(Post, on_delete=models.CASCADE, related_name='answers', verbose_name="所属问题")

    # 审核信息
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending', verbose_name="审核状态")
    reviewed_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL,
                                    related_name='reviewed_answers', verbose_name="审核管理员")
    reviewed_at = models.DateTimeField(null=True, blank=True, verbose_name="审核时间")
    review_notes = models.TextField(blank=True, verbose_name="审核备注")

    # 统计信息
    likes = models.IntegerField(default=0, verbose_name="点赞数")
    is_accepted = models.BooleanField(default=False, verbose_name="是否被采纳")
    reward_coins = models.IntegerField(default=0, verbose_name="获得奖励虚拟币")

    created_at = models.DateTimeField(default=timezone.now, verbose_name="回答时间")
    updated_at = models.DateTimeField(auto_now=True, verbose_name="更新时间")

    def __str__(self):
        return f"答案：{self.content[:50]}... ({self.author.username})"

    class Meta:
        ordering = ['-likes', '-created_at']  # 按点赞数和时间排序
        verbose_name = "问答答案"
        verbose_name_plural = "问答答案管理"


class AnswerLike(models.Model):
    """答案点赞记录"""
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='answer_likes', verbose_name="点赞用户")
    answer = models.ForeignKey(Answer, on_delete=models.CASCADE, related_name='user_likes', verbose_name="点赞答案")
    created_at = models.DateTimeField(default=timezone.now, verbose_name="点赞时间")

    class Meta:
        ordering = ['-created_at']
        verbose_name = "答案点赞"
        verbose_name_plural = "答案点赞记录"

    def __str__(self):
        return f"{self.user.username} 点赞答案 {self.answer.id}"


class TaskAssignment(models.Model):
    """兼职任务分配记录"""
    STATUS_CHOICES = [
        ('pending', '待接受'),
        ('accepted', '已接受'),
        ('in_progress', '进行中'),
        ('completed', '已完成'),
        ('cancelled', '已取消'),
    ]

    task = models.ForeignKey(Post, on_delete=models.CASCADE, related_name='assignments', verbose_name="任务")
    assignee = models.ForeignKey(User, on_delete=models.CASCADE, related_name='assigned_tasks', verbose_name="执行者")
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending', verbose_name="任务状态")

    # 任务完成信息
    completed_at = models.DateTimeField(null=True, blank=True, verbose_name="完成时间")
    completion_notes = models.TextField(blank=True, verbose_name="完成说明")

    # 奖励信息
    reward_money = models.DecimalField(max_digits=8, decimal_places=2, default=0, verbose_name="奖励金额(元)", help_text="人民币金额")
    assignee_contact = models.TextField(blank=True, verbose_name="接单者联系方式", help_text="接单者提供的联系方式")
    contact_shared = models.BooleanField(default=False, verbose_name="已推送联系方式", help_text="是否已向接单者推送发布者联系方式")
    contact_shared_at = models.DateTimeField(null=True, blank=True, verbose_name="联系方式推送时间")
    rewarded_at = models.DateTimeField(null=True, blank=True, verbose_name="奖励发放时间")

    created_at = models.DateTimeField(default=timezone.now, verbose_name="分配时间")
    updated_at = models.DateTimeField(auto_now=True, verbose_name="更新时间")

    def __str__(self):
        return f"{self.assignee.username} - {self.task.title}"

    class Meta:
        unique_together = ('task', 'assignee')  # 一个任务只能分配给一个人一次
        ordering = ['-created_at']
        verbose_name = "任务分配"
        verbose_name_plural = "任务分配记录"


class Notification(models.Model):
    """通知记录"""
    NOTIFICATION_TYPES = [
        ('task_cancelled', '任务被取消'),
        ('task_completed', '任务已完成'),
        ('task_accepted', '任务被接受'),
        ('story_reward', '故事被打赏'),
        ('system', '系统通知'),
        ('lostfound_finder', '有人捡到您的物品'),
    ]

    recipient = models.ForeignKey(User, on_delete=models.CASCADE, related_name='notifications', verbose_name="接收者")
    notification_type = models.CharField(max_length=20, choices=NOTIFICATION_TYPES, verbose_name="通知类型")
    title = models.CharField(max_length=200, verbose_name="通知标题")
    content = models.TextField(verbose_name="通知内容")
    related_task = models.ForeignKey('Post', null=True, blank=True, on_delete=models.SET_NULL, verbose_name="相关任务")
    related_assignment = models.ForeignKey('TaskAssignment', null=True, blank=True, on_delete=models.SET_NULL, verbose_name="相关任务分配")
    related_lostfound = models.ForeignKey('LostFound', null=True, blank=True, on_delete=models.SET_NULL, verbose_name="相关失物招领")
    is_read = models.BooleanField(default=False, verbose_name="是否已读")
    created_at = models.DateTimeField(default=timezone.now, verbose_name="创建时间")

    class Meta:
        ordering = ['-created_at']
        verbose_name = "通知"
        verbose_name_plural = "通知记录"

    def __str__(self):
        return f"{self.recipient.username}: {self.title}"


# ============ 跳蚤市场模型 ============

class FleaMarketItem(models.Model):
    """跳蚤市场商品"""

    CATEGORY_CHOICES = [
        ('books', '书籍资料'),
        ('electronics', '电子产品'),
        ('clothing', '衣物鞋帽'),
        ('sports', '运动用品'),
        ('daily', '生活用品'),
        ('furniture', '家具电器'),
        ('beauty', '美妆护肤'),
        ('other', '其他'),
    ]

    STATUS_CHOICES = [
        ('active', '上架中'),
        ('sold', '已售出'),
        ('inactive', '已下架'),
        ('expired', '已过期'),
    ]

    QUALITY_CHOICES = [
        ('new', '全新'),
        ('like_new', '九成新'),
        ('good', '八成新'),
        ('fair', '六成新'),
        ('poor', '其他'),
    ]

    # 基本信息
    title = models.CharField(max_length=200, verbose_name="商品标题")
    description = models.TextField(verbose_name="商品描述")
    category = models.CharField(max_length=20, choices=CATEGORY_CHOICES, verbose_name="商品分类")

    # 价格信息
    price = models.DecimalField(max_digits=8, decimal_places=2, verbose_name="价格（元）")
    negotiable = models.BooleanField(default=False, verbose_name="可议价")

    # 商品属性
    quality = models.CharField(max_length=20, choices=QUALITY_CHOICES, default='good', verbose_name="商品成色")
    brand = models.CharField(max_length=100, blank=True, verbose_name="品牌")
    model = models.CharField(max_length=100, blank=True, verbose_name="型号")

    # 联系方式
    contact_info = models.TextField(verbose_name="联系方式")

    # 交易信息
    trade_location = models.CharField(max_length=200, verbose_name="交易地点", help_text="建议填写宿舍楼或校园具体位置")
    delivery_available = models.BooleanField(default=False, verbose_name="支持邮寄")

    # 图片
    images = models.TextField(blank=True, verbose_name="商品图片", help_text="存储图片URL的JSON字符串")

    # 用户和状态
    seller = models.ForeignKey(User, on_delete=models.CASCADE, related_name='flea_market_items', verbose_name="卖家")
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='active', verbose_name="商品状态")

    # 统计信息
    views = models.IntegerField(default=0, verbose_name="浏览次数")
    favorites = models.IntegerField(default=0, verbose_name="收藏次数")

    # 时间戳
    created_at = models.DateTimeField(default=timezone.now, verbose_name="发布时间")
    updated_at = models.DateTimeField(auto_now=True, verbose_name="更新时间")
    sold_at = models.DateTimeField(null=True, blank=True, verbose_name="售出时间")

    def __str__(self):
        return f"{self.title} - {self.seller.username}"

    class Meta:
        ordering = ['-created_at']
        verbose_name = "跳蚤市场商品"
        verbose_name_plural = "跳蚤市场商品"

    def get_images_list(self):
        """获取图片URL列表"""
        if not self.images:
            return []
        try:
            return json.loads(self.images)
        except:
            return []

    def increment_views(self):
        """增加浏览次数"""
        self.views += 1
        self.save(update_fields=['views'])

    def increment_favorites(self):
        """增加收藏次数"""
        self.favorites += 1
        self.save(update_fields=['favorites'])

    def decrement_favorites(self):
        """减少收藏次数"""
        if self.favorites > 0:
            self.favorites -= 1
            self.save(update_fields=['favorites'])


class FleaMarketFavorite(models.Model):
    """跳蚤市场收藏记录"""
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='flea_market_favorites', verbose_name="用户")
    item = models.ForeignKey(FleaMarketItem, on_delete=models.CASCADE, related_name='user_favorites', verbose_name="商品")
    created_at = models.DateTimeField(default=timezone.now, verbose_name="收藏时间")

    class Meta:
        unique_together = ('user', 'item')
        ordering = ['-created_at']
        verbose_name = "商品收藏"
        verbose_name_plural = "商品收藏记录"

    def __str__(self):
        return f"{self.user.username} 收藏 {self.item.title}"


class FleaMarketOrder(models.Model):
    """跳蚤市场订单"""

    STATUS_CHOICES = [
        ('pending', '待确认'),
        ('confirmed', '已确认'),
        ('completed', '已完成'),
        ('cancelled', '已取消'),
    ]

    PAYMENT_CHOICES = [
        ('cash', '现金'),
        ('transfer', '转账'),
        ('online', '在线支付'),
    ]

    order_number = models.CharField(max_length=50, unique=True, verbose_name="订单号")
    item = models.ForeignKey(FleaMarketItem, on_delete=models.CASCADE, related_name='orders', verbose_name="商品")
    buyer = models.ForeignKey(User, on_delete=models.CASCADE, related_name='flea_market_orders', verbose_name="买家")
    seller = models.ForeignKey(User, on_delete=models.CASCADE, related_name='sold_orders', verbose_name="卖家")

    # 交易信息
    quantity = models.IntegerField(default=1, verbose_name="数量")
    agreed_price = models.DecimalField(max_digits=8, decimal_places=2, verbose_name="成交价格")
    payment_method = models.CharField(max_length=20, choices=PAYMENT_CHOICES, default='cash', verbose_name="支付方式")

    # 联系方式
    buyer_contact = models.TextField(verbose_name="买家联系方式")
    seller_contact = models.TextField(verbose_name="卖家联系方式")

    # 交易地点和时间
    trade_location = models.CharField(max_length=200, verbose_name="交易地点")
    trade_datetime = models.DateTimeField(null=True, blank=True, verbose_name="约定交易时间")

    # 状态
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending', verbose_name="订单状态")
    notes = models.TextField(blank=True, verbose_name="备注信息")

    # 时间戳
    created_at = models.DateTimeField(default=timezone.now, verbose_name="下单时间")
    updated_at = models.DateTimeField(auto_now=True, verbose_name="更新时间")
    completed_at = models.DateTimeField(null=True, blank=True, verbose_name="完成时间")

    def save(self, *args, **kwargs):
        if not self.order_number:
            # 生成订单号：FM + 年月日时分秒 + 用户ID后4位
            timestamp = timezone.now().strftime('%Y%m%d%H%M%S')
            user_suffix = str(self.buyer.id).zfill(4)[-4:]
            self.order_number = f"FM{timestamp}{user_suffix}"
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.order_number} - {self.item.title}"

    class Meta:
        ordering = ['-created_at']
        verbose_name = "跳蚤市场订单"
        verbose_name_plural = "跳蚤市场订单"


class FleaMarketReview(models.Model):
    """跳蚤市场评价"""

    RATING_CHOICES = [
        (1, '1星'),
        (2, '2星'),
        (3, '3星'),
        (4, '4星'),
        (5, '5星'),
    ]

    order = models.OneToOneField(FleaMarketOrder, on_delete=models.CASCADE, related_name='review', verbose_name="订单")
    reviewer = models.ForeignKey(User, on_delete=models.CASCADE, related_name='flea_market_reviews', verbose_name="评价人")
    reviewed_user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='received_reviews', verbose_name="被评价人")

    rating = models.IntegerField(choices=RATING_CHOICES, verbose_name="评分")
    content = models.TextField(verbose_name="评价内容")

    # 是否匿名评价
    is_anonymous = models.BooleanField(default=False, verbose_name="匿名评价")

    created_at = models.DateTimeField(default=timezone.now, verbose_name="评价时间")

    def __str__(self):
        return f"{self.reviewer.username} 对 {self.reviewed_user.username} 的评价"

    class Meta:
        ordering = ['-created_at']
        verbose_name = "商品评价"
        verbose_name_plural = "商品评价"


class FleaMarketReport(models.Model):
    """跳蚤市场商品举报"""
    
    REASON_CHOICES = [
        ('spam', '垃圾广告'),
        ('fake', '虚假商品'),
        ('price', '价格欺诈'),
        ('contact', '联系方式无效'),
        ('copyright', '侵犯版权'),
        ('other', '其他'),
    ]
    
    STATUS_CHOICES = [
        ('pending', '待处理'),
        ('reviewed', '已审查'),
        ('dismissed', '已驳回'),
        ('action_taken', '已处理'),
    ]
    
    item = models.ForeignKey(FleaMarketItem, on_delete=models.CASCADE, related_name='reports', verbose_name="被举报商品")
    reporter = models.ForeignKey(User, on_delete=models.CASCADE, related_name='flea_market_reports', verbose_name="举报人")
    
    reason = models.CharField(max_length=20, choices=REASON_CHOICES, verbose_name="举报原因")
    description = models.TextField(verbose_name="详细说明")
    
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending', verbose_name="处理状态")
    admin_note = models.TextField(blank=True, verbose_name="处理备注")
    handled_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name='handled_reports', verbose_name="处理人")
    
    created_at = models.DateTimeField(default=timezone.now, verbose_name="举报时间")
    handled_at = models.DateTimeField(null=True, blank=True, verbose_name="处理时间")

    class Meta:
        ordering = ['-created_at']
        verbose_name = "商品举报"
        verbose_name_plural = "商品举报记录"

    def __str__(self):
        return f"{self.reporter.username} 举报 {self.item.title}"


# ============ 失物招领模型 ============

class LostFound(models.Model):
    """失物招领信息"""
    TYPE_CHOICES = [
        ('lost', '丢失'),
        ('found', '招领'),
    ]

    CATEGORY_CHOICES = [
        ('card', '校园卡/学生证'),
        ('key', '钥匙'),
        ('electronics', '电子产品'),
        ('wallet', '钱包'),
        ('clothing', '衣物'),
        ('stationery', '文具'),
        ('umbrella', '雨伞'),
        ('water_bottle', '水杯/水壶'),
        ('other', '其他'),
    ]

    CAMPUS_CHOICES = [
        ('main', '主校区'),
        ('east', '东校区'),
        ('west', '西校区'),
    ]

    STATUS_CHOICES = [
        ('active', '进行中'),
        ('resolved', '已找回'),
        ('expired', '已过期'),
    ]

    # 基本信息
    type = models.CharField(max_length=10, choices=TYPE_CHOICES, verbose_name="类型")
    category = models.CharField(max_length=20, choices=CATEGORY_CHOICES, verbose_name="物品分类")
    item = models.CharField(max_length=100, verbose_name="物品名称")
    place = models.CharField(max_length=100, verbose_name="地点")
    campus = models.CharField(max_length=10, choices=CAMPUS_CHOICES, verbose_name="校区")

    # 时间信息
    datetime = models.DateTimeField(verbose_name="丢失/发现时间")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="发布时间")
    updated_at = models.DateTimeField(auto_now=True, verbose_name="更新时间")

    # 描述信息
    description = models.TextField(verbose_name="详细描述")
    contact = models.TextField(verbose_name="联系方式")

    # 图片
    image = models.ImageField(upload_to='lostfound/', null=True, blank=True, verbose_name="物品图片")

    # 状态和用户
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default='active', verbose_name="状态")
    author = models.ForeignKey(User, on_delete=models.CASCADE, related_name='lostfound_posts', verbose_name="发布者")

    # 统计信息
    views = models.IntegerField(default=0, verbose_name="浏览次数")

    class Meta:
        ordering = ['-created_at']
        verbose_name = "失物招领"
        verbose_name_plural = "失物招领信息"

    def __str__(self):
        return f"{self.get_type_display()}: {self.item} - {self.author.username}"


class Department(models.Model):
    """专业/院系信息"""
    name = models.CharField(max_length=100, unique=True, verbose_name="专业名称")
    code = models.CharField(max_length=20, blank=True, verbose_name="专业代码")
    description = models.TextField(blank=True, verbose_name="专业描述")
    is_active = models.BooleanField(default=True, verbose_name="是否激活")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="创建时间")
    updated_at = models.DateTimeField(auto_now=True, verbose_name="更新时间")

    class Meta:
        ordering = ['name']
        verbose_name = "专业"
        verbose_name_plural = "专业管理"

    def __str__(self):
        return f"{self.name} ({self.code})" if self.code else self.name


class Course(models.Model):
    """课程信息"""
    name = models.CharField(max_length=100, verbose_name="课程名称")
    code = models.CharField(max_length=20, blank=True, verbose_name="课程代码")
    description = models.TextField(blank=True, verbose_name="课程描述")
    department = models.ForeignKey(Department, on_delete=models.CASCADE, related_name='courses', verbose_name="所属专业")
    credits = models.DecimalField(max_digits=3, decimal_places=1, default=0.0, verbose_name="学分")
    is_active = models.BooleanField(default=True, verbose_name="是否激活")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="创建时间")
    updated_at = models.DateTimeField(auto_now=True, verbose_name="更新时间")

    class Meta:
        ordering = ['department__name', 'name']
        verbose_name = "课程"
        verbose_name_plural = "课程管理"
        unique_together = ['department', 'name']  # 同一专业下课程名称不能重复

    def __str__(self):
        return f"{self.name} ({self.code})" if self.code else self.name


class LearningResource(models.Model):
    """学习资料"""
    TYPE_CHOICES = [
        ('note', '笔记'),
        ('exam', '真题'),
        ('ppt', '课件'),
        ('book', '教材'),
        ('video', '视频'),
        ('code', '代码'),
        ('other', '其他'),
    ]

    STATUS_CHOICES = [
        ('pending', '待审核'),
        ('approved', '已通过'),
        ('rejected', '已拒绝'),
    ]

    # 基本信息
    title = models.CharField(max_length=200, verbose_name="资料标题")
    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name='learning_resources', verbose_name="课程")
    type = models.CharField(max_length=20, choices=TYPE_CHOICES, default='note', verbose_name="资料类型")

    # 内容
    description = models.TextField(blank=True, verbose_name="资料描述")
    file = models.FileField(upload_to='resources/', null=True, blank=True, verbose_name="上传文件")
    link = models.TextField(blank=True, verbose_name="网盘链接或分享文本")

    # 用户信息
    author = models.ForeignKey(User, on_delete=models.CASCADE, related_name='learning_resources', verbose_name="上传者")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="上传时间")
    updated_at = models.DateTimeField(auto_now=True, verbose_name="更新时间")

    # 状态和审核
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending', verbose_name="审核状态")
    is_active = models.BooleanField(default=True, verbose_name="是否显示")

    # 统计信息
    downloads = models.IntegerField(default=0, verbose_name="下载次数")
    views = models.IntegerField(default=0, verbose_name="浏览次数")
    rating = models.DecimalField(max_digits=3, decimal_places=2, default=0.00, verbose_name="平均评分")
    rating_count = models.IntegerField(default=0, verbose_name="评分人数")
    likes = models.IntegerField(default=0, verbose_name="点赞次数")
    dislikes = models.IntegerField(default=0, verbose_name="点踩次数")
    favorites = models.IntegerField(default=0, verbose_name="收藏次数")

    class Meta:
        ordering = ['-created_at']
        verbose_name = "学习资料"
        verbose_name_plural = "学习资料"

    def __str__(self):
        return f"{self.title} - {self.course}"

    def get_type_display(self):
        type_dict = dict(self.TYPE_CHOICES)
        return type_dict.get(self.type, self.type)

    def get_download_url(self):
        """获取下载链接"""
        if self.file:
            return self.file.url
        elif self.link:
            return self.link
        return None

    def increment_downloads(self):
        """增加下载次数"""
        self.downloads += 1
        self.save(update_fields=['downloads'])

    def increment_views(self):
        """增加浏览次数"""
        self.views += 1
        self.save(update_fields=['views'])

    def update_rating(self, new_rating):
        """更新平均评分"""
        total_rating = float(self.rating) * self.rating_count
        self.rating_count += 1
        self.rating = (total_rating + new_rating) / self.rating_count
        self.save(update_fields=['rating', 'rating_count'])


class ResourceLike(models.Model):
    """资料点赞记录"""
    resource = models.ForeignKey(LearningResource, on_delete=models.CASCADE, related_name='resource_likes')
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='user_likes')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('resource', 'user')
        verbose_name = "资料点赞"
        verbose_name_plural = "资料点赞"

    def __str__(self):
        return f"{self.user.username} 点赞 {self.resource.title}"


class ResourceDislike(models.Model):
    """资料点踩记录"""
    resource = models.ForeignKey(LearningResource, on_delete=models.CASCADE, related_name='resource_dislikes')
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='user_dislikes')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('resource', 'user')
        verbose_name = "资料点踩"
        verbose_name_plural = "资料点踩"

    def __str__(self):
        return f"{self.user.username} 点踩 {self.resource.title}"


class ResourceFavorite(models.Model):
    """资料收藏记录"""
    resource = models.ForeignKey(LearningResource, on_delete=models.CASCADE, related_name='resource_favorites')
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='user_favorites')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('resource', 'user')
        verbose_name = "资料收藏"
        verbose_name_plural = "资料收藏"

    def __str__(self):
        return f"{self.user.username} 收藏 {self.resource.title}"


class ResourceDownload(models.Model):
    """资料下载记录"""
    resource = models.ForeignKey(LearningResource, on_delete=models.CASCADE, related_name='download_records')
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='resource_downloads')
    downloaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ['resource', 'user']  # 每个用户对每个资料只能下载一次记录
        ordering = ['-downloaded_at']

    def __str__(self):
        return f"{self.user.username} 下载了 {self.resource.title}"


class ResourceRating(models.Model):
    """资料评分记录"""
    resource = models.ForeignKey(LearningResource, on_delete=models.CASCADE, related_name='ratings')
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='resource_ratings')
    rating = models.IntegerField(choices=[(i, i) for i in range(1, 6)], verbose_name="评分")  # 1-5星
    comment = models.TextField(blank=True, verbose_name="评价内容")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ['resource', 'user']  # 每个用户对每个资料只能评分一次
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.user.username} 为 {self.resource.title} 评分 {self.rating}星"


class ResourceReport(models.Model):
    """资料举报记录"""
    REPORT_CHOICES = [
        ('inappropriate', '内容不当'),
        ('copyright', '侵犯版权'),
        ('spam', '垃圾内容'),
        ('broken', '链接失效'),
        ('other', '其他'),
    ]

    resource = models.ForeignKey(LearningResource, on_delete=models.CASCADE, related_name='reports')
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='resource_reports')
    reason = models.CharField(max_length=20, choices=REPORT_CHOICES, verbose_name="举报原因")
    description = models.TextField(blank=True, verbose_name="详细说明")
    created_at = models.DateTimeField(auto_now_add=True)
    is_resolved = models.BooleanField(default=False, verbose_name="是否已处理")

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.user.username} 举报 {self.resource.title}"


class CampusMap(models.Model):
    """校园地图配置"""
    name = models.CharField(max_length=100, verbose_name="地图名称")
    image = models.ImageField(upload_to='campus_maps/', verbose_name="地图图片", null=True, blank=True)
    description = models.TextField(blank=True, verbose_name="地图描述")
    
    # 地图中心坐标和缩放级别（用于Leaflet地图）
    center_lat = models.DecimalField(max_digits=10, decimal_places=6, default=26.0614, verbose_name="中心纬度")
    center_lng = models.DecimalField(max_digits=10, decimal_places=6, default=119.2097, verbose_name="中心经度")
    zoom_level = models.IntegerField(default=16, verbose_name="缩放级别")
    
    # 地图尺寸（用于坐标转换，保留兼容性）
    map_width = models.IntegerField(default=1000, verbose_name="地图原始宽度")
    map_height = models.IntegerField(default=800, verbose_name="地图原始高度")
    
    is_active = models.BooleanField(default=True, verbose_name="是否启用")
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.name

    class Meta:
        verbose_name = "校园地图"
        verbose_name_plural = "校园地图"


class CampusBuilding(models.Model):
    """校园建筑物"""
    BUILDING_TYPES = [
        ('teaching', '教学楼'),
        ('library', '图书馆'),
        ('dormitory', '宿舍楼'),
        ('canteen', '食堂'),
        ('gym', '体育馆'),
        ('lab', '实验楼'),
        ('office', '办公楼'),
        ('road', '道路'),
        ('other', '其他'),
    ]
    
    name = models.CharField(max_length=100, verbose_name="建筑名称")
    type = models.CharField(max_length=20, choices=BUILDING_TYPES, default='other', verbose_name="建筑类型")
    description = models.TextField(blank=True, verbose_name="建筑描述")
    
    # 位置坐标
    latitude = models.DecimalField(max_digits=10, decimal_places=6, verbose_name="纬度")
    longitude = models.DecimalField(max_digits=10, decimal_places=6, verbose_name="经度")
    
    # 道路数据（仅当 type='road' 时使用）
    road_data = models.JSONField(null=True, blank=True, verbose_name="道路数据", 
                                 help_text="存储道路终点坐标等信息")
    
    # 显示属性
    color = models.CharField(max_length=20, default='#007bff', verbose_name="图标颜色")
    icon = models.CharField(max_length=50, default='building', verbose_name="图标名称")
    
    # 关联地图
    campus_map = models.ForeignKey(CampusMap, null=True, blank=True, on_delete=models.SET_NULL,
                                   related_name='buildings', verbose_name="所属地图")
    
    is_active = models.BooleanField(default=True, verbose_name="是否显示")
    created_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL,
                                   related_name='created_buildings', verbose_name="创建者")
    
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="创建时间")
    updated_at = models.DateTimeField(auto_now=True, verbose_name="更新时间")

    def __str__(self):
        return f"{self.name} ({self.get_type_display()})"

    class Meta:
        verbose_name = "校园建筑"
        verbose_name_plural = "校园建筑物"
        ordering = ['type', 'name']


class SoilArea(models.Model):
    """校园土壤种植区域"""
    STATUS_CHOICES = [
        ('available', '可种植'),
        ('planted', '已种植'),
        ('reserved', '已预订'),
        ('maintenance', '维护中'),
    ]

    PRODUCT_TYPE_CHOICES = [
        ('planting_right', '种植权'),  # 买家购买后自己决定种什么
        ('naming_right', '命名权'),    # 已种植的树，买家购买命名权
    ]

    name = models.CharField(max_length=100, verbose_name="区域名称")
    location = models.CharField(max_length=200, verbose_name="具体位置描述")
    area_size = models.DecimalField(max_digits=6, decimal_places=2, verbose_name="区域面积(平方米)")
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='available', verbose_name="状态")
    price = models.IntegerField(default=200, verbose_name="价格(虚拟币)")
    description = models.TextField(blank=True, verbose_name="区域描述")
    
    # 商品类型
    product_type = models.CharField(max_length=20, choices=PRODUCT_TYPE_CHOICES, 
                                   default='planting_right', verbose_name="商品类型")

    # 坐标位置（百分比，相对于地图图片）
    pos_x = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True, verbose_name="X坐标(%)")
    pos_y = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True, verbose_name="Y坐标(%)")
    radius = models.IntegerField(default=30, verbose_name="标记半径(像素)")
    
    # 所属地图
    map = models.ForeignKey(CampusMap, null=True, blank=True, on_delete=models.SET_NULL,
                            related_name='areas', verbose_name="所属地图")
    
    # 关联商城商品（用于商城购买）
    product = models.ForeignKey(Product, null=True, blank=True, on_delete=models.SET_NULL,
                                related_name='soil_areas', verbose_name="关联商品")

    # 种植相关字段
    planted_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL,
                                   related_name='planted_trees', verbose_name="种植人/购买人")
    planted_at = models.DateTimeField(null=True, blank=True, verbose_name="种植/购买时间")
    planting_deadline = models.DateTimeField(null=True, blank=True, verbose_name="种植截止时间")

    # 命名相关字段（对于命名权商品，这是已有的树名；对于种植权，这是买家种植后的名称）
    tree_name = models.CharField(max_length=100, null=True, blank=True, verbose_name="树木名称")
    tree_species = models.CharField(max_length=100, null=True, blank=True, verbose_name="树木品种")
    original_tree_name = models.CharField(max_length=100, null=True, blank=True, verbose_name="原树木名称（用于命名权）")
    named_at = models.DateTimeField(null=True, blank=True, verbose_name="命名时间")
    
    # 故事相关字段
    story_title = models.CharField(max_length=200, null=True, blank=True, verbose_name="故事标题")
    story_content = models.TextField(blank=True, verbose_name="故事内容")
    story_images = models.TextField(blank=True, verbose_name="故事图片", help_text="JSON格式存储图片URL列表")
    story_updated_at = models.DateTimeField(null=True, blank=True, verbose_name="故事更新时间")
    is_shared = models.BooleanField(default=False, verbose_name="是否分享到故事墙")

    # 管理字段
    is_active = models.BooleanField(default=True, verbose_name="是否上架")
    created_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL,
                                   related_name='created_soil_areas', verbose_name="创建者")

    created_at = models.DateTimeField(auto_now_add=True, verbose_name="创建时间")
    updated_at = models.DateTimeField(auto_now=True, verbose_name="更新时间")

    def __str__(self):
        return f"{self.name} - {self.location}"

    class Meta:
        verbose_name = "土壤种植区域"
        verbose_name_plural = "土壤种植区域"
        ordering = ['-created_at']


# 为 SoilArea 添加百分比坐标字段的迁移
# 使用 South Django migrations 或直接修改字段
# 这里添加注释说明需要手动处理字段添加

class AdoptionPlant(models.Model):
    """校园绿植认养"""
    DIFFICULTY_CHOICES = [
        ('简单', '简单'),
        ('中等', '中等'),
        ('困难', '困难'),
    ]

    STATUS_CHOICES = [
        ('available', '可认养'),
        ('adopted', '已认养'),
        ('maintenance', '维护中'),
    ]

    name = models.CharField(max_length=100, verbose_name="绿植名称")
    species = models.CharField(max_length=100, verbose_name="品种")
    location = models.CharField(max_length=200, verbose_name="具体位置")
    latitude = models.DecimalField(max_digits=10, decimal_places=6, null=True, blank=True, verbose_name="纬度")
    longitude = models.DecimalField(max_digits=10, decimal_places=6, null=True, blank=True, verbose_name="经度")
    difficulty = models.CharField(max_length=20, choices=DIFFICULTY_CHOICES, default='简单', verbose_name="养护难度")
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='available', verbose_name="状态")
    adoption_fee = models.IntegerField(default=50, verbose_name="认养费用(虚拟币/月)")
    description = models.TextField(blank=True, verbose_name="绿植描述")
    care_instructions = models.TextField(blank=True, verbose_name="养护说明")

    # 认养相关字段
    adopted_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL,
                                   related_name='adopted_plants', verbose_name="认养人")
    adopted_at = models.DateTimeField(null=True, blank=True, verbose_name="认养时间")
    adoption_expires = models.DateTimeField(null=True, blank=True, verbose_name="认养到期时间")

    # 管理字段
    is_active = models.BooleanField(default=True, verbose_name="是否上架")
    created_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL,
                                   related_name='created_adoption_plants', verbose_name="创建者")

    created_at = models.DateTimeField(auto_now_add=True, verbose_name="创建时间")
    updated_at = models.DateTimeField(auto_now=True, verbose_name="更新时间")

    def __str__(self):
        return f"{self.name} ({self.species})"

    class Meta:
        verbose_name = "绿植认养"
        verbose_name_plural = "绿植认养"
        ordering = ['-created_at']


class WarehouseItem(models.Model):
    """用户仓库物品：购买后暂存在仓库，用户可放置/使用"""
    STATUS_CHOICES = [
        ('stored', '已存放'),
        ('used', '已使用'),
        ('discarded', '已丢弃'),
    ]

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='warehouse_items', verbose_name="用户")
    product = models.ForeignKey(Product, null=True, blank=True, on_delete=models.SET_NULL, related_name='warehouse_items', verbose_name="商品")
    order = models.ForeignKey('Order', null=True, blank=True, on_delete=models.SET_NULL, related_name='warehouse_items', verbose_name="关联订单")
    snapshot = models.TextField(blank=True, verbose_name="商品快照(JSON)")
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='stored', verbose_name="状态")
    created_at = models.DateTimeField(default=timezone.now, verbose_name="入库时间")

    def __str__(self):
        return f"{self.user.username} - {self.product.name if self.product else '物品'} ({self.get_status_display()})"

    class Meta:
        ordering = ['-created_at']
        verbose_name = "仓库物品"
        verbose_name_plural = "仓库物品"


class FeedCarousel(models.Model):
    """动态圈轮播图"""
    title = models.CharField(max_length=200, verbose_name="标题")
    image = models.ImageField(upload_to='carousel/', verbose_name="轮播图片")
    link_type = models.CharField(max_length=20, choices=[
        ('post', '动态详情'),
        ('url', '外部链接'),
        ('none', '无链接'),
    ], default='none', verbose_name="链接类型")
    link_url = models.CharField(max_length=500, blank=True, verbose_name="链接地址")
    link_post = models.ForeignKey(Post, null=True, blank=True, on_delete=models.SET_NULL, 
                                  related_name='carousel_items', verbose_name="关联动态")
    
    order = models.IntegerField(default=0, verbose_name="排序")
    is_active = models.BooleanField(default=True, verbose_name="是否启用")
    
    created_by = models.ForeignKey(User, on_delete=models.CASCADE, related_name='created_carousels', verbose_name="创建者")
    created_at = models.DateTimeField(default=timezone.now, verbose_name="创建时间")
    updated_at = models.DateTimeField(auto_now=True, verbose_name="更新时间")
    
    # 统计信息
    views = models.IntegerField(default=0, verbose_name="浏览次数")
    clicks = models.IntegerField(default=0, verbose_name="点击次数")

    def __str__(self):
        return self.title

    class Meta:
        ordering = ['order', '-created_at']
        verbose_name = "轮播图"
        verbose_name_plural = "轮播图管理"


class FeedTag(models.Model):
    """动态圈标签"""
    name = models.CharField(max_length=50, unique=True, verbose_name="标签名称")
    description = models.CharField(max_length=200, blank=True, verbose_name="标签描述")
    color = models.CharField(max_length=20, default='#007bff', verbose_name="标签颜色")
    icon = models.CharField(max_length=50, blank=True, verbose_name="图标")
    
    is_hot = models.BooleanField(default=False, verbose_name="是否热门")
    is_active = models.BooleanField(default=True, verbose_name="是否启用")
    
    # 统计信息
    use_count = models.IntegerField(default=0, verbose_name="使用次数")
    
    created_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, 
                                   related_name='created_tags', verbose_name="创建者")
    created_at = models.DateTimeField(default=timezone.now, verbose_name="创建时间")
    updated_at = models.DateTimeField(auto_now=True, verbose_name="更新时间")

    def __str__(self):
        return self.name

    class Meta:
        ordering = ['-use_count', 'name']
        verbose_name = "动态标签"
        verbose_name_plural = "动态标签管理"


class PlantStoryReport(models.Model):
    """绿植故事举报"""
    REASON_CHOICES = [
        ('inappropriate', '内容不当'),
        ('spam', '垃圾信息'),
        ('fake', '虚假信息'),
        ('other', '其他'),
    ]
    
    STATUS_CHOICES = [
        ('pending', '待处理'),
        ('reviewed', '已审查'),
        ('dismissed', '已驳回'),
        ('action_taken', '已处理'),
    ]
    
    reporter = models.ForeignKey(User, on_delete=models.CASCADE, related_name='plant_story_reports', verbose_name="举报人")
    story_owner = models.ForeignKey(User, on_delete=models.CASCADE, related_name='reported_plant_stories', verbose_name="故事作者")
    plant_id = models.CharField(max_length=64, verbose_name="绿植ID")
    
    reason = models.CharField(max_length=20, choices=REASON_CHOICES, verbose_name="举报原因")
    description = models.TextField(verbose_name="详细说明")
    
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending', verbose_name="处理状态")
    admin_note = models.TextField(blank=True, verbose_name="处理备注")
    handled_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, 
                                   related_name='handled_plant_story_reports', verbose_name="处理人")
    
    created_at = models.DateTimeField(default=timezone.now, verbose_name="举报时间")
    handled_at = models.DateTimeField(null=True, blank=True, verbose_name="处理时间")

    class Meta:
        ordering = ['-created_at']
        verbose_name = "绿植故事举报"
        verbose_name_plural = "绿植故事举报记录"

    def __str__(self):
        return f"{self.reporter.username} 举报 {self.story_owner.username} 的绿植故事"


# ===============================
# 系统设置模型（将业务参数存入数据库）
# ===============================

class SystemSettings(models.Model):
    """系统设置 - 存储可配置的業務参数"""
    
    # 设置分类
    CATEGORY_CHOICES = [
        ('coin', '虚拟币设置'),
        ('post', '发布设置'),
        ('task', '任务设置'),
        ('plant', '绿植设置'),
        ('other', '其他设置'),
    ]
    
    key = models.CharField(max_length=100, unique=True, verbose_name="设置键名", 
                          help_text="程序中使用的唯一标识，如: post_cost, task_deadline_hours")
    name = models.CharField(max_length=200, verbose_name="设置名称", help_text="显示名称，如: 发布动态消耗虚拟币")
    value = models.CharField(max_length=500, verbose_name="设置值")
    category = models.CharField(max_length=20, choices=CATEGORY_CHOICES, default='other', verbose_name="分类")
    description = models.TextField(blank=True, verbose_name="说明描述")
    is_active = models.BooleanField(default=True, verbose_name="是否启用")
    created_at = models.DateTimeField(default=timezone.now, verbose_name="创建时间")
    updated_at = models.DateTimeField(auto_now=True, verbose_name="更新时间")
    
    class Meta:
        ordering = ['category', 'key']
        verbose_name = "系统设置"
        verbose_name_plural = "系统设置"
    
    def __str__(self):
        return f"{self.name} ({self.key})"
    
    @classmethod
    def get_value(cls, key, default=None):
        """获取设置值，如果不存在则返回默认值"""
        try:
            setting = cls.objects.get(key=key, is_active=True)
            return setting.value
        except cls.DoesNotExist:
            return default
    
    @classmethod
    def get_int(cls, key, default=0):
        """获取整数类型的设置值"""
        try:
            return int(cls.get_value(key, default))
        except (ValueError, TypeError):
            return default
    
    @classmethod
    def get_float(cls, key, default=0.0):
        """获取浮点类型的设置值"""
        try:
            return float(cls.get_value(key, default))
        except (ValueError, TypeError):
            return default
    
    @classmethod
    def get_bool(cls, key, default=False):
        """获取布尔类型的设置值"""
        value = cls.get_value(key, default)
        if isinstance(value, bool):
            return value
        if isinstance(value, str):
            return value.lower() in ('true', '1', 'yes', 'on')
        return default


# 初始化默认系统设置的信号
from django.db.models.signals import post_migrate
from django.dispatch import receiver

DEFAULT_SETTINGS = [
    # 虚拟币设置
    {'key': 'student_initial_coin', 'name': '学生初始虚拟币', 'value': '100', 'category': 'coin', 'description': '新注册学生用户获得的初始虚拟币数量'},
    {'key': 'teacher_initial_coin', 'name': '教师初始虚拟币', 'value': '500', 'category': 'coin', 'description': '新注册教师用户获得的初始虚拟币数量'},
    {'key': 'daily_login_reward', 'name': '每日登录奖励', 'value': '10', 'category': 'coin', 'description': '用户每日首次登录（账号密码登录）自动发放的虚拟币'},
    {'key': 'daily_checkin_reward', 'name': '每日签到基础奖励', 'value': '10', 'category': 'coin', 'description': '弹窗「每日签到」基础虚拟币；未单独配置时与每日登录奖励一致'},
    {'key': 'daily_checkin_streak_bonus', 'name': '连续签到额外奖励', 'value': '0', 'category': 'coin', 'description': '与昨日连续签到时额外增加的虚拟币（0 表示仅基础奖励）'},
    
    # 发布设置
    {'key': 'post_cost', 'name': '发布动态消耗虚拟币', 'value': '5', 'category': 'post', 'description': '用户在动态圈发布一条动态消耗的虚拟币（第一条免费）'},
    {'key': 'qa_post_cost', 'name': '发布问答消耗虚拟币', 'value': '5', 'category': 'post', 'description': '用户在问答中心发布一个问题消耗的虚拟币'},
    {'key': 'job_post_cost', 'name': '发布兼职消耗虚拟币', 'value': '3', 'category': 'post', 'description': '用户发布一个兼职任务消耗的虚拟币'},
    {'key': 'post_cooldown_seconds', 'name': '发布间隔时间(秒)', 'value': '300', 'category': 'post', 'description': '发布两条动态之间的最小间隔时间（秒）'},
    
    # 任务设置
    {'key': 'task_deadline_hours', 'name': '任务完成时限(小时)', 'value': '6', 'category': 'task', 'description': '兼职任务从接单到完成的时限（小时）'},
    {'key': 'task_overdue_penalty', 'name': '任务超时处罚虚拟币', 'value': '100', 'category': 'task', 'description': '任务超时未完成扣除的虚拟币数量'},
    {'key': 'task_default_limit', 'name': '任务默认人数限制', 'value': '1', 'category': 'task', 'description': '兼职任务默认的接单人数上限'},
    {'key': 'max_concurrent_tasks', 'name': '最大同时接单数', 'value': '5', 'category': 'task', 'description': '用户最多同时接取的任务数量'},
    {'key': 'max_daily_tasks', 'name': '每天最多接单数', 'value': '5', 'category': 'task', 'description': '用户每天（0点到24点）最多能接的单数'},
    
    # 绿植设置
    {'key': 'planting_deadline_days', 'name': '种植截止天数', 'value': '7', 'category': 'plant', 'description': '购买种植权后需要完成种植的天数'},
    {'key': 'adoption_expires_days', 'name': '认养到期天数', 'value': '30', 'category': 'plant', 'description': '绿植认养的默认到期天数'},
    {'key': 'naming_price', 'name': '命名权价格', 'value': '100', 'category': 'plant', 'description': '购买树木命名权消耗的虚拟币'},
    {'key': 'adoption_fee_default', 'name': '认养费用默认(虚拟币/月)', 'value': '50', 'category': 'plant', 'description': '绿植认养的默认月费用'},
    {'key': 'soil_default_price', 'name': '土壤默认价格', 'value': '200', 'category': 'plant', 'description': '土壤种植区域的默认价格'},
    {'key': 'soil_default_radius', 'name': '土壤默认半径', 'value': '30', 'category': 'plant', 'description': '土壤种植区域的默认显示半径'},
    
    # 地图设置
    {'key': 'map_center_lat', 'name': '地图中心纬度', 'value': '26.0614', 'category': 'other', 'description': '校园地图的中心纬度'},
    {'key': 'map_center_lng', 'name': '地图中心经度', 'value': '119.2097', 'category': 'other', 'description': '校园地图的中心经度'},
    {'key': 'map_default_zoom', 'name': '地图默认缩放级别', 'value': '16', 'category': 'other', 'description': '校园地图的默认缩放级别'},
    
    # 敏感词设置
    {'key': 'sensitive_word_check_enabled', 'name': '敏感词检查是否启用', 'value': 'true', 'category': 'other', 'description': '是否启用敏感词检查功能'},
]

@receiver(post_migrate)
def create_default_settings(sender, **kwargs):
    """在数据库迁移后创建默认设置"""
    if sender.name == 'accounts':
        for setting_data in DEFAULT_SETTINGS:
            SystemSettings.objects.get_or_create(
                key=setting_data['key'],
                defaults=setting_data
            )
