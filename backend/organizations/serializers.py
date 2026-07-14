from rest_framework import serializers

from accounts.models import User
from accounts.serializers import UserSerializer
from .models import Organization


class OrganizationSerializer(serializers.ModelSerializer):
    admin_user = serializers.SerializerMethodField()
    usage = serializers.SerializerMethodField()

    class Meta:
        model = Organization
        fields = [
            "id",
            "name",
            "email",
            "phone",
            "address",
            "plan",
            "subscription_expiry",
            "max_employees",
            "status",
            "admin_user",
            "usage",
            "created_at",
            "updated_at",
        ]

    def get_admin_user(self, obj):
        prefetched = getattr(obj, "admin_users", None)
        if prefetched is not None:
            user = prefetched[0] if prefetched else None
            return UserSerializer(user).data if user else None
        user = obj.users.filter(role__in=[User.Role.ORG_ADMIN, User.Role.ADMIN]).order_by("id").first()
        return UserSerializer(user).data if user else None

    def get_usage(self, obj):
        users_count = getattr(obj, "users_count", None)
        employees_count = getattr(obj, "employees_count", None)
        return {
            "users": users_count if users_count is not None else obj.users.count(),
            "employees": employees_count if employees_count is not None else obj.users.filter(role=User.Role.EMPLOYEE).count(),
        }
