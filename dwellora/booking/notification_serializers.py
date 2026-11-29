from rest_framework import serializers

from .messaging_models import ReservationNotification


class ReservationNotificationSerializer(serializers.ModelSerializer):
    reservation_id = serializers.IntegerField(read_only=True)
    message_id = serializers.IntegerField(read_only=True)
    sender_username = serializers.SerializerMethodField()
    title = serializers.SerializerMethodField()
    message_preview = serializers.SerializerMethodField()

    class Meta:
        model = ReservationNotification
        fields = (
            "id",
            "event_type",
            "title",
            "reservation_id",
            "message_id",
            "sender_username",
            "message_preview",
            "created_at",
            "read_at",
        )
        read_only_fields = fields

    def get_sender_username(self, obj):
        if obj.message_id:
            return obj.message.sender.username
        actor = obj.status_event.actor if obj.status_event_id else None
        return actor.username if actor else "Dwellora"

    def get_title(self, obj):
        titles = {
            ReservationNotification.EventType.MESSAGE_RECEIVED: "New reservation message",
            ReservationNotification.EventType.RESERVATION_CREATED: "New reservation request",
            ReservationNotification.EventType.RESERVATION_CONFIRMED: "Reservation confirmed",
            ReservationNotification.EventType.RESERVATION_CANCELLED: "Reservation cancelled",
            ReservationNotification.EventType.RESERVATION_REJECTED: "Reservation request declined",
            ReservationNotification.EventType.RESERVATION_EXPIRED: "Reservation hold expired",
            ReservationNotification.EventType.RESERVATION_COMPLETED: "Reservation stay completed",
        }
        return titles.get(obj.event_type, "Reservation update")

    def get_message_preview(self, obj):
        if obj.message_id:
            return obj.message.body[:120]
        if obj.status_event_id and obj.status_event.note:
            return obj.status_event.note[:120]
        return "There is an update to this reservation."
