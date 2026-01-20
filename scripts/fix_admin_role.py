from django.contrib.auth.models import User
from accounts.models import Profile
import json

result = {}
try:
    user = User.objects.get(username='admin')
    try:
        profile = user.profile
    except Profile.DoesNotExist:
        profile = Profile.objects.create(user=user, role='admin', coin=1000)
        result['created_profile'] = True
    else:
        result['old_role'] = profile.role
        if profile.role != 'admin':
            profile.role = 'admin'
            profile.save()
            result['updated_role'] = True
        else:
            result['updated_role'] = False
    result['user_is_active'] = user.is_active
    result['user_is_staff'] = user.is_staff
except Exception as e:
    result['error'] = str(e)

print(json.dumps(result, ensure_ascii=False))

