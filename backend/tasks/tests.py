from datetime import timedelta

from unittest.mock import patch

from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import User
from employees.models import EmployeeProfile
from organizations.models import Organization
from projects.models import AdminNotification, Notification, Project, Team, TeamMember
from .email_notifications import queue_daily_summary_emails, queue_due_daily_summary_emails, queue_task_assignment_email
from .models import DailySummaryEmailLog, DailySummarySettings, EmailLog, Task, TaskComment, TaskCommentVisibility, TaskWorkAssignment, TaskWorkEvent
from .presence import close_task_chat, open_task_chat


@override_settings(
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    CELERY_TASK_ALWAYS_EAGER=True,
    DEFAULT_NOTIFICATION_CC=[
        "adi.hanumanthu@myhubtechnologies.com",
        "sriyaa.narisety@myhubtechnologies.com",
    ],
)
class TaskEmailWorkflowTests(TestCase):
    def setUp(self):
        self.organization = Organization.objects.create(name="MyHub", email="myhub@example.com")
        self.admin = User.objects.create_user(
            email="admin@example.com",
            full_name="Admin User",
            role=User.Role.ADMIN,
            organization=self.organization,
        )
        self.sub_admin = User.objects.create_user(
            email="subadmin@example.com",
            full_name="Sub Admin User",
            role=User.Role.SUB_ADMIN,
            organization=self.organization,
            permitted_screens=["tasks"],
        )
        self.employee_user = User.objects.create_user(
            email="employee@example.com",
            full_name="Employee User",
            role=User.Role.EMPLOYEE,
            organization=self.organization,
        )
        self.employee = EmployeeProfile.objects.create(
            user=self.employee_user,
            c_code="EMP001",
            team=EmployeeProfile.Team.IT,
            department="IT",
            designation="Developer",
        )
        self.tester_user = User.objects.create_user(
            email="tester@example.com",
            full_name="Tester User",
            role=User.Role.EMPLOYEE,
            organization=self.organization,
        )
        self.tester = EmployeeProfile.objects.create(
            user=self.tester_user,
            c_code="QA001",
            team=EmployeeProfile.Team.IT,
            department="QA",
            designation="Tester",
        )
        self.task = Task.objects.create(
            employee=self.employee,
            title="Prepare report",
            description="Create the weekly delivery report.",
            priority=Task.Priority.HIGH,
            assigned_by=self.admin,
        )

    def test_assignment_email_is_logged_sent_and_not_duplicated(self):
        DailySummarySettings.objects.create(
            organization=self.organization,
            recipient_emails=["reports@example.com"],
            cc_emails=["task-copy@example.com"],
            updated_by=self.admin,
        )

        queue_task_assignment_email(self.task)
        queue_task_assignment_email(self.task)

        logs = EmailLog.objects.filter(task=self.task, email_type=EmailLog.EmailType.TASK_ASSIGNED)
        self.assertEqual(logs.count(), 1)
        self.assertEqual(logs.get().status, EmailLog.Status.SENT)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["employee@example.com"])
        self.assertEqual(mail.outbox[0].cc, ["task-copy@example.com"])
        self.assertIn("New Task Assigned - Prepare report", mail.outbox[0].subject)
        self.assertIn("Open Task", mail.outbox[0].body)
        self.assertIn("MyHub", mail.outbox[0].alternatives[0][0])
        self.assertIn("href=", mail.outbox[0].alternatives[0][0])

    def test_developer_cannot_mark_task_completed_directly(self):
        client = APIClient()
        client.force_authenticate(self.employee_user)

        response = client.patch(f"/api/employee/tasks/{self.task.id}/status/", {"status": Task.Status.COMPLETED}, format="json")
        self.assertEqual(response.status_code, 400)

        logs = EmailLog.objects.filter(task=self.task)
        self.assertEqual(logs.count(), 0)
        self.assertEqual(AdminNotification.objects.filter(task=self.task, user=self.admin).count(), 0)
        self.assertEqual(len(mail.outbox), 0)

    def test_multiple_custom_labels_and_stage_specific_reopen_permissions(self):
        backend_two_user = User.objects.create_user(
            email="backend-two@example.com", full_name="Backend Two", role=User.Role.EMPLOYEE, organization=self.organization,
        )
        backend_two = EmployeeProfile.objects.create(
            user=backend_two_user, c_code="BE002", team=EmployeeProfile.Team.IT, department="IT", designation="Backend Developer",
        )
        frontend_user = User.objects.create_user(
            email="frontend@example.com", full_name="Frontend User", role=User.Role.EMPLOYEE, organization=self.organization,
        )
        frontend = EmployeeProfile.objects.create(
            user=frontend_user, c_code="FE001", team=EmployeeProfile.Team.IT, department="Frontend", designation="Frontend Developer",
        )
        admin_client = APIClient()
        admin_client.force_authenticate(self.admin)
        created = admin_client.post(
            "/api/admin/tasks/",
            {
                "employee": self.employee.id,
                "backend_developers": [self.employee.id, backend_two.id],
                "frontend_developers": [frontend.id],
                "testers": [self.tester.id],
                "title": "Full stack workflow",
                "description": "Backend, QA, then frontend.",
                "task_labels": ["BACKEND", "FRONTEND", "Payments API"],
                "priority": Task.Priority.HIGH,
                "status": Task.Status.IN_PROGRESS,
            },
            format="json",
        )
        self.assertEqual(created.status_code, 201)
        task = Task.objects.get(id=created.data["data"]["id"])
        self.assertEqual(task.task_labels, ["BACKEND", "FRONTEND", "Payments API"])
        self.assertEqual(set(task.backend_developers.values_list("id", flat=True)), {self.employee.id, backend_two.id})

        backend_client = APIClient()
        backend_client.force_authenticate(backend_two_user)
        tester_client = APIClient()
        tester_client.force_authenticate(self.tester_user)
        frontend_client = APIClient()
        frontend_client.force_authenticate(frontend_user)

        self.assertEqual(backend_client.patch(f"/api/employee/tasks/{task.id}/status/", {"status": Task.Status.PUSHED_TO_TESTING}, format="json").status_code, 200)
        backend_work = TaskWorkAssignment.objects.get(task=task, employee=backend_two, role=TaskWorkAssignment.Role.BACKEND)
        self.assertEqual(backend_work.status, TaskWorkAssignment.WorkStatus.COMPLETED)
        self.assertEqual(backend_work.completion_count, 1)
        task.refresh_from_db()
        self.assertEqual(task.status, Task.Status.PUSHED_TO_TESTING)
        backend_dashboard = backend_client.get("/api/employee/tasks/", {"dashboard": "true"})
        self.assertEqual(backend_dashboard.data["data"]["summary"]["role_work"]["BACKEND"]["completion_cycles"], 1)
        self.assertEqual(tester_client.patch(f"/api/employee/tasks/{task.id}/status/", {"status": Task.Status.IN_PROGRESS}, format="json").status_code, 200)
        self.assertEqual(tester_client.patch(f"/api/employee/tasks/{task.id}/status/", {"status": Task.Status.FRONTEND_PENDING}, format="json").status_code, 200)
        tester_work = TaskWorkAssignment.objects.get(task=task, employee=self.tester, role=TaskWorkAssignment.Role.TESTER)
        self.assertEqual(tester_work.status, TaskWorkAssignment.WorkStatus.COMPLETED)
        self.assertEqual(tester_work.completion_count, 1)
        backend_waiting = backend_client.get("/api/employee/tasks/", {"status_group": "waiting"})
        frontend_work = frontend_client.get("/api/employee/tasks/", {"status_group": "my_work"})
        frontend_pending = frontend_client.get(
            "/api/employee/tasks/", {"status_group": "my_work", "work_state": Task.Status.PENDING}
        )
        frontend_in_progress = frontend_client.get(
            "/api/employee/tasks/", {"status_group": "my_work", "work_state": Task.Status.IN_PROGRESS}
        )
        tester_waiting = tester_client.get("/api/employee/tasks/", {"status_group": "waiting"})
        self.assertEqual([item["id"] for item in backend_waiting.data["data"]["results"]], [task.id])
        self.assertEqual([item["id"] for item in frontend_work.data["data"]["results"]], [task.id])
        self.assertEqual([item["id"] for item in frontend_pending.data["data"]["results"]], [task.id])
        self.assertEqual(frontend_in_progress.data["data"]["count"], 0)
        self.assertEqual([item["id"] for item in tester_waiting.data["data"]["results"]], [task.id])
        self.assertEqual(backend_client.patch(f"/api/employee/tasks/{task.id}/status/", {"status": Task.Status.FRONTEND_IN_PROGRESS}, format="json").status_code, 403)
        self.assertEqual(frontend_client.patch(f"/api/employee/tasks/{task.id}/status/", {"status": Task.Status.FRONTEND_IN_PROGRESS}, format="json").status_code, 200)
        frontend_in_progress = frontend_client.get(
            "/api/employee/tasks/", {"status_group": "my_work", "work_state": Task.Status.IN_PROGRESS}
        )
        frontend_pending = frontend_client.get(
            "/api/employee/tasks/", {"status_group": "my_work", "work_state": Task.Status.PENDING}
        )
        self.assertEqual([item["id"] for item in frontend_in_progress.data["data"]["results"]], [task.id])
        self.assertEqual(frontend_pending.data["data"]["count"], 0)
        self.assertEqual(frontend_client.patch(f"/api/employee/tasks/{task.id}/status/", {"status": Task.Status.PUSHED_TO_TESTING}, format="json").status_code, 200)
        frontend_work_assignment = TaskWorkAssignment.objects.get(task=task, employee=frontend, role=TaskWorkAssignment.Role.FRONTEND)
        self.assertEqual(frontend_work_assignment.status, TaskWorkAssignment.WorkStatus.COMPLETED)
        self.assertEqual(frontend_work_assignment.completion_count, 1)
        self.assertEqual(tester_client.patch(f"/api/employee/tasks/{task.id}/status/", {"status": Task.Status.IN_PROGRESS}, format="json").status_code, 200)
        reopened = tester_client.patch(
            f"/api/employee/tasks/{task.id}/status/", {"status": Task.Status.FRONTEND_REOPENED}, format="json"
        )
        self.assertEqual(reopened.status_code, 200)
        self.assertEqual(reopened.data["data"]["viewer_status"], Task.Status.FRONTEND_REOPENED)
        frontend_work_assignment.refresh_from_db()
        tester_work.refresh_from_db()
        self.assertEqual(frontend_work_assignment.status, TaskWorkAssignment.WorkStatus.REOPENED)
        self.assertEqual(frontend_work_assignment.reopen_count, 1)
        self.assertEqual(tester_work.completion_count, 2)
        self.assertEqual(TaskWorkEvent.objects.filter(assignment=tester_work, status=TaskWorkAssignment.WorkStatus.COMPLETED).count(), 2)
        self.assertEqual(backend_client.patch(f"/api/employee/tasks/{task.id}/status/", {"status": Task.Status.IN_PROGRESS}, format="json").status_code, 403)
        self.assertEqual(frontend_client.patch(f"/api/employee/tasks/{task.id}/status/", {"status": Task.Status.FRONTEND_IN_PROGRESS}, format="json").status_code, 200)

    @patch("tasks.views.schedule_employee_notification_push")
    def test_jira_style_developer_tester_verified_workflow(self, push_mock):
        DailySummarySettings.objects.create(
            organization=self.organization,
            recipient_emails=["reports@example.com"],
            cc_emails=["qa-copy@example.com"],
            updated_by=self.admin,
        )
        self.task.tester = self.tester
        self.task.status = Task.Status.IN_PROGRESS
        self.task.save(update_fields=["tester", "status"])

        developer_client = APIClient()
        developer_client.force_authenticate(self.employee_user)
        response = developer_client.post(f"/api/employee/tasks/{self.task.id}/push-testing/", {}, format="json")

        self.assertEqual(response.status_code, 200)
        self.task.refresh_from_db()
        self.assertIsNotNone(self.task.testing_requested_at)
        self.assertEqual(self.task.testing_requested_by, self.employee_user)
        self.assertEqual(self.task.testing_status, Task.Status.PENDING)
        self.assertEqual(self.task.status, Task.Status.PUSHED_TO_TESTING)
        self.assertEqual(response.data["data"]["viewer_status"], Task.Status.PUSHED_TO_TESTING)
        notification = Notification.objects.get(task=self.task, employee=self.tester)
        self.assertIn("ready for testing", notification.title.lower())
        push_mock.assert_called_once_with(notification.id)
        log = EmailLog.objects.get(task=self.task, email_type=EmailLog.EmailType.TASK_READY_FOR_TESTING)
        self.assertEqual(log.status, EmailLog.Status.SENT)
        self.assertEqual(log.recipient_email, "tester@example.com")
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["tester@example.com"])
        self.assertEqual(mail.outbox[0].cc, ["qa-copy@example.com"])
        self.assertIn("Task Ready For Testing - Prepare report", mail.outbox[0].subject)

        tester_client = APIClient()
        tester_client.force_authenticate(self.tester_user)
        task_list = tester_client.get("/api/employee/tasks/")
        self.assertEqual(task_list.status_code, 200)
        task_ids = [item["id"] for item in task_list.data["data"]["results"]]
        self.assertIn(self.task.id, task_ids)
        tester_task = next(item for item in task_list.data["data"]["results"] if item["id"] == self.task.id)
        self.assertEqual(tester_task["status"], Task.Status.PUSHED_TO_TESTING)
        self.assertEqual(tester_task["viewer_status"], Task.Status.PENDING)
        tester_pending_tab = tester_client.get("/api/employee/tasks/", {"status": Task.Status.PENDING})
        self.assertEqual(tester_pending_tab.status_code, 200)
        tester_pending_ids = [item["id"] for item in tester_pending_tab.data["data"]["results"]]
        self.assertIn(self.task.id, tester_pending_ids)

        status_response = tester_client.patch(
            f"/api/employee/tasks/{self.task.id}/status/",
            {"status": Task.Status.IN_PROGRESS},
            format="json",
        )
        self.assertEqual(status_response.status_code, 200)
        self.task.refresh_from_db()
        self.assertEqual(self.task.status, Task.Status.PUSHED_TO_TESTING)
        self.assertEqual(self.task.testing_status, Task.Status.IN_PROGRESS)
        self.assertEqual(status_response.data["data"]["status"], Task.Status.PUSHED_TO_TESTING)
        self.assertEqual(status_response.data["data"]["viewer_status"], Task.Status.IN_PROGRESS)

        reopen_response = tester_client.patch(
            f"/api/employee/tasks/{self.task.id}/status/",
            {"status": Task.Status.REOPENED},
            format="json",
        )
        self.assertEqual(reopen_response.status_code, 200)
        self.task.refresh_from_db()
        self.assertEqual(self.task.status, Task.Status.REOPENED)
        self.assertEqual(self.task.testing_status, Task.Status.REOPENED)
        self.assertTrue(Notification.objects.filter(task=self.task, employee=self.employee, title__icontains="reopened").exists())
        tester_reopened_tab = tester_client.get("/api/employee/tasks/", {"status": Task.Status.REOPENED})
        self.assertEqual(tester_reopened_tab.status_code, 200)
        tester_reopened_ids = [item["id"] for item in tester_reopened_tab.data["data"]["results"]]
        self.assertIn(self.task.id, tester_reopened_ids)
        developer_reopened_tab = developer_client.get("/api/employee/tasks/", {"status": Task.Status.REOPENED})
        self.assertEqual(developer_reopened_tab.status_code, 200)
        developer_reopened_ids = [item["id"] for item in developer_reopened_tab.data["data"]["results"]]
        self.assertIn(self.task.id, developer_reopened_ids)
        tester_reopened_summary = tester_client.get("/api/employee/tasks/", {"dashboard": "true"})
        self.assertEqual(tester_reopened_summary.data["data"]["summary"]["reopened_tasks"], 1)
        self.assertEqual(tester_reopened_summary.data["data"]["summary"]["completed_tasks"], 1)

        developer_progress_response = developer_client.patch(
            f"/api/employee/tasks/{self.task.id}/status/",
            {"status": Task.Status.IN_PROGRESS},
            format="json",
        )
        self.assertEqual(developer_progress_response.status_code, 200)
        self.task.refresh_from_db()
        self.assertEqual(self.task.status, Task.Status.IN_PROGRESS)

        push_again_response = developer_client.patch(
            f"/api/employee/tasks/{self.task.id}/status/",
            {"status": Task.Status.PUSHED_TO_TESTING},
            format="json",
        )
        self.assertEqual(push_again_response.status_code, 200)
        self.task.refresh_from_db()
        self.assertEqual(self.task.status, Task.Status.PUSHED_TO_TESTING)
        self.assertEqual(self.task.testing_status, Task.Status.PENDING)

        tester_progress_again = tester_client.patch(
            f"/api/employee/tasks/{self.task.id}/status/",
            {"status": Task.Status.IN_PROGRESS},
            format="json",
        )
        self.assertEqual(tester_progress_again.status_code, 200)

        complete_response = tester_client.patch(
            f"/api/employee/tasks/{self.task.id}/status/",
            {"status": Task.Status.TESTING_VERIFIED},
            format="json",
        )
        self.assertEqual(complete_response.status_code, 200)
        self.task.refresh_from_db()
        self.assertEqual(self.task.status, Task.Status.TESTING_VERIFIED)
        self.assertEqual(self.task.testing_status, Task.Status.TESTING_VERIFIED)
        self.assertEqual(complete_response.data["data"]["viewer_status"], Task.Status.TESTING_VERIFIED)
        tester_summary = tester_client.get("/api/employee/tasks/", {"dashboard": "true"})
        self.assertEqual(tester_summary.status_code, 200)
        self.assertEqual(tester_summary.data["data"]["summary"]["completed_tasks"], 1)
        self.assertEqual(tester_summary.data["data"]["summary"]["testing_verified_tasks"], 1)
        self.assertEqual(tester_summary.data["data"]["summary"]["open_tasks"], 0)
        tester_completed_tab = tester_client.get("/api/employee/tasks/", {"status": Task.Status.TESTING_VERIFIED})
        self.assertEqual(tester_completed_tab.status_code, 200)
        tester_completed_ids = [item["id"] for item in tester_completed_tab.data["data"]["results"]]
        self.assertIn(self.task.id, tester_completed_ids)

        production_request = tester_client.post(
            f"/api/employee/tasks/{self.task.id}/production-request/",
            {},
            format="json",
        )
        self.assertEqual(production_request.status_code, 200)
        self.task.refresh_from_db()
        self.assertEqual(self.task.status, Task.Status.PRODUCTION_REQUESTED)
        self.assertEqual(self.task.testing_status, Task.Status.PRODUCTION_REQUESTED)
        self.assertEqual(production_request.data["data"]["viewer_status"], Task.Status.PRODUCTION_REQUESTED)
        production_log = EmailLog.objects.get(task=self.task, email_type=EmailLog.EmailType.TASK_PRODUCTION_REQUEST)
        self.assertEqual(production_log.status, EmailLog.Status.SENT)
        self.assertEqual(production_log.recipient_email, "employee@example.com")
        self.assertEqual(len(mail.outbox), 2)
        self.assertIn("Production Push Requested - Prepare report", mail.outbox[1].subject)
        self.assertTrue(Notification.objects.filter(task=self.task, employee=self.employee, title__icontains="Production push requested").exists())

        developer_production_tab = developer_client.get("/api/employee/tasks/", {"status": Task.Status.PRODUCTION})
        self.assertEqual(developer_production_tab.status_code, 200)
        developer_production_ids = [item["id"] for item in developer_production_tab.data["data"]["results"]]
        self.assertIn(self.task.id, developer_production_ids)
        developer_production_summary = developer_client.get("/api/employee/tasks/", {"dashboard": "true"})
        self.assertEqual(developer_production_summary.data["data"]["summary"]["production_tasks"], 1)
        developer_groups = developer_production_summary.data["data"]["summary"]["workflow_groups"]
        self.assertEqual(developer_groups["waiting"], 1)
        self.assertEqual(developer_groups["completed"], 0)
        waiting_response = developer_client.get("/api/employee/tasks/", {"status_group": "waiting"})
        self.assertEqual(waiting_response.data["data"]["count"], developer_groups["waiting"])
        self.assertEqual(waiting_response.data["data"]["results"][0]["id"], self.task.id)

        pushed_to_production = developer_client.patch(
            f"/api/employee/tasks/{self.task.id}/status/",
            {"status": Task.Status.PRODUCTION},
            format="json",
        )
        self.assertEqual(pushed_to_production.status_code, 200)
        self.task.refresh_from_db()
        self.assertEqual(self.task.status, Task.Status.PRODUCTION)
        self.assertEqual(self.task.testing_status, Task.Status.PRODUCTION)
        self.assertEqual(pushed_to_production.data["data"]["viewer_status"], Task.Status.PRODUCTION)
        production_pushed_log = EmailLog.objects.get(task=self.task, email_type=EmailLog.EmailType.TASK_PRODUCTION_PUSHED)
        self.assertEqual(production_pushed_log.status, EmailLog.Status.SENT)
        self.assertEqual(production_pushed_log.recipient_email, "tester@example.com")
        self.assertEqual(len(mail.outbox), 3)
        self.assertIn("Task Pushed To Production - Prepare report", mail.outbox[2].subject)

        history_statuses = list(self.task.status_history.values_list("new_status", flat=True))
        self.assertIn(Task.Status.PUSHED_TO_TESTING, history_statuses)
        self.assertIn(Task.Status.REOPENED, history_statuses)
        self.assertIn(Task.Status.TESTING_VERIFIED, history_statuses)
        self.assertIn(Task.Status.PRODUCTION_REQUESTED, history_statuses)
        self.assertIn(Task.Status.PRODUCTION, history_statuses)

    def test_task_tester_must_have_tester_or_qa_role(self):
        client = APIClient()
        client.force_authenticate(self.admin)

        response = client.post(
            "/api/admin/tasks/",
            {
                "employee": self.employee.id,
                "tester": self.employee.id,
                "title": "Invalid tester",
                "description": "Developer cannot be the tester.",
                "priority": Task.Priority.MEDIUM,
                "status": Task.Status.PENDING,
            },
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("tester", response.data["data"])

    def test_tester_cannot_bypass_production_request(self):
        self.task.tester = self.tester
        self.task.status = Task.Status.PUSHED_TO_TESTING
        self.task.testing_status = Task.Status.IN_PROGRESS
        self.task.testing_requested_at = timezone.now()
        self.task.save(update_fields=["tester", "status", "testing_status", "testing_requested_at"])
        client = APIClient()
        client.force_authenticate(self.tester_user)

        response = client.patch(
            f"/api/employee/tasks/{self.task.id}/status/",
            {"status": Task.Status.PRODUCTION},
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.task.refresh_from_db()
        self.assertEqual(self.task.status, Task.Status.PUSHED_TO_TESTING)
        self.assertEqual(self.task.testing_status, Task.Status.IN_PROGRESS)

    def test_push_to_testing_is_idempotent(self):
        self.task.tester = self.tester
        self.task.status = Task.Status.PUSHED_TO_TESTING
        self.task.testing_status = Task.Status.PENDING
        self.task.testing_requested_at = timezone.now()
        self.task.save(update_fields=["tester", "status", "testing_status", "testing_requested_at"])
        client = APIClient()
        client.force_authenticate(self.employee_user)

        response = client.post(f"/api/employee/tasks/{self.task.id}/push-testing/", {}, format="json")

        self.assertEqual(response.status_code, 200)
        self.assertIn("already", response.data["message"].lower())

    def test_ready_for_testing_email_reaches_every_assigned_tester_once(self):
        second_user = User.objects.create_user(
            email="tester-two@example.com",
            full_name="Second Tester",
            role=User.Role.EMPLOYEE,
            organization=self.organization,
        )
        second_tester = EmployeeProfile.objects.create(
            user=second_user,
            c_code="QA002",
            team=EmployeeProfile.Team.IT,
            department="QA",
            designation="QA Engineer",
        )
        self.task.tester = self.tester
        self.task.status = Task.Status.IN_PROGRESS
        self.task.save(update_fields=["tester", "status"])
        self.task.testers.set([self.tester, second_tester])
        client = APIClient()
        client.force_authenticate(self.employee_user)

        first = client.post(f"/api/employee/tasks/{self.task.id}/push-testing/", {}, format="json")
        second = client.post(f"/api/employee/tasks/{self.task.id}/push-testing/", {}, format="json")

        self.assertEqual(first.status_code, 200)
        self.assertEqual(second.status_code, 200)
        logs = EmailLog.objects.filter(task=self.task, email_type=EmailLog.EmailType.TASK_READY_FOR_TESTING)
        self.assertEqual(logs.count(), 2)
        self.assertEqual(set(logs.values_list("recipient_email", flat=True)), {"tester@example.com", "tester-two@example.com"})
        self.assertEqual(len(mail.outbox), 2)

    @patch("tasks.views.schedule_admin_notification_push")
    def test_employee_comment_notifies_only_task_creator(self, push_mock):
        other_admin = User.objects.create_user(
            email="other-admin@example.com",
            full_name="Other Admin",
            role=User.Role.ADMIN,
            organization=self.organization,
        )
        client = APIClient()
        client.force_authenticate(self.employee_user)

        response = client.post(f"/api/employee/tasks/{self.task.id}/comments/", {"comment": "Please review this update."}, format="json")

        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(AdminNotification.objects.filter(task=self.task, user=self.admin, notification_type=AdminNotification.NotificationType.TASK_COMMENT).count(), 1)
        self.assertFalse(AdminNotification.objects.filter(task=self.task, user=other_admin).exists())
        notification = AdminNotification.objects.get(task=self.task, user=self.admin, notification_type=AdminNotification.NotificationType.TASK_COMMENT)
        push_mock.assert_called_once_with(notification.id)

    def test_employee_comment_can_upload_attachment(self):
        client = APIClient()
        client.force_authenticate(self.employee_user)
        storage = TaskComment._meta.get_field("attachment").storage
        content = b"%PDF-1.4 task proof"
        upload = SimpleUploadedFile("proof.pdf", content, content_type="application/pdf")

        with patch.object(storage, "exists", return_value=False), patch.object(storage, "_save", return_value="task-comments/proof.pdf"), patch.object(storage, "url", return_value="https://example.com/proof.pdf"):
            response = client.post(
                f"/api/employee/tasks/{self.task.id}/comments/",
                {"comment": "", "attachment": upload},
                format="multipart",
            )

        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["data"]["attachment_name"], "proof.pdf")
        self.assertEqual(response.data["data"]["attachment_content_type"], "application/pdf")
        self.assertEqual(response.data["data"]["attachment_size"], len(content))
        self.assertEqual(response.data["data"]["attachment_url"], "https://example.com/proof.pdf")

    def test_employee_can_delete_own_comment_and_s3_attachment(self):
        client = APIClient()
        client.force_authenticate(self.employee_user)
        comment = TaskComment.objects.create(
            task=self.task,
            commented_by=self.employee_user,
            recipient=self.admin,
            comment="Proof attached",
            attachment="task-comments/proof.pdf",
            attachment_name="proof.pdf",
            attachment_content_type="application/pdf",
            attachment_size=128,
        )
        storage = TaskComment._meta.get_field("attachment").storage

        with patch.object(storage, "delete") as delete_mock, patch("tasks.views.broadcast_to_user"):
            response = client.delete(f"/api/employee/tasks/{self.task.id}/comments/{comment.id}/")

        self.assertEqual(response.status_code, 200, response.data)
        self.assertFalse(TaskComment.objects.filter(id=comment.id).exists())
        delete_mock.assert_called_once_with("task-comments/proof.pdf")

    def test_organization_admin_can_delete_other_sender_comment_for_everyone(self):
        client = APIClient()
        client.force_authenticate(self.admin)
        comment = TaskComment.objects.create(
            task=self.task,
            commented_by=self.employee_user,
            recipient=self.admin,
            comment="Employee message",
        )

        response = client.delete(f"/api/admin/tasks/{self.task.id}/comments/{comment.id}/")

        self.assertEqual(response.status_code, 200)
        self.assertFalse(TaskComment.objects.filter(id=comment.id).exists())

    def test_task_comment_history_uses_twenty_message_pages(self):
        TaskComment.objects.bulk_create([
            TaskComment(
                task=self.task,
                commented_by=self.employee_user,
                recipient=self.admin,
                comment=f"Message {index}",
            )
            for index in range(25)
        ])
        client = APIClient()
        client.force_authenticate(self.employee_user)

        response = client.get(f"/api/employee/tasks/{self.task.id}/comments/", {"page_size": 100})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["data"]["page_size"], 20)
        self.assertEqual(response.data["data"]["page_count"], 20)
        self.assertEqual(response.data["data"]["count"], 25)
        self.assertTrue(response.data["data"]["has_next"])

    def test_task_comment_retry_is_idempotent_by_client_message_id(self):
        client = APIClient()
        client.force_authenticate(self.employee_user)
        payload = {"comment": "Retry safe", "client_message_id": "task-message-123"}

        first = client.post(f"/api/employee/tasks/{self.task.id}/comments/", payload, format="json")
        second = client.post(f"/api/employee/tasks/{self.task.id}/comments/", payload, format="json")

        self.assertEqual(first.status_code, 201)
        self.assertEqual(second.status_code, 200)
        self.assertEqual(first.data["data"]["id"], second.data["data"]["id"])
        self.assertEqual(TaskComment.objects.filter(task=self.task, client_message_id="task-message-123").count(), 1)
        self.assertEqual(AdminNotification.objects.filter(task=self.task, notification_type=AdminNotification.NotificationType.TASK_COMMENT).count(), 1)

    def test_delete_task_comment_for_me_keeps_message_for_other_participants(self):
        comment = TaskComment.objects.create(
            task=self.task,
            commented_by=self.employee_user,
            recipient=self.admin,
            comment="Personal hide",
        )
        employee_client = APIClient()
        employee_client.force_authenticate(self.employee_user)
        admin_client = APIClient()
        admin_client.force_authenticate(self.admin)

        deleted = employee_client.delete(f"/api/employee/tasks/{self.task.id}/comments/{comment.id}/?scope=me")
        employee_history = employee_client.get(f"/api/employee/tasks/{self.task.id}/comments/")
        admin_history = admin_client.get(f"/api/admin/tasks/{self.task.id}/comments/")

        self.assertEqual(deleted.status_code, 200)
        self.assertTrue(TaskComment.objects.filter(id=comment.id).exists())
        self.assertTrue(TaskCommentVisibility.objects.filter(comment=comment, user=self.employee_user).exists())
        self.assertNotIn(comment.id, [item["id"] for item in employee_history.data["data"]["results"]])
        self.assertIn(comment.id, [item["id"] for item in admin_history.data["data"]["results"]])

    @patch("tasks.views.schedule_admin_notification_push")
    def test_active_task_conversation_suppresses_notification(self, push_mock):
        client = APIClient()
        client.force_authenticate(self.employee_user)
        open_task_chat(self.admin.id, self.task.id)
        try:
            response = client.post(
                f"/api/employee/tasks/{self.task.id}/comments/",
                {"comment": "You are already viewing this", "client_message_id": "active-task-chat"},
                format="json",
            )
        finally:
            close_task_chat(self.admin.id, self.task.id)

        self.assertEqual(response.status_code, 201)
        self.assertFalse(AdminNotification.objects.filter(task=self.task, notification_type=AdminNotification.NotificationType.TASK_COMMENT).exists())
        push_mock.assert_not_called()

    @patch("tasks.views.schedule_employee_notification_push")
    def test_admin_comment_sends_employee_task_comment_push(self, push_mock):
        client = APIClient()
        client.force_authenticate(self.admin)

        response = client.post(f"/api/admin/tasks/{self.task.id}/comments/", {"comment": "Please check the latest note."}, format="json")

        self.assertEqual(response.status_code, 201)
        notification = Notification.objects.get(task=self.task, employee=self.employee)
        self.assertEqual(notification.notification_type, Notification.NotificationType.TASK_COMMENT)
        push_mock.assert_called_once_with(notification.id)

    def test_daily_summary_is_sent_once_per_configured_recipient_and_date(self):
        settings_obj = DailySummarySettings.objects.create(
            organization=self.organization,
            enabled=True,
            send_time="18:30",
            recipient_emails=["reports@example.com", "lead@example.com"],
            cc_emails=["owner@example.com"],
            updated_by=self.admin,
        )
        queue_daily_summary_emails(timezone.localdate())
        queue_daily_summary_emails(timezone.localdate())

        logs = DailySummaryEmailLog.objects.filter(admin_user=self.admin)
        self.assertEqual(logs.count(), 1)
        self.assertEqual(logs.get().status, DailySummaryEmailLog.Status.SENT)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["reports@example.com", "lead@example.com"])
        self.assertEqual(mail.outbox[0].cc, [])
        self.assertIn("Hi team", mail.outbox[0].body)
        self.assertIn("Hi team", mail.outbox[0].alternatives[0][0])
        self.assertEqual(logs.get().cc_emails, [])
        self.assertNotIn("cc_emails", logs.get().payload)
        self.assertFalse(DailySummaryEmailLog.objects.filter(admin_user=self.sub_admin).exists())
        self.assertNotIn("admin@example.com", mail.outbox[0].to)
        self.assertNotIn("subadmin@example.com", mail.outbox[0].to)
        self.assertEqual(logs.get().payload["department_sections"][0]["department"], "IT")
        self.assertEqual(logs.get().payload["department_sections"][0]["employees"][0]["designation"], "Developer")
        self.assertEqual(str(logs.get().summary_time), "18:30:00")

    def test_due_daily_summary_sends_when_time_has_passed_and_allows_changed_time(self):
        now = timezone.localtime()
        first_time = (now - timedelta(minutes=2)).time().replace(second=0, microsecond=0)
        second_time = (now - timedelta(minutes=1)).time().replace(second=0, microsecond=0)
        settings_obj = DailySummarySettings.objects.create(
            organization=self.organization,
            enabled=True,
            send_time=first_time,
            recipient_emails=["reports@example.com"],
            updated_by=self.admin,
        )

        queue_due_daily_summary_emails()
        queue_due_daily_summary_emails()

        self.assertEqual(DailySummaryEmailLog.objects.filter(admin_user=self.admin).count(), 1)
        self.assertEqual(len(mail.outbox), 1)

        settings_obj.send_time = second_time
        settings_obj.save(update_fields=["send_time", "updated_at"])
        queue_due_daily_summary_emails()

        self.assertEqual(DailySummaryEmailLog.objects.filter(admin_user=self.admin).count(), 2)
        self.assertEqual(len(mail.outbox), 2)

    def test_daily_summary_settings_api_saves_recipients_and_time(self):
        client = APIClient()
        client.force_authenticate(self.admin)

        response = client.put(
            "/api/admin/report-summary-settings/",
            {
                "enabled": True,
                "send_time": "19:15",
                "recipient_emails": ["Reports@Example.com", "reports@example.com"],
                "cc_emails": ["Owner@Example.com", "owner@example.com"],
            },
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        payload = response.data["data"]
        self.assertTrue(payload["enabled"])
        self.assertEqual(payload["send_time"], "19:15:00")
        self.assertEqual(payload["recipient_emails"], ["reports@example.com"])
        self.assertEqual(payload["cc_emails"], ["owner@example.com"])

    def test_employee_dashboard_returns_aggregate_counts_and_only_priority_preview(self):
        Task.objects.create(
            employee=self.employee,
            title="Verified task",
            status=Task.Status.TESTING_VERIFIED,
            assigned_by=self.admin,
        )
        Task.objects.create(
            employee=self.employee,
            title="Reopened overdue task",
            status=Task.Status.REOPENED,
            priority=Task.Priority.URGENT,
            due_date=timezone.localdate() - timedelta(days=1),
            assigned_by=self.admin,
        )
        client = APIClient()
        client.force_authenticate(self.employee_user)

        response = client.get("/api/employee/tasks/?dashboard=true")

        self.assertEqual(response.status_code, 200)
        payload = response.data["data"]
        self.assertEqual(payload["summary"]["open_tasks"], 2)
        self.assertEqual(payload["summary"]["pending_tasks"], 1)
        self.assertEqual(payload["summary"]["in_progress_tasks"], 0)
        self.assertEqual(payload["summary"]["completed_tasks"], 1)
        self.assertEqual(payload["summary"]["blocked_tasks"], 1)
        self.assertEqual(payload["summary"]["overdue_tasks"], 1)
        self.assertEqual(payload["summary"]["testing_verified_tasks"], 1)
        self.assertEqual(payload["summary"]["reopened_tasks"], 1)
        self.assertEqual(payload["summary"]["workflow_groups"], {
            "my_work": 1,
            "testing": 0,
            "reopened": 1,
            "waiting": 0,
            "completed": 1,
        })
        self.assertEqual(payload["priority_tasks"][0]["title"], "Reopened overdue task")

        reopened_response = client.get("/api/employee/tasks/", {"status_group": "reopened"})
        self.assertEqual(reopened_response.status_code, 200)
        self.assertEqual(reopened_response.data["data"]["count"], payload["summary"]["workflow_groups"]["reopened"])
        self.assertEqual(reopened_response.data["data"]["results"][0]["title"], "Reopened overdue task")

    def test_daily_summary_counts_completed_testing_work_for_tester(self):
        Task.objects.create(
            employee=self.employee,
            tester=self.tester,
            title="Verified QA task",
            status=Task.Status.TESTING_VERIFIED,
            testing_status=Task.Status.TESTING_VERIFIED,
            testing_requested_at=timezone.now(),
            assigned_by=self.admin,
        )
        Task.objects.create(
            employee=self.employee,
            tester=self.tester,
            title="Reopened QA task",
            status=Task.Status.REOPENED,
            testing_status=Task.Status.REOPENED,
            testing_requested_at=timezone.now(),
            assigned_by=self.admin,
        )

        from .email_notifications import daily_summary_payload

        payload = daily_summary_payload(self.admin, timezone.localdate())
        employees = [
            employee
            for section in payload["department_sections"]
            for employee in section["employees"]
        ]
        tester_row = next(employee for employee in employees if employee["c_code"] == self.tester.c_code)

        self.assertEqual(tester_row["assigned"], 2)
        self.assertEqual(tester_row["completed"], 2)
        self.assertEqual(tester_row["testing_verified"], 1)
        self.assertEqual(tester_row["reopened"], 1)

    def test_employee_task_list_filters_by_status_for_tabs(self):
        Task.objects.create(
            employee=self.employee,
            title="In progress task",
            status=Task.Status.IN_PROGRESS,
            assigned_by=self.admin,
        )
        Task.objects.create(
            employee=self.employee,
            title="Completed task",
            status=Task.Status.COMPLETED,
            assigned_by=self.admin,
        )
        client = APIClient()
        client.force_authenticate(self.employee_user)

        response = client.get(f"/api/employee/tasks/?status={Task.Status.IN_PROGRESS}")

        self.assertEqual(response.status_code, 200)
        payload = response.data["data"]
        self.assertEqual(payload["count"], 1)
        self.assertEqual(payload["results"][0]["title"], "In progress task")
        self.assertEqual(payload["results"][0]["status"], Task.Status.IN_PROGRESS)

    @patch("tasks.views.schedule_employee_notification_push")
    def test_backlog_task_is_hidden_until_sent(self, push_mock):
        admin_client = APIClient()
        admin_client.force_authenticate(self.admin)

        create_response = admin_client.post(
            "/api/admin/tasks/",
            {
                "employee": self.employee.id,
                "title": "Future implementation",
                "description": "Build later.",
                "task_type": "Roadmap Planning",
                "task_labels": ["BACKEND", "Future Release"],
                "priority": Task.Priority.MEDIUM,
                "status": Task.Status.PENDING,
                "task_bucket": Task.TaskBucket.BACKLOG,
            },
            format="json",
        )

        self.assertEqual(create_response.status_code, 201)
        task = Task.objects.get(title="Future implementation")
        self.assertEqual(task.task_bucket, Task.TaskBucket.BACKLOG)
        self.assertEqual(task.task_type, "Roadmap Planning")
        self.assertEqual(task.task_labels, ["BACKEND", "Future Release"])
        self.assertFalse(Notification.objects.filter(task=task).exists())
        self.assertEqual(len(mail.outbox), 0)

        employee_client = APIClient()
        employee_client.force_authenticate(self.employee_user)
        employee_list = employee_client.get("/api/employee/tasks/")
        task_ids = [item["id"] for item in employee_list.data["data"]["results"]]
        self.assertNotIn(task.id, task_ids)

        send_response = admin_client.post(f"/api/admin/tasks/{task.id}/send/", {}, format="json")

        self.assertEqual(send_response.status_code, 200)
        task.refresh_from_db()
        self.assertEqual(task.task_bucket, Task.TaskBucket.NORMAL)
        self.assertEqual(Notification.objects.filter(task=task, notification_type=Notification.NotificationType.TASK_ASSIGNED).count(), 1)
        employee_list = employee_client.get("/api/employee/tasks/")
        task_ids = [item["id"] for item in employee_list.data["data"]["results"]]
        self.assertIn(task.id, task_ids)

    @patch("tasks.views.schedule_employee_notification_push")
    def test_move_normal_task_to_backlog_removes_from_employee_bucket_and_notifies(self, push_mock):
        admin_client = APIClient()
        admin_client.force_authenticate(self.admin)
        employee_client = APIClient()
        employee_client.force_authenticate(self.employee_user)

        move_response = admin_client.post(f"/api/admin/tasks/{self.task.id}/move-backlog/", {}, format="json")

        self.assertEqual(move_response.status_code, 200)
        self.task.refresh_from_db()
        self.assertEqual(self.task.task_bucket, Task.TaskBucket.BACKLOG)
        notification = Notification.objects.get(task=self.task, notification_type=Notification.NotificationType.TASK_UPDATED)
        self.assertIn("backlog", notification.title.lower())
        push_mock.assert_called_once_with(notification.id)
        employee_list = employee_client.get("/api/employee/tasks/")
        task_ids = [item["id"] for item in employee_list.data["data"]["results"]]
        self.assertNotIn(self.task.id, task_ids)

    def test_employee_can_create_task_only_inside_assigned_project_for_project_members(self):
        project_a = Project.objects.create(name="Project A", code="PROJA", created_by=self.admin)
        project_b = Project.objects.create(name="Project B", code="PROJB", created_by=self.admin)
        team_a = Team.objects.create(project=project_a, name="Project A Team", team_type=Team.TeamType.DEVELOPMENT, created_by=self.admin)
        team_b = Team.objects.create(project=project_b, name="Project B Team", team_type=Team.TeamType.DEVELOPMENT, created_by=self.admin)
        teammate_user = User.objects.create_user(
            email="teammate@example.com",
            full_name="Project A Teammate",
            role=User.Role.EMPLOYEE,
            organization=self.organization,
        )
        outsider_user = User.objects.create_user(
            email="outsider@example.com",
            full_name="Project B Outsider",
            role=User.Role.EMPLOYEE,
            organization=self.organization,
        )
        teammate = EmployeeProfile.objects.create(user=teammate_user, c_code="EMP002", team=EmployeeProfile.Team.IT, department="IT", designation="Developer")
        outsider = EmployeeProfile.objects.create(user=outsider_user, c_code="EMP003", team=EmployeeProfile.Team.IT, department="IT", designation="Developer")
        TeamMember.objects.create(team=team_a, employee=self.employee, role_type=TeamMember.RoleType.DEVELOPER)
        TeamMember.objects.create(team=team_a, employee=teammate, role_type=TeamMember.RoleType.DEVELOPER)
        TeamMember.objects.create(team=team_b, employee=outsider, role_type=TeamMember.RoleType.DEVELOPER)
        client = APIClient()
        client.force_authenticate(self.employee_user)

        valid_response = client.post(
            "/api/employee/tasks/",
            {
                "project": project_a.id,
                "employee": teammate.id,
                "title": "Project task",
                "description": "Project member can receive this task.",
                "task_type": "New Implementation",
                "task_label": Task.TaskLabel.FRONTEND,
                "priority": Task.Priority.MEDIUM,
                "status": Task.Status.PENDING,
            },
            format="json",
        )
        invalid_project_response = client.post(
            "/api/employee/tasks/",
            {
                "project": project_b.id,
                "employee": outsider.id,
                "title": "Invalid project",
                "description": "Should be rejected.",
                "task_type": "New Implementation",
                "task_label": Task.TaskLabel.BACKEND,
                "priority": Task.Priority.MEDIUM,
                "status": Task.Status.PENDING,
            },
            format="json",
        )
        invalid_assignee_response = client.post(
            "/api/employee/tasks/",
            {
                "project": project_a.id,
                "employee": outsider.id,
                "title": "Invalid assignee",
                "description": "Should be rejected.",
                "task_type": "New Implementation",
                "task_label": Task.TaskLabel.BACKEND,
                "priority": Task.Priority.MEDIUM,
                "status": Task.Status.PENDING,
            },
            format="json",
        )

        self.assertEqual(valid_response.status_code, 201)
        created = Task.objects.get(title="Project task")
        self.assertEqual(created.project, project_a)
        self.assertEqual(created.employee, teammate)
        self.assertEqual(created.assigned_by, self.employee_user)
        self.assertEqual(invalid_project_response.status_code, 400)
        self.assertIn("project", invalid_project_response.data["data"])
        self.assertEqual(invalid_assignee_response.status_code, 400)
        self.assertIn("employee", invalid_assignee_response.data["data"])

    @patch("tasks.views.schedule_task_created_side_effects")
    def test_employee_can_create_project_task_with_tester_and_team(self, side_effects_mock):
        project = Project.objects.create(name="Project With QA", code="PROJQA", created_by=self.admin)
        dev_team = Team.objects.create(project=project, name="Development", team_type=Team.TeamType.DEVELOPMENT, created_by=self.admin)
        qa_team = Team.objects.create(project=project, name="Testing", team_type=Team.TeamType.TESTING, created_by=self.admin)
        teammate_user = User.objects.create_user(
            email="dev-teammate@example.com",
            full_name="Developer Teammate",
            role=User.Role.EMPLOYEE,
            organization=self.organization,
        )
        tester_user = User.objects.create_user(
            email="qa-teammate@example.com",
            full_name="QA Teammate",
            role=User.Role.EMPLOYEE,
            organization=self.organization,
        )
        teammate = EmployeeProfile.objects.create(user=teammate_user, c_code="EMPQA1", team=EmployeeProfile.Team.IT, department="IT", designation="Developer")
        tester = EmployeeProfile.objects.create(user=tester_user, c_code="EMPQA2", team=EmployeeProfile.Team.IT, department="QA", designation="QA Engineer")
        TeamMember.objects.create(team=dev_team, employee=self.employee, role_type=TeamMember.RoleType.DEVELOPER)
        TeamMember.objects.create(team=dev_team, employee=teammate, role_type=TeamMember.RoleType.DEVELOPER)
        TeamMember.objects.create(team=qa_team, employee=tester, role_type=TeamMember.RoleType.TESTER)
        client = APIClient()
        client.force_authenticate(self.employee_user)

        response = client.post(
            "/api/employee/tasks/",
            {
                "project": project.id,
                "team": dev_team.id,
                "employee": teammate.id,
                "tester": tester.id,
                "title": "Project task with QA",
                "description": "Use the full task form fields.",
                "task_type": "Enhancement",
                "task_label": Task.TaskLabel.BACKEND,
                "priority": Task.Priority.HIGH,
                "status": Task.Status.IN_PROGRESS,
                "due_date": timezone.localdate().isoformat(),
            },
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        created = Task.objects.get(title="Project task with QA")
        self.assertEqual(created.project, project)
        self.assertEqual(created.team, dev_team)
        self.assertEqual(created.employee, teammate)
        self.assertEqual(created.tester, tester)
        self.assertEqual(created.assigned_by, self.employee_user)
        self.assertEqual(response.data["data"]["tester"], tester.id)
        notification = Notification.objects.get(task=created, employee=teammate, notification_type=Notification.NotificationType.TASK_ASSIGNED)
        self.assertIn("Project task assigned", notification.title)
        side_effects_mock.assert_called_once_with(created.id)

    def test_employee_created_task_list_filters_and_paginates_only_own_created_tasks(self):
        project = Project.objects.create(name="Created Tasks Project", code="CTP", created_by=self.admin)
        dev_team = Team.objects.create(project=project, name="Created Tasks Team", team_type=Team.TeamType.DEVELOPMENT, created_by=self.admin)
        teammate_user = User.objects.create_user(
            email="created-assignee@example.com",
            full_name="Created Assignee",
            role=User.Role.EMPLOYEE,
            organization=self.organization,
        )
        other_creator_user = User.objects.create_user(
            email="other-creator@example.com",
            full_name="Other Creator",
            role=User.Role.EMPLOYEE,
            organization=self.organization,
        )
        teammate = EmployeeProfile.objects.create(user=teammate_user, c_code="EMPCRT1", team=EmployeeProfile.Team.IT, department="IT", designation="Developer")
        other_creator = EmployeeProfile.objects.create(user=other_creator_user, c_code="EMPCRT2", team=EmployeeProfile.Team.IT, department="IT", designation="Developer")
        TeamMember.objects.create(team=dev_team, employee=self.employee, role_type=TeamMember.RoleType.DEVELOPER)
        TeamMember.objects.create(team=dev_team, employee=teammate, role_type=TeamMember.RoleType.DEVELOPER)
        TeamMember.objects.create(team=dev_team, employee=other_creator, role_type=TeamMember.RoleType.DEVELOPER)
        own_high = Task.objects.create(
            employee=teammate,
            project=project,
            title="Created filter high",
            description="Visible created task.",
            priority=Task.Priority.HIGH,
            status=Task.Status.PENDING,
            assigned_by=self.employee_user,
        )
        own_low = Task.objects.create(
            employee=teammate,
            project=project,
            title="Created filter low",
            description="Second visible created task.",
            priority=Task.Priority.LOW,
            status=Task.Status.IN_PROGRESS,
            assigned_by=self.employee_user,
        )
        Task.objects.create(
            employee=self.employee,
            project=project,
            title="Created by somebody else",
            description="Hidden from this created list.",
            priority=Task.Priority.HIGH,
            status=Task.Status.PENDING,
            assigned_by=other_creator_user,
        )
        client = APIClient()
        client.force_authenticate(self.employee_user)

        page_response = client.get("/api/employee/tasks/created/", {"page_size": 1})
        filter_response = client.get("/api/employee/tasks/created/", {"priority": Task.Priority.HIGH, "search": "filter"})
        detail_response = client.get(f"/api/employee/tasks/{own_high.id}/")
        comment_response = client.post(f"/api/employee/tasks/{own_high.id}/comments/", {"comment": "Please pick this up."}, format="json")

        self.assertEqual(page_response.status_code, 200)
        self.assertEqual(page_response.data["data"]["count"], 2)
        self.assertEqual(len(page_response.data["data"]["results"]), 1)
        self.assertTrue(page_response.data["data"]["has_next"])
        self.assertEqual(filter_response.status_code, 200)
        self.assertEqual(filter_response.data["data"]["count"], 1)
        self.assertEqual(filter_response.data["data"]["results"][0]["id"], own_high.id)
        self.assertNotEqual(filter_response.data["data"]["results"][0]["id"], own_low.id)
        self.assertEqual(detail_response.status_code, 200)
        self.assertEqual(detail_response.data["data"]["id"], own_high.id)
        self.assertEqual(comment_response.status_code, 201)
        self.assertEqual(Notification.objects.filter(task=own_high, employee=teammate, notification_type=Notification.NotificationType.TASK_COMMENT).count(), 1)

    def test_employee_can_update_and_delete_only_own_created_tasks(self):
        project = Project.objects.create(name="Created Edit Project", code="CTE", created_by=self.admin)
        team = Team.objects.create(project=project, name="Created Edit Team", team_type=Team.TeamType.DEVELOPMENT, created_by=self.admin)
        teammate_user = User.objects.create_user(
            email="created-edit-assignee@example.com",
            full_name="Created Edit Assignee",
            role=User.Role.EMPLOYEE,
            organization=self.organization,
        )
        other_creator_user = User.objects.create_user(
            email="created-edit-other@example.com",
            full_name="Created Edit Other",
            role=User.Role.EMPLOYEE,
            organization=self.organization,
        )
        teammate = EmployeeProfile.objects.create(user=teammate_user, c_code="EMPED1", team=EmployeeProfile.Team.IT, department="IT", designation="Developer")
        other_creator = EmployeeProfile.objects.create(user=other_creator_user, c_code="EMPED2", team=EmployeeProfile.Team.IT, department="IT", designation="Developer")
        TeamMember.objects.create(team=team, employee=self.employee, role_type=TeamMember.RoleType.DEVELOPER)
        TeamMember.objects.create(team=team, employee=teammate, role_type=TeamMember.RoleType.DEVELOPER)
        TeamMember.objects.create(team=team, employee=other_creator, role_type=TeamMember.RoleType.DEVELOPER)
        own_task = Task.objects.create(
            employee=teammate,
            project=project,
            title="Editable created task",
            description="Before edit.",
            priority=Task.Priority.MEDIUM,
            status=Task.Status.PENDING,
            assigned_by=self.employee_user,
        )
        other_task = Task.objects.create(
            employee=self.employee,
            project=project,
            title="Other creator task",
            description="Hidden.",
            priority=Task.Priority.HIGH,
            status=Task.Status.PENDING,
            assigned_by=other_creator_user,
        )
        client = APIClient()
        client.force_authenticate(self.employee_user)

        update_response = client.put(
            f"/api/employee/tasks/created/{own_task.id}/",
            {
                "employee": teammate.id,
                "project": project.id,
                "title": "Edited created task",
                "task_type": "Bug",
                "task_label": Task.TaskLabel.BACKEND,
                "task_labels": ["BACKEND", "FRONTEND", "Release 2026"],
                "backend_developers": [teammate.id, self.employee.id],
                "frontend_developers": [other_creator.id],
                "description": "After edit.",
                "priority": Task.Priority.URGENT,
                "status": Task.Status.IN_PROGRESS,
                "due_date": None,
            },
            format="json",
        )
        forbidden_update = client.put(
            f"/api/employee/tasks/created/{other_task.id}/",
            {
                "employee": self.employee.id,
                "project": project.id,
                "title": "Should not edit",
                "task_type": "Bug",
                "task_label": Task.TaskLabel.BACKEND,
                "description": "Blocked.",
                "priority": Task.Priority.LOW,
                "status": Task.Status.IN_PROGRESS,
                "due_date": None,
            },
            format="json",
        )
        self.assertEqual(update_response.status_code, 200)
        own_task.refresh_from_db()
        self.assertEqual(own_task.title, "Edited created task")
        self.assertEqual(own_task.priority, Task.Priority.URGENT)
        self.assertEqual(own_task.status, Task.Status.IN_PROGRESS)
        self.assertEqual(own_task.task_labels, ["BACKEND", "FRONTEND", "Release 2026"])
        self.assertEqual(set(own_task.backend_developers.values_list("id", flat=True)), {teammate.id, self.employee.id})
        self.assertEqual(list(own_task.frontend_developers.values_list("id", flat=True)), [other_creator.id])
        self.assertEqual(forbidden_update.status_code, 404)
        delete_response = client.delete(f"/api/employee/tasks/created/{own_task.id}/")
        forbidden_delete = client.delete(f"/api/employee/tasks/created/{other_task.id}/")
        self.assertEqual(delete_response.status_code, 200)
        self.assertFalse(Task.objects.filter(id=own_task.id).exists())
        self.assertEqual(forbidden_delete.status_code, 404)
        self.assertTrue(Task.objects.filter(id=other_task.id).exists())

    def test_employee_task_detail_link_enforces_project_visibility(self):
        project_a = Project.objects.create(name="Project A Link", code="PROJAL", created_by=self.admin)
        project_b = Project.objects.create(name="Project B Link", code="PROJBL", created_by=self.admin)
        team_a = Team.objects.create(project=project_a, name="Visible Link Team", team_type=Team.TeamType.DEVELOPMENT, created_by=self.admin)
        team_b = Team.objects.create(project=project_b, name="Hidden Link Team", team_type=Team.TeamType.DEVELOPMENT, created_by=self.admin)
        outsider_user = User.objects.create_user(
            email="hidden-link@example.com",
            full_name="Hidden Link User",
            role=User.Role.EMPLOYEE,
            organization=self.organization,
        )
        outsider = EmployeeProfile.objects.create(user=outsider_user, c_code="EMPLNK", team=EmployeeProfile.Team.IT, department="IT", designation="Developer")
        TeamMember.objects.create(team=team_a, employee=self.employee, role_type=TeamMember.RoleType.DEVELOPER)
        TeamMember.objects.create(team=team_b, employee=outsider, role_type=TeamMember.RoleType.DEVELOPER)
        visible_task = Task.objects.create(employee=outsider, project=project_a, title="Visible shared task", description="Visible.", assigned_by=self.admin)
        hidden_task = Task.objects.create(employee=outsider, project=project_b, title="Hidden shared task", description="Hidden.", assigned_by=self.admin)
        client = APIClient()
        client.force_authenticate(self.employee_user)

        visible_response = client.get(f"/api/employee/tasks/{visible_task.id}/")
        hidden_response = client.get(f"/api/employee/tasks/{hidden_task.id}/")

        self.assertEqual(visible_response.status_code, 200)
        self.assertEqual(visible_response.data["data"]["id"], visible_task.id)
        self.assertEqual(hidden_response.status_code, 403)
        self.assertIn("permission", hidden_response.data["message"].lower())

    def test_employee_can_load_teams_only_for_assigned_task_project(self):
        project_a = Project.objects.create(name="Project A Teams", code="PROJAT", created_by=self.admin)
        project_b = Project.objects.create(name="Project B Teams", code="PROJBT", created_by=self.admin)
        team_a = Team.objects.create(project=project_a, name="Visible Team", team_type=Team.TeamType.DEVELOPMENT, created_by=self.admin)
        team_b = Team.objects.create(project=project_b, name="Hidden Team", team_type=Team.TeamType.DEVELOPMENT, created_by=self.admin)
        outsider_user = User.objects.create_user(
            email="hidden-team@example.com",
            full_name="Hidden Team User",
            role=User.Role.EMPLOYEE,
            organization=self.organization,
        )
        outsider = EmployeeProfile.objects.create(user=outsider_user, c_code="EMPHTM", team=EmployeeProfile.Team.IT, department="IT", designation="Developer")
        TeamMember.objects.create(team=team_a, employee=self.employee, role_type=TeamMember.RoleType.DEVELOPER)
        TeamMember.objects.create(team=team_b, employee=outsider, role_type=TeamMember.RoleType.DEVELOPER)
        client = APIClient()
        client.force_authenticate(self.employee_user)

        visible_response = client.get(f"/api/employee/task-projects/{project_a.id}/teams/", {"page_size": 50})
        hidden_response = client.get(f"/api/employee/task-projects/{project_b.id}/teams/", {"page_size": 50})

        self.assertEqual(visible_response.status_code, 200)
        team_ids = [item["id"] for item in visible_response.data["data"]["results"]]
        self.assertEqual(team_ids, [team_a.id])
        self.assertEqual(hidden_response.status_code, 403)

    def test_sub_admin_can_open_direct_task_link_inside_organization(self):
        task = Task.objects.create(
            employee=self.employee,
            title="Sub admin shared task",
            description="Direct access is allowed.",
            assigned_by=self.admin,
        )
        client = APIClient()
        client.force_authenticate(self.sub_admin)

        response = client.get(f"/api/admin/tasks/{task.id}/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["data"]["id"], task.id)

    def test_employee_project_task_list_is_limited_to_member_projects(self):
        project_a = Project.objects.create(name="Project A Visible", code="PROJAV", created_by=self.admin)
        project_b = Project.objects.create(name="Project B Hidden", code="PROJBH", created_by=self.admin)
        team_a = Team.objects.create(project=project_a, name="Visible Team", team_type=Team.TeamType.DEVELOPMENT, created_by=self.admin)
        team_b = Team.objects.create(project=project_b, name="Hidden Team", team_type=Team.TeamType.DEVELOPMENT, created_by=self.admin)
        outsider_user = User.objects.create_user(
            email="hidden@example.com",
            full_name="Hidden User",
            role=User.Role.EMPLOYEE,
            organization=self.organization,
        )
        outsider = EmployeeProfile.objects.create(user=outsider_user, c_code="EMP004", team=EmployeeProfile.Team.IT, department="IT", designation="Developer")
        TeamMember.objects.create(team=team_a, employee=self.employee, role_type=TeamMember.RoleType.DEVELOPER)
        TeamMember.objects.create(team=team_b, employee=outsider, role_type=TeamMember.RoleType.DEVELOPER)
        visible_task = Task.objects.create(employee=self.employee, project=project_a, title="Visible project task", description="Visible.", assigned_by=self.admin)
        Task.objects.create(employee=outsider, project=project_b, title="Hidden project task", description="Hidden.", assigned_by=self.admin)
        client = APIClient()
        client.force_authenticate(self.employee_user)

        visible_response = client.get("/api/employee/tasks/project/", {"project": project_a.id, "page_size": 50})
        hidden_response = client.get("/api/employee/tasks/project/", {"project": project_b.id, "page_size": 50})

        self.assertEqual(visible_response.status_code, 200)
        task_ids = [item["id"] for item in visible_response.data["data"]["results"]]
        self.assertEqual(task_ids, [visible_task.id])
        self.assertEqual(hidden_response.status_code, 403)

    def test_targeted_backend_and_frontend_production_push_flow(self):
        backend_two_user = User.objects.create_user(
            email="backend-prod@example.com", full_name="Backend Prod", role=User.Role.EMPLOYEE, organization=self.organization,
        )
        backend_two = EmployeeProfile.objects.create(
            user=backend_two_user, c_code="BE-PROD", team=EmployeeProfile.Team.IT, department="IT", designation="Backend Developer",
        )
        frontend_user = User.objects.create_user(
            email="frontend-prod@example.com", full_name="Frontend Prod", role=User.Role.EMPLOYEE, organization=self.organization,
        )
        frontend = EmployeeProfile.objects.create(
            user=frontend_user, c_code="FE-PROD", team=EmployeeProfile.Team.IT, department="IT", designation="Frontend Developer",
        )
        self.task.tester = self.tester
        self.task.status = Task.Status.TESTING_VERIFIED
        self.task.testing_status = Task.Status.TESTING_VERIFIED
        self.task.save(update_fields=["tester", "status", "testing_status"])
        self.task.backend_developers.add(backend_two)
        self.task.frontend_developers.add(frontend)

        tester_client = APIClient()
        tester_client.force_authenticate(self.tester_user)
        backend_client = APIClient()
        backend_client.force_authenticate(backend_two_user)
        frontend_client = APIClient()
        frontend_client.force_authenticate(frontend_user)

        backend_request = tester_client.post(
            f"/api/employee/tasks/{self.task.id}/production-request/", {"target": "BACKEND"}, format="json",
        )
        self.assertEqual(backend_request.status_code, 200)
        self.task.refresh_from_db()
        self.assertIsNotNone(self.task.backend_production_requested_at)
        self.assertIsNone(self.task.frontend_production_requested_at)
        self.assertEqual(
            Notification.objects.filter(task=self.task, title__icontains="backend production push requested").count(), 2,
        )
        self.assertEqual(
            EmailLog.objects.filter(task=self.task, email_type=EmailLog.EmailType.TASK_PRODUCTION_REQUEST).count(), 2,
        )

        duplicate_request = tester_client.post(
            f"/api/employee/tasks/{self.task.id}/production-request/", {"target": "BACKEND"}, format="json",
        )
        self.assertEqual(duplicate_request.status_code, 200)
        self.assertEqual(
            Notification.objects.filter(task=self.task, title__icontains="backend production push requested").count(), 2,
        )

        frontend_request = tester_client.post(
            f"/api/employee/tasks/{self.task.id}/production-request/", {"target": "FRONTEND"}, format="json",
        )
        self.assertEqual(frontend_request.status_code, 200)
        self.assertEqual(
            EmailLog.objects.filter(task=self.task, email_type=EmailLog.EmailType.TASK_FRONTEND_PRODUCTION_REQUEST).count(), 1,
        )

        cross_team_push = frontend_client.post(
            f"/api/employee/tasks/{self.task.id}/production-push/", {"target": "BACKEND"}, format="json",
        )
        self.assertEqual(cross_team_push.status_code, 403)

        frontend_push = frontend_client.post(
            f"/api/employee/tasks/{self.task.id}/production-push/", {"target": "FRONTEND"}, format="json",
        )
        self.assertEqual(frontend_push.status_code, 200)
        self.task.refresh_from_db()
        self.assertIsNotNone(self.task.frontend_production_pushed_at)
        self.assertEqual(self.task.status, Task.Status.PRODUCTION_REQUESTED)

        backend_push = backend_client.post(
            f"/api/employee/tasks/{self.task.id}/production-push/", {"target": "BACKEND"}, format="json",
        )
        self.assertEqual(backend_push.status_code, 200)
        self.task.refresh_from_db()
        self.assertIsNotNone(self.task.backend_production_pushed_at)
        self.assertEqual(self.task.status, Task.Status.PRODUCTION)
        self.assertEqual(self.task.testing_status, Task.Status.PRODUCTION)
        self.assertTrue(
            EmailLog.objects.filter(task=self.task, email_type=EmailLog.EmailType.TASK_FRONTEND_PRODUCTION_PUSHED).exists(),
        )
        self.assertTrue(
            EmailLog.objects.filter(task=self.task, email_type=EmailLog.EmailType.TASK_PRODUCTION_PUSHED).exists(),
        )

        notifications_before = Notification.objects.filter(task=self.task).count()
        duplicate_push = backend_client.post(
            f"/api/employee/tasks/{self.task.id}/production-push/", {"target": "BACKEND"}, format="json",
        )
        self.assertEqual(duplicate_push.status_code, 200)
        self.assertEqual(Notification.objects.filter(task=self.task).count(), notifications_before)


@override_settings(
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    CELERY_TASK_ALWAYS_EAGER=True,
)
class TaskAssignmentAccessTests(TestCase):
    def setUp(self):
        self.organization = Organization.objects.create(name="MyHub", email="myhub-access@example.com")
        self.admin = User.objects.create_user(
            email="admin-access@example.com",
            full_name="Admin User",
            role=User.Role.ADMIN,
            organization=self.organization,
        )
        self.sub_admin = User.objects.create_user(
            email="it-subadmin@example.com",
            full_name="IT Sub Admin",
            role=User.Role.SUB_ADMIN,
            organization=self.organization,
            permitted_screens=["tasks", "projects"],
            team_access=["IT"],
        )
        self.it_user = User.objects.create_user(
            email="it.employee@example.com",
            full_name="IT Employee",
            role=User.Role.EMPLOYEE,
            organization=self.organization,
        )
        self.sales_user = User.objects.create_user(
            email="sales.employee@example.com",
            full_name="Sales Employee",
            role=User.Role.EMPLOYEE,
            organization=self.organization,
        )
        self.it_employee = EmployeeProfile.objects.create(
            user=self.it_user,
            c_code="IT001",
            team=EmployeeProfile.Team.IT,
            department="IT",
            designation="Developer",
        )
        self.sales_employee = EmployeeProfile.objects.create(
            user=self.sales_user,
            c_code="SA001",
            team=EmployeeProfile.Team.SALES,
            department="Sales",
            designation="Sales Executive",
        )
        self.project = Project.objects.create(name="Portal", code="PORTAL", created_by=self.admin)
        self.team = Team.objects.create(
            project=self.project,
            name="IT Delivery",
            team_type=Team.TeamType.DEVELOPMENT,
            lead=self.it_employee,
            created_by=self.admin,
        )
        TeamMember.objects.create(team=self.team, employee=self.it_employee, role_type=TeamMember.RoleType.DEVELOPER)
        self.client = APIClient()
        self.client.force_authenticate(self.sub_admin)

    def task_payload(self, employee, team=None, project=None):
        return {
            "employee": employee.id,
            "project": project.id if project else self.project.id,
            "team": team.id if team else "",
            "title": "Prepare sprint update",
            "description": "Share the delivery status with the client.",
            "task_type": "Client Delivery",
            "task_labels": ["BACKEND", "Client Update"],
            "priority": Task.Priority.MEDIUM,
            "status": Task.Status.PENDING,
            "due_date": None,
        }

    def test_sub_admin_employee_picker_is_limited_to_team_access(self):
        response = self.client.get("/api/admin/employees/", {"active": "true", "page_size": 200})

        self.assertEqual(response.status_code, 200)
        employees = response.data["data"]["results"]
        self.assertEqual([employee["id"] for employee in employees], [self.it_employee.id])

    def test_sub_admin_cannot_assign_task_to_employee_outside_team_access(self):
        response = self.client.post("/api/admin/tasks/", self.task_payload(self.sales_employee), format="json")

        self.assertEqual(response.status_code, 400)
        self.assertIn("employee", response.data["data"])
        self.assertFalse(Task.objects.filter(employee=self.sales_employee).exists())

    def test_task_employee_must_belong_to_selected_project_team(self):
        response = self.client.post("/api/admin/tasks/", self.task_payload(self.sales_employee, team=self.team), format="json")

        self.assertEqual(response.status_code, 400)
        self.assertIn("employee", response.data["data"])

    def test_sub_admin_can_assign_task_to_allowed_team_member(self):
        response = self.client.post("/api/admin/tasks/", self.task_payload(self.it_employee, team=self.team), format="json")

        self.assertEqual(response.status_code, 201)
        created = Task.objects.get()
        self.assertEqual(created.employee, self.it_employee)
        self.assertEqual(created.task_type, "Client Delivery")
        self.assertEqual(created.task_labels, ["BACKEND", "Client Update"])

    def test_sub_admin_created_task_appears_in_task_list(self):
        create_response = self.client.post("/api/admin/tasks/", self.task_payload(self.it_employee, team=self.team), format="json")
        self.assertEqual(create_response.status_code, 201)

        list_response = self.client.get("/api/admin/tasks/", {"page_size": 200})

        self.assertEqual(list_response.status_code, 200)
        task_ids = [task["id"] for task in list_response.data["data"]["results"]]
        self.assertEqual(task_ids, [create_response.data["data"]["id"]])

    def test_sub_admin_keeps_visibility_of_own_created_task_after_team_access_changes(self):
        task = Task.objects.create(
            employee=self.it_employee,
            project=self.project,
            team=self.team,
            title="Access edge case",
            description="Task created while sub admin had IT access.",
            assigned_by=self.sub_admin,
        )
        self.sub_admin.team_access = []
        self.sub_admin.save(update_fields=["team_access"])

        response = self.client.get("/api/admin/tasks/", {"page_size": 200})

        self.assertEqual(response.status_code, 200)
        task_ids = [item["id"] for item in response.data["data"]["results"]]
        self.assertEqual(task_ids, [task.id])
