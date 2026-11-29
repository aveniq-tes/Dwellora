from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models


class ReservationMessageQuerySet(models.QuerySet):
    """Block bulk mutations that would bypass model-level immutability."""

    def update(self, **kwargs):
        raise ValidationError("Reservation messages are append-only.")

    def delete(self):
        raise ValidationError("Reservation messages cannot be deleted.")


class ReservationMessage(models.Model):
    """A private, append-only message exchanged by reservation participants."""

    reservation = models.ForeignKey(
        "booking.Reservation",
        on_delete=models.PROTECT,
        related_name="messages",
    )
    sender = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="reservation_messages_sent",
    )
    body = models.TextField(max_length=4000)
    created_at = models.DateTimeField(auto_now_add=True)

    objects = ReservationMessageQuerySet.as_manager()

    class Meta:
        db_table = "booking_reservation_message"
        ordering = ["created_at", "pk"]
        indexes = [
            models.Index(fields=["reservation", "created_at"], name="reservation_msg_time_idx"),
        ]

    def clean(self):
        super().clean()
        if not self.body or not self.body.strip():
            raise ValidationError({"body": "A message cannot be empty."})
        if len(self.body) > 4000:
            raise ValidationError({"body": "Messages cannot exceed 4,000 characters."})

    def save(self, *args, **kwargs):
        self.body = self.body.strip()
        if self.pk and type(self).objects.filter(pk=self.pk).exists():
            raise ValidationError("Reservation messages are append-only.")
        self.full_clean()
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Reservation messages cannot be deleted.")


class ReservationConversationState(models.Model):
    """Per-participant read cursor for a private reservation conversation."""

    reservation = models.ForeignKey(
        "booking.Reservation",
        on_delete=models.CASCADE,
        related_name="conversation_states",
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="reservation_conversation_states",
    )
    last_read_message = models.ForeignKey(
        ReservationMessage,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="read_by_states",
    )
    last_read_at = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "booking_reservation_conversation_state"
        constraints = [
            models.UniqueConstraint(
                fields=["reservation", "user"],
                name="unique_reservation_conversation_reader",
            ),
        ]
        indexes = [
            models.Index(fields=["user", "updated_at"], name="res_conv_state_user_idx"),
        ]

    def clean(self):
        super().clean()
        if (
            self.last_read_message_id
            and self.reservation_id
            and self.last_read_message.reservation_id != self.reservation_id
        ):
            raise ValidationError({
                "last_read_message": "The read cursor must belong to this reservation."
            })

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)
