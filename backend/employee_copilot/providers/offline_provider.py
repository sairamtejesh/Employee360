import json
import re

from .base_provider import AIResponse, BaseAIProvider


class OfflineProvider(BaseAIProvider):
    provider_name = "offline"
    model = "employee360-offline"

    def complete(self, messages):
        context = self._context_from_messages(messages)
        question = self._last_user_message(messages)
        answer = self._answer(context, question)
        return AIResponse(content=answer, token_usage={"provider": self.provider_name, "model": self.model})

    def _context_from_messages(self, messages):
        system = next((item.get("content", "") for item in messages if item.get("role") == "system"), "")
        marker = "Retrieved Employee360 context:"
        if marker not in system:
            return {}
        raw = system.split(marker, 1)[1].strip()
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            return {}

    def _last_user_message(self, messages):
        for item in reversed(messages):
            if item.get("role") == "user":
                return item.get("content", "")
        return ""

    def _answer(self, context, question):
        text = re.sub(r"\s+", " ", question or "").strip().lower()
        if self._wants(text, "who am i", "who i am", "profile", "my details"):
            return self._profile(context)
        if self._wants(text, "leave", "wfh", "balance", "lop"):
            return self._leave(context)
        if self._wants(text, "holiday", "calendar", "festival"):
            return self._holidays(context)
        if self._wants(text, "task", "priority", "deadline", "overdue", "today", "focus"):
            return self._tasks(context)
        if self._wants(text, "attendance", "check in", "check-in", "late", "present", "absent"):
            return self._attendance(context)
        if self._wants(text, "project", "team", "lead", "allocation"):
            return self._projects(context)
        if self._wants(text, "notification", "alert", "unread"):
            return self._notifications(context)
        if self._wants(text, "asset", "laptop", "device"):
            return self._assets(context)
        if self._wants(text, "payslip", "payroll", "salary slip"):
            return self._payslips(context)
        if self._wants(text, "cafeteria", "lunch", "booking", "table"):
            return self._cafeteria(context)
        if self._wants(text, "draft", "write", "rewrite", "eod", "status update", "message", "mail", "email"):
            return self._draft(question, context)
        return self._overview(context)

    def _wants(self, text, *terms):
        return any(term in text for term in terms)

    def _profile(self, context):
        employee = context.get("employee") or {}
        lines = [
            "Here is your Employee360 profile:",
            f"- Name: {employee.get('name') or 'Not available'}",
            f"- Email: {employee.get('email') or 'Not available'}",
            f"- Employee code: {employee.get('c_code') or 'Not available'}",
            f"- Department: {employee.get('department') or 'Not available'}",
            f"- Designation: {employee.get('designation') or 'Not available'}",
            f"- Team: {employee.get('team') or 'Not available'}",
            f"- Joining date: {employee.get('joining_date') or 'Not available'}",
        ]
        return "\n".join(lines)

    def _leave(self, context):
        leave = context.get("leave_and_wfh") or {}
        balance = leave.get("balance") or {}
        requests = leave.get("recent_requests") or []
        lines = ["Your leave/WFH snapshot:"]
        if balance:
            for key, value in balance.items():
                lines.append(f"- {self._label(key)}: {value}")
        else:
            lines.append("- Leave balance was not found in the retrieved context.")
        if requests:
            lines.append("\nRecent requests:")
            for item in requests[:5]:
                lines.append(f"- {item.get('type')} {item.get('start_date')} to {item.get('end_date')}: {item.get('status')} ({item.get('total_days')} day(s))")
        return "\n".join(lines)

    def _holidays(self, context):
        data = context.get("holiday_calendar") or {}
        holidays = data.get("upcoming") or []
        if not holidays:
            return "I could not find upcoming holidays in the retrieved context. Please check Holiday Calendar for the latest list."
        lines = [f"Upcoming holidays for {data.get('year') or 'this year'}:"]
        for item in holidays[:10]:
            lines.append(f"- {item.get('date')}: {item.get('title')} ({item.get('type')})")
        return "\n".join(lines)

    def _tasks(self, context):
        data = context.get("tasks") or {}
        open_tasks = data.get("open") or []
        priority = data.get("urgent_or_high_priority") or []
        lines = [
            "Task snapshot:",
            f"- Open tasks: {data.get('open_count', 0)}",
            f"- Overdue tasks: {data.get('overdue_count', 0)}",
            f"- Completed tasks: {data.get('completed_count', 0)}",
        ]
        selected = priority or open_tasks
        if selected:
            lines.append("\nSuggested focus:")
            for item in selected[:6]:
                due = item.get("due_date") or "No due date"
                lines.append(f"- {item.get('title')} | {item.get('priority')} | {item.get('status')} | due {due}")
        else:
            lines.append("\nNo open tasks were found in the retrieved context.")
        return "\n".join(lines)

    def _attendance(self, context):
        data = context.get("attendance") or {}
        today = data.get("today") or {}
        lines = [
            "Today's attendance:",
            f"- Status: {today.get('status') or 'Not recorded'}",
            f"- Mode: {today.get('mode') or 'Not available'}",
            f"- Check-in: {today.get('check_in_at') or 'Not available'}",
            f"- Check-out: {today.get('check_out_at') or 'Not available'}",
            f"- Worked minutes: {today.get('net_work_minutes') or 0}",
            f"- Late minutes: {today.get('late_minutes') or 0}",
        ]
        return "\n".join(lines)

    def _projects(self, context):
        projects = context.get("projects") or []
        if not projects:
            return "I could not find assigned projects in the retrieved context."
        lines = ["Your project/team memberships:"]
        for item in projects[:8]:
            lines.append(f"- {item.get('project')} / {item.get('team')}: {item.get('role')} ({item.get('allocation_percentage')}%)")
        return "\n".join(lines)

    def _notifications(self, context):
        notifications = context.get("notifications") or []
        if not notifications:
            return "No recent notifications were found in the retrieved context."
        lines = ["Recent notifications:"]
        for item in notifications[:8]:
            status = "unread" if not item.get("is_read") else "read"
            lines.append(f"- {item.get('title')} ({status}): {item.get('message')}")
        return "\n".join(lines)

    def _assets(self, context):
        assets = context.get("assets") or []
        if not assets:
            return "I could not find assigned assets in the retrieved context."
        lines = ["Your assigned assets:"]
        for item in assets[:8]:
            lines.append(f"- {item.get('asset_name')} ({item.get('asset_code')}): {item.get('status')}")
        return "\n".join(lines)

    def _payslips(self, context):
        payslips = context.get("payslips") or []
        if not payslips:
            return "I could not find released payslips in the retrieved context."
        lines = ["Released payslips:"]
        for item in payslips[:6]:
            lines.append(f"- {item.get('period')}: download available")
        return "\n".join(lines)

    def _cafeteria(self, context):
        data = context.get("cafeteria") or {}
        bookings = data.get("recent_bookings") or []
        settings = data.get("settings") or {}
        lines = [
            "Cafeteria snapshot:",
            f"- Booking unlock time: {settings.get('booking_unlock_time') or 'Not available'}",
            f"- Lunch window: {settings.get('lunch_start_time') or 'Not available'} to {settings.get('lunch_end_time') or 'Not available'}",
        ]
        if bookings:
            lines.append("\nRecent bookings:")
            for item in bookings[:5]:
                lines.append(f"- {item.get('date')} {item.get('time')}: {item.get('table')} ({item.get('status')})")
        return "\n".join(lines)

    def _draft(self, question, context):
        employee = context.get("employee") or {}
        name = (employee.get("name") or "").split(" ")[0] or "there"
        return (
            f"Sure, {name}. Here is a clean draft you can edit:\n\n"
            "Hi Team,\n\n"
            f"{question.strip()}\n\n"
            "Please let me know if anything else is needed from my side.\n\n"
            "Thanks."
        )

    def _overview(self, context):
        return "\n\n".join([
            self._profile(context),
            self._tasks(context),
            self._attendance(context),
        ])

    def _label(self, value):
        return str(value).replace("_", " ").strip().title()
