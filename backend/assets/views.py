from datetime import timedelta

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import Count, Prefetch, Q, Sum
from django.http import FileResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.generics import ListCreateAPIView, RetrieveUpdateAPIView
from rest_framework.views import APIView

from accounts.models import AdminActivityLog, User
from accounts.permissions import IsAdminUserRole, IsEmployeeUserRole, IsSuperAdminRole
from accounts.security import log_admin_activity
from employees.models import EmployeeProfile
from office_work_tracker.pagination import manual_paginated_api_response, paginated_api_response
from office_work_tracker.responses import api_response
from .models import AssetAssignment, AssetCategory, AssetMaintenanceLog, CompanyAsset
from .notifications import notify_admins_asset_event, notify_employee_asset_assigned
from .serializers import (
    AssetAssignSerializer,
    AssetAssignmentSerializer,
    AssetCategorySerializer,
    AssetMaintenanceLogSerializer,
    AssetReturnSerializer,
    CompanyAssetSerializer,
)


ASSET_ADMIN_SCREENS = ["assets", "asset_management", "company_assets"]


def admin_org(user):
    return getattr(user, "organization", None)


def scoped_assets_for_admin(user):
    organization = admin_org(user)
    if not organization:
        return CompanyAsset.objects.none()
    return CompanyAsset.objects.filter(organization=organization)


def log_asset_activity(request, action, target, description, metadata=None):
    try:
        log_admin_activity(
            request,
            action,
            "assets",
            target=target,
            description=description,
            metadata=metadata or {},
        )
    except Exception:
        pass


def delete_asset_file(asset):
    if asset.invoice_file:
        storage = asset.invoice_file.storage
        name = asset.invoice_file.name
        if name and storage.exists(name):
            storage.delete(name)


def default_categories():
    return [
        "Laptop",
        "Desktop",
        "Monitor",
        "Mobile",
        "SIM Card",
        "ID Card",
        "Access Card",
        "Keyboard",
        "Mouse",
        "Charger",
        "Bag",
        "Other",
    ]


def ensure_global_categories(user=None):
    for name in default_categories():
        AssetCategory.objects.get_or_create(
            organization=None,
            name=name,
            defaults={"created_by": user, "description": "Default company asset category."},
        )


class AdminAssetCategoryListCreateView(ListCreateAPIView):
    permission_classes = [IsAdminUserRole]
    required_admin_screens = ASSET_ADMIN_SCREENS
    serializer_class = AssetCategorySerializer

    def get_queryset(self):
        ensure_global_categories(self.request.user)
        organization = admin_org(self.request.user)
        return AssetCategory.objects.filter(Q(organization__isnull=True) | Q(organization=organization), is_active=True)

    def list(self, request, *args, **kwargs):
        return api_response(True, "Asset categories fetched.", self.get_serializer(self.get_queryset(), many=True).data)

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        category = serializer.save(organization=request.user.organization, created_by=request.user)
        log_asset_activity(request, AdminActivityLog.Action.CREATE, category, "Asset category created.")
        return api_response(True, "Asset category created.", self.get_serializer(category).data, 201)


