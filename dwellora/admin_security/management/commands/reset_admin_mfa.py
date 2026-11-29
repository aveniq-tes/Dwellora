from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError

from admin_security.models import AdminMFADevice


class Command(BaseCommand):
    help = "Remove a staff member's admin MFA device so they can enrol again."

    def add_arguments(self, parser):
        parser.add_argument("--username", required=True)

    def handle(self, *args, **options):
        user_model = get_user_model()
        try:
            user = user_model.objects.get(username=options["username"], is_staff=True)
        except user_model.DoesNotExist as exc:
            raise CommandError("No staff account exists with that username.") from exc
        deleted, _ = AdminMFADevice.objects.filter(user=user).delete()
        if not deleted:
            raise CommandError("That staff account has no MFA device to reset.")
        self.stdout.write(self.style.SUCCESS(f"Removed admin MFA for {user.get_username()}. They must enrol again."))
