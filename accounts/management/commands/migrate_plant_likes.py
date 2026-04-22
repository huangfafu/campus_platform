from django.core.management.base import BaseCommand
from django.contrib.auth.models import User
from accounts.models import Profile, PlantStoryLike
import json


class Command(BaseCommand):
    help = "Migrate liked_by lists stored inside Profile.owned_plants JSON into PlantStoryLike records"

    def add_arguments(self, parser):
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Don't write changes, just report what would be done.",
        )

    def handle(self, *args, **options):
        dry_run = options["dry_run"]
        total_profiles = 0
        total_created = 0
        total_skipped = 0

        profiles = Profile.objects.all()
        for profile in profiles:
            total_profiles += 1
            try:
                plants = json.loads(profile.owned_plants or "[]")
            except Exception:
                plants = []

            updated = False
            for plant in plants:
                plant_id = plant.get("id")
                liked_by = plant.get("liked_by", []) or []
                if not plant_id or not liked_by:
                    continue

                for uid in list(liked_by):
                    try:
                        user = User.objects.get(id=int(uid))
                    except Exception:
                        self.stdout.write(self.style.WARNING(f"Profile {profile.user.id}: user id {uid} not found, skipping"))
                        total_skipped += 1
                        continue

                    # create if not exists
                    if PlantStoryLike.objects.filter(user=user, owner=profile.user, plant_id=str(plant_id)).exists():
                        total_skipped += 1
                    else:
                        if not dry_run:
                            PlantStoryLike.objects.create(user=user, owner=profile.user, plant_id=str(plant_id))
                        total_created += 1

                # After processing liked_by, sync likes count and clear liked_by to avoid duplication
                like_count = PlantStoryLike.objects.filter(owner=profile.user, plant_id=str(plant_id)).count()
                plant["likes"] = like_count
                plant["liked_by"] = []  # clear legacy list
                updated = True

            if updated and not dry_run:
                profile.owned_plants = json.dumps(plants, ensure_ascii=False)
                profile.save(update_fields=["owned_plants"])

        self.stdout.write(self.style.SUCCESS(f"Processed {total_profiles} profiles. Created {total_created} PlantStoryLike records, skipped {total_skipped} entries."))

from django.core.management.base import BaseCommand
from django.contrib.auth.models import User
from accounts.models import Profile, PlantStoryLike
import json


class Command(BaseCommand):
    help = "Migrate liked_by lists in Profile.owned_plants into PlantStoryLike rows"

    def add_arguments(self, parser):
        parser.add_argument(
            '--dry-run',
            action='store_true',
            help='Show what would be migrated without making changes',
        )

    def handle(self, *args, **options):
        dry_run = options.get('dry_run', False)
        total_created = 0
        total_profiles = 0
        self.stdout.write("Starting migration of plant likes...")

        profiles = Profile.objects.all()
        for profile in profiles:
            total_profiles += 1
            try:
                plants = json.loads(profile.owned_plants or "[]")
            except Exception:
                plants = []

            updated = False
            for plant in plants:
                plant_id = str(plant.get("id"))
                liked_by = plant.get("liked_by") or []
                # normalize to list of ints/strings
                if not isinstance(liked_by, list):
                    continue

                for liker in liked_by:
                    try:
                        liker_id = int(liker)
                    except Exception:
                        try:
                            liker_id = int(str(liker))
                        except Exception:
                            continue

                    try:
                        user = User.objects.get(id=liker_id)
                    except User.DoesNotExist:
                        continue

                    exists = PlantStoryLike.objects.filter(user=user, owner=profile.user, plant_id=plant_id).exists()
                    if not exists:
                        if not dry_run:
                            PlantStoryLike.objects.create(user=user, owner=profile.user, plant_id=plant_id)
                        total_created += 1

                # After ensuring likes, sync count
                likes_count = PlantStoryLike.objects.filter(owner=profile.user, plant_id=plant_id).count()
                if plant.get("likes") != likes_count:
                    plant["likes"] = likes_count
                    updated = True

            if updated and not dry_run:
                profile.owned_plants = json.dumps(plants)
                profile.save(update_fields=['owned_plants'])

        self.stdout.write(self.style.SUCCESS(f"Profiles scanned: {total_profiles}"))
        self.stdout.write(self.style.SUCCESS(f"PlantStoryLike rows created (or would be created in dry-run): {total_created}"))
        if dry_run:
            self.stdout.write("Dry run complete. No database changes were made.")
        else:
            self.stdout.write(self.style.SUCCESS("Migration complete."))

