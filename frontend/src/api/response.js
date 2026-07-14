export function getPayload(response, fallback = null) {
  if (response?.data !== undefined) return response.data;
  return response ?? fallback;
}

export function getList(response) {
  const payload = getPayload(response, []);
  if (Array.isArray(payload)) return payload;
  if (Array.isArray(payload?.results)) return payload.results;
  if (Array.isArray(payload?.data)) return payload.data;
  if (Array.isArray(payload?.notifications)) return payload.notifications;
  if (Array.isArray(payload?.notifications?.results)) return payload.notifications.results;
  if (Array.isArray(payload?.employees?.results)) return payload.employees.results;
  return [];
}

export function getPageInfo(response, nestedKey = null) {
  const payload = getPayload(response, {});
  const page = nestedKey ? payload?.[nestedKey] : payload;
  const currentPage = Number(page?.page || 1);
  const pageSize = Number(page?.page_size || page?.results?.length || 0);
  const totalCount = Number(page?.count || 0);
  const totalPages = Number(page?.total_pages || (pageSize ? Math.max(Math.ceil(totalCount / pageSize), 1) : 1));
  return {
    count: totalCount,
    pageCount: Number(page?.page_count || page?.results?.length || 0),
    page: currentPage,
    pageSize,
    totalPages,
    next: page?.next || null,
    previous: page?.previous || null,
    hasNext: page?.has_next ?? Boolean(page?.next),
    hasPrevious: page?.has_previous ?? Boolean(page?.previous),
  };
}

export function getPageUrl(page, targetPage) {
  const source = page?.next || page?.previous;
  if (!source || !targetPage) return null;
  return normalizePageLink(source, targetPage);
}

export function getPageLink(link, targetPage = null) {
  return normalizePageLink(link, targetPage);
}

function normalizePageLink(link, targetPage = null) {
  if (!link) return null;
  try {
    const url = new URL(link, window.location.origin);
    if (targetPage) url.searchParams.set("page", String(targetPage));
    const path = url.pathname.startsWith("/api/") ? url.pathname.slice(4) : url.pathname;
    return `${path}${url.search}`;
  } catch {
    return null;
  }
}

export function getNotificationPayload(response) {
  const payload = getPayload(response, { unread_count: 0, notifications: [] });
  const notificationsPayload = payload.notifications;
  return {
    unread_count: payload.unread_count || 0,
    notifications: Array.isArray(notificationsPayload)
      ? notificationsPayload
      : Array.isArray(notificationsPayload?.results)
        ? notificationsPayload.results
        : [],
    page: getPageInfo(response, "notifications"),
  };
}
