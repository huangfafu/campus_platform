#!/usr/bin/env python3
import json
from django.utils import timezone
from django.contrib.auth import authenticate
from django.contrib.auth.models import User
from accounts.models import (
    Profile, Post, Comment, Product, Order, CoinTransaction,
    TeacherVerification, ViolationReport, ViolationPenalty,
    ContentAuditRecord, OperationLog
)

now = timezone.now()
out = {"steps": []}

def step_desc(name, info):
    out["steps"].append({"step": name, "info": info})

# Step 1: Content publish by student -> admin audits approve
alice = User.objects.filter(username="alice").first()
admin = User.objects.filter(username="superadmin").first()
step1 = {}
post = Post.objects.create(title="测试：违规敏感词包含spamword", content="这里包含 spamword 的内容", section="dynamic", author=alice, status="pending", created_at=now)
step1["post_created"] = {"id": post.id, "status": post.status}
# Admin audits and rejects if sensitive found else approve
from accounts.models import SensitiveWord
contains_sensitive = any(sw.word in post.content for sw in SensitiveWord.objects.filter(is_active=True))
if contains_sensitive:
    post.status = "rejected"
    post.review_notes = "包含敏感词"
else:
    post.status = "approved"
post.reviewed_by = admin
post.reviewed_at = timezone.now()
post.save()
# record audit and operation log
audit = ContentAuditRecord.objects.create(content_type="post", content_id=post.id, content_title=post.title, content_author=post.author, action="reject" if contains_sensitive else "approve", reason=post.review_notes, auditor=admin, audited_at=timezone.now())
OperationLog.objects.create(operator=admin, module="content", action="reject" if contains_sensitive else "approve", description=f"审核帖子 {post.id} {post.title}", target_type="post", target_id=post.id, ip_address="127.0.0.1", user_agent="script", created_at=timezone.now())
step1["post_final_status"] = post.status
step_desc("内容发布与审核", step1)

# Step 2: Purchase flow - alice buys prod1
step2 = {}
prod = Product.objects.filter(name__icontains="算法题库").first()
alice_profile = alice.profile
before_coin = alice_profile.coin
order = Order.objects.create(buyer=alice, product=prod, quantity=1, total_price=prod.price, status="processing", contact_info="alice", delivery_address="校园", notes="测试购买", created_at=now)
# Deduct coin
alice_profile.coin -= prod.price
alice_profile.save()
CoinTransaction.objects.create(user=alice, amount=-prod.price, transaction_type="purchase", description=f"购买{prod.name}", admin_user=admin)
order.status = "completed"
order.processed_by = admin
order.processed_at = timezone.now()
order.save()
OperationLog.objects.create(operator=admin, module="shop", action="update", description=f"处理订单 {order.order_number}", target_type="order", target_id=order.id, ip_address="127.0.0.1", user_agent="script", created_at=timezone.now())
step2["product"] = prod.name
step2["alice_before_coin"] = before_coin
step2["alice_after_coin"] = alice_profile.coin
step2["order_number"] = order.order_number
step_desc("商城购买流程", step2)

# Step 3: Teacher verification for new user charlie
step3 = {}
charlie, created = User.objects.get_or_create(username="charlie", defaults={"email":"charlie@example.com"})
if created:
    charlie.set_password("Charlie123!")
    charlie.save()
# create only if not exists
tv, tv_created = TeacherVerification.objects.get_or_create(user=charlie, defaults={
    "teacher_id":"T2001", "department":"Math", "position":"Lecturer", "verification_documents":"doc", "status":"pending", "submitted_at":now
})
step3["submitted"] = {"id": tv.id, "status": tv.status, "created": tv_created}
# admin approves
tv.status = "approved"
tv.reviewed_by = admin
tv.reviewed_at = timezone.now()
tv.review_notes = "审核通过"
tv.save()
# update profile role
prof_charlie, _ = Profile.objects.get_or_create(user=charlie, defaults={"role":"student","coin":100})
prof_charlie.role = "teacher"
prof_charlie.teacher_id = tv.teacher_id
prof_charlie.save()
OperationLog.objects.create(operator=admin, module="teacher", action="approve", description=f"通过教师认证 {charlie.username}", target_type="teacher_verification", target_id=tv.id, ip_address="127.0.0.1", user_agent="script", created_at=timezone.now())
step3["final_status"] = tv.status
step3["charlie_role"] = prof_charlie.role
step_desc("教师认证流程", step3)

# Ensure variable bob references the teacher user
bob = User.objects.filter(username="bob").first()
if not bob:
    # fallback to any teacher user
    bob = User.objects.filter(profile__role='teacher').first()
if not bob:
    raise SystemExit("找不到教师用户 bob")

# Step 4: Violation report and penalty
step4 = {}
vr, vr_created = ViolationReport.objects.get_or_create(reporter=alice, reported_user=bob, violation_type="inappropriate", defaults={
    "description":"测试举报", "evidence":"screenshot", "status":"pending", "created_at":now
})
step4["report_created"] = vr_created
step4["report_id"] = vr.id
# admin issues penalty coin_deduct 100
pen = ViolationPenalty.objects.create(user=bob, penalty_type="coin_deduct", reason="违规", coin_amount=50, duration_days=0, admin_user=admin, related_report=vr, created_at=now)
# apply penalty
bob.profile.coin -= 50
bob.profile.save()
CoinTransaction.objects.create(user=bob, amount=-50, transaction_type="penalty", description="违规处罚扣除", admin_user=admin)
vr.status = "resolved"
vr.resolved_by = admin
vr.resolved_at = timezone.now()
vr.resolution_note = "处理完毕"
vr.save()
OperationLog.objects.create(operator=admin, module="violation", action="adjust", description=f"处罚用户 {bob.username}", target_type="violation_penalty", target_id=pen.id, ip_address="127.0.0.1", user_agent="script", created_at=timezone.now())
step4["penalty"] = {"id": pen.id, "type": pen.penalty_type}
step4["bob_coin_after"] = bob.profile.coin
step_desc("违规举报与处罚流程", step4)

# Step 5: Check operation logs summary
logs = OperationLog.objects.order_by("-created_at")[:10]
logs_summary = [{"operator": l.operator.username, "module": l.module, "action": l.action, "desc": l.description} for l in logs]
step_desc("操作日志检查", logs_summary)

print(json.dumps(out, ensure_ascii=False, indent=2))

