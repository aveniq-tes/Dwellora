from rest_framework import serializers

from .messaging_models import ReservationMessage


class ReservationMessageSerializer(serializers.ModelSerializer):
    sender_id = serializers.IntegerField(read_only=True)
    sender_username = serializers.CharField(source="sender.username", read_only=True)

    class Meta:
        model = ReservationMessage
        fields = ("id", "reservation", "sender_id", "sender_username", "body", "created_at")
        read_only_fields = fields

