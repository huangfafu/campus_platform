# 清理 Profile.owned_soil 旧数据：绿植故事土壤/土地仅来自地图（SoilArea），不再使用该字段

from django.db import migrations


def clear_owned_soil(apps, schema_editor):
    Profile = apps.get_model('accounts', 'Profile')
    Profile.objects.all().update(owned_soil='[]')


def noop(apps, schema_editor):
    pass


class Migration(migrations.Migration):

    dependencies = [
        ('accounts', '0045_add_soilarea_is_shared'),
    ]

    operations = [
        migrations.RunPython(clear_owned_soil, noop),
    ]
