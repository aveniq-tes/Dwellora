import secrets

from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = "Generate a high-entropy secret URL segment for the Django admin."

    def handle(self, *args, **options):
        value = secrets.token_urlsafe(48)
        self.stdout.write(value)
        self.stdout.write(
            self.style.WARNING(
                "Store this value in your deployment secret manager as DJANGO_ADMIN_URL. "
                "Do not commit it or share it in logs."
            ),
            ending="\n",
        )
