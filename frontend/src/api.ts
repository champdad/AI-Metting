import { useEffect, useState } from 'react'

export const base = '/api/v1'
export async function request<T>(route: string, method = 'GET', payload?: unknown, signal?: AbortSignal): Promise<T> {
  const form = payload instanceof FormData
  const response = await fetch(base + route, {
    method, signal,
    headers: payload && !form ? { 'Content-Type': 'application/json' } : undefined,
    body: payload ? form ? payload : JSON.stringify(payload) : undefined,
  })
  if (!response.ok) {
    if (response.status === 401 && !route.startsWith('/auth/')) window.dispatchEvent(new Event('meeting-session-expired'))
    const error = await response.json().catch(() => ({}))
    const detail = error.detail
    throw new Error(typeof detail === 'string' ? detail : Array.isArray(detail)
      ? detail.map(item => item.loc.slice(1).join('.') + ' — ' + item.msg).join(' · ')
      : 'Le service est indisponible. Réessayez dans un instant.')
  }
  return response.status === 204 ? undefined as T : response.json()
}

export function useResource<T>(route: string) {
  const [revision, setRevision] = useState(0)
  const [result, setResult] = useState<{ route: string; revision: number; data?: T; error?: string }>()

  useEffect(() => {
    const controller = new AbortController()
    request<T>(route, 'GET', undefined, controller.signal)
      .then(data => setResult({ route, revision, data }))
      .catch((failure: Error) => {
        if (!controller.signal.aborted) setResult({ route, revision, error: failure.message })
      })
    return () => controller.abort()
  }, [route, revision])

  const current = result?.route === route && result.revision === revision ? result : undefined
  return { data: current?.data, error: current?.error, reload: () => setRevision(value => value + 1) }
}