class AdminAssetListCreateView(ListCreateAPIView):
    permission_classes = [IsAdminUserRole]
    required_admin_screens = ASSET_ADMIN_SCREENS
    serializer_class = CompanyAssetSerializer

    def get_queryset(self):
        queryset = scoped_assets_for_admin(self.request.user).select_related("category").prefetch_related(
            Prefetch(
                "assignments",
                queryset=AssetAssignment.objects.select_related("employee__user", "asset").filter(
                    assignment_status__in=AssetAssignment.ACTIVE_STATUSES
                ),
                to_attr="current_assignments",
            )
        )
        queryset = queryset.filter(is_active=True)
        params = self.request.query_params
        if params.get("status"):
            queryset = queryset.filter(status=params["status"])
        if params.get("category"):
            queryset = queryset.filter(category_id=params["category"])
        if params.get("main_category"):
            queryset = queryset.filter(main_category__iexact=params["main_category"])
        if params.get("sub_category"):
            queryset = queryset.filter(Q(sub_categories__contains=[params["sub_category"]]) | Q(sub_category__iexact=params["sub_category"]))
        if params.get("condition"):
            queryset = queryset.filter(condition=params["condition"])
        if params.get("assigned_to"):
            queryset = queryset.filter(assignments__employee_id=params["assigned_to"], assignments__assignment_status__in=AssetAssignment.ACTIVE_STATUSES)
        if params.get("warranty_expiring") in {"true", "1"}:
            today = timezone.localdate()
            queryset = queryset.filter(warranty_expiry_date__gte=today, warranty_expiry_date__lte=today + timedelta(days=30))
        if params.get("purchase_date_from"):
            queryset = queryset.filter(purchase_date__gte=params["purchase_date_from"])
        if params.get("purchase_date_to"):
            queryset = queryset.filter(purchase_date__lte=params["purchase_date_to"])
        search = params.get("search")
        if search:
            queryset = queryset.filter(
                Q(asset_name__icontains=search)
                | Q(asset_code__icontains=search)
                | Q(main_category__icontains=search)
                | Q(sub_category__icontains=search)
                | Q(sub_categories__icontains=search)
            )
        for asset in queryset:
            asset._current_assignment = asset.current_assignments[0] if getattr(asset, "current_assignments", []) else None
        return queryset.distinct()

    def list(self, request, *args, **kwargs):
        return paginated_api_response(self, self.get_queryset(), "Assets fetched.")

    @transaction.atomic
    def create(self, request, *args, **kwargs):
        payload = request.data.copy()
        employee_id = payload.pop("employee_id", None)
        if isinstance(employee_id, list):
            employee_id = employee_id[0] if employee_id else None
        assignment_payload = {
            key: payload.pop(key)
            for key in ("assigned_date", "expected_return_date", "issue_condition", "issue_notes", "acknowledgement_required")
            if key in payload
        }
        if employee_id:
            assignment_payload["employee_id"] = employee_id
            assignment_serializer = AssetAssignSerializer(data=assignment_payload, context={"request": request})
            assignment_serializer.is_valid(raise_exception=True)

        serializer = self.get_serializer(data=payload, context={"request": request})
        serializer.is_valid(raise_exception=True)
        try:
            asset = serializer.save(organization=request.user.organization, created_by=request.user)
        except (IntegrityError, ValidationError):
            return api_response(False, "Asset code already exists for this organization.", None, 400)
        log_asset_activity(request, AdminActivityLog.Action.CREATE, asset, "Asset created.")
        if employee_id:
            assignment = create_asset_assignment(asset, request.user, assignment_serializer)
            notify_employee_asset_assigned(assignment)
            log_asset_activity(request, AdminActivityLog.Action.CREATE, assignment, "Asset assigned to employee during creation.")
        message = "Asset created and assigned." if employee_id else "Asset created."
        return api_response(True, message, self.get_serializer(asset, context={"request": request}).data, 201)


class AdminAssetDetailView(RetrieveUpdateAPIView):
    permission_classes = [IsAdminUserRole]
    required_admin_screens = ASSET_ADMIN_SCREENS
    serializer_class = CompanyAssetSerializer

    def get_queryset(self):
        return scoped_assets_for_admin(self.request.user).select_related("category")

    def retrieve(self, request, *args, **kwargs):
        asset = self.get_object()
        data = self.get_serializer(asset, context={"request": request}).data
        data["assignments"] = AssetAssignmentSerializer(
            asset.assignments.select_related("employee__user", "asset__category")[:25],
            many=True,
            context={"request": request},
        ).data
        data["maintenance_logs"] = AssetMaintenanceLogSerializer(asset.maintenance_logs.all()[:25], many=True).data
        return api_response(True, "Asset fetched.", data)

    def update(self, request, *args, **kwargs):
        asset = self.get_object()
        serializer = self.get_serializer(asset, data=request.data, partial=True, context={"request": request})
        serializer.is_valid(raise_exception=True)
        try:
            asset = serializer.save()
        except (IntegrityError, ValidationError):
            return api_response(False, "Asset code already exists for this organization.", None, 400)
        log_asset_activity(request, AdminActivityLog.Action.UPDATE, asset, "Asset updated.")
        return api_response(True, "Asset updated.", self.get_serializer(asset, context={"request": request}).data)

    def delete(self, request, *args, **kwargs):
        asset = self.get_object()
        target = str(asset)
        delete_asset_file(asset)
        asset.delete()
        log_asset_activity(request, AdminActivityLog.Action.DELETE, target, "Asset permanently deleted.")
        return api_response(True, "Asset permanently deleted.", None)


