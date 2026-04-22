# Generated manually for 网盘分享整段文案存储

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("accounts", "0051_add_story_reward_notification"),
    ]

    operations = [
        migrations.AlterField(
            model_name="learningresource",
            name="link",
            field=models.TextField(blank=True, verbose_name="网盘链接或分享文本"),
        ),
    ]
