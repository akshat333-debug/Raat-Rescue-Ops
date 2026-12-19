import { signOut, token } from './auth'

const BASE = import.meta.env.VITE_API_URL // set in web/.env.local (ApiUrl output of backend/deploy.sh)

export async function api(path, { method = 'GET', body } = {}) {
  if (!BASE) throw new Error('VITE_API_URL not set: copy ApiUrl from backend/deploy.sh into web/.env.local')
  const r = await fetch(BASE + path, {
    method,
    headers: { 'content-type': 'application/json', ...(token() && { authorization: `Bearer ${token()}` }) },
    body: body && JSON.stringify(body),
  })
  if (r.status === 401 && token()) {  // login expired: drop it and show the sign-in screen
    signOut()
    location.reload()
  }
  const data = await r.json().catch(() => ({}))
  if (!r.ok) throw Object.assign(new Error(data.error || r.statusText), { status: r.status })
  return data
}

// Photo or voice note straight to S3 through a short-lived presigned POST; returns the object key.
export async function upload(kind, blob) {
  const type = blob.type.split(';')[0]
  const p = await api('/uploads', { method: 'POST', body: { kind, content_type: type } })
  const form = new FormData()
  Object.entries(p.fields).forEach(([k, v]) => form.append(k, v))
  form.append('file', blob)
  const r = await fetch(p.url, { method: 'POST', body: form })
  if (!r.ok) throw Object.assign(new Error(`${kind} upload failed (${r.status})`), { status: r.status })
  return p.key
}
