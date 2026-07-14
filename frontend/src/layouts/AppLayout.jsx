import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Bell, BellRing, Boxes, Building2, CalendarCheck2, CalendarDays, Check, ClipboardCheck, ClipboardList, CreditCard, FolderKanban, KeyRound, LayoutDashboard, Laptop, LifeBuoy, LogOut, Mail, MessageCircle, PanelLeftClose, PanelLeftOpen, ReceiptText, ScrollText, Settings, ShieldCheck, UserRound, UsersRound, FileBarChart2, Utensils, Wifi, WifiOff, X } from "lucide-react";
import { NavLink, useLocation, useNavigate } from "react-router-dom";
import api from "../api/client.js";
import { getNotificationPayload } from "../api/response.js";
import BrandMark from "../components/BrandMark.jsx";
import { clearSession, getUser } from "../utils/auth.js";
import { currentNotificationPermission, enablePushAlerts, pushAlertsSupported, registerPushServiceWorker, syncPushSubscription } from "../utils/pushNotifications.js";
import useNetworkStatus from "../hooks/useNetworkStatus.js";
import useRealtime from "../hooks/useRealtime.js";
import { EMPLOYEE_COPILOT_ENABLED } from "../config/features.js";

const adminLinks = [
  ["/admin/dashboard", "Dashboard", LayoutDashboard, "dashboard"],
  ["/admin/projects", "Projects", FolderKanban, "projects"],
  ["/admin/teams", "Teams", Boxes, "teams"],
  {
    label: "HRM",
    icon: UsersRound,
    children: [
      ["/admin/employees", "Employees", UsersRound, "employees"],
      ["/admin/attendance", "Attendance", CalendarCheck2, "attendance"],
      ["/admin/policies", "Policies", ScrollText, "policies"],
      ["/admin/holidays", "Holiday Calendar", CalendarDays, "holidays"],
      ["/admin/leave-requests", "Leave & WFH", CalendarCheck2, "leave_requests"],
      ["/admin/payroll", "Payroll", ReceiptText, "payroll"],
      ["/admin/assets", "Assets", Laptop, "assets"],
      ["/admin/cafeteria", "Cafeteria", Utensils, "cafeteria"],
    ],
  },
  {
    label: "Tasks",
    icon: ClipboardList,
    children: [
      ["/admin/tasks", "Tasks", ClipboardList, "tasks"],
      ["/admin/tasks/backlog", "Backlog", ClipboardCheck, "tasks"],
    ],
  },
  ["/admin/work-updates", "Work Updates", ClipboardList, "work_updates"],
  ["/admin/chat", "Team Chat", MessageCircle, "chat"],
  ["/admin/reports", "Reports", FileBarChart2, "reports"],
  {
    label: "Settings",
    icon: Settings,
    children: [
      ["/admin/settings/email", "Email Settings", Mail, "email_settings"],
      ["/admin/settings/cafeteria", "Cafeteria Settings", Utensils, "cafeteria_settings"],
      ["/admin/settings/global", "Global Settings", KeyRound, "global_settings"],
    ],
  },
  ["/admin/sub-admins", "Admin Access", ShieldCheck, "sub_admins"]
];

const employeeLinks = [
  ["/employee/dashboard", "Dashboard", LayoutDashboard, "dashboard"],
  ...(EMPLOYEE_COPILOT_ENABLED ? [["/employee/copilot", "Employee Copilot", MessageCircle, "copilot"]] : []),
  ["/employee/chat", "Team Chat", MessageCircle, "chat"],
  { type: "separator" },
  {
    label: "Work",
    icon: FolderKanban,
    children: [
      ["/employee/projects", "Projects", FolderKanban, "projects"],
      ["/employee/tasks", "Tasks", ClipboardCheck, "tasks"],
      ["/employee/work-updates", "Work Updates", ScrollText, "work_updates"],
    ],
  },
  { type: "separator" },
  {
    label: "HR",
    icon: UserRound,
    children: [
      ["/employee/attendance", "Attendance", CalendarCheck2, "attendance"],
      ["/employee/leave-requests", "Leave & WFH", CalendarCheck2, "leave_requests"],
      ["/employee/payslips", "Payslips", ReceiptText, "payslips"],
      ["/employee/assets", "My Assets", Laptop, "assets"],
      ["/employee/holidays", "Holiday Calendar", CalendarDays, "holidays"],
    ],
  },
  { type: "separator" },
  {
    label: "Company",
    icon: Building2,
    children: [
      ["/employee/policies", "Policies", ScrollText, "policies"],
      ["/employee/cafeteria", "Cafeteria", Utensils, "cafeteria"],
      ["/employee/notifications", "Notifications", Bell, "notifications"],
    ],
  },
  { type: "separator" },
  {
    label: "Account",
    icon: Settings,
    children: [
      ["/employee/profile", "Profile", UserRound, "profile"],
    ],
  }
];

const superAdminLinks = [
  ["/super-admin/dashboard", "Dashboard", LayoutDashboard],
  ["/super-admin/organizations", "Organizations", Building2],
  ["/super-admin/organizations", "Subscriptions", CreditCard],
  ["/super-admin/organizations", "Support", LifeBuoy],
  ["/super-admin/assets", "Assets", Laptop],
  ["/super-admin/organizations", "Settings", Settings],
];

function pushPreferenceKey(role, userId) {
  return `employee360PushPreference:${role}:${userId || "anonymous"}`;
}

function isTaskClosed(notification) {
  return ["TESTING_VERIFIED", "COMPLETED", "CANCELLED"].includes(notification?.task_status);
}

function canUseAdminNotifications(user) {
  return user?.role !== "SUB_ADMIN" || ["tasks", "leave_requests", "work_updates", "attendance"].some((screen) => user?.permitted_screens?.includes(screen));
}

