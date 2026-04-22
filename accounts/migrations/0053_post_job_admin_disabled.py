from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("accounts", "0052_learningresource_link_textfield"),
    ]

    operations = [
        migrations.AddField(
            model_name="post",
            name="job_admin_disabled",
            field=models.BooleanField(
                default=False,
                help_text="为真时学生端任务列表不展示；与删除不同，可重新上架",
                verbose_name="管理员下架兼职",
            ),
        ),
    ]