class AdminAssetAssignView(APIView):
    permission_classes = [IsAdminUserRole]
    required_admin_screens = ASSET_ADMIN_SCREENS

    @transaction.atomic
    def post(self, request, pk):
        asset = get_object_or_404(scoped_assets_for_admin(request.user), pk=pk, is_active=True)
        if asset.status != CompanyAsset.Status.AVAILABLE:
            return api_response(False, "Only available assets can be assigned.", None, 400)
        serializer = AssetAssignSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        if asset.assignments.filter(assignment_status__in=AssetAssignment.ACTIVE_STATUSES).exists():
            return api_response(False, "Asset is already assigned.", None, 400)
        assignment = create_asset_assignment(asset, request.user, serializer)
        notify_employee_asset_assigned(assignment)
        log_asset_activity(request, AdminActivityLog.Action.CREATE, assignment, "Asset assigned to employee.")
        return api_response(True, "Asset assigned.", AssetAssignmentSerializer(assignment, context={"request": request}).data, 201)


def create_asset_assignment(asset, user, serializer):
    assignment = AssetAssignment.objects.create(
        organization=user.organization,
        asset=asset,
        employee=serializer.context["employee"],
        assigned_by=user,
        assigned_date=serializer.validated_data.get("assigned_date") or timezone.localdate(),
        expected_return_date=serializer.validated_data.get("expected_return_date"),
        issue_condition=serializer.validated_data["issue_condition"],
        issue_notes=serializer.validated_data.get("issue_notes", ""),
        acknowledgement_required=serializer.validated_data["acknowledgement_required"],
    )
    asset.status = CompanyAsset.Status.ASSIGNED
    asset.condition = assignment.issue_condition
    asset.save(update_fields=["status", "condition", "updated_at"])
    return assignment


class AdminAssetReturnView(APIView):
    permission_classes = [IsAdminUserRole]
    required_admin_screens = ASSET_ADMIN_SCREENS

    @transaction.atomic
    def post(self, request, pk):
        asset = get_object_or_404(scoped_assets_for_admin(request.user), pk=pk, is_active=True)
        assignment = asset.assignments.filter(assignment_status__in=AssetAssignment.ACTIVE_STATUSES).select_related("employee__user", "asset__category").first()
        if not assignment:
            return api_response(False, "Asset has no active assignment.", None, 400)
        serializer = AssetReturnSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        condition = serializer.validated_data["return_condition"]
        assignment.assignment_status = AssetAssignment.Status.RETURNED
        assignment.returned_date = serializer.validated_data.get("returned_date") or timezone.localdate()
        assignment.returned_to = request.user
        assignment.return_condition = condition
        assignment.return_notes = serializer.validated_data.get("return_notes", "")
        assignment.save()
        if condition in {AssetAssignment.Condition.GOOD, AssetAssignment.Condition.FAIR}:
            asset.status = CompanyAsset.Status.AVAILABLE
            asset.condition = condition
        elif condition == AssetAssignment.Condition.LOST:
            asset.status = CompanyAsset.Status.LOST
            asset.condition = CompanyAsset.Condition.LOST
        else:
            asset.status = CompanyAsset.Status.UNDER_REPAIR
            asset.condition = CompanyAsset.Condition.DAMAGED
        asset.save(update_fields=["status", "condition", "updated_at"])
        log_asset_activity(request, AdminActivityLog.Action.UPDATE, assignment, "Asset returned.")
        return api_response(True, "Asset returned.", AssetAssignmentSerializer(assignment, context={"request": request}).data)


