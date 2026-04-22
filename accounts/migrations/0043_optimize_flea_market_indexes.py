# Generated manually for performance optimization

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('accounts', '0042_plantstoryreport_feedtag_feedcarousel'),
    ]

    operations = [
        # 为跳蚤市场商品表添加索引，加速查询
        migrations.AddIndex(
            model_name='fleamarketitem',
            index=models.Index(fields=['status', '-created_at'], name='flea_status_created_idx'),
        ),
        migrations.AddIndex(
            model_name='fleamarketitem',
            index=models.Index(fields=['category', 'status'], name='flea_category_status_idx'),
        ),
        migrations.AddIndex(
            model_name='fleamarketitem',
            index=models.Index(fields=['price'], name='flea_price_idx'),
        ),
        migrations.AddIndex(
            model_name='fleamarketitem',
            index=models.Index(fields=['-favorites', '-views'], name='flea_popular_idx'),
        ),
    ]

