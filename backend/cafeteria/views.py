from django.db import IntegrityError, transaction
from django.db.models import Count, Q, Sum
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.generics import ListCreateAPIView, RetrieveUpdateAPIView
from rest_framework.views import APIView

from accounts.models import AdminActivityLog, User
from accounts.permissions import IsAdminUserRole, IsEmployeeUserRole
from accounts.security import log_admin_activity
from employees.models import EmployeeProfile
from employees.serializers import EmployeeListSerializer
from office_work_tracker.pagination import manual_paginated_api_response, paginated_api_response
from office_work_tracker.realtime import broadcast, broadcast_dashboard
from office_work_tracker.responses import api_response
from .models import CafeteriaActivityLog, CafeteriaBooking, CafeteriaBookingParticipant, CafeteriaTable, generate_lunch_slots, get_cafeteria_settings
from .notifications import notify_booking_participants
from .serializers import (
    CafeteriaActivitySerializer,
    CafeteriaBookingCreateSerializer,
    CafeteriaBookingSerializer,
    CafeteriaSettingsSerializer,
    CafeteriaSlotAvailabilitySerializer,
    CafeteriaTableSerializer,
    employee_has_slot_booking,
)


CAFETERIA_ADMIN_SCREENS = ["cafeteria"]
CAFETERIA_SETTINGS_ADMIN_SCREENS = ["cafeteria_settings"]


def scoped_tables(user):
    organization = getattr(user, "organization", None)
    if not organization:
        return CafeteriaTable.objects.none()
    return CafeteriaTable.objects.filter(organization=organization)


def scoped_bookings(user):
    organization = getattr(user, "organization", None)
    if not organization:
        return CafeteriaBooking.objects.none()
    return CafeteriaBooking.objects.filter(organization=organization)


def log_cafeteria_activity(request, action, target, description, metadata=None):
    try:
        log_admin_activity(request, action, "cafeteria", target=target, description=description, metadata=metadata or {})
    except Exception:
        pass
    try:
        CafeteriaActivityLog.objects.create(
            organization=request.user.organization,
            actor=request.user,
            table=target if isinstance(target, CafeteriaTable) else getattr(target, "table", None),
            booking=target if isinstance(target, CafeteriaBooking) else None,
            action=action,
            message=description,
            metadata=metadata or {},
        )
    except Exception:
        pass


def broadcast_cafeteria_update(organization_id):
    broadcast(f"cafeteria_{organization_id}", "cafeteria.update", {"organization_id": organization_id})
    broadcast_dashboard({"source": "cafeteria"})


def slot_datetime(booking_date, start_time):
    return timezone.make_aware(timezone.datetime.combine(booking_date, start_time))


