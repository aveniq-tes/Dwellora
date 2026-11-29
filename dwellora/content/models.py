from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models, transaction
from django.utils import timezone
from django.utils.text import slugify


class Page(models.Model):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        PUBLISHED = "published", "Published"
        ARCHIVED = "archived", "Archived"

    title = models.CharField(max_length=180)
    slug = models.SlugField(max_length=200, unique=True)
    summary = models.CharField(max_length=320, blank=True)
    body = models.TextField(help_text="Write page content in Markdown. Render and sanitise it in the public presentation layer.")
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.DRAFT, db_index=True)
    meta_title = models.CharField(max_length=180, blank=True)
    meta_description = models.CharField(max_length=320, blank=True)
    canonical_url = models.URLField(blank=True)
    featured_image_url = models.URLField(blank=True)
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="content_pages",
    )
    published_at = models.DateTimeField(null=True, blank=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at"]
        verbose_name = "page"
        verbose_name_plural = "pages"
        indexes = [
            models.Index(fields=["status", "-published_at"], name="content_page_publish_idx"),
        ]

    def __str__(self):
        return self.title

    @property
    def is_published(self):
        return self.status == self.Status.PUBLISHED and self.published_at is not None

    def clean(self):
        super().clean()
        if self.status == self.Status.PUBLISHED:
            errors = {}
            if not self.published_at:
                errors["published_at"] = "Publish this page using the Publish action so its publication time is recorded."
            if not self.body.strip():
                errors["body"] = "A published page must contain content."
            if errors:
                raise ValidationError(errors)

    def save(self, *args, **kwargs):
        if not self.slug:
            base_slug = slugify(self.title) or "page"
            candidate = base_slug
            suffix = 2
            queryset = type(self).objects.all()
            if self.pk:
                queryset = queryset.exclude(pk=self.pk)
            while queryset.filter(slug=candidate).exists():
                candidate = f"{base_slug}-{suffix}"
                suffix += 1
            self.slug = candidate
        return super().save(*args, **kwargs)

    @transaction.atomic
    def publish(self):
        if not self.body.strip():
            raise ValidationError({"body": "A page needs content before it can be published."})
        self.status = self.Status.PUBLISHED
        self.published_at = self.published_at or timezone.now()
        self.save(update_fields=["status", "published_at", "updated_at"])

    @transaction.atomic
    def unpublish(self):
        self.status = self.Status.DRAFT
        self.published_at = None
        self.save(update_fields=["status", "published_at", "updated_at"])

    @transaction.atomic
    def archive(self):
        self.status = self.Status.ARCHIVED
        self.save(update_fields=["status", "updated_at"])


class PageRevision(models.Model):
    page = models.ForeignKey(Page, on_delete=models.PROTECT, related_name="revisions")
    revision_number = models.PositiveIntegerField()
    title = models.CharField(max_length=180)
    slug = models.SlugField(max_length=200)
    summary = models.CharField(max_length=320, blank=True)
    body = models.TextField()
    meta_title = models.CharField(max_length=180, blank=True)
    meta_description = models.CharField(max_length=320, blank=True)
    canonical_url = models.URLField(blank=True)
    featured_image_url = models.URLField(blank=True)
    saved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="content_page_revisions",
    )
    created_at = models.DateTimeField(default=timezone.now, editable=False)

    class Meta:
        ordering = ["-revision_number"]
        constraints = [
            models.UniqueConstraint(fields=["page", "revision_number"], name="content_page_revision_unique"),
        ]

    def __str__(self):
        return f"{self.page} · revision {self.revision_number}"

    def save(self, *args, **kwargs):
        if self.pk:
            raise ValidationError("Page revisions are immutable.")
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Page revisions are immutable.")


class NavigationMenu(models.Model):
    class Location(models.TextChoices):
        PRIMARY = "primary", "Primary navigation"
        FOOTER = "footer", "Footer"
        ACCOUNT = "account", "Account navigation"

    name = models.CharField(max_length=100, unique=True)
    location = models.CharField(max_length=16, choices=Location.choices, default=Location.PRIMARY)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["location", "name"]

    def __str__(self):
        return self.name


class NavigationItem(models.Model):
    menu = models.ForeignKey(NavigationMenu, on_delete=models.CASCADE, related_name="items")
    label = models.CharField(max_length=100)
    page = models.ForeignKey(Page, on_delete=models.SET_NULL, null=True, blank=True, related_name="navigation_items")
    external_url = models.URLField(blank=True)
    position = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)
    open_in_new_tab = models.BooleanField(default=False)

    class Meta:
        ordering = ["position", "pk"]
        constraints = [
            models.UniqueConstraint(fields=["menu", "position"], name="content_menu_item_position_unique"),
        ]

    def __str__(self):
        return f"{self.menu}: {self.label}"

    def clean(self):
        super().clean()
        has_page = self.page_id is not None
        has_url = bool(self.external_url)
        if has_page == has_url:
            raise ValidationError("Choose exactly one destination: an internal page or an external URL.")
        if self.is_active and self.page_id and not self.page.is_published:
            raise ValidationError({"page": "Active navigation items can only link to published pages."})


class AnnouncementBanner(models.Model):
    class Audience(models.TextChoices):
        EVERYONE = "everyone", "Everyone"
        GUESTS = "guests", "Guests"
        PROVIDERS = "providers", "Property providers"

    title = models.CharField(max_length=140)
    message = models.CharField(max_length=320)
    link_label = models.CharField(max_length=60, blank=True)
    link_url = models.URLField(blank=True)
    audience = models.CharField(max_length=12, choices=Audience.choices, default=Audience.EVERYONE)
    starts_at = models.DateTimeField(default=timezone.now)
    ends_at = models.DateTimeField(null=True, blank=True)
    is_active = models.BooleanField(default=False, db_index=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_content_announcements",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-starts_at"]

    def __str__(self):
        return self.title

    def clean(self):
        super().clean()
        if self.ends_at and self.starts_at and self.ends_at <= self.starts_at:
            raise ValidationError({"ends_at": "The end time must be later than the start time."})
        if self.link_label and not self.link_url:
            raise ValidationError({"link_url": "A destination URL is required when a link label is provided."})

    @property
    def is_live(self):
        now = timezone.now()
        return self.is_active and self.starts_at <= now and (self.ends_at is None or self.ends_at > now)


class FAQ(models.Model):
    category = models.CharField(max_length=80, default="General", db_index=True)
    question = models.CharField(max_length=240)
    answer = models.TextField(help_text="Use plain text or Markdown. Sanitise rendered output in the public presentation layer.")
    position = models.PositiveIntegerField(default=0)
    is_published = models.BooleanField(default=False, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["category", "position", "pk"]
        verbose_name = "FAQ"
        verbose_name_plural = "FAQs"
        constraints = [
            models.UniqueConstraint(fields=["category", "question"], name="content_faq_category_question_unique"),
        ]

    def __str__(self):
        return self.question
