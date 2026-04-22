# 清理“我的仓库”中来自商城的旧土壤/命名权相关条目，与地图 SoilArea 数据统一

from django.db import migrations, models


def clean_old_warehouse_mall_items(apps, schema_editor):
    WarehouseItem = apps.get_model('accounts', 'WarehouseItem')
    # 删除：来自商城订单且与土壤/命名/种植相关的仓库条目（与地图 SoilArea 统一，不再保留旧背包数据）
    to_delete = []
    for item in WarehouseItem.objects.filter(snapshot__icontains='shop_order_id').select_related('product'):
        snap = (item.snapshot or '') or ''
        # 商城订单且与地图/土壤/区域相关
        if 'area_id' in snap or 'soil_id' in snap or '土壤' in snap or '地图' in snap:
            to_delete.append(item.id)
            continue
        if item.product_id is None:
            to_delete.append(item.id)
            continue
        if item.product:
            name = (item.product.name or '') or ''
            if '命名' in name or '种植' in name or '土壤' in name:
                to_delete.append(item.id)
    if to_delete:
        WarehouseItem.objects.filter(id__in=to_delete).delete()


def noop(apps, schema_editor):
    pass


class Migration(migrations.Migration):

    dependencies = [
        ('accounts', '0046_clear_owned_soil'),
    ]

    operations = [
        migrations.RunPython(clean_old_warehouse_mall_items, noop),
    ]
