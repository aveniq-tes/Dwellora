from django.contrib import admin, messages
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Max
from django.utils import timezone
from unfold.admin import ModelAdmin, TabularInline

from .models import AnnouncementBanner, FAQ, NavigationItem, NavigationMenu, Page, PageRevision


class PageRevisionInline(TabularInline):
    model = PageRevision
    extra = 0
    can_delete = False
    fields = ("revision_number", "title", "saved_by", "created_at")
    readonly_fields = fields
    ordering = ("-revision_number",)

    def has_add_permission(self, request, obj=None):
        return False


class NavigationItemInline(TabularInline):
    model = NavigationItem
    extra = 0
    fields = ("label", "page", "external_url", "position", "is_active", "open_in_new_tab")
    autocomplete_fields = ("page",)


@admin.register(Page)
class PageAdmin(ModelAdmin):
    list_display = ("title", "slug", "status", "author", "published_at", "updated_at")
    list_filter = ("status", "published_at", "updated_at")
    search_fields = ("title", "slug", "summary", "body", "meta_title")
    prepopulated_fields = {"slug": ("title",)}
    autocomplete_fields = ("author",)
    readonly_fields = ("status", "published_at", "created_at", "updated_at")
    inlines = (PageRevisionInline,)
    list_per_page = 30
    fieldsets = (
        ("Page content", {"fields": ("title", "slug", "summary", "body", "author", "status")}),
        ("Search and sharing", {"classes": ("collapse",), "fields": ("meta_title", "meta_description", "canonical_url", "featured_image_url")}),
        ("Publication", {"fields": ("published_at", "created_at", "updated_at")}),
    )
    actions = ("publish_pages", "return_to_draft", "archive_pages")

    @admin.action(description="Publish selected pages")
    def publish_pages(self, request, queryset):
        published = 0
        for page in queryset:
            try:
                page.publish()
                published += 1
            except ValidationError as exc:
                self.message_user(request, f"{page}: {exc}", level=messages.ERROR)
        if published:
            self.message_user(request, f"Published {published} page(s).", level=messages.SUCCESS)

    @admin.action(description="Return selected pages to draft")
    def return_to_draft(self, request, queryset):
        count = 0
        for page in queryset:
            page.unpublish()
            count += 1
        self.message_user(request, f"Returned {count} page(s) to draft.")

    @admin.action(description="Archive selected pages")
    def archive_pages(self, request, queryset):
        count = 0
        for page in queryset:
            page.archive()
            count += 1
        self.message_user(request, f"Archived {count} page(s).")

    def has_delete_permission(self, request, obj=None):
        return False

    def save_model(self, request, obj, form, change):
        if not obj.author_id:
            obj.author = request.user
        with transaction.atomic():
            super().save_model(request, obj, form, change)
            if change:
                Page.objects.select_for_update().get(pk=obj.pk)
            latest = PageRevision.objects.filter(page=obj).aggregate(value=Max("revision_number"))["value"] or 0
            PageRevision.objects.create(
                page=obj,
                revision_number=latest + 1,
                title=obj.title,
                slug=obj.slug,
                summary=obj.summary,
                body=obj.body,
                meta_title=obj.meta_title,
                meta_description=obj.meta_description,
                canonical_url=obj.canonical_url,
                featured_image_url=obj.featured_image_url,
                saved_by=request.user,
            )


@admin.register(PageRevision)
class PageRevisionAdmin(ModelAdmin):
    list_display = ("page", "revision_number", "saved_by", "created_at")
    list_filter = ("created_at",)
    search_fields = ("page__title", "title", "body", "saved_by__username")
    readonly_fields = tuple(field.name for field in PageRevision._meta.fields)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(NavigationMenu)
class NavigationMenuAdmin(ModelAdmin):
    list_display = ("name", "location", "is_active", "updated_at")
    list_filter = ("location", "is_active")
    search_fields = ("name",)
    inlines = (NavigationItemInline,)


@admin.register(NavigationItem)
class NavigationItemAdmin(ModelAdmin):
    list_display = ("label", "menu", "page", "external_url", "position", "is_active")
    list_filter = ("menu", "is_active", "open_in_new_tab")
    search_fields = ("label", "page__title", "external_url")
    autocomplete_fields = ("menu", "page")


@admin.register(AnnouncementBanner)
class AnnouncementBannerAdmin(ModelAdmin):
    list_display = ("title", "audience", "is_active", "is_live", "starts_at", "ends_at")
    list_filter = ("audience", "is_active", "starts_at")
    search_fields = ("title", "message")
    readonly_fields = ("created_by", "created_at", "updated_at")
    actions = ("activate_banners", "deactivate_banners")

    def save_model(self, request, obj, form, change):
        if not obj.created_by_id:
            obj.created_by = request.user
        super().save_model(request, obj, form, change)

    @admin.action(description="Activate selected banners")
    def activate_banners(self, request, queryset):
        count = queryset.update(is_active=True, updated_at=timezone.now())
        self.message_user(request, f"Activated {count} banner(s).")

    @admin.action(description="Deactivate selected banners")
    def deactivate_banners(self, request, queryset):
        count = queryset.update(is_active=False, updated_at=timezone.now())
        self.message_user(request, f"Deactivated {count} banner(s).")


@admin.register(FAQ)
class FAQAdmin(ModelAdmin):
    list_display = ("question", "category", "position", "is_published", "updated_at")
    list_filter = ("category", "is_published")
    search_fields = ("question", "answer", "category")
    list_editable = ("position", "is_published")



def can_view_pages(request):
    return request.user.has_perm("content.view_page")


def can_view_menus(request):
    return request.user.has_perm("content.view_navigationmenu")


def can_view_announcements(request):
    return request.user.has_perm("content.view_announcementbanner")


def can_view_faqs(request):
    return request.user.has_perm("content.view_faq")


def can_view_listings(request):
    return request.user.has_perm("property.view_listing")


def can_view_reservations(request):
    return request.user.has_perm("booking.view_reservation")


def can_view_ownership_claims(request):
    return request.user.has_perm("property.view_propertyownership")


def can_view_profiles(request):
    return request.user.has_perm("accounts.view_profile")


def can_view_groups(request):
    return request.user.has_perm("auth.view_group")
