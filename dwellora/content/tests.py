from datetime import timedelta

from django.contrib import admin
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from django.contrib.auth.models import Group
from unfold.admin import ModelAdmin as UnfoldModelAdmin

from accounts.models import Profile
from admin_security.crypto import encrypt_secret
from admin_security.models import AdminMFADevice

from .models import AnnouncementBanner, FAQ, NavigationItem, NavigationMenu, Page, PageRevision


class ContentManagementTests(TestCase):
    def test_page_generates_unique_slug_from_title(self):
        first = Page.objects.create(title="About Dwellora", body="First page")
        second = Page.objects.create(title="About Dwellora", body="Second page")
        self.assertEqual(first.slug, "about-dwellora")
        self.assertEqual(second.slug, "about-dwellora-2")

    def test_publish_sets_timestamp_and_unpublish_returns_to_draft(self):
        page = Page.objects.create(title="Terms", body="Terms and conditions")
        page.publish()
        page.refresh_from_db()
        self.assertEqual(page.status, Page.Status.PUBLISHED)
        self.assertIsNotNone(page.published_at)
        page.unpublish()
        page.refresh_from_db()
        self.assertEqual(page.status, Page.Status.DRAFT)
        self.assertIsNone(page.published_at)

    def test_empty_page_cannot_be_published(self):
        page = Page.objects.create(title="Empty page", body=" ")
        with self.assertRaises(ValidationError):
            page.publish()

    def test_revisions_are_immutable(self):
        page = Page.objects.create(title="Privacy", body="Initial text")
        revision = PageRevision.objects.create(
            page=page,
            revision_number=1,
            title=page.title,
            slug=page.slug,
            summary=page.summary,
            body=page.body,
        )
        revision.body = "Changed"
        with self.assertRaises(ValidationError):
            revision.save()
        with self.assertRaises(ValidationError):
            revision.delete()

    def test_navigation_item_requires_exactly_one_destination(self):
        menu = NavigationMenu.objects.create(name="Primary")
        item = NavigationItem(menu=menu, label="Home")
        with self.assertRaises(ValidationError):
            item.full_clean()

    def test_active_navigation_cannot_link_to_draft_page(self):
        menu = NavigationMenu.objects.create(name="Primary")
        page = Page.objects.create(title="Draft page", body="Draft")
        item = NavigationItem(menu=menu, label="Draft", page=page)
        with self.assertRaises(ValidationError):
            item.full_clean()

    def test_announcement_end_must_follow_start(self):
        start = timezone.now()
        banner = AnnouncementBanner(
            title="Notice",
            message="Scheduled maintenance",
            starts_at=start,
            ends_at=start - timedelta(minutes=1),
        )
        with self.assertRaises(ValidationError):
            banner.full_clean()

    def test_faq_is_unpublished_by_default(self):
        faq = FAQ.objects.create(question="How do I book?", answer="Choose a listing.")
        self.assertFalse(faq.is_published)


    def test_cms_models_are_registered_with_unfold_admin(self):
        for model in (Page, PageRevision, NavigationMenu, NavigationItem, AnnouncementBanner, FAQ, Profile, Group):
            self.assertIn(model, admin.site._registry)
            self.assertIsInstance(admin.site._registry[model], UnfoldModelAdmin)


    def test_admin_dashboard_exposes_content_and_marketplace_counts(self):
        from django.test import RequestFactory
        from .dashboard import dashboard_callback

        Page.objects.create(title="Published", body="Published content", status=Page.Status.PUBLISHED, published_at=timezone.now())
        Page.objects.create(title="Draft", body="Draft content")
        AnnouncementBanner.objects.create(
            title="Maintenance",
            message="A short maintenance notice",
            starts_at=timezone.now() - timedelta(minutes=1),
            is_active=True,
        )
        request = RequestFactory().get("/admin/")
        request.user = type("AdminUser", (), {"has_perm": lambda self, permission: True})()
        context = dashboard_callback(request, {})
        dashboard = context["dwellora_dashboard"]
        self.assertEqual(dashboard["published_pages"], 1)
        self.assertEqual(dashboard["draft_pages"], 1)
        self.assertEqual(dashboard["active_announcements"], 1)
        self.assertSetEqual(set(dashboard["recent_pages"].values_list("title", flat=True)), {"Draft", "Published"})


    def test_admin_saves_complete_immutable_page_revisions(self):
        from django.test import RequestFactory

        editor = Profile.objects.create_user(
            username="cms-editor",
            password="safe-test-password",
            bio="Content editor",
        )
        page = Page(
            title="About Dwellora",
            body="First version",
            canonical_url="https://example.test/about",
            featured_image_url="https://example.test/about.jpg",
            author=editor,
        )
        page_admin = admin.site._registry[Page]
        request = RequestFactory().post("/admin/content/page/add/")
        request.user = editor
        page_admin.save_model(request, page, None, False)

        first_revision = page.revisions.get(revision_number=1)
        self.assertEqual(first_revision.slug, "about-dwellora")
        self.assertEqual(first_revision.canonical_url, "https://example.test/about")
        self.assertEqual(first_revision.featured_image_url, "https://example.test/about.jpg")

        page.title = "About Dwellora updated"
        page.slug = "about-dwellora-updated"
        page.body = "Second version"
        page.canonical_url = "https://example.test/about-updated"
        page_admin.save_model(request, page, None, True)

        self.assertEqual(page.revisions.count(), 2)
        latest = page.revisions.get(revision_number=2)
        self.assertEqual(latest.title, "About Dwellora updated")
        self.assertEqual(latest.slug, "about-dwellora-updated")
        self.assertEqual(latest.body, "Second version")
        self.assertEqual(latest.canonical_url, "https://example.test/about-updated")


    def test_unfold_admin_dashboard_renders_for_staff_superuser(self):
        editor = Profile.objects.create_superuser(
            username="cms-admin",
            password="safe-test-password",
            bio="Dwellora administrator",
        )
        device = AdminMFADevice.objects.create(
            user=editor,
            encrypted_secret=encrypt_secret("JBSWY3DPEHPK3PXP"),
            is_confirmed=True,
        )
        self.client.force_login(editor)
        session = self.client.session
        session["admin_mfa_verified_at"] = timezone.now().timestamp()
        session["admin_mfa_device_id"] = device.pk
        session.save()
        response = self.client.get(reverse("admin:index"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Dwellora operations")
        self.assertContains(response, "Content management")
