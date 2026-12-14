export const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || '').trim().replace(/\/$/, '');

function readCookie(name: string): string {
  const match = document.cookie.match(new RegExp(`(^|;\\s*)${name}=([^;]*)`));
  return match ? decodeURIComponent(match[2]) : '';
}

let cachedCsrfToken = '';

export function clearCsrfToken(): void {
  cachedCsrfToken = '';
}

export function buildBackendUrl(path: string): string {
  if (/^https?:\/\//i.test(path)) return path;
  const normalizedPath = path.startsWith('/') ? path : `/${path}`;
  return `${API_BASE_URL}${normalizedPath}`;
}

export async function ensureCsrfToken(forceRefresh = false): Promise<string> {
  if (!forceRefresh) {
    const cookieToken = readCookie('csrftoken');
    if (cookieToken) {
      cachedCsrfToken = cookieToken;
      return cookieToken;
    }
    if (cachedCsrfToken) {
      return cachedCsrfToken;
    }
  }

  const res = await fetch(buildBackendUrl('/api/v1/accounts/csrf/'), {
    method: 'GET',
    credentials: 'include',
    headers: { Accept: 'application/json' },
  });

  const contentType = res.headers.get('content-type') || '';
  if (!res.ok || !contentType.includes('application/json')) {
    throw new Error(
      `Django backend check failed (HTTP ${res.status}) at ${API_BASE_URL || window.location.origin}.`
    );
  }

  const data = (await res.json().catch(() => ({}))) as { csrfToken?: string };
  cachedCsrfToken = data.csrfToken || readCookie('csrftoken') || '';
  return cachedCsrfToken;
}

export class ApiError extends Error {
  status: number;
  data: unknown;

  constructor(message: string, status: number, data?: unknown) {
    super(message);
    this.status = status;
    this.data = data;
  }
}

function extractErrorMessage(data: unknown, fallback: string): string {
  if (!data || typeof data !== 'object') return fallback;
  const obj = data as Record<string, unknown>;
  if (typeof obj.detail === 'string') return obj.detail;
  if (typeof obj.message === 'string') return obj.message;
  for (const [key, val] of Object.entries(obj)) {
    if (key === 'csrfToken') continue;
    if (Array.isArray(val) && val.length > 0) {
      return key === 'non_field_errors' ? String(val[0]) : `${key.replace(/_/g, ' ')}: ${String(val[0])}`;
    }
    if (typeof val === 'string') {
      return `${key.replace(/_/g, ' ')}: ${val}`;
    }
  }
  return fallback;
}

export async function apiRequest<T>(path: string, options: RequestInit = {}): Promise<T> {
  const method = (options.method || 'GET').toUpperCase();
  const isUnsafe = !['GET', 'HEAD', 'OPTIONS', 'TRACE'].includes(method);
  const headers: Record<string, string> = {
    Accept: 'application/json',
  };

  if (!(options.body instanceof FormData)) {
    headers['Content-Type'] = 'application/json';
  }

  if (isUnsafe) {
    const csrf = (await ensureCsrfToken()) || readCookie('csrftoken');
    if (csrf) {
      headers['X-CSRFToken'] = csrf;
    }
  }

  const res = await fetch(buildBackendUrl(path), {
    ...options,
    credentials: 'include',
    headers: {
      ...headers,
      ...(options.headers as Record<string, string> | undefined),
    },
  });

  const contentType = res.headers.get('content-type') || '';
  const text = await res.text();

  if (contentType.includes('text/html') && !contentType.includes('application/json')) {
    throw new Error(
      'Received HTML instead of a Django REST JSON response. Verify VITE_API_BASE_URL points to your running Django backend.'
    );
  }

  let data: unknown = {};
  if (text) {
    try {
      data = JSON.parse(text);
    } catch {
      data = { detail: text };
    }
  }

  if (data && typeof data === 'object' && typeof (data as { csrfToken?: unknown }).csrfToken === 'string') {
    cachedCsrfToken = (data as { csrfToken: string }).csrfToken;
  }

  if (!res.ok) {
    throw new ApiError(extractErrorMessage(data, `Request failed (${res.status})`), res.status, data);
  }

  return data as T;
}

export async function downloadBackendFile(path: string, fallbackFilename: string): Promise<void> {
  const res = await fetch(buildBackendUrl(path), {
    method: 'GET',
    credentials: 'include',
  });

  const contentType = res.headers.get('content-type') || '';
  if (!res.ok) {
    if (contentType.includes('application/json')) {
      const errData = await res.json().catch(() => ({}));
      throw new ApiError(extractErrorMessage(errData, `Export failed (${res.status})`), res.status, errData);
    }
    throw new Error(`Export failed (${res.status}). Ensure you are signed in to the Django backend.`);
  }

  if (contentType.includes('text/html')) {
    throw new Error('Export failed: received HTML instead of report binary. Verify VITE_API_BASE_URL.');
  }

  const disposition = res.headers.get('content-disposition') || '';
  const filenameMatch = disposition.match(/filename\*?=(?:UTF-8'')?["']?([^"';]+)["']?/i);
  const filename = filenameMatch ? decodeURIComponent(filenameMatch[1]) : fallbackFilename;

  const blob = await res.blob();
  const objectUrl = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = objectUrl;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  window.setTimeout(() => URL.revokeObjectURL(objectUrl), 1000);
}

export function unwrapList<T>(payload: T[] | { results?: T[] } | null | undefined): T[] {
  if (!payload) return [];
  if (Array.isArray(payload)) return payload;
  if (Array.isArray(payload.results)) return payload.results;
  return [];
}
