from django.utils import timezone
from rest_framework.generics import ListCreateAPIView, RetrieveUpdateDestroyAPIView, ListAPIView

from accounts.permissions import IsAdminUserRole, IsEmployeeUserRole
from office_work_tracker.pagination import paginated_api_response
from office_work_tracker.responses import api_response
from .models import Holiday
from .serializers import HolidaySerializer


class AdminHolidayListCreateView(ListCreateAPIView):
    permission_classes = [IsAdminUserRole]
    serializer_class = HolidaySerializer
    required_admin_screen = "holidays"

    def get_queryset(self):
        queryset = Holiday.objects.filter(organization=self.request.user.organization)
        year = self.request.query_params.get("year")
        holiday_type = self.request.query_params.get("holiday_type")
        search = self.request.query_params.get("search")
        if year:
            queryset = queryset.filter(date__year=year)
        if holiday_type:
            queryset = queryset.filter(holiday_type=holiday_type)
        if search:
            queryset = queryset.filter(title__icontains=search)
        return queryset

    def list(self, request, *args, **kwargs):
        return paginated_api_response(self, self.get_queryset(), "Holidays fetched.")

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        holiday = serializer.save(organization=request.user.organization, created_by=request.user)
        return api_response(True, "Holiday created.", self.get_serializer(holiday).data, 201)


class AdminHolidayDetailView(RetrieveUpdateDestroyAPIView):
    permission_classes = [IsAdminUserRole]
    serializer_class = HolidaySerializer
    required_admin_screen = "holidays"

    def get_queryset(self):
        return Holiday.objects.filter(organization=self.request.user.organization)

    def update(self, request, *args, **kwargs):
        serializer = self.get_serializer(self.get_object(), data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        return api_response(True, "Holiday updated.", self.get_serializer(serializer.save()).data)

    def destroy(self, request, *args, **kwargs):
        self.get_object().delete()
        return api_response(True, "Holiday deleted.", None)


class EmployeeHolidayListView(ListAPIView):
    permission_classes = [IsEmployeeUserRole]
    serializer_class = HolidaySerializer
    pagination_class = None
    required_employee_screen = "holidays"

    def get_queryset(self):
        year = self.request.query_params.get("year") or timezone.localdate().year
        return Holiday.objects.filter(
            organization=self.request.user.organization,
            date__year=year,
        )

    def list(self, request, *args, **kwargs):
        return api_response(True, "Holiday calendar fetched.", self.get_serializer(self.get_queryset(), many=True).data)
