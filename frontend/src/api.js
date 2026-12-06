const BASE = `${import.meta.env.VITE_API_URL || 'http://localhost:8000'}/api/v1`
const TOKEN_KEY = 'draftdesk_token'
const RETURNING_KEY = 'draftdesk_returning_at'
const RETURNING_WINDOW_MS = 30 * 24 * 60 * 60 * 1000

export function getToken() {
  return localStorage.getItem(TOKEN_KEY)
}

export function setToken(token) {
  localStorage.setItem(TOKEN_KEY, token)
}

export function clearToken() {
  localStorage.removeItem(TOKEN_KEY)
}

export function markReturning() {
  localStorage.setItem(RETURNING_KEY, String(Date.now()))
}

export function isReturning() {
  const seenAt = Number(localStorage.getItem(RETURNING_KEY))
  return Number.isFinite(seenAt) && Date.now() - seenAt < RETURNING_WINDOW_MS
}

async function request(path, options = {}) {
  const token = getToken()
  const body = options.body
  const headers = {
    ...(token ? { Authorization: `Bearer ${token}` } : {}),
    ...options.headers,
  }
  // Let the browser set multipart boundaries for file uploads.
  if (!(body instanceof FormData) && !headers['Content-Type']) {
    headers['Content-Type'] = 'application/json'
  }

  const response = await fetch(`${BASE}${path}`, {
    ...options,
    headers,
  })

  if (response.status === 401) {
    clearToken()
    window.location.assign('/login')
    throw new Error('Session expired')
  }
  if (!response.ok) {
    let detail = response.statusText
    try {
      detail = (await response.json()).detail || detail
    } catch {
      // Keep the HTTP status text if the body is not JSON.
    }
    throw new Error(typeof detail === 'string' ? detail : JSON.stringify(detail))
  }
  if (response.status === 204) return null
  return response.json()
}

function query(params = {}) {
  const search = new URLSearchParams(params).toString()
  return search ? `?${search}` : ''
}

// Public webhook: authenticated by a shared secret, not the user's JWT.
// Deliberately does not redirect on 401 — a 401 here means a bad secret.
export async function sendInbound(payload, secret) {
  const response = await fetch(`${BASE}/inbound`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      'X-Inbound-Secret': secret,
    },
    body: JSON.stringify(payload),
  })
  if (!response.ok) {
    let detail = response.statusText
    try {
      detail = (await response.json()).detail || detail
    } catch {
      // Keep the status text when the body is not JSON.
    }
    throw new Error(typeof detail === 'string' ? detail : JSON.stringify(detail))
  }
  return response.json()
}

export const api = {
  login: (email, password) =>
    request('/auth/login', {
      method: 'POST',
      body: JSON.stringify({ email, password }),
    }),
  register: (email, password) =>
    request('/auth/register', {
      method: 'POST',
      body: JSON.stringify({ email, password }),
    }),
  authConfig: () => request('/auth/config'),
  me: () => request('/auth/me'),
  dashboard: () => request('/dashboard'),
  allPerformance: () => request('/tickets/performance'),
  performance: (userId) => request(`/tickets/performance/${userId}`),
  tickets: (params) => request(`/tickets${query(params)}`),
  ticket: (id) => request(`/tickets/${id}`),
  events: (id) => request(`/tickets/${id}/events`),
  triage: (id) => request(`/tickets/${id}/triage`, { method: 'POST' }),
  editDraft: (id, draftReply) =>
    request(`/tickets/${id}/draft`, {
      method: 'PATCH',
      body: JSON.stringify({ draft_reply: draftReply }),
    }),
  approve: (id) => request(`/tickets/${id}/approve`, { method: 'POST' }),
  reject: (id, reason) =>
    request(`/tickets/${id}/reject`, {
      method: 'POST',
      body: JSON.stringify({ reason: reason || null }),
    }),
  updateStatus: (id, status) =>
    request(`/tickets/${id}`, {
      method: 'PATCH',
      body: JSON.stringify({ status }),
    }),
  knowledge: (params) => request(`/knowledge${query(params)}`),
  addKnowledge: (payload) =>
    request('/knowledge', { method: 'POST', body: JSON.stringify(payload) }),
  importKnowledgeFile: (formData) =>
    request('/knowledge/import/file', { method: 'POST', body: formData }),
  importKnowledgeLink: (payload) =>
    request('/knowledge/import/link', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  approveKnowledge: (id) => request(`/knowledge/${id}/approve`, { method: 'POST' }),
  rejectKnowledge: (id) => request(`/knowledge/${id}/reject`, { method: 'POST' }),
  deleteKnowledge: (id) => request(`/knowledge/${id}`, { method: 'DELETE' }),
}
