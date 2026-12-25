import { useCallback, useEffect, useState } from 'react'

export async function api<T>(path: string, body?: unknown): Promise<T> {
  const response = await fetch(`/api/${path}`, body === undefined ? {} : {
    method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify(body),
  })
  const data = await response.json().catch(() => null)
  if (!response.ok) throw new Error(data?.error ?? 'The help desk server is not answering')
  return data as T
}

/** Loads data, refreshes it on a timer, and keeps the last good data on screen if a refresh fails. */
export function useData<T>(path: string, everySeconds = 15) {
  const [data, setData] = useState<T | null>(null)
  const [error, setError] = useState<string | null>(null)
  const reload = useCallback(async () => {
    try { setData(await api<T>(path)); setError(null) } catch (e) { setError((e as Error).message) }
  }, [path])
  useEffect(() => {
    void reload()
    const timer = setInterval(reload, everySeconds * 1000)
    return () => clearInterval(timer)
  }, [reload, everySeconds])
  return { data, error, reload }
}

/** Runs one action at a time and keeps its error message for the screen. */
export function useAction() {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const run = async (work: () => Promise<unknown>) => {
    setBusy(true); setError(null)
    try { await work() } catch (e) { setError((e as Error).message) } finally { setBusy(false) }
  }
  return { busy, error, run }
}