class AdminAssetUnassignView(APIView):
    permission_classes = [IsAdminUserRole]
    required_admin_screens = ASSET_ADMIN_SCREENS

    @transaction.atomic
    def post(self, request, pk):
        asset = get_object_or_404(scoped_assets_for_admin(request.user), pk=pk, is_active=True)
        assignment = asset.assignments.filter(
            assignment_status__in=AssetAssignment.ACTIVE_STATUSES,
        ).select_related("employee__user", "asset__category").first()
        if not assignment:
            return api_response(False, "Asset has no active assignment.", None, 400)

        assignment.assignment_status = AssetAssignment.Status.RETURNED
        assignment.returned_date = timezone.localdate()
        assignment.returned_to = request.user
        assignment.return_condition = AssetAssignment.Condition.GOOD
        assignment.return_notes = (request.data.get("notes") or "Unassigned by admin.").strip()
        assignment.save()
        asset.status = CompanyAsset.Status.AVAILABLE
        asset.condition = CompanyAsset.Condition.GOOD
        asset.save(update_fields=["status", "condition", "updated_at"])
        log_asset_activity(request, AdminActivityLog.Action.UPDATE, assignment, "Asset unassigned from employee.")
        return api_response(True, "Asset unassigned.", AssetAssignmentSerializer(assignment, context={"request": request}).data)


class AdminAssetMarkLostView(APIView):
    permission_classes = [IsAdminUserRole]
    required_admin_screens = ASSET_ADMIN_SCREENS

    @transaction.atomic
    def post(self, request, pk):
        asset = get_object_or_404(scoped_assets_for_admin(request.user), pk=pk, is_active=True)
        assignment = asset.assignments.filter(assignment_status__in=AssetAssignment.ACTIVE_STATUSES).first()
        if assignment:
            assignment.assignment_status = AssetAssignment.Status.LOST
            assignment.return_condition = AssetAssignment.Condition.LOST
            assignment.return_notes = request.data.get("notes", assignment.return_notes)
            assignment.save()
        asset.status = CompanyAsset.Status.LOST
        asset.condition = CompanyAsset.Condition.LOST
        asset.save(update_fields=["status", "condition", "updated_at"])
        log_asset_activity(request, AdminActivityLog.Action.UPDATE, asset, "Asset marked lost.")
        return api_response(True, "Asset marked lost.", CompanyAssetSerializer(asset, context={"request": request}).data)


class AdminAssetMarkDamagedView(APIView):
    permission_classes = [IsAdminUserRole]
    required_admin_screens = ASSET_ADMIN_SCREENS

    def post(self, request, pk):
        asset = get_object_or_404(scoped_assets_for_admin(request.user), pk=pk, is_active=True)
        asset.status = request.data.get("status") if request.data.get("status") in {CompanyAsset.Status.UNDER_REPAIR, CompanyAsset.Status.ASSIGNED} else CompanyAsset.Status.UNDER_REPAIR
        asset.condition = CompanyAsset.Condition.DAMAGED
        asset.save(update_fields=["status", "condition", "updated_at"])
        log_asset_activity(request, AdminActivityLog.Action.UPDATE, asset, "Asset marked damaged.")
        return api_response(True, "Asset marked damaged.", CompanyAssetSerializer(asset, context={"request": request}).data)


class AdminAssetAssignmentsView(APIView):
    permission_classes = [IsAdminUserRole]
    required_admin_screens = ASSET_ADMIN_SCREENS

    def get(self, request, pk):
        asset = get_object_or_404(scoped_assets_for_admin(request.user), pk=pk, is_active=True)
        queryset = asset.assignments.select_related("employee__user", "asset__category")
        return manual_paginated_api_response(request, queryset, AssetAssignmentSerializer, "Asset assignment history fetched.", {"request": request})


class AdminAssetMaintenanceView(ListCreateAPIView):
    permission_classes = [IsAdminUserRole]
    required_admin_screens = ASSET_ADMIN_SCREENS
    serializer_class = AssetMaintenanceLogSerializer

    def get_asset(self):
        return get_object_or_404(scoped_assets_for_admin(self.request.user), pk=self.kwargs["pk"], is_active=True)

    def get_queryset(self):
        return self.get_asset().maintenance_logs.all()

    def list(self, request, *args, **kwargs):
        return paginated_api_response(self, self.get_queryset(), "Maintenance logs fetched.")

    def create(self, request, *args, **kwargs):
        asset = self.get_asset()
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        log = serializer.save(asset=asset, organization=request.user.organization, created_by=request.user)
        log_asset_activity(request, AdminActivityLog.Action.CREATE, log, "Asset maintenance log created.")
        return api_response(True, "Maintenance log created.", self.get_serializer(log).data, 201)


