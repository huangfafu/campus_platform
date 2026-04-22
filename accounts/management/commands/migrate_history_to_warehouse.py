from django.core.management.base import BaseCommand
from django.db import transaction
import json

from accounts.models import (
    FleaMarketOrder,
    ResourceDownload,
    LostFound,
    WarehouseItem,
)


class Command(BaseCommand):
    help = "Migrate historical items (flea market, resources, lostfound) into WarehouseItem"

    def add_arguments(self, parser):
        parser.add_argument(
            "--apply",
            action="store_true",
            help="Actually create WarehouseItem records. Without this flag runs a dry-run and shows counts.",
        )

    def handle(self, *args, **options):
        apply_changes = options.get("apply", False)
        self.stdout.write("Starting historical migration to WarehouseItem (apply=%s)" % apply_changes)

        stats = {"flea_check": 0, "flea_create": 0, "flea_skip": 0,
                 "res_check": 0, "res_create": 0, "res_skip": 0,
                 "lost_check": 0, "lost_create": 0, "lost_skip": 0}

        # Flea market: completed orders -> buyer receives item
        flea_orders = FleaMarketOrder.objects.filter(status="completed").select_related("item", "buyer")
        for order in flea_orders.iterator():
            stats["flea_check"] += 1
            try:
                flea_id = order.item.id
            except Exception:
                stats["flea_skip"] += 1
                continue
            # check existing
            exists = WarehouseItem.objects.filter(user=order.buyer, snapshot__contains=f'"flea_item_id": {flea_id}').exists()
            if exists:
                stats["flea_skip"] += 1
                continue
            stats["flea_create"] += 1
            if apply_changes:
                try:
                    WarehouseItem.objects.create(
                        user=order.buyer,
                        product=None,
                        order=None,
                        snapshot=json.dumps({
                            "source": "flea_market",
                            "flea_item_id": flea_id,
                            "title": getattr(order.item, "title", None),
                            "quantity": order.quantity,
                        }),
                    )
                except Exception as e:
                    self.stderr.write(f"Failed to create flea WarehouseItem for order {order.id}: {e}")

        # Resources: ResourceDownload -> create entry for downloader
        downloads = ResourceDownload.objects.select_related("resource", "user").all()
        for dl in downloads.iterator():
            stats["res_check"] += 1
            try:
                resource_id = dl.resource.id
            except Exception:
                stats["res_skip"] += 1
                continue
            exists = WarehouseItem.objects.filter(user=dl.user, snapshot__contains=f'"resource_id": {resource_id}').exists()
            if exists:
                stats["res_skip"] += 1
                continue
            stats["res_create"] += 1
            if apply_changes:
                try:
                    WarehouseItem.objects.create(
                        user=dl.user,
                        product=None,
                        order=None,
                        snapshot=json.dumps({
                            "source": "resources",
                            "resource_id": resource_id,
                            "title": getattr(dl.resource, "title", None),
                        }),
                    )
                except Exception as e:
                    self.stderr.write(f"Failed to create resource WarehouseItem for download id {dl.id}: {e}")

        # LostFound: resolved -> author receives item
        losts = LostFound.objects.filter(status="resolved").all()
        for item in losts.iterator():
            stats["lost_check"] += 1
            exists = WarehouseItem.objects.filter(user=item.author, snapshot__contains=f'"lostfound_id": {item.id}').exists()
            if exists:
                stats["lost_skip"] += 1
                continue
            stats["lost_create"] += 1
            if apply_changes:
                try:
                    WarehouseItem.objects.create(
                        user=item.author,
                        product=None,
                        order=None,
                        snapshot=json.dumps({
                            "source": "lostfound",
                            "lostfound_id": item.id,
                            "title": item.item,
                        }),
                    )
                except Exception as e:
                    self.stderr.write(f"Failed to create lostfound WarehouseItem for item id {item.id}: {e}")

        # Summary
        self.stdout.write("Migration summary (dry-run=%s):" % (not apply_changes))
        self.stdout.write(json.dumps(stats, indent=2, ensure_ascii=False))
        if not apply_changes:
            self.stdout.write("Run this command with --apply to create WarehouseItem records.")
        else:
            self.stdout.write("Migration applied.")