function canHandleEmployeeNotification(user, notification) {
  return notification?.notification_type === "TEAM_CHAT" || hasEmployeeScreenAccess(user, "notifications");
}

function notificationTarget(notification, role) {
  if (notification?.notification_type === "TEAM_CHAT") {
    const path = role === "ADMIN" ? "/admin/chat" : "/employee/chat";
    return notification.chat_conversation_id ? `${path}?conversation=${notification.chat_conversation_id}` : path;
  }
  if (notification?.leave_request) return role === "ADMIN" ? `/admin/leave-requests?request=${notification.leave_request}` : "/employee/leave-requests";
  if (notification?.task) return role === "ADMIN" ? `/admin/tasks?task=${notification.task}` : `/employee/tasks?task=${notification.task}`;
  if (notification?.notification_type === "ATTENDANCE_CORRECTION") return "/admin/attendance";
  if (notification?.title?.startsWith("Payslip available")) return "/employee/payslips";
  return role === "ADMIN" ? "/admin/notifications" : "/employee/notifications";
}

function isNavigationGroup(link) {
  return !Array.isArray(link) && Array.isArray(link.children);
}

function isNavigationSeparator(link) {
  return !Array.isArray(link) && link?.type === "separator";
}

function hasScreenAccess(user, screen) {
  if (screen === "chat") return true;
  return user?.role !== "SUB_ADMIN" || user?.permitted_screens?.includes(screen);
}

function visibleAdminLinks(user) {
  if (user?.role !== "SUB_ADMIN") return adminLinks;
  return adminLinks
    .map((link) => {
      if (!isNavigationGroup(link)) return hasScreenAccess(user, link[3]) ? link : null;
      const children = link.children.filter((child) => hasScreenAccess(user, child[3]));
      return children.length ? { ...link, children } : null;
    })
    .filter(Boolean);
}

function hasEmployeeScreenAccess(user, screen) {
  if (screen === "chat") return true;
  return !screen || !user?.permitted_screens?.length || user.permitted_screens.includes(screen);
}

function visibleEmployeeLinks(user) {
  return employeeLinks
    .map((link) => {
      if (isNavigationSeparator(link)) return link;
      if (!isNavigationGroup(link)) return hasEmployeeScreenAccess(user, link[3]) ? link : null;
      const children = link.children.filter((child) => hasEmployeeScreenAccess(user, child[3]));
      return children.length ? { ...link, children } : null;
    })
    .filter((link, index, links) => {
      if (!link) return false;
      if (!isNavigationSeparator(link)) return true;
      const previous = links.slice(0, index).reverse().find(Boolean);
      const next = links.slice(index + 1).find(Boolean);
      return previous && next && !isNavigationSeparator(previous) && !isNavigationSeparator(next);
    });
}

function flattenNavigationLinks(links) {
  return links.flatMap((link) => {
    if (isNavigationSeparator(link)) return [];
    return isNavigationGroup(link) ? link.children : [link];
  });
}

