const API_BASE = (import.meta.env.VITE_API_URL || '/api').replace(/\/$/, '')

export async function request(path, options = {}) {
  const { body, headers = {}, ...rest } = options
  const isForm = typeof FormData !== 'undefined' && body instanceof FormData
  const response = await fetch(`${API_BASE}${path}`, {
    ...rest,
    headers: {
      ...(body && !isForm ? { 'Content-Type': 'application/json' } : {}),
      ...headers,
    },
    body: body && !isForm ? JSON.stringify(body) : body,
  })
  if (!response.ok) {
    let message = `Request failed (${response.status})`
    try {
      const payload = await response.json()
      message = payload.detail || payload.message || message
    } catch { /* keep the status message */ }
    throw new Error(message)
  }
  if (response.status === 204) return null
  const contentType = response.headers.get('content-type') || ''
  if (contentType.includes('application/pdf')) return { blob: await response.blob(), headers: response.headers }
  if (contentType.includes('application/json')) return response.json()
  return response.text()
}

export const get = (path, options) => request(path, options)
export const post = (path, body) => request(path, { method: 'POST', body })
export const remove = (path) => request(path, { method: 'DELETE' })
