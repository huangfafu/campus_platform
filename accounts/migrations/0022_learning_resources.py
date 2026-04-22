# Generated manually for learning resources

from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ('accounts', '0021_lostfound'),
    ]

    operations = [
        migrations.CreateModel(
            name='LearningResource',
            fields=[
                ('id', models.AutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('title', models.CharField(max_length=200, verbose_name='资料标题')),
                ('course', models.CharField(max_length=100, verbose_name='课程名称')),
                ('type', models.CharField(choices=[('note', '笔记'), ('exam', '真题'), ('ppt', '课件'), ('book', '教材'), ('video', '视频'), ('code', '代码'), ('other', '其他')], default='note', max_length=20, verbose_name='资料类型')),
                ('description', models.TextField(blank=True, verbose_name='资料描述')),
                ('file', models.FileField(blank=True, null=True, upload_to='resources/', verbose_name='上传文件')),
                ('link', models.URLField(blank=True, verbose_name='下载链接')),
                ('author', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='learning_resources', to='auth.user', verbose_name='上传者')),
                ('created_at', models.DateTimeField(auto_now_add=True, verbose_name='上传时间')),
                ('updated_at', models.DateTimeField(auto_now=True, verbose_name='更新时间')),
                ('status', models.CharField(choices=[('pending', '待审核'), ('approved', '已通过'), ('rejected', '已拒绝')], default='pending', max_length=20, verbose_name='审核状态')),
                ('is_active', models.BooleanField(default=True, verbose_name='是否显示')),
                ('downloads', models.IntegerField(default=0, verbose_name='下载次数')),
                ('views', models.IntegerField(default=0, verbose_name='浏览次数')),
                ('rating', models.DecimalField(decimal_places=2, default=0.0, max_digits=3, verbose_name='平均评分')),
                ('rating_count', models.IntegerField(default=0, verbose_name='评分人数')),
            ],
            options={
                'verbose_name': '学习资料',
                'verbose_name_plural': '学习资料',
                'ordering': ['-created_at'],
            },
        ),
        migrations.CreateModel(
            name='ResourceDownload',
            fields=[
                ('id', models.AutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('downloaded_at', models.DateTimeField(auto_now_add=True)),
                ('resource', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='download_records', to='accounts.learningresource')),
                ('user', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='resource_downloads', to='auth.user')),
            ],
            options={
                'ordering': ['-downloaded_at'],
            },
        ),
        migrations.CreateModel(
            name='ResourceRating',
            fields=[
                ('id', models.AutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('rating', models.IntegerField(choices=[(1, '1'), (2, '2'), (3, '3'), (4, '4'), (5, '5')], verbose_name='评分')),
                ('comment', models.TextField(blank=True, verbose_name='评价内容')),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('resource', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='ratings', to='accounts.learningresource')),
                ('user', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='resource_ratings', to='auth.user')),
            ],
            options={
                'ordering': ['-created_at'],
            },
        ),
        migrations.CreateModel(
            name='ResourceReport',
            fields=[
                ('id', models.AutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('reason', models.CharField(choices=[('inappropriate', '内容不当'), ('copyright', '侵犯版权'), ('spam', '垃圾内容'), ('broken', '链接失效'), ('other', '其他')], max_length=20, verbose_name='举报原因')),
                ('description', models.TextField(blank=True, verbose_name='详细说明')),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('is_resolved', models.BooleanField(default=False, verbose_name='是否已处理')),
                ('resource', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='reports', to='accounts.learningresource')),
                ('user', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='resource_reports', to='auth.user')),
            ],
            options={
                'ordering': ['-created_at'],
            },
        ),
        migrations.AlterUniqueTogether(
            name='resourcerating',
            unique_together={('resource', 'user')},
        ),
        migrations.AlterUniqueTogether(
            name='resourcedownload',
            unique_together={('resource', 'user')},
        ),
        migrations.AlterUniqueTogether(
            name='resourcereport',
            unique_together=set(),
        ),
    ]