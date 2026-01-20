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

    # 统计字段
    coin = models.IntegerField(default=0, verbose_name="虚拟币")
    level = models.IntegerField(default=1, verbose_name="等级")
    posts_count = models.IntegerField(default=0, verbose_name="发帖数")
    active_today = models.IntegerField(default=0, verbose_name="今日活跃")

    # 教师编号（仅教师需要）
    teacher_id = models.CharField(max_length=20, null=True, blank=True, unique=True, verbose_name="教师编号")

    # 拥有的绿植（用TextField存储JSON字符串）
    owned_plants = models.TextField(default="[]", verbose_name="拥有的绿植", help_text="存储用户拥有的绿植信息（JSON格式）")

    # 拥有的土壤（用TextField存储JSON字符串）
    owned_soil = models.TextField(default="[]", verbose_name="拥有的土壤", help_text="存储用户拥有的土壤信息（JSON格式）")
    
    # 管理员的上级管理员（用于构建管理员层级）
    managed_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL,
                                   related_name='managed_admins', verbose_name="上级管理员")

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
            # 生成订单号：ORD + 年月日时分秒 + 用户ID后4位
            timestamp = timezone.now().strftime('%Y%m%d%H%M%S')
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