export default function AppLayout({ role, children }) {
  const user = getUser();
  const navigate = useNavigate();
  const location = useLocation();
  const links = role === "SUPER_ADMIN"
    ? superAdminLinks
    : role === "ADMIN"
      ? visibleAdminLinks(user)
      : visibleEmployeeLinks(user);
  const canSeeEmployeeNotifications = role === "EMPLOYEE" && hasEmployeeScreenAccess(user, "notifications");
  const online = useNetworkStatus();
  const [unreadCount, setUnreadCount] = useState(0);
  const [adminUnreadCount, setAdminUnreadCount] = useState(0);
  const [chatUnreadCount, setChatUnreadCount] = useState(0);
  const [notificationPanelOpen, setNotificationPanelOpen] = useState(false);
  const [notificationPreview, setNotificationPreview] = useState({ unread_count: 0, notifications: [] });
  const [notificationPanelLoading, setNotificationPanelLoading] = useState(false);
  const [notificationPanelError, setNotificationPanelError] = useState("");
  const [urgentAlert, setUrgentAlert] = useState(null);
  const [showPushPrompt, setShowPushPrompt] = useState(false);
  const [showPushDeniedHelp, setShowPushDeniedHelp] = useState(false);
  const [confirmLogout, setConfirmLogout] = useState(false);
  const [sidebarCollapsed, setSidebarCollapsed] = useState(() => localStorage.getItem("myhubSidebarCollapsed") === "true");
  const lastSoundNotificationId = useRef(null);
  const [notificationPermission, setNotificationPermission] = useState(
    pushAlertsSupported() ? window.Notification.permission : "unsupported"
  );
  const [presenceStatus, setPresenceStatus] = useState(user?.role === "EMPLOYEE" ? "ONLINE" : "");
  const realtime = useRealtime(role !== "SUPER_ADMIN");
  const seenNotificationIds = useRef(new Set(JSON.parse(localStorage.getItem("seenBrowserNotificationIds") || "[]")));
  const dismissedUrgentIds = useRef(new Set(JSON.parse(localStorage.getItem("dismissedUrgentNotificationIds") || "[]")));
  const pushPreference = useRef(localStorage.getItem(pushPreferenceKey(role, user?.id)));
  const presenceStatusRef = useRef(presenceStatus);
  const lastPresenceActivityRef = useRef(0);

  const notificationStatus = useMemo(() => {
    if (notificationPermission === "granted") return "Push alerts on";
    if (notificationPermission === "denied") return "Push alerts blocked";
    if (notificationPermission === "unsupported") return "Push unavailable";
    return "Enable push alerts";
  }, [notificationPermission]);

  const notificationEndpoint = role === "ADMIN" ? "/admin/notifications/" : "/employee/notifications/";
  const notificationsPath = role === "ADMIN" ? "/admin/notifications" : "/employee/notifications";
  const visibleLinks = sidebarCollapsed ? flattenNavigationLinks(links) : links;

  const toggleSidebar = () => {
    setSidebarCollapsed((current) => {
      localStorage.setItem("myhubSidebarCollapsed", String(!current));
      return !current;
    });
  };

  const performLogout = () => {
    if (role === "EMPLOYEE") {
      realtime.send("presence.set", { presence_status: "OFFLINE" });
      api.patch("/employee/presence/", { presence_status: "OFFLINE" }).catch(() => {});
    }
    clearSession();
    navigate(role === "SUPER_ADMIN" ? "/super-admin/login" : role === "ADMIN" ? "/admin/login" : "/employee/login");
  };

  const persistIds = useCallback((key, ids) => {
    localStorage.setItem(key, JSON.stringify([...ids].slice(-100)));
  }, []);

  const showChromeNotification = useCallback((notification) => {
    if (!("Notification" in window) || window.Notification.permission !== "granted") return;
    const title = notification.notification_type === "LEAVE_REQUEST"
      ? "MyHub leave request"
      : notification.task_priority === "HIGH" || notification.task_priority === "URGENT"
      ? "MyHub urgent task"
      : notification.title || "MyHub";
    const bodyParts = [notification.message];
    if (notification.leave_employee_name) bodyParts.push(`Employee: ${notification.leave_employee_name}`);
    if (notification.leave_start_date) bodyParts.push(`Dates: ${notification.leave_start_date} to ${notification.leave_end_date}`);
    if (notification.task_title) bodyParts.push(`Task: ${notification.task_title}`);
    if (notification.task_due_date) bodyParts.push(`Due: ${notification.task_due_date}`);

    const browserNotification = new window.Notification(title, {
      body: bodyParts.filter(Boolean).join("\n"),
      tag: `task-notification-${notification.id}`,
      requireInteraction: notification.task_priority === "HIGH" || notification.task_priority === "URGENT",
    });
    browserNotification.onclick = () => {
      window.focus();
      navigate(notificationTarget(notification, role));
      browserNotification.close();
    };
  }, [navigate, role]);

  const loadChatUnreadCount = useCallback(async () => {
    if (role === "SUPER_ADMIN") return;
    try {
      const response = await api.get("/chat/unread-count/");
      setChatUnreadCount(Number(response.data?.unread_count || 0));
    } catch {
      // Chat remains usable even if the compact badge request is temporarily unavailable.
    }
  }, [role]);

  useEffect(() => {
    if (role === "SUPER_ADMIN") return undefined;
    let refreshTimer;
    const refresh = () => {
      window.clearTimeout(refreshTimer);
      refreshTimer = window.setTimeout(loadChatUnreadCount, 80);
    };
    loadChatUnreadCount();
    window.addEventListener("employee360:chat.message.new", refresh);
    window.addEventListener("employee360:chat.message.seen", refresh);
    window.addEventListener("employee360:chat.unread.changed", refresh);
    return () => {
      window.clearTimeout(refreshTimer);
      window.removeEventListener("employee360:chat.message.new", refresh);
      window.removeEventListener("employee360:chat.message.seen", refresh);
      window.removeEventListener("employee360:chat.unread.changed", refresh);
    };
  }, [loadChatUnreadCount, role]);

  const openNotification = useCallback(async (notification) => {
    setNotificationPanelOpen(false);
    if (!notification?.is_read) {
      try {
        await api.put(`${notificationEndpoint}${notification.id}/read/`, {});
        const nextUnread = Math.max(0, (role === "ADMIN" ? adminUnreadCount : unreadCount) - 1);
        if (role === "ADMIN") setAdminUnreadCount(nextUnread);
        if (role === "EMPLOYEE") setUnreadCount(nextUnread);
        window.dispatchEvent(new CustomEvent("employee360:notification.read", { detail: { unread_count: nextUnread } }));
      } catch {
        // Navigation is still more useful than trapping the user in the dropdown.
      }
    }
    navigate(notificationTarget(notification, role));
  }, [adminUnreadCount, navigate, notificationEndpoint, role, unreadCount]);

  const askForNotifications = async () => {
    localStorage.setItem(pushPreferenceKey(role, user?.id), "requested");
    pushPreference.current = "requested";
    const result = await enablePushAlerts(role === "ADMIN" ? "ADMIN" : "EMPLOYEE");
    const permission = currentNotificationPermission();
    setNotificationPermission(result.enabled ? "granted" : permission);
    if (result.enabled) {
      localStorage.setItem(pushPreferenceKey(role, user?.id), "granted");
      pushPreference.current = "granted";
    }
    if (result.reason === "denied") {
      localStorage.setItem(pushPreferenceKey(role, user?.id), "denied");
      pushPreference.current = "denied";
      setShowPushDeniedHelp(true);
    }
    if (!result.enabled && result.reason !== "denied") {
      localStorage.setItem(pushPreferenceKey(role, user?.id), "dismissed");
      pushPreference.current = "dismissed";
    }
    setShowPushPrompt(false);
  };

  const loadNotificationPreview = useCallback(async () => {
    if (role === "SUPER_ADMIN") return;
    if (role === "EMPLOYEE" && !canSeeEmployeeNotifications) return;
    setNotificationPanelLoading(true);
    setNotificationPanelError("");
    try {
      const response = await api.get(notificationEndpoint, { params: { status: "unread", page_size: 20 } });
      const payload = getNotificationPayload(response);
      setNotificationPreview({ unread_count: payload.unread_count, notifications: payload.notifications });
      if (role === "ADMIN") setAdminUnreadCount(payload.unread_count || 0);
      if (role === "EMPLOYEE") setUnreadCount(payload.unread_count || 0);
    } catch (err) {
      setNotificationPanelError(err.message || "Could not load notifications.");
    } finally {
      setNotificationPanelLoading(false);
    }
  }, [canSeeEmployeeNotifications, notificationEndpoint, role]);

  const markAllNotificationsRead = async () => {
    if (role === "SUPER_ADMIN") return;
    setNotificationPanelError("");
    try {
      await api.post(`${notificationEndpoint}mark-all-read/`, {});
      setNotificationPreview({ unread_count: 0, notifications: [] });
      if (role === "ADMIN") setAdminUnreadCount(0);
      if (role === "EMPLOYEE") setUnreadCount(0);
    } catch (err) {
      setNotificationPanelError(err.message || "Could not mark notifications as seen.");
    }
  };

  useEffect(() => {
    if (!notificationPanelOpen) return undefined;
    loadNotificationPreview();
    const closeOnOutsideIntent = (event) => {
      if (event.key === "Escape") setNotificationPanelOpen(false);
    };
    window.addEventListener("keydown", closeOnOutsideIntent);
    return () => window.removeEventListener("keydown", closeOnOutsideIntent);
  }, [loadNotificationPreview, notificationPanelOpen]);

  useEffect(() => {
    if (role === "SUPER_ADMIN" || !pushAlertsSupported()) return undefined;
    registerPushServiceWorker().catch(() => {});
    const syncPermission = () => {
      const permission = currentNotificationPermission();
      setNotificationPermission(permission);
      if (permission === "granted") {
        localStorage.setItem(pushPreferenceKey(role, user?.id), "granted");
        pushPreference.current = "granted";
        syncPushSubscription(role === "ADMIN" ? "ADMIN" : "EMPLOYEE").catch(() => {});
      }
      if (permission === "denied") {
        localStorage.setItem(pushPreferenceKey(role, user?.id), "denied");
        pushPreference.current = "denied";
      }
    };
    window.addEventListener("focus", syncPermission);
    document.addEventListener("visibilitychange", syncPermission);
    syncPermission();
    return () => {
      window.removeEventListener("focus", syncPermission);
      document.removeEventListener("visibilitychange", syncPermission);
    };
  }, [role, user?.id]);

  const playUrgentSound = useCallback(() => {
    try {
      const AudioContext = window.AudioContext || window.webkitAudioContext;
      if (!AudioContext) return;
      const context = new AudioContext();
      const playTone = (frequency, startTime) => {
        const oscillator = context.createOscillator();
        const gain = context.createGain();
        oscillator.type = "sine";
        oscillator.frequency.setValueAtTime(frequency, startTime);
        gain.gain.setValueAtTime(0.0001, startTime);
        gain.gain.exponentialRampToValueAtTime(0.18, startTime + 0.03);
        gain.gain.exponentialRampToValueAtTime(0.0001, startTime + 0.38);
        oscillator.connect(gain);
        gain.connect(context.destination);
        oscillator.start(startTime);
        oscillator.stop(startTime + 0.4);
      };

      const now = context.currentTime;
      playTone(880, now);
      playTone(660, now + 0.45);
      window.setTimeout(() => context.close(), 1200);
    } catch {
      // Browser audio can be blocked until the user interacts with the page.
    }
  }, []);

  useEffect(() => {
    if (!["ADMIN", "EMPLOYEE"].includes(role)) return undefined;
    if (pushAlertsSupported()) {
      const permission = window.Notification.permission;
      const preference = localStorage.getItem(pushPreferenceKey(role, user?.id));
      pushPreference.current = preference;
      setNotificationPermission(permission);
      if (permission === "granted") {
        localStorage.setItem(pushPreferenceKey(role, user?.id), "granted");
        pushPreference.current = "granted";
      }
      if (["ADMIN", "EMPLOYEE"].includes(role) && permission === "default" && !["granted", "dismissed", "requested"].includes(preference)) setShowPushPrompt(true);
      if (permission === "denied" && preference !== "denied_help_seen") setShowPushDeniedHelp(true);
    }

    let cancelled = false;
    const handleNotification = (notification) => {
      if (role !== "EMPLOYEE" || !canHandleEmployeeNotification(user, notification)) return;
      setUnreadCount((count) => count + (notification.is_read ? 0 : 1));
      setNotificationPreview((current) => ({
        unread_count: current.unread_count + (notification.is_read ? 0 : 1),
        notifications: [notification, ...(current.notifications || [])].slice(0, 10),
      }));
      const isUrgent = (notification.task_priority === "HIGH" || notification.task_priority === "URGENT") && !isTaskClosed(notification);
      if (!isTaskClosed(notification) && !seenNotificationIds.current.has(notification.id)) {
        seenNotificationIds.current.add(notification.id);
        persistIds("seenBrowserNotificationIds", seenNotificationIds.current);
      }
      if (isUrgent && !dismissedUrgentIds.current.has(notification.id)) {
        setUrgentAlert(notification);
        if (lastSoundNotificationId.current !== notification.id) {
          lastSoundNotificationId.current = notification.id;
          playUrgentSound();
        }
      }
    };
    const handleRead = (event) => {
    if (role === "EMPLOYEE" && canSeeEmployeeNotifications) setUnreadCount(event.detail?.unread_count || 0);
    };
    const loadNotifications = async () => {
      if (role !== "EMPLOYEE" || !canSeeEmployeeNotifications) return;
      try {
        const response = await api.get("/employee/notifications/", { params: { page_size: 20 } });
        if (cancelled) return;
        const payload = getNotificationPayload(response);
        const notifications = payload.notifications || [];
        setUnreadCount(payload.unread_count || 0);

        notifications
          .filter((notification) => !notification.is_read && notification.notification_type === "TASK_ASSIGNED" && !isTaskClosed(notification))
          .forEach(handleNotification);
      } catch {
        // Keep the layout usable if initial history loading fails.
      }
    };

    const handleSocketNotification = (event) => handleNotification(event.detail || {});
    window.addEventListener("employee360:notification.new", handleSocketNotification);
    window.addEventListener("employee360:notification.read", handleRead);
    loadNotifications();
    return () => {
      cancelled = true;
      window.removeEventListener("employee360:notification.new", handleSocketNotification);
      window.removeEventListener("employee360:notification.read", handleRead);
    };
  }, [canSeeEmployeeNotifications, persistIds, playUrgentSound, role, showChromeNotification, user?.id]);

  useEffect(() => {
    presenceStatusRef.current = presenceStatus;
  }, [presenceStatus]);

  useEffect(() => {
    if (role !== "EMPLOYEE") return undefined;

    const setPresence = (presence_status) => {
      setPresenceStatus(presence_status);
      realtime.send("presence.set", { presence_status });
      return api.patch("/employee/presence/", { presence_status }).catch(() => {});
    };
    const markActive = () => {
      const now = Date.now();
      if (now - lastPresenceActivityRef.current < 10000) return;
      lastPresenceActivityRef.current = now;
      if (presenceStatusRef.current !== "ONLINE") {
        setPresence("ONLINE");
      } else {
        realtime.send("presence.activity", {});
        api.post("/employee/presence/").catch(() => {});
      }
    };
    const checkIdle = () => {
      if (Date.now() - lastPresenceActivityRef.current > 5 * 60 * 1000 && presenceStatusRef.current === "ONLINE") {
        setPresence("AWAY");
      }
    };
    const heartbeat = () => {
      if (presenceStatusRef.current !== "OFFLINE") realtime.send("presence.heartbeat", {});
    };
    lastPresenceActivityRef.current = Date.now();
    setPresence("ONLINE");

    const activityEvents = ["mousemove", "mousedown", "keydown", "scroll", "touchstart"];
    activityEvents.forEach((eventName) => window.addEventListener(eventName, markActive, { passive: true }));
    document.addEventListener("visibilitychange", markActive);
    const idleTimer = window.setInterval(checkIdle, 30000);
    const heartbeatTimer = window.setInterval(heartbeat, 25000);
    return () => {
      activityEvents.forEach((eventName) => window.removeEventListener(eventName, markActive));
      document.removeEventListener("visibilitychange", markActive);
      window.clearInterval(idleTimer);
      window.clearInterval(heartbeatTimer);
    };
  }, [role, realtime.send]);

  const updatePresence = async (presence_status) => {
    setPresenceStatus(presence_status);
    realtime.send("presence.set", { presence_status });
    try {
      await api.patch("/employee/presence/", { presence_status });
    } catch {
      // Keep the switch responsive; the socket reconnect flow will resync presence.
    }
  };

  useEffect(() => {
    const canSeeAdminNotifications = role === "ADMIN" && canUseAdminNotifications(user);
    if (!canSeeAdminNotifications) return undefined;

    let cancelled = false;
    const loadAdminNotifications = async () => {
      try {
        const response = await api.get("/admin/notifications/", { params: { status: "unread", page_size: 20 } });
        if (!cancelled) setAdminUnreadCount(getNotificationPayload(response).unread_count || 0);
      } catch {
        // Initial unread count loading should not interrupt the admin workspace.
      }
    };

    const handleSocketNotification = (event) => {
      const notification = event.detail || {};
      setAdminUnreadCount((count) => count + (notification.is_read ? 0 : 1));
      setNotificationPreview((current) => ({
        unread_count: current.unread_count + (notification.is_read ? 0 : 1),
        notifications: [notification, ...(current.notifications || [])].slice(0, 10),
      }));
      if (!notification.is_read && !seenNotificationIds.current.has(`admin-${notification.id}`)) {
        seenNotificationIds.current.add(`admin-${notification.id}`);
        persistIds("seenBrowserNotificationIds", seenNotificationIds.current);
      }
    };
    const handleRead = (event) => setAdminUnreadCount(event.detail?.unread_count || 0);
    window.addEventListener("employee360:notification.new", handleSocketNotification);
    window.addEventListener("employee360:notification.read", handleRead);
    loadAdminNotifications();
    return () => {
      cancelled = true;
      window.removeEventListener("employee360:notification.new", handleSocketNotification);
      window.removeEventListener("employee360:notification.read", handleRead);
    };
  }, [persistIds, role, showChromeNotification, user]);

  const closeUrgentAlert = () => {
    if (urgentAlert?.id) {
      dismissedUrgentIds.current.add(urgentAlert.id);
      persistIds("dismissedUrgentNotificationIds", dismissedUrgentIds.current);
    }
    setUrgentAlert(null);
  };

  const today = new Date().toLocaleDateString(undefined, { weekday: "short", month: "short", day: "numeric" });

  return (
    <div className="app-shell min-h-screen pb-20 md:flex md:h-screen md:overflow-hidden md:pb-0">
      <aside className={`app-sidebar border-b border-white/10 text-white md:sticky md:top-0 md:flex md:h-screen md:flex-col md:overflow-hidden md:border-b-0 md:border-r ${sidebarCollapsed ? "md:w-20" : "md:w-72"}`}>
        <div className="border-b border-white/10 px-4 py-4 md:px-5 md:py-5">
          <div className={`flex items-center gap-3 ${sidebarCollapsed ? "md:justify-center" : ""}`}>
            <div className={sidebarCollapsed ? "md:hidden" : ""}>
              <BrandMark />
            </div>
            <div className={sidebarCollapsed ? "md:hidden" : ""}>
              <div className="text-base font-black leading-tight md:text-lg">MyHub</div>
              <div className="text-xs uppercase text-white/55">{role === "SUPER_ADMIN" ? "platform owner" : (user?.role === "SUB_ADMIN" ? "sub admin" : role.toLowerCase())} workspace</div>
            </div>
            <button
              type="button"
              className={`${sidebarCollapsed ? "md:mx-auto" : "ml-auto"} hidden rounded-md p-2 text-white/70 transition hover:bg-white/10 hover:text-white md:inline-flex`}
              onClick={toggleSidebar}
              title={sidebarCollapsed ? "Open sidebar" : "Close sidebar"}
              aria-label={sidebarCollapsed ? "Open sidebar" : "Close sidebar"}
            >
              {sidebarCollapsed ? <PanelLeftOpen size={18} /> : <PanelLeftClose size={18} />}
            </button>
          </div>
        </div>
        <nav className="fixed inset-x-0 bottom-0 z-40 flex gap-1 overflow-x-auto border-t border-white/10 bg-ink p-2 shadow-2xl shadow-ink/20 md:static md:block md:flex-1 md:space-y-1 md:border-t-0 md:bg-transparent md:p-3 md:shadow-none">
          {visibleLinks.map((link, index) => isNavigationSeparator(link) ? (
            <NavigationSeparator key={`separator-${index}`} />
          ) : isNavigationGroup(link) ? (
            <NavigationGroup key={link.label} group={link} pathname={location.pathname} collapsed={sidebarCollapsed} chatUnreadCount={chatUnreadCount} />
          ) : (
            <NavigationLink key={link[0]} link={link} collapsed={sidebarCollapsed} badge={link[3] === "chat" ? chatUnreadCount : 0} />
          ))}
        </nav>
        <div className="hidden border-t border-white/10 p-3 md:block">
          <button className={`flex w-full items-center gap-2 rounded-md px-3 py-3 text-sm font-bold text-white/80 hover:bg-white/10 hover:text-white ${sidebarCollapsed ? "justify-center" : ""}`} onClick={() => setConfirmLogout(true)} title="Logout" aria-label="Logout">
            <LogOut size={18} /> <span className={sidebarCollapsed ? "md:hidden" : ""}>Logout</span>
          </button>
        </div>
      </aside>
      <main className="app-main min-w-0 flex-1 md:h-screen md:overflow-y-auto">
        <header className="app-header sticky top-0 z-30 flex flex-wrap items-start justify-between gap-3 border-b border-white/70 bg-white/95 px-5 py-3 backdrop-blur">
          <div className="min-w-0 flex-1">
            <div className="text-xs font-bold uppercase text-slate-400">{today}</div>
            <div className="truncate font-semibold">{user?.full_name || user?.email}</div>
          </div>
          <div className="app-header-actions flex min-w-0 flex-wrap items-center justify-end gap-2">
            {canSeeEmployeeNotifications && (
              <div className="notification-anchor relative">
                <button
                  type="button"
                  className="app-icon-action btn-secondary !w-auto relative"
                  onClick={() => setNotificationPanelOpen((open) => !open)}
                  title="Notifications"
                  aria-label="Notifications"
                >
                  <Bell size={16} />
                  <span className="hidden sm:inline">Notifications</span>
                  {unreadCount > 0 && (
                    <span className="absolute -right-2 -top-2 rounded-full bg-accent px-1.5 py-0.5 text-[10px] font-bold text-white">
                      {unreadCount}
                    </span>
                  )}
                </button>
                {notificationPanelOpen && (
                  <NotificationDropdown
                    loading={notificationPanelLoading}
                    error={notificationPanelError}
                    data={notificationPreview}
                    onMarkAll={markAllNotificationsRead}
                    onOpen={openNotification}
                    onViewAll={() => { setNotificationPanelOpen(false); navigate(notificationsPath); }}
                    onClose={() => setNotificationPanelOpen(false)}
                  />
                )}
              </div>
            )}
            {role !== "SUPER_ADMIN" && (
              <span className={`app-status-pill inline-flex items-center gap-2 rounded-full border px-3 py-2 text-xs font-bold ${realtime.status === "connected" ? "border-emerald-200 bg-emerald-50 text-emerald-700" : "border-amber-200 bg-amber-50 text-amber-700"}`} title="Realtime connection">
                {realtime.status === "connected" ? <Wifi size={15} /> : <WifiOff size={15} />}
                <span>{realtime.status === "connected" ? "Live" : "Reconnecting"}</span>
              </span>
            )}
            {role === "EMPLOYEE" && (
              <button
                type="button"
                className={`app-status-pill inline-flex h-10 min-w-0 items-center gap-2 rounded-full border px-3 text-sm font-bold transition ${presenceStatus === "ONLINE" ? "border-emerald-200 bg-emerald-50 text-emerald-700" : presenceStatus === "AWAY" ? "border-amber-200 bg-amber-50 text-amber-700" : "border-red-200 bg-red-50 text-red-700"}`}
                onClick={() => updatePresence(presenceStatus === "ONLINE" ? "OFFLINE" : "ONLINE")}
                title="Toggle online status"
              >
                <span className={`h-2.5 w-2.5 rounded-full ${presenceStatus === "ONLINE" ? "bg-emerald-500" : presenceStatus === "AWAY" ? "bg-amber-500" : "bg-red-500"}`} />
                <span>{presenceStatus === "ONLINE" ? "Online" : presenceStatus === "AWAY" ? "Away" : "Offline"}</span>
              </button>
            )}
            {role === "ADMIN" && canUseAdminNotifications(user) && (
              <div className="notification-anchor relative">
                <button
                  type="button"
                  className="app-icon-action btn-secondary !w-auto relative"
                  onClick={notificationPermission === "default" ? askForNotifications : () => setNotificationPanelOpen((open) => !open)}
                  title="Admin notifications"
                  aria-label="Admin notifications"
                >
                  <Bell size={16} />
                  <span className="hidden sm:inline">Notifications</span>
                  {adminUnreadCount > 0 && (
                    <span className="absolute -right-2 -top-2 rounded-full bg-accent px-1.5 py-0.5 text-[10px] font-bold text-white">
                      {adminUnreadCount}
                    </span>
                  )}
                </button>
                {notificationPanelOpen && (
                  <NotificationDropdown
                    loading={notificationPanelLoading}
                    error={notificationPanelError}
                    data={notificationPreview}
                    onMarkAll={markAllNotificationsRead}
                    onOpen={openNotification}
                    onViewAll={() => { setNotificationPanelOpen(false); navigate(notificationsPath); }}
                    onClose={() => setNotificationPanelOpen(false)}
                  />
                )}
              </div>
            )}
            <button className="app-logout-action btn-secondary !w-auto md:hidden" onClick={() => setConfirmLogout(true)} aria-label="Logout">
              <LogOut size={16} /> <span>Logout</span>
            </button>
          </div>
        </header>
        {!online && (
          <div className="border-b border-red-200 bg-red-50 px-5 py-2 text-sm font-semibold text-accent">
            You are offline. Some actions are paused until the connection returns.
          </div>
        )}
        <section className="app-content mx-auto w-full max-w-7xl p-4 md:p-6">{children}</section>
      </main>
      {urgentAlert && (
        <div className="modal-backdrop">
          <div className="w-full max-w-md rounded-lg border border-red-100 bg-white p-5 text-center shadow-2xl shadow-red-950/20">
            <button className="ml-auto flex rounded-full p-2 text-slate-400 hover:bg-slate-100 hover:text-ink" onClick={closeUrgentAlert} aria-label="Close urgent task alert">
              <X size={18} />
            </button>
            <div className="mx-auto mb-4 grid h-16 w-16 place-items-center rounded-full bg-red-100 text-accent">
              <BellRing size={30} />
            </div>
            <div className="text-xs font-bold uppercase tracking-wide text-accent">Urgent task</div>
            <h2 className="mt-2 text-2xl font-bold text-ink">{urgentAlert.task_title || urgentAlert.title}</h2>
            <p className="mt-3 text-sm leading-6 text-slate-600">
              This task was marked {urgentAlert.task_priority?.toLowerCase()} priority. Please review it as soon as possible.
            </p>
            {urgentAlert.task_due_date && (
              <div className="mt-4 rounded-md bg-red-50 px-3 py-2 text-sm font-semibold text-accent">
                Due date: {urgentAlert.task_due_date}
              </div>
            )}
            <div className="mt-5 flex flex-col gap-2 sm:flex-row">
              <button className="btn-primary flex-1 bg-accent hover:bg-accent/90" onClick={() => { closeUrgentAlert(); navigate("/employee/tasks"); }}>
                View Task
              </button>
              <button className="btn-secondary flex-1" onClick={closeUrgentAlert}>Got it</button>
            </div>
          </div>
        </div>
      )}
      {confirmLogout && (
        <div className="modal-backdrop">
          <div className="w-full max-w-sm rounded-lg border border-line bg-white p-5 shadow-2xl">
            <div className="flex items-center gap-3">
              <div className="grid h-11 w-11 place-items-center rounded-full bg-red-50 text-accent"><LogOut size={20} /></div>
              <div>
                <h2 className="text-lg font-black text-ink">Logout?</h2>
                <p className="text-sm text-slate-500">Your employee status will switch to offline.</p>
              </div>
            </div>
            <div className="mt-5 flex gap-2">
              <button className="btn-secondary flex-1" onClick={() => setConfirmLogout(false)}>Cancel</button>
              <button className="btn-primary flex-1 bg-accent hover:bg-accent/90" onClick={performLogout}><Check size={16} /> Logout</button>
            </div>
          </div>
        </div>
      )}
      {["ADMIN", "EMPLOYEE"].includes(role) && showPushPrompt && (
        <div className="modal-backdrop">
          <div className="w-full max-w-md rounded-lg border border-line bg-white p-5 shadow-2xl">
            <div className="flex items-start justify-between gap-3">
              <div>
                <div className="text-xs font-bold uppercase text-brand">Notifications</div>
                <h2 className="mt-1 text-xl font-black text-ink">Enable task alerts</h2>
              </div>
              <button className="btn-secondary !w-auto" onClick={() => { localStorage.setItem(pushPreferenceKey(role, user?.id), "dismissed"); pushPreference.current = "dismissed"; setShowPushPrompt(false); }} aria-label="Close notification prompt"><X size={18} /></button>
            </div>
            <p className="mt-3 text-sm leading-6 text-slate-600">
              Get high priority task alerts and new message notifications even when this app is open in another browser tab.
            </p>
            <div className="mt-5 flex flex-col gap-2 sm:flex-row">
              <button className="btn-primary flex-1" onClick={askForNotifications}>Allow Notifications</button>
              <button className="btn-secondary flex-1" onClick={() => { localStorage.setItem(pushPreferenceKey(role, user?.id), "dismissed"); pushPreference.current = "dismissed"; setShowPushPrompt(false); }}>Not now</button>
            </div>
          </div>
        </div>
      )}
      {["ADMIN", "EMPLOYEE"].includes(role) && showPushDeniedHelp && (
        <div className="fixed bottom-4 right-4 z-50 max-w-sm rounded-lg border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900 shadow-xl">
          <button className="float-right rounded p-1 text-amber-700 hover:bg-amber-100" onClick={() => { localStorage.setItem(pushPreferenceKey(role, user?.id), "denied_help_seen"); setShowPushDeniedHelp(false); }} aria-label="Close notification help"><X size={16} /></button>
          <div className="font-black">Notifications are blocked</div>
          <p className="mt-1 leading-6">Open your browser site settings for MyHub, set Notifications to Allow, then reload the page.</p>
        </div>
      )}
    </div>
  );
}