class AdminAssetMaintenanceDetailView(RetrieveUpdateAPIView):
    permission_classes = [IsAdminUserRole]
    required_admin_screens = ASSET_ADMIN_SCREENS
    serializer_class = AssetMaintenanceLogSerializer

    def get_queryset(self):
        organization = admin_org(self.request.user)
        return AssetMaintenanceLog.objects.filter(organization=organization)

    def update(self, request, *args, **kwargs):
        log = self.get_object()
        serializer = self.get_serializer(log, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        log = serializer.save()
        log_asset_activity(request, AdminActivityLog.Action.UPDATE, log, "Asset maintenance log updated.")
        return api_response(True, "Maintenance log updated.", self.get_serializer(log).data)


class AdminAssetSummaryView(APIView):
    permission_classes = [IsAdminUserRole]
    required_admin_screens = ASSET_ADMIN_SCREENS

    def get(self, request):
        assets = scoped_assets_for_admin(request.user).filter(is_active=True)
        today = timezone.localdate()
        active_assignments = AssetAssignment.objects.filter(organization=request.user.organization, assignment_status__in=AssetAssignment.ACTIVE_STATUSES)
        data = {
            "total_assets": assets.count(),
            "available_assets": assets.filter(status=CompanyAsset.Status.AVAILABLE).count(),
            "assigned_assets": assets.filter(status=CompanyAsset.Status.ASSIGNED).count(),
            "under_repair": assets.filter(status=CompanyAsset.Status.UNDER_REPAIR).count(),
            "lost": assets.filter(status=CompanyAsset.Status.LOST).count(),
            "damaged": assets.filter(condition=CompanyAsset.Condition.DAMAGED).count(),
            "warranty_expiring": assets.filter(warranty_expiry_date__gte=today, warranty_expiry_date__lte=today + timedelta(days=30)).count(),
            "category_counts": list(assets.values("main_category").annotate(count=Count("id")).order_by("main_category")),
            "recently_assigned_assets": AssetAssignmentSerializer(
                active_assignments.select_related("asset__category", "employee__user").order_by("-created_at")[:5],
                many=True,
                context={"request": request},
            ).data,
            "pending_employee_acknowledgements": active_assignments.filter(acknowledgement_required=True, employee_acknowledged=False).count(),
        }
        return api_response(True, "Asset summary fetched.", data)


class AdminAssetInvoiceView(APIView):
    permission_classes = [IsAdminUserRole]
    required_admin_screens = ASSET_ADMIN_SCREENS

    def get(self, request, pk):
        asset = get_object_or_404(scoped_assets_for_admin(request.user), pk=pk, is_active=True)
        if not asset.invoice_file:
            return api_response(False, "Invoice file not found.", None, 404)
        return FileResponse(asset.invoice_file.open("rb"), as_attachment=True, filename=asset.invoice_file.name.split("/")[-1])


class EmployeeAssetListView(APIView):
    permission_classes = [IsEmployeeUserRole]
    required_employee_screen = "assets"

    def get(self, request):
        employee = request.user.employee_profile
        assignments = AssetAssignment.objects.select_related("asset__category", "employee__user").filter(employee=employee)
        current = assignments.filter(assignment_status__in=AssetAssignment.ACTIVE_STATUSES)
        history = assignments.exclude(assignment_status__in=AssetAssignment.ACTIVE_STATUSES)
        profile = {
            "id": employee.id,
            "c_code": employee.c_code,
            "designation": employee.designation,
            "joining_date": employee.joining_date,
            "probation_period_weeks": employee.probation_period_weeks,
            "is_employee_probation_completed": employee.is_employee_probation_completed,
            "employment_status_label": "Normal employee" if employee.is_employee_probation_completed else "Probation period",
        }
        return api_response(
            True,
            "My assets fetched.",
            {
                "profile": profile,
                "current_assets": AssetAssignmentSerializer(current, many=True, context={"request": request}).data,
                "history": AssetAssignmentSerializer(history[:50], many=True, context={"request": request}).data,
            },
        )


class EmployeeAssetAcknowledgeView(APIView):
    permission_classes = [IsEmployeeUserRole]
    required_employee_screen = "assets"

    def post(self, request, pk):
        assignment = get_object_or_404(
            AssetAssignment.objects.select_related("asset", "employee__user"),
            pk=pk,
            employee=request.user.employee_profile,
            assignment_status__in=AssetAssignment.ACTIVE_STATUSES,
        )
        assignment.employee_acknowledged = True
        assignment.employee_acknowledged_at = timezone.now()
        assignment.save(update_fields=["employee_acknowledged", "employee_acknowledged_at", "updated_at"])
        notify_admins_asset_event(assignment, "Asset acknowledged", f"{assignment.employee.user.full_name} acknowledged {assignment.asset.asset_name}.")
        return api_response(True, "Asset acknowledged.", AssetAssignmentSerializer(assignment, context={"request": request}).data)


class EmployeeAssetReturnRequestView(APIView):
    permission_classes = [IsEmployeeUserRole]
    required_employee_screen = "assets"

    def post(self, request, pk):
        assignment = get_object_or_404(
            AssetAssignment.objects.select_related("asset", "employee__user"),
            pk=pk,
            employee=request.user.employee_profile,
            assignment_status=AssetAssignment.Status.ASSIGNED,
        )
        assignment.assignment_status = AssetAssignment.Status.RETURN_REQUESTED
        assignment.save(update_fields=["assignment_status", "updated_at"])
        notify_admins_asset_event(assignment, "Asset return requested", f"{assignment.employee.user.full_name} requested return for {assignment.asset.asset_name}.")
        return api_response(True, "Return requested.", AssetAssignmentSerializer(assignment, context={"request": request}).data)


class SuperAdminAssetSummaryView(APIView):
    permission_classes = [IsSuperAdminRole]

    def get(self, request):
        rows = (
            CompanyAsset.objects.filter(is_active=True)
            .values("organization_id", "organization__name")
            .annotate(
                total_assets=Count("id"),
                assigned=Count("id", filter=Q(status=CompanyAsset.Status.ASSIGNED)),
                available=Count("id", filter=Q(status=CompanyAsset.Status.AVAILABLE)),
                damaged=Count("id", filter=Q(condition=CompanyAsset.Condition.DAMAGED)),
                lost=Count("id", filter=Q(status=CompanyAsset.Status.LOST)),
                under_repair=Count("id", filter=Q(status=CompanyAsset.Status.UNDER_REPAIR)),
                total_asset_value=Sum("purchase_cost"),
            )
            .order_by("organization__name")
        )
        totals = {
            "total_assets": sum(row["total_assets"] for row in rows),
            "assigned": sum(row["assigned"] for row in rows),
            "available": sum(row["available"] for row in rows),
            "damaged": sum(row["damaged"] for row in rows),
            "lost": sum(row["lost"] for row in rows),
            "under_repair": sum(row["under_repair"] for row in rows),
        }
        return api_response(True, "Asset platform summary fetched.", {"totals": totals, "organizations": list(rows)})


class SuperAdminAssetCategoryListCreateView(ListCreateAPIView):
    permission_classes = [IsSuperAdminRole]
    serializer_class = AssetCategorySerializer

    def get_queryset(self):
        ensure_global_categories(self.request.user)
        return AssetCategory.objects.filter(organization__isnull=True, is_active=True)

    def list(self, request, *args, **kwargs):
        return api_response(True, "Global asset categories fetched.", self.get_serializer(self.get_queryset(), many=True).data)

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        category = serializer.save(organization=None, created_by=request.user)
        log_asset_activity(request, AdminActivityLog.Action.CREATE, category, "Global asset category created.")
        return api_response(True, "Global asset category created.", self.get_serializer(category).data, 201)
