# Generated migration for SoilArea story and product type updates

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('accounts', '0037_soilarea_product'),
    ]

    operations = [
        migrations.AddField(
            model_name='soilarea',
            name='product_type',
            field=models.CharField(
                choices=[('planting_right', '种植权'), ('naming_right', '命名权')],
                default='planting_right',
                max_length=20,
                verbose_name='商品类型'
            ),
        ),
        migrations.AddField(
            model_name='soilarea',
            name='tree_species',
            field=models.CharField(blank=True, max_length=100, null=True, verbose_name='树木品种'),
        ),
        migrations.AddField(
            model_name='soilarea',
            name='story_title',
            field=models.CharField(blank=True, max_length=200, null=True, verbose_name='故事标题'),
        ),
        migrations.AddField(
            model_name='soilarea',
            name='story_content',
            field=models.TextField(blank=True, verbose_name='故事内容'),
        ),
        migrations.AddField(
            model_name='soilarea',
            name='story_images',
            field=models.TextField(blank=True, help_text='JSON格式存储图片URL列表', verbose_name='故事图片'),
        ),
        migrations.AddField(
            model_name='soilarea',
            name='story_updated_at',
            field=models.DateTimeField(blank=True, null=True, verbose_name='故事更新时间'),
        ),
    ]

