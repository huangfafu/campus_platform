#!/usr/bin/env python3
import json
from django.utils import timezone
from django.contrib.auth.models import User
from accounts.models import Profile, Product, Order, Post, Comment, ViolationReport, ViolationPenalty, CoinTransaction, TeacherVerification, OperationLog, ContentAuditRecord, SensitiveWord

results = {"created": {}}

now = timezone.now()

def get_or_create_user(username, email, password, role, teacher_id=None, coin=None, is_staff=False):
    u, created = User.objects.get_or_create(username=username, defaults={"email": email})
    if created:
        u.set_password(password)
        u.is_staff = is_staff
        u.save()
    # ensure profile
    profile, pcreated = Profile.objects.get_or_create(user=u, defaults={
        "role": role,
        "coin": coin if coin is not None else (500 if role=="teacher" else 100),
        "teacher_id": teacher_id
    })
    if not pcreated:
        profile.role = role
        if teacher_id:
            profile.teacher_id = teacher_id
        if coin is not None:
            profile.coin = coin
        profile.save()
    return u

# 1. ensure users
admin = get_or_create_user("superadmin", "superadmin@example.com", "SuperAdmin123!", "admin", coin=10000, is_staff=True)
mgr = get_or_create_user("manager", "mgr@example.com", "Manager123!", "admin", coin=5000, is_staff=True)
stud = get_or_create_user("alice", "alice@example.com", "Alice123!", "student", coin=300)
teach = get_or_create_user("bob", "bob@example.com", "Bob123!", "teacher", teacher_id="T1001", coin=800)

# link manager as admin superior
Profile.objects.filter(user=admin).update(managed_by=None)
Profile.objects.filter(user=mgr).update(managed_by=admin)

results["created"]["users"] = [u.username for u in (admin, mgr, stud, teach)]

# 2. create some sensitive words
sw1, _ = SensitiveWord.objects.get_or_create(word="spamword", defaults={"category":"advertisement","level":"high","description":"广告词","created_by":admin})
sw2, _ = SensitiveWord.objects.get_or_create(word="badword", defaults={"category":"inappropriate","level":"high","description":"不当用语","created_by":admin})
results["created"]["sensitive_words"] = [sw1.word, sw2.word]

# 3. create posts and comments
post1, _ = Post.objects.get_or_create(title="如何学习算法", author=stud, defaults={
    "content":"大家分享学习算法的好资源。", "section":"qa", "status":"approved", "reward_coins":10, "created_at": now
})
post2, _ = Post.objects.get_or_create(title="二手教材转让", author=teach, defaults={
    "content":"有一本计算机网络教材转让，价格可议。", "section":"dynamic", "status":"pending", "created_at": now
})
comm1, _ = Comment.objects.get_or_create(content="我推荐刷leetcode", author=teach, post=post1, defaults={"status":"approved","created_at":now})
results["created"]["posts"] = [post1.id, post2.id]
results["created"]["comments"] = [comm1.id]

# 4. create product and order
prod1, _ = Product.objects.get_or_create(name="算法题库PDF", created_by=teach, defaults={
    "description":"完整算法题库", "price":50, "category":"digital", "stock":100, "status":"active", "created_at":now, "reviewed_by":admin, "reviewed_at":now
})
order1 = Order.objects.create(buyer=stud, product=prod1, quantity=1, total_price=50, contact_info="alice", delivery_address="校园", notes="无", created_at=now, status="completed", processed_by=admin, processed_at=now)
results["created"]["product"]=prod1.id
results["created"]["order"]=order1.order_number

# 5. create teacher verification for another user
tv = TeacherVerification.objects.create(user=teach, teacher_id="T1001", department="CS", position="Lecturer", verification_documents="doc", status="approved", submitted_at=now, reviewed_at=now, reviewed_by=admin)
results["created"]["teacher_verification"]=tv.id

# 6. create violation and penalty flow
vr = ViolationReport.objects.create(reporter=stud, reported_user=teach, violation_type="inappropriate", description="包含不当词", evidence="screenshot", status="pending", created_at=now)
vp = ViolationPenalty.objects.create(user=teach, penalty_type="warning", reason="警告", coin_amount=0, duration_days=0, admin_user=admin, related_report=vr, created_at=now)
results["created"]["violation_report"]=vr.id
results["created"]["violation_penalty"]=vp.id

# 7. coin transactions
ct1 = CoinTransaction.objects.create(user=stud, amount=+10, transaction_type="reward", description="回答奖励", admin_user=admin)
ct2 = CoinTransaction.objects.create(user=stud, amount=-50, transaction_type="purchase", description="购买教材", admin_user=admin)
results["created"]["coin_transactions"]=[ct1.id, ct2.id]

# 8. operation logs
ol1 = OperationLog.objects.create(operator=admin, module="shop", action="create", description="上架算法题库", target_type="product", target_id=prod1.id, ip_address="127.0.0.1", user_agent="script", created_at=now)
ol2 = OperationLog.objects.create(operator=mgr, module="user", action="update", description="调整用户余额", target_type="user", target_id=stud.id, ip_address="127.0.0.1", user_agent="script", created_at=now)
results["created"]["operation_logs"]=[ol1.id, ol2.id]

print(json.dumps(results, ensure_ascii=False, indent=2))

