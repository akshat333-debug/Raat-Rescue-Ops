const BASE = import.meta.env.VITE_API_URL // set in web/.env.local (ApiUrl output of backend/deploy.sh)

export async function api(path, { method = 'GET', body } = {}) {
  if (!BASE) throw new Error('VITE_API_URL not set: copy ApiUrl from backend/deploy.sh into web/.env.local')
  const r = await fetch(BASE + path, {
    method,
    headers: { 'content-type': 'application/json' },
    body: body && JSON.stringify(body),
  })
  const data = await r.json()
  if (!r.ok) throw new Error(data.error || r.statusText)
  return data
}
