# Generated migration for SoilArea.original_tree_name field

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('accounts', '0047_clean_old_warehouse_mall_items'),
    ]

    operations = [
        migrations.AddField(
            model_name='soilarea',
            name='original_tree_name',
            field=models.CharField(
                blank=True,
                max_length=100,
                null=True,
                verbose_name='原树木名称（用于命名权）'
            ),
        ),
    ]