function NavigationSeparator() {
  return <div className="my-3 hidden border-t border-white/10 md:block" />;
}

function NavigationLink({ link, nested = false, collapsed = false, badge = 0 }) {
  const [to, label, Icon] = link;
  return (
    <NavLink
      to={to}
      end={to === "/admin/tasks"}
      title={label}
      className={({ isActive }) =>
        `relative flex min-w-[76px] flex-col items-center gap-1 rounded-md px-2 py-2 text-center text-[11px] font-semibold md:flex-row md:gap-2 md:text-sm ${
          collapsed ? "md:min-w-0 md:justify-center md:px-2" : "md:min-w-max md:px-3"
        } ${
          nested && !collapsed ? "md:ml-7 md:py-2" : ""
        } ${isActive ? "bg-white text-ink shadow-sm" : "text-white/72 hover:bg-white/10 hover:text-white"}`
      }
    >
      <Icon className="shrink-0" size={18} />
      <span className={collapsed ? "md:hidden" : ""}>{label}</span>
      {badge > 0 && <span className={`${collapsed ? "md:absolute md:right-1 md:top-1" : "md:ml-auto"} rounded-full bg-accent px-1.5 py-0.5 text-[10px] font-black leading-none text-white`}>{badge > 99 ? "99+" : badge}</span>}
    </NavLink>
  );
}