def slot_table_rows(organization, booking_date):
    tables = list(
        CafeteriaTable.objects.filter(organization=organization)
        .order_by("floor", "zone", "table_number")
    )
    bookings = (
        CafeteriaBooking.objects.filter(
            organization=organization,
            booking_date=booking_date,
            booking_status=CafeteriaBooking.Status.BOOKED,
        )
        .values("table_id", "start_time")
        .annotate(booked_seats=Sum("seats_reserved"), booking_count=Count("id"))
    )
    booked_map = {(row["table_id"], row["start_time"]): row for row in bookings}
    now = timezone.now()
    local_time = timezone.localtime(now).time()
    slots = []
    settings_obj = get_cafeteria_settings(organization)
    booking_open = local_time >= settings_obj.booking_unlock_time
    for slot in generate_lunch_slots(booking_date, settings_obj=settings_obj):
        is_past = now >= slot_datetime(booking_date, slot["start_time"])
        table_rows = []
        for table in tables:
            row = booked_map.get((table.id, slot["start_time"]), {})
            booked = int(row.get("booked_seats") or 0)
            capacity = int(table.total_seats or 0)
            available = max(capacity - booked, 0)
            if table.status != CafeteriaTable.Status.ACTIVE:
                status = "INACTIVE"
            elif available <= 0:
                status = "FULL"
            elif is_past:
                status = "PAST"
            elif not booking_open:
                status = "WAITING"
            elif available <= max(1, capacity // 4):
                status = "FEW_LEFT"
            else:
                status = "AVAILABLE"
            table_rows.append({
                "id": table.id,
                "table_id": table.id,
                "table_number": table.table_number,
                "table_name": table.table_name,
                "capacity": capacity,
                "total_capacity": capacity,
                "booked_seats": booked,
                "available_seats": available,
                "booking_count": int(row.get("booking_count") or 0),
                "status": status,
                "active": table.status == CafeteriaTable.Status.ACTIVE,
                "floor": table.floor,
                "zone": table.zone,
            })
        slots.append({
            "id": slot["id"],
            "slot_id": slot["id"],
            "slot_number": slot["slot_number"],
            "booking_date": booking_date,
            "label": slot["label"],
            "start_time": slot["start_time"].strftime("%H:%M"),
            "end_time": slot["end_time"].strftime("%H:%M"),
            "cleaning_start_time": slot["cleaning_start_time"].strftime("%H:%M"),
            "cleaning_end_time": slot["cleaning_end_time"].strftime("%H:%M"),
            "is_past": is_past,
            "booking_open": booking_open,
            "booking_unlock_time": settings_obj.booking_unlock_time.strftime("%H:%M"),
            "lunch_start_time": settings_obj.lunch_start_time.strftime("%H:%M"),
            "lunch_end_time": settings_obj.lunch_end_time.strftime("%H:%M"),
            "slot_duration_minutes": settings_obj.slot_duration_minutes,
            "break_duration_minutes": settings_obj.break_duration_minutes,
            "tables": table_rows,
        })
    return slots


class AdminCafeteriaTableListCreateView(ListCreateAPIView):
    permission_classes = [IsAdminUserRole]
    required_admin_screens = CAFETERIA_ADMIN_SCREENS
    serializer_class = CafeteriaTableSerializer

    def get_queryset(self):
        queryset = scoped_tables(self.request.user)
        params = self.request.query_params
        if params.get("status"):
            queryset = queryset.filter(status=params["status"])
        if params.get("search"):
            search = params["search"]
            query = Q(table_name__icontains=search)
            if search.isdigit():
                query |= Q(table_number=int(search))
            queryset = queryset.filter(query)
        return queryset

    def list(self, request, *args, **kwargs):
        return paginated_api_response(self, self.get_queryset(), "Cafeteria tables fetched.")

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        try:
            table = serializer.save(organization=request.user.organization, created_by=request.user)
        except IntegrityError:
            return api_response(False, "A table with this number already exists.", None, 400)
        log_cafeteria_activity(request, AdminActivityLog.Action.CREATE, table, "Cafeteria table created.")
        broadcast_cafeteria_update(request.user.organization_id)
        return api_response(True, "Cafeteria table created.", self.get_serializer(table, context={"request": request}).data, 201)


class AdminCafeteriaTableDetailView(RetrieveUpdateAPIView):
    permission_classes = [IsAdminUserRole]
    required_admin_screens = CAFETERIA_ADMIN_SCREENS
    serializer_class = CafeteriaTableSerializer

    def get_queryset(self):
        return scoped_tables(self.request.user)

    def retrieve(self, request, *args, **kwargs):
        return api_response(True, "Cafeteria table fetched.", self.get_serializer(self.get_object(), context={"request": request}).data)

    def update(self, request, *args, **kwargs):
        table = self.get_object()
        serializer = self.get_serializer(table, data=request.data, partial=True, context={"request": request})
        serializer.is_valid(raise_exception=True)
        try:
            table = serializer.save()
        except IntegrityError:
            return api_response(False, "A table with this number already exists.", None, 400)
        log_cafeteria_activity(request, AdminActivityLog.Action.UPDATE, table, "Cafeteria table updated.")
        broadcast_cafeteria_update(request.user.organization_id)
        return api_response(True, "Cafeteria table updated.", self.get_serializer(table, context={"request": request}).data)

    def delete(self, request, *args, **kwargs):
        table = self.get_object()
        if table.bookings.exists():
            CafeteriaTable.objects.filter(pk=table.pk).update(status=CafeteriaTable.Status.INACTIVE, updated_at=timezone.now())
            message = "Cafeteria table disabled because it has booking history."
        else:
            table.delete()
            message = "Cafeteria table deleted."
        log_cafeteria_activity(request, AdminActivityLog.Action.DELETE, table, message)
        broadcast_cafeteria_update(request.user.organization_id)
        return api_response(True, message, None)


class AdminCafeteriaBookingsView(APIView):
    permission_classes = [IsAdminUserRole]
    required_admin_screens = CAFETERIA_ADMIN_SCREENS

    def get(self, request):
        queryset = scoped_bookings(request.user).select_related("table", "booked_by__user").prefetch_related("participants__employee__user")
        if request.query_params.get("booking_date"):
            queryset = queryset.filter(booking_date=request.query_params["booking_date"])
        if request.query_params.get("status"):
            queryset = queryset.filter(booking_status=request.query_params["status"])
        return manual_paginated_api_response(request, queryset, CafeteriaBookingSerializer, "Cafeteria bookings fetched.", {"request": request})


class AdminCafeteriaDashboardView(APIView):
    permission_classes = [IsAdminUserRole]
    required_admin_screens = CAFETERIA_ADMIN_SCREENS

    def get(self, request):
        today = timezone.localdate()
        active = scoped_bookings(request.user).filter(booking_date=today, booking_status=CafeteriaBooking.Status.BOOKED)
        seats = active.aggregate(total=Sum("seats_reserved"))["total"] or 0
        capacity = scoped_tables(request.user).filter(status=CafeteriaTable.Status.ACTIVE).aggregate(total=Sum("total_seats"))["total"] or 0
        peak = active.values("start_time").annotate(seats=Sum("seats_reserved")).order_by("-seats", "start_time").first()
        data = {
            "today_bookings": active.count(),
            "cancelled_bookings": scoped_bookings(request.user).filter(booking_date=today, booking_status=CafeteriaBooking.Status.CANCELLED).count(),
            "total_tables": scoped_tables(request.user).count(),
            "active_tables": scoped_tables(request.user).filter(status=CafeteriaTable.Status.ACTIVE).count(),
            "booked_seats": seats,
            "total_capacity": capacity,
            "available_seats": max(capacity - seats, 0),
            "live_occupancy_percent": round((seats / max(capacity, 1)) * 100),
            "peak_hour": peak["start_time"].strftime("%H:%M") if peak else None,
            "recent_activity": CafeteriaActivitySerializer(CafeteriaActivityLog.objects.filter(organization=request.user.organization)[:10], many=True).data,
        }
        return api_response(True, "Cafeteria dashboard fetched.", data)


class CafeteriaSettingsView(APIView):
    permission_classes = [IsAdminUserRole | IsEmployeeUserRole]
    required_admin_screens = CAFETERIA_SETTINGS_ADMIN_SCREENS

    def get(self, request):
        return api_response(True, "Cafeteria settings fetched.", CafeteriaSettingsSerializer(get_cafeteria_settings(request.user.organization)).data)

    def put(self, request):
        if request.user.role not in {User.Role.ADMIN, User.Role.ORG_ADMIN, User.Role.SUB_ADMIN}:
            return api_response(False, "Only admins can update cafeteria settings.", None, 403)
        settings_obj = get_cafeteria_settings(request.user.organization)
        serializer = CafeteriaSettingsSerializer(settings_obj, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save(updated_by=request.user)
        log_cafeteria_activity(request, AdminActivityLog.Action.UPDATE, settings_obj, "Cafeteria settings updated.")
        broadcast_cafeteria_update(request.user.organization_id)
        return api_response(True, "Cafeteria settings saved.", serializer.data)


class AdminCafeteriaCancelBookingView(APIView):
    permission_classes = [IsAdminUserRole]
    required_admin_screens = CAFETERIA_ADMIN_SCREENS

    def delete(self, request, pk):
        booking = get_object_or_404(scoped_bookings(request.user).select_related("table", "booked_by__user"), pk=pk)
        if booking.booking_status == CafeteriaBooking.Status.CANCELLED:
            return api_response(True, "Booking is already cancelled.", CafeteriaBookingSerializer(booking, context={"request": request}).data)
        cancelled_at = timezone.now()
        CafeteriaBooking.objects.filter(pk=booking.pk).update(booking_status=CafeteriaBooking.Status.CANCELLED, cancelled_by=request.user, cancelled_at=cancelled_at, updated_at=cancelled_at)
        booking.booking_status = CafeteriaBooking.Status.CANCELLED
        notify_booking_participants(booking, "Cafeteria booking cancelled", f"Booking for {booking.table.table_name} has been cancelled.")
        log_cafeteria_activity(request, AdminActivityLog.Action.UPDATE, booking, "Cafeteria booking cancelled by admin.")
        broadcast_cafeteria_update(request.user.organization_id)
        return api_response(True, "Booking cancelled.", CafeteriaBookingSerializer(booking, context={"request": request}).data)


class CafeteriaSlotsView(APIView):
    permission_classes = [IsEmployeeUserRole | IsAdminUserRole]

    def get(self, request):
        serializer = CafeteriaSlotAvailabilitySerializer(data=request.query_params)
        serializer.is_valid(raise_exception=True)
        booking_date = serializer.validated_data["booking_date"]
        return api_response(True, "Cafeteria slots fetched.", slot_table_rows(request.user.organization, booking_date))


class EmployeeAvailableTablesView(CafeteriaSlotsView):
    required_employee_screen = "cafeteria"


class EmployeeCafeteriaBookView(APIView):
    permission_classes = [IsEmployeeUserRole]
    required_employee_screen = "cafeteria"

    @transaction.atomic
    def post(self, request):
        serializer = CafeteriaBookingCreateSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        employee = request.user.employee_profile
        participants = data["participants"]
        if len(participants) + 1 > data["seats_reserved"]:
            return api_response(False, "Seats reserved must cover you and all selected participants.", None, 400)
        people = [employee, *participants]
        for person in people:
            if employee_has_slot_booking(person, data["booking_date"], data["slot"]["start_time"]):
                return api_response(False, f"{person.user.full_name} already has a cafeteria booking for this slot.", None, 400)

        table = CafeteriaTable.objects.select_for_update().get(pk=data["table"].pk)
        booked = CafeteriaBooking.objects.filter(
            table=table,
            booking_date=data["booking_date"],
            start_time=data["slot"]["start_time"],
            booking_status=CafeteriaBooking.Status.BOOKED,
        ).aggregate(total=Sum("seats_reserved"))["total"] or 0
        available = table.total_seats - booked
        if table.status != CafeteriaTable.Status.ACTIVE:
            return api_response(False, "Inactive tables cannot be booked.", None, 400)
        if data["seats_reserved"] > available:
            return api_response(False, f"Only {available} seat(s) are available for this table and slot.", {"available_seats": available}, 400)
        try:
            booking = CafeteriaBooking.objects.create(
                organization=request.user.organization,
                table=table,
                booked_by=employee,
                booking_date=data["booking_date"],
                start_time=data["slot"]["start_time"],
                end_time=data["slot"]["end_time"],
                seats_reserved=data["seats_reserved"],
            )
        except IntegrityError:
            return api_response(False, "You already booked this table for this slot.", None, 400)
        CafeteriaBookingParticipant.objects.bulk_create([
            CafeteriaBookingParticipant(booking=booking, employee=participant) for participant in participants
        ])
        booking = CafeteriaBooking.objects.select_related("table", "booked_by__user").prefetch_related("participants__employee__user").get(pk=booking.pk)
        notify_booking_participants(booking, "Cafeteria booking confirmed", "Your cafeteria seats have been booked successfully.")
        log_cafeteria_activity(request, CafeteriaActivityLog.Action.BOOKED, booking, f"{employee.user.full_name} booked {booking.seats_reserved} cafeteria seat(s).")
        broadcast_cafeteria_update(request.user.organization_id)
        return api_response(True, "Your cafeteria seats have been booked successfully.", CafeteriaBookingSerializer(booking, context={"request": request}).data, 201)


class EmployeeMyCafeteriaBookingsView(APIView):
    permission_classes = [IsEmployeeUserRole]
    required_employee_screen = "cafeteria"

    def get(self, request):
        employee = request.user.employee_profile
        queryset = scoped_bookings(request.user).select_related("table", "booked_by__user").prefetch_related("participants__employee__user").filter(
            Q(booked_by=employee) | Q(participants__employee=employee)
        ).exclude(booked_by=employee, employee_deleted_at__isnull=False).distinct()
        return manual_paginated_api_response(request, queryset, CafeteriaBookingSerializer, "My cafeteria bookings fetched.", {"request": request})


class EmployeeCancelCafeteriaBookingView(AdminCafeteriaCancelBookingView):
    permission_classes = [IsEmployeeUserRole]
    required_employee_screen = "cafeteria"

    def delete(self, request, pk):
        booking = get_object_or_404(scoped_bookings(request.user).select_related("table", "booked_by__user"), pk=pk, booked_by=request.user.employee_profile)
        if timezone.now() >= booking.starts_at:
            return api_response(False, "Booking can be cancelled only before reservation start time.", None, 400)
        return super().delete(request, pk)


class EmployeeDeleteCafeteriaBookingView(APIView):
    permission_classes = [IsEmployeeUserRole]
    required_employee_screen = "cafeteria"

    def delete(self, request, pk):
        booking = get_object_or_404(scoped_bookings(request.user), pk=pk, booked_by=request.user.employee_profile)
        if booking.booking_status != CafeteriaBooking.Status.CANCELLED:
            return api_response(False, "Only cancelled bookings can be removed from history.", None, 400)
        CafeteriaBooking.objects.filter(pk=booking.pk).update(employee_deleted_at=timezone.now(), updated_at=timezone.now())
        return api_response(True, "Cancelled booking removed from your history.", None)


class EmployeeRepeatCafeteriaBookingView(APIView):
    permission_classes = [IsEmployeeUserRole]
    required_employee_screen = "cafeteria"

    def put(self, request, pk):
        booking = get_object_or_404(scoped_bookings(request.user).prefetch_related("participants__employee__user"), pk=pk)
        data = {
            "booking_date": timezone.localdate(),
            "seats_reserved": booking.seats_reserved,
            "participant_ids": [participant.employee_id for participant in booking.participants.all()],
            "participants": EmployeeListSerializer([participant.employee for participant in booking.participants.all()], many=True).data,
            "slot_id": booking.start_time.strftime("%H:%M"),
        }
        return api_response(True, "Repeat booking details prepared.", data)


class CafeteriaTodayLayoutView(CafeteriaSlotsView):
    pass


class CafeteriaActivityView(APIView):
    permission_classes = [IsEmployeeUserRole | IsAdminUserRole]

    def get(self, request):
        queryset = CafeteriaActivityLog.objects.select_related("actor", "table").filter(organization=request.user.organization)
        return api_response(True, "Cafeteria activity fetched.", CafeteriaActivitySerializer(queryset[:30], many=True).data)


class EmployeeCafeteriaDashboardView(APIView):
    permission_classes = [IsEmployeeUserRole]
    required_employee_screen = "cafeteria"

    def get_required_employee_screens(self):
        return ["dashboard", "cafeteria"]

    def get(self, request):
        employee = request.user.employee_profile
        booking = scoped_bookings(request.user).select_related("table", "booked_by__user").prefetch_related("participants__employee__user").filter(
            Q(booked_by=employee) | Q(participants__employee=employee),
            booking_status=CafeteriaBooking.Status.BOOKED,
            booking_date=timezone.localdate(),
            end_time__gt=timezone.localtime().time(),
        ).order_by("start_time").first()
        return api_response(True, "Today's cafeteria booking fetched.", CafeteriaBookingSerializer(booking, context={"request": request}).data if booking else None)


class EmployeeSearchForCafeteriaView(APIView):
    permission_classes = [IsEmployeeUserRole]
    required_employee_screen = "cafeteria"

    def get(self, request):
        search = request.query_params.get("search", "").strip()
        queryset = EmployeeProfile.objects.select_related("user").filter(user__organization=request.user.organization, user__is_active=True).exclude(user=request.user)
        if search:
            queryset = queryset.filter(Q(user__full_name__icontains=search) | Q(c_code__icontains=search) | Q(user__email__icontains=search))
        return api_response(True, "Employees fetched.", EmployeeListSerializer(queryset[:20], many=True).data)
