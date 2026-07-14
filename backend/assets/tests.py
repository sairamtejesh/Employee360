from django.test import TestCase
from rest_framework.test import APIClient

from accounts.models import User
from employees.models import EmployeeProfile
from organizations.models import Organization
from .models import AssetAssignment, AssetCategory, AssetMaintenanceLog, CompanyAsset


class AssetManagementTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.org = Organization.objects.create(name="MyHub", email="org@myhub.test")
        self.other_org = Organization.objects.create(name="Other", email="org@other.test")
        self.admin = User.objects.create_user(
            email="admin@myhub.test",
            full_name="Admin",
            role=User.Role.ADMIN,
            organization=self.org,
        )
        self.employee_user = User.objects.create_user(
            email="emp@myhub.test",
            full_name="Employee One",
            role=User.Role.EMPLOYEE,
            organization=self.org,
        )
        self.employee = EmployeeProfile.objects.create(
            user=self.employee_user,
            c_code="EMP001",
            department="IT",
            designation="IT",
        )
        self.other_user = User.objects.create_user(
            email="other@myhub.test",
            full_name="Employee Two",
            role=User.Role.EMPLOYEE,
            organization=self.org,
        )
        self.other_employee = EmployeeProfile.objects.create(
            user=self.other_user,
            c_code="EMP002",
            department="IT",
            designation="IT",
        )
        self.other_admin = User.objects.create_user(
            email="admin@other.test",
            full_name="Other Admin",
            role=User.Role.ADMIN,
            organization=self.other_org,
        )
        self.category = AssetCategory.objects.create(name="Laptop", organization=self.org, created_by=self.admin)

    def auth(self, user):
        self.client.force_authenticate(user=user)

    def create_asset(self, code="LAP-001", organization=None):
        return CompanyAsset.objects.create(
            organization=organization or self.org,
            category=self.category if organization in {None, self.org} else None,
            asset_name="Dell Latitude",
            asset_code=code,
            condition=CompanyAsset.Condition.GOOD,
            status=CompanyAsset.Status.AVAILABLE,
            created_by=self.admin,
        )

    def test_admin_can_create_asset_in_own_organization(self):
        self.auth(self.admin)
        response = self.client.post(
            "/api/admin/assets/",
            {"asset_name": "MacBook Pro", "asset_code": " lap-002 ", "category": self.category.id, "condition": "GOOD"},
            format="json",
        )
        self.assertEqual(response.status_code, 201)
        asset = CompanyAsset.objects.get(asset_code="LAP-002")
        self.assertEqual(asset.organization, self.org)

    def test_admin_can_create_and_assign_asset_from_same_form(self):
        self.auth(self.admin)
        response = self.client.post(
            "/api/admin/assets/",
            {
                "asset_name": "Developer Laptop",
                "asset_code": "LAP-NEW",
                "main_category": "Laptop",
                "sub_categories": ["Mouse", "Keyboard", "Laptop charger"],
                "condition": "GOOD",
                "employee_id": self.employee.id,
                "issue_notes": "Issued during onboarding",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        asset = CompanyAsset.objects.get(asset_code="LAP-NEW")
        self.assertEqual(asset.status, CompanyAsset.Status.ASSIGNED)
        self.assertEqual(asset.main_category, "Laptop")
        self.assertEqual(asset.sub_categories, ["Mouse", "Keyboard", "Laptop charger"])
        self.assertEqual(asset.sub_category, "Mouse, Keyboard, Laptop charger")
        self.assertTrue(AssetAssignment.objects.filter(asset=asset, employee=self.employee).exists())

    def test_asset_code_unique_per_organization(self):
        self.create_asset("LAP-003")
        self.auth(self.admin)
        response = self.client.post("/api/admin/assets/", {"asset_name": "Duplicate", "asset_code": "lap-003"}, format="json")
        self.assertEqual(response.status_code, 400)

    def test_admin_cannot_access_other_organization_asset(self):
        asset = self.create_asset("OTH-001", organization=self.other_org)
        self.auth(self.admin)
        response = self.client.get(f"/api/admin/assets/{asset.id}/")
        self.assertEqual(response.status_code, 404)

    def test_assignment_updates_status_to_assigned_and_employee_can_see_own_asset(self):
        asset = self.create_asset()
        self.auth(self.admin)
        response = self.client.post(f"/api/admin/assets/{asset.id}/assign/", {"employee_id": self.employee.id, "issue_condition": "GOOD"}, format="json")
        self.assertEqual(response.status_code, 201)
        asset.refresh_from_db()
        self.assertEqual(asset.status, CompanyAsset.Status.ASSIGNED)

        self.auth(self.employee_user)
        response = self.client.get("/api/employee/assets/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data["data"]["current_assets"]), 1)
        self.assertEqual(response.data["data"]["current_assets"][0]["asset"]["asset_code"], "LAP-001")

    def test_employee_cannot_see_others_assets(self):
        asset = self.create_asset()
        AssetAssignment.objects.create(organization=self.org, asset=asset, employee=self.other_employee, assigned_by=self.admin)
        self.auth(self.employee_user)
        response = self.client.get("/api/employee/assets/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["data"]["current_assets"], [])

    def test_asset_return_updates_status_to_available(self):
        asset = self.create_asset()
        AssetAssignment.objects.create(organization=self.org, asset=asset, employee=self.employee, assigned_by=self.admin)
        asset.status = CompanyAsset.Status.ASSIGNED
        asset.save(update_fields=["status", "updated_at"])
        self.auth(self.admin)
        response = self.client.post(f"/api/admin/assets/{asset.id}/return/", {"return_condition": "GOOD"}, format="json")
        self.assertEqual(response.status_code, 200)
        asset.refresh_from_db()
        self.assertEqual(asset.status, CompanyAsset.Status.AVAILABLE)

    def test_admin_unassign_removes_asset_from_employee_current_assets(self):
        asset = self.create_asset("LAP-UNASSIGN")
        AssetAssignment.objects.create(organization=self.org, asset=asset, employee=self.employee, assigned_by=self.admin)
        asset.status = CompanyAsset.Status.ASSIGNED
        asset.save(update_fields=["status", "updated_at"])
        self.auth(self.admin)

        response = self.client.post(f"/api/admin/assets/{asset.id}/unassign/", {}, format="json")

        self.assertEqual(response.status_code, 200)
        asset.refresh_from_db()
        self.assertEqual(asset.status, CompanyAsset.Status.AVAILABLE)
        self.auth(self.employee_user)
        employee_response = self.client.get("/api/employee/assets/")
        self.assertEqual(employee_response.data["data"]["current_assets"], [])

    def test_cannot_assign_already_assigned_asset(self):
        asset = self.create_asset()
        AssetAssignment.objects.create(organization=self.org, asset=asset, employee=self.employee, assigned_by=self.admin)
        asset.status = CompanyAsset.Status.ASSIGNED
        asset.save(update_fields=["status", "updated_at"])
        self.auth(self.admin)
        self.assertEqual(self.client.post(f"/api/admin/assets/{asset.id}/assign/", {"employee_id": self.other_employee.id}, format="json").status_code, 400)

    def test_delete_asset_permanently_removes_related_rows(self):
        asset = self.create_asset()
        AssetAssignment.objects.create(organization=self.org, asset=asset, employee=self.employee, assigned_by=self.admin)
        AssetMaintenanceLog.objects.create(organization=self.org, asset=asset, maintenance_type=AssetMaintenanceLog.MaintenanceType.SERVICE, description="Service")
        self.auth(self.admin)

        response = self.client.delete(f"/api/admin/assets/{asset.id}/")

        self.assertEqual(response.status_code, 200)
        self.assertFalse(CompanyAsset.objects.filter(id=asset.id).exists())
        self.assertFalse(AssetAssignment.objects.filter(asset_id=asset.id).exists())
        self.assertFalse(AssetMaintenanceLog.objects.filter(asset_id=asset.id).exists())

    def test_maintenance_log_creation_works(self):
        asset = self.create_asset()
        self.auth(self.admin)
        response = self.client.post(
            f"/api/admin/assets/{asset.id}/maintenance/",
            {"maintenance_type": "SERVICE", "description": "Quarterly service", "status": "OPEN"},
            format="json",
        )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(AssetMaintenanceLog.objects.count(), 1)

    def test_super_admin_summary_works(self):
        self.create_asset()
        super_admin = User.objects.create_user(email="owner@test.com", full_name="Owner", role=User.Role.SUPER_ADMIN)
        self.auth(super_admin)
        response = self.client.get("/api/super-admin/assets/summary/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["data"]["totals"]["total_assets"], 1)

    def test_sub_admin_permission_requires_asset_screen(self):
        asset = self.create_asset()
        sub_admin = User.objects.create_user(
            email="sub@myhub.test",
            full_name="Sub",
            role=User.Role.SUB_ADMIN,
            organization=self.org,
            permitted_screens=[],
            team_access=["IT"],
        )
        self.auth(sub_admin)
        self.assertEqual(self.client.get("/api/admin/assets/").status_code, 403)
        sub_admin.permitted_screens = ["assets"]
        sub_admin.save()
        self.assertEqual(self.client.get("/api/admin/assets/").status_code, 200)
        self.assertEqual(asset.organization, self.org)

    def test_sub_admin_with_asset_access_receives_categories_and_scoped_assignees(self):
        sub_admin = User.objects.create_user(
            email="asset.manager@myhub.test",
            full_name="Asset Manager",
            role=User.Role.SUB_ADMIN,
            organization=self.org,
            permitted_screens=["assets"],
            team_access=["IT"],
        )
        other_department_user = User.objects.create_user(
            email="sales@myhub.test",
            full_name="Sales Employee",
            role=User.Role.EMPLOYEE,
            organization=self.org,
        )
        EmployeeProfile.objects.create(
            user=other_department_user,
            c_code="EMP003",
            department="SALES",
            designation="Sales",
        )
        self.auth(sub_admin)

        category_response = self.client.get("/api/admin/assets/categories/")
        employee_response = self.client.get("/api/admin/employees/?active=true&page_size=200")

        self.assertEqual(category_response.status_code, 200)
        category_names = {item["name"] for item in category_response.data["data"]}
        self.assertIn("Laptop", category_names)
        self.assertEqual(employee_response.status_code, 200)
        employee_codes = {item["c_code"] for item in employee_response.data["data"]["results"]}
        self.assertEqual(employee_codes, {"EMP001", "EMP002"})
