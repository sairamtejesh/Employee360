from rest_framework import serializers

from .models import Holiday


class HolidaySerializer(serializers.ModelSerializer):
    holiday_type_label = serializers.CharField(source="get_holiday_type_display", read_only=True)

    class Meta:
        model = Holiday
        fields = [
            "id",
            "title",
            "date",
            "holiday_type",
            "holiday_type_label",
            "color",
            "description",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["created_at", "updated_at"]

    def validate_title(self, value):
        value = value.strip()
        if len(value) < 2:
            raise serializers.ValidationError("Holiday title must be at least 2 characters.")
        return value

    def validate(self, attrs):
        request = self.context.get("request")
        organization = getattr(getattr(request, "user", None), "organization", None)
        date = attrs.get("date", getattr(self.instance, "date", None))
        title = attrs.get("title", getattr(self.instance, "title", ""))
        queryset = Holiday.objects.filter(organization=organization, date=date, title__iexact=title)
        if self.instance:
            queryset = queryset.exclude(id=self.instance.id)
        if organization and queryset.exists():
            raise serializers.ValidationError("This holiday already exists on the selected date.")
        return attrs