function NavigationGroup({ group, pathname, collapsed = false, chatUnreadCount = 0 }) {
  const [open, setOpen] = useState(false);
  const GroupIcon = group.icon;
  const active = group.children.some(([to]) => pathname === to || pathname.startsWith(`${to}/`));
  const expanded = open || active;

  return (
    <div className="flex min-w-max flex-col gap-1 rounded-md bg-white/5 p-1 md:block md:bg-transparent md:p-0">
      <button
        type="button"
        className={`flex min-w-[76px] flex-col items-center gap-1 rounded-md px-2 py-2 text-center text-[11px] font-black uppercase md:flex-row md:gap-2 md:text-xs ${collapsed ? "md:min-w-0 md:justify-center md:px-2" : "md:min-w-full md:px-3"} ${active ? "text-white" : "text-white/55 hover:bg-white/10 hover:text-white"}`}
        onClick={() => setOpen((value) => !value)}
        title={group.label}
      >
        <GroupIcon className="shrink-0" size={18} />
        <span className={collapsed ? "md:hidden" : ""}>{group.label}</span>
        <span className={`ml-auto hidden text-sm transition md:inline ${collapsed ? "md:hidden" : ""} ${expanded ? "rotate-90" : ""}`}>&rsaquo;</span>
      </button>
      {expanded && !collapsed && (
        <div className="flex gap-1 md:block">
          {group.children.map((child) => <NavigationLink key={child[0]} link={child} nested collapsed={collapsed} badge={child[3] === "chat" ? chatUnreadCount : 0} />)}
        </div>
      )}
    </div>
  );
}

