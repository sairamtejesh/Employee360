from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from accounts.models import User
from employees.models import EmployeeActivityLog, EmployeeProfile, EmployeeSessionLog
from organizations.models import Organization
from projects.models import AdminNotification, Notification, Project, Team, TeamMember
from tasks.models import Task, TaskComment
from work_updates.models import DailyWorkUpdate


class Command(BaseCommand):
    help = "Create repeatable sample data for API and UI smoke testing."

    def handle(self, *args, **options):
        today = timezone.localdate()
        now = timezone.now()

        org, _ = Organization.objects.update_or_create(
            email="qa.employee360@example.com",
            defaults={
                "name": "MyHub QA Workspace",
                "phone": "9000000000",
                "address": "QA test address",
                "plan": Organization.Plan.BUSINESS,
                "status": Organization.Status.ACTIVE,
                "subscription_expiry": today + timedelta(days=90),
                "max_employees": 100,
            },
        )

        admin, _ = User.objects.update_or_create(
            email="qa.admin@example.com",
            defaults={
                "full_name": "QA Admin",
                "mobile": "9000000001",
                "role": User.Role.ADMIN,
                "organization": org,
                "is_active": True,
                "is_staff": True,
            },
        )
        admin.set_password("QaAdmin@123")
        admin.save(update_fields=["password"])

        employees = []
        employee_specs = [
            ("QA001", "Asha Tester", "qa.asha@example.com", "QA", "QA Engineer", EmployeeProfile.PresenceStatus.ONLINE),
            ("QA002", "Ravi Developer", "qa.ravi@example.com", "Engineering", "Frontend Engineer", EmployeeProfile.PresenceStatus.AWAY),
            ("QA003", "Meera Analyst", "qa.meera@example.com", "Business Analysis", "Business Analyst", EmployeeProfile.PresenceStatus.OFFLINE),
            ("QA004", "Kiran DevOps", "qa.kiran@example.com", "DevOps", "DevOps Engineer", EmployeeProfile.PresenceStatus.BUSY),
        ]
        for c_code, name, email, department, designation, presence in employee_specs:
            user, _ = User.objects.update_or_create(
                email=email,
                defaults={
                    "full_name": name,
                    "mobile": "9000000002",
                    "role": User.Role.EMPLOYEE,
                    "organization": org,
                    "is_active": True,
                },
            )
            employee, _ = EmployeeProfile.objects.update_or_create(
                c_code=c_code,
                defaults={
                    "user": user,
                    "department": department,
                    "designation": designation,
                    "joining_date": today - timedelta(days=120),
                    "presence_status": presence,
                    "last_active_at": now if presence != EmployeeProfile.PresenceStatus.OFFLINE else now - timedelta(hours=8),
                    "active_since": now - timedelta(hours=2) if presence != EmployeeProfile.PresenceStatus.OFFLINE else None,
                    "created_by": admin,
                },
            )
            employees.append(employee)

        project_specs = [
            ("QA-PORTAL", "QA Portal Upgrade", Project.Status.ACTIVE, Project.Priority.HIGH),
            ("QA-MOBILE", "Mobile Attendance Pilot", Project.Status.ON_HOLD, Project.Priority.MEDIUM),
            ("QA-AUDIT", "Compliance Audit", Project.Status.COMPLETED, Project.Priority.LOW),
        ]
        projects = []
        for code, name, status, priority in project_specs:
            project, _ = Project.objects.update_or_create(
                code=code,
                defaults={
                    "name": name,
                    "client_name": "Internal QA",
                    "description": f"Sample project for {name}.",
                    "status": status,
                    "priority": priority,
                    "start_date": today - timedelta(days=30),
                    "end_date": today + timedelta(days=30),
                    "created_by": admin,
                },
            )
            projects.append(project)

        teams = []
        for project in projects[:2]:
            team, _ = Team.objects.update_or_create(
                project=project,
                name=f"{project.code} Delivery Team",
                defaults={
                    "team_type": Team.TeamType.DEVELOPMENT,
                    "team_size": len(employees),
                    "description": "Sample delivery team.",
                    "lead": employees[0],
                    "created_by": admin,
                },
            )
            teams.append(team)
            for employee in employees:
                TeamMember.objects.update_or_create(
                    team=team,
                    employee=employee,
                    defaults={"role_type": TeamMember.RoleType.DEVELOPER, "allocation_percentage": 75},
                )

        task_specs = [
            ("Prepare regression suite", Task.Priority.HIGH, Task.Status.IN_PROGRESS, 3, employees[0], projects[0], teams[0]),
            ("Fix dashboard layout", Task.Priority.URGENT, Task.Status.PENDING, 1, employees[1], projects[0], teams[0]),
            ("Document API scenarios", Task.Priority.MEDIUM, Task.Status.COMPLETED, -2, employees[2], projects[0], teams[0]),
            ("Review deployment health", Task.Priority.LOW, Task.Status.BLOCKED, -1, employees[3], projects[1], teams[1]),
            ("Close audit checklist", Task.Priority.MEDIUM, Task.Status.CANCELLED, 10, employees[0], projects[2], None),
        ]
        tasks = []
        for title, priority, status, due_offset, employee, project, team in task_specs:
            task, _ = Task.objects.update_or_create(
                title=f"[QA] {title}",
                employee=employee,
                defaults={
                    "description": f"Seeded task for {title}.",
                    "priority": priority,
                    "status": status,
                    "due_date": today + timedelta(days=due_offset),
                    "project": project,
                    "team": team,
                    "assigned_by": admin,
                },
            )
            tasks.append(task)
            Notification.objects.update_or_create(
                employee=employee,
                task=task,
                notification_type=Notification.NotificationType.TASK_ASSIGNED,
                defaults={
                    "project": project,
                    "title": f"Seeded task assigned: {task.title}",
                    "message": f"{priority.title()} priority task created for API testing.",
                    "is_read": status == Task.Status.COMPLETED,
                },
            )

        for task in tasks[:4]:
            TaskComment.objects.get_or_create(
                task=task,
                commented_by=task.employee.user,
                recipient=admin,
                comment=f"Seeded employee comment for {task.title}",
            )
            AdminNotification.objects.update_or_create(
                user=admin,
                task=task,
                notification_type=AdminNotification.NotificationType.TASK_COMMENT,
                defaults={
                    "project": task.project,
                    "title": f"Seeded comment: {task.title}",
                    "message": f"{task.employee.user.full_name}: API smoke-test comment.",
                    "is_read": False,
                },
            )

        for index, employee in enumerate(employees):
            EmployeeSessionLog.objects.update_or_create(
                employee=employee,
                login_at=now - timedelta(hours=index + 2),
                defaults={
                    "last_seen_at": now - timedelta(minutes=index * 10),
                    "logout_at": None if employee.presence_status != EmployeeProfile.PresenceStatus.OFFLINE else now - timedelta(hours=1),
                    "is_active": employee.presence_status != EmployeeProfile.PresenceStatus.OFFLINE,
                    "user_agent": "MyHub QA Seeder",
                    "ip_address": "127.0.0.1",
                },
            )
            EmployeeActivityLog.objects.get_or_create(
                employee=employee,
                actor=admin,
                action=EmployeeActivityLog.Action.PRESENCE,
                description=f"Seeded presence state {employee.presence_status}.",
            )
            for day_offset in range(0, 5):
                task = tasks[(index + day_offset) % len(tasks)]
                DailyWorkUpdate.objects.update_or_create(
                    employee=employee,
                    task=task,
                    work_date=today - timedelta(days=day_offset),
                    title=f"Seeded update {day_offset + 1} for {employee.c_code}",
                    defaults={
                        "description": "Seeded work update for API coverage.",
                        "status": DailyWorkUpdate.Status.COMPLETED if day_offset % 2 else DailyWorkUpdate.Status.IN_PROGRESS,
                        "time_spent_minutes": 45 + (day_offset * 15),
                        "remarks": "Generated by seed_api_test_data.",
                    },
                )

        self.stdout.write(self.style.SUCCESS(
            f"Seeded API test data: org={org.email}, admin={admin.email}, employees={len(employees)}, tasks={len(tasks)}"
        ))
