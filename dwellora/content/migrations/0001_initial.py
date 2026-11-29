import django.db.models.deletion
import django.utils.timezone
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="AnnouncementBanner",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("title", models.CharField(max_length=140)),
                ("message", models.CharField(max_length=320)),
                ("link_label", models.CharField(blank=True, max_length=60)),
                ("link_url", models.URLField(blank=True)),
                ("audience", models.CharField(choices=[("everyone", "Everyone"), ("guests", "Guests"), ("providers", "Property providers")], default="everyone", max_length=12)),
                ("starts_at", models.DateTimeField(default=django.utils.timezone.now)),
                ("ends_at", models.DateTimeField(blank=True, null=True)),
                ("is_active", models.BooleanField(db_index=True, default=False)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("created_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="created_content_announcements", to=settings.AUTH_USER_MODEL)),
            ],
            options={"ordering": ["-starts_at"]},
        ),
        migrations.CreateModel(
            name="FAQ",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("category", models.CharField(db_index=True, default="General", max_length=80)),
                ("question", models.CharField(max_length=240)),
                ("answer", models.TextField(help_text="Use plain text or Markdown. Sanitise rendered output in the public presentation layer.")),
                ("position", models.PositiveIntegerField(default=0)),
                ("is_published", models.BooleanField(db_index=True, default=False)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
            ],
            options={
                "verbose_name": "FAQ",
                "verbose_name_plural": "FAQs",
                "ordering": ["category", "position", "pk"],
                "constraints": [models.UniqueConstraint(fields=("category", "question"), name="content_faq_category_question_unique")],
            },
        ),
        migrations.CreateModel(
            name="NavigationMenu",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("name", models.CharField(max_length=100, unique=True)),
                ("location", models.CharField(choices=[("primary", "Primary navigation"), ("footer", "Footer"), ("account", "Account navigation")], default="primary", max_length=16)),
                ("is_active", models.BooleanField(default=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
            ],
            options={"ordering": ["location", "name"]},
        ),
        migrations.CreateModel(
            name="Page",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("title", models.CharField(max_length=180)),
                ("slug", models.SlugField(max_length=200, unique=True)),
                ("summary", models.CharField(blank=True, max_length=320)),
                ("body", models.TextField(help_text="Write page content in Markdown. Render and sanitise it in the public presentation layer.")),
                ("status", models.CharField(choices=[("draft", "Draft"), ("published", "Published"), ("archived", "Archived")], db_index=True, default="draft", max_length=12)),
                ("meta_title", models.CharField(blank=True, max_length=180)),
                ("meta_description", models.CharField(blank=True, max_length=320)),
                ("canonical_url", models.URLField(blank=True)),
                ("featured_image_url", models.URLField(blank=True)),
                ("published_at", models.DateTimeField(blank=True, db_index=True, null=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("author", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="content_pages", to=settings.AUTH_USER_MODEL)),
            ],
            options={
                "verbose_name": "page",
                "verbose_name_plural": "pages",
                "ordering": ["-updated_at"],
                "indexes": [models.Index(fields=["status", "-published_at"], name="content_page_publish_idx")],
            },
        ),
        migrations.CreateModel(
            name="PageRevision",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("revision_number", models.PositiveIntegerField()),
                ("title", models.CharField(max_length=180)),
                ("slug", models.SlugField(max_length=200)),
                ("summary", models.CharField(blank=True, max_length=320)),
                ("body", models.TextField()),
                ("meta_title", models.CharField(blank=True, max_length=180)),
                ("meta_description", models.CharField(blank=True, max_length=320)),
                ("canonical_url", models.URLField(blank=True)),
                ("featured_image_url", models.URLField(blank=True)),
                ("created_at", models.DateTimeField(default=django.utils.timezone.now, editable=False)),
                ("page", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="revisions", to="content.page")),
                ("saved_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="content_page_revisions", to=settings.AUTH_USER_MODEL)),
            ],
            options={
                "ordering": ["-revision_number"],
                "constraints": [models.UniqueConstraint(fields=("page", "revision_number"), name="content_page_revision_unique")],
            },
        ),
        migrations.CreateModel(
            name="NavigationItem",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("label", models.CharField(max_length=100)),
                ("external_url", models.URLField(blank=True)),
                ("position", models.PositiveIntegerField(default=0)),
                ("is_active", models.BooleanField(default=True)),
                ("open_in_new_tab", models.BooleanField(default=False)),
                ("menu", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="items", to="content.navigationmenu")),
                ("page", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="navigation_items", to="content.page")),
            ],
            options={
                "ordering": ["position", "pk"],
                "constraints": [models.UniqueConstraint(fields=("menu", "position"), name="content_menu_item_position_unique")],
            },
        ),
    ]