function NotificationDropdown({ loading, error, data, onMarkAll, onOpen, onViewAll, onClose }) {
  const notifications = (data.notifications || []).slice(0, 6);

  return (
    <div className="notification-dropdown fixed inset-x-3 top-3 z-50 max-h-[calc(100dvh-1.5rem)] overflow-hidden rounded-lg border border-line bg-white p-3 text-left shadow-2xl sm:absolute sm:inset-x-auto sm:right-0 sm:top-12 sm:w-[min(23rem,calc(100vw-2rem))]">
      <div className="flex items-center justify-between gap-3">
        <div>
          <div className="text-xs font-black uppercase text-slate-400">Notifications</div>
          <div className="text-lg font-black text-ink">{data.unread_count || 0} unread</div>
        </div>
        <div className="flex items-center gap-2">
          <button className="btn-secondary !w-auto" onClick={onMarkAll} disabled={!data.unread_count}>
            <Check size={15} /> <span className="hidden min-[380px]:inline">Mark all</span>
          </button>
          <button className="btn-secondary !w-auto sm:hidden" onClick={onClose} aria-label="Close notifications">
            <X size={15} />
          </button>
        </div>
      </div>
      {error && <div className="mt-3 rounded-md border border-red-200 bg-red-50 px-3 py-2 text-xs font-semibold text-accent">{error}</div>}
      <div className="mt-3 max-h-[min(22rem,calc(100dvh-10rem))] overflow-y-auto overscroll-contain">
        {loading ? (
          <div className="space-y-2">
            {[1, 2, 3].map((item) => <div key={item} className="h-16 animate-pulse rounded-md bg-slate-100" />)}
          </div>
        ) : notifications.length ? (
          <div className="space-y-2">
            {notifications.map((notification) => (
              <button key={notification.id} className="w-full rounded-md border border-line p-3 text-left transition hover:border-brand/40 hover:bg-slate-50" onClick={() => onOpen(notification)}>
                <div className="flex items-start justify-between gap-2">
                  <div className="line-clamp-1 text-sm font-bold text-ink">{notification.title}</div>
                  <div className="shrink-0 text-[10px] font-bold uppercase text-slate-400">
                    {notification.created_at ? new Date(notification.created_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }) : ""}
                  </div>
                </div>
                <div className="mt-1 line-clamp-2 text-xs leading-5 text-slate-500">{notification.message}</div>
                {notification.leave_request && (
                  <div className="mt-2 inline-flex rounded bg-blue-50 px-2 py-1 text-[11px] font-black uppercase text-blue-700">
                    View approval
                  </div>
                )}
              </button>
            ))}
          </div>
        ) : (
          <div className="rounded-md border border-dashed border-line p-4 text-sm font-semibold text-slate-500">No unread notifications.</div>
        )}
      </div>
      <button className="btn-primary mt-3 w-full justify-center" onClick={onViewAll}>View all</button>
    </div>
  );
}
