from django.contrib.auth.models import User
from accounts.models import Post
from django.utils import timezone

alice = User.objects.filter(username='alice').first()
if not alice:
    raise SystemExit('alice 用户不存在')

post = Post.objects.create(title='', content='前端测试成功发布（非敏感）', section='dynamic', author=alice, status='approved', created_at=timezone.now())
print({'id': post.id, 'status': post.status, 'content': post.content, 'author': alice.username})
