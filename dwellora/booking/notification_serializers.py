from rest_framework import serializers

from .messaging_models import ReservationNotification


class ReservationNotificationSerializer(serializers.ModelSerializer):
    reservation_id = serializers.IntegerField(read_only=True)
    message_id = serializers.IntegerField(read_only=True)
    sender_username = serializers.CharField(source="message.sender.username", read_only=True)
    message_preview = serializers.SerializerMethodField()

    class Meta:
        model = ReservationNotification
        fields = (
            "id",
            "event_type",
            "reservation_id",
            "message_id",
            "sender_username",
            "message_preview",
            "created_at",
            "read_at",
        )
        read_only_fields = fields

    def get_message_preview(self, obj):
        return obj.message.body[:120]
