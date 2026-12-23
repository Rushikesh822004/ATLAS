import { describe, it, expect, beforeEach, vi } from 'vitest'
import { AxiosError, AxiosHeaders, type InternalAxiosRequestConfig } from 'axios'
import {
  ACCESS_TOKEN_KEY,
  AUTH_STORE_KEY,
  REFRESH_TOKEN_KEY,
  authApi,
  client,
  setStoredTokens,
} from '../services/api'
import { useAuthStore } from '../app/store'

function createMemoryStorage() {
  const store = new Map<string, string>()
  return {
    getItem: (key: string) => (store.has(key) ? store.get(key)! : null),
    setItem: (key: string, value: string) => {
      store.set(key, String(value))
    },
    removeItem: (key: string) => {
      store.delete(key)
    },
    clear: () => store.clear(),
  }
}

function make401Error(config: InternalAxiosRequestConfig) {
  return new AxiosError(
    'Unauthorized',
    'ERR_BAD_REQUEST',
    config,
    undefined,
    {
      status: 401,
      statusText: 'Unauthorized',
      headers: {},
      config,
      data: { detail: 'Unauthorized' },
    }
  )
}

describe('Phase 5C: Frontend Authentication & Token Lifecycle', () => {
  beforeEach(() => {
    vi.restoreAllMocks()
    vi.stubGlobal('localStorage', createMemoryStorage())
    vi.stubGlobal('window', {
      location: { pathname: '/dashboard', href: 'http://localhost:3000/dashboard' },
    })
    useAuthStore.setState({
      user: null,
      accessToken: null,
      refreshToken: null,
      isAuthenticated: false,
      isLoading: false,
    })
  })

  it('calls backend POST /auth/logout with refresh token and clears all storage', async () => {
    setStoredTokens('acc-1', 'ref-1')
    localStorage.setItem(AUTH_STORE_KEY, JSON.stringify({ state: { isAuthenticated: true }, version: 0 }))
    useAuthStore.setState({
      user: { id: 'u1', email: 'a@atlas.local', full_name: 'Admin', role: 'admin', is_active: true, created_at: '2026-01-01', last_login_at: null },
      accessToken: 'acc-1',
      refreshToken: 'ref-1',
      isAuthenticated: true,
    })

    const logoutSpy = vi.spyOn(authApi, 'logout').mockResolvedValue({ message: 'ok' })

    await useAuthStore.getState().logout()

    expect(logoutSpy).toHaveBeenCalledTimes(1)
    expect(logoutSpy).toHaveBeenCalledWith('ref-1')
    expect(localStorage.getItem(ACCESS_TOKEN_KEY)).toBeNull()
    expect(localStorage.getItem(REFRESH_TOKEN_KEY)).toBeNull()
    expect(localStorage.getItem(AUTH_STORE_KEY)).toBeNull()
    expect(useAuthStore.getState().isAuthenticated).toBe(false)
    expect(useAuthStore.getState().user).toBeNull()
  })

  it('completes local logout and clears tokens even if backend is offline', async () => {
    setStoredTokens('acc-2', 'ref-2')
    localStorage.setItem(AUTH_STORE_KEY, JSON.stringify({ state: { isAuthenticated: true }, version: 0 }))
    useAuthStore.setState({ accessToken: 'acc-2', refreshToken: 'ref-2', isAuthenticated: true })

    vi.spyOn(authApi, 'logout').mockRejectedValue(new Error('Network Error'))

    await useAuthStore.getState().logout()

    expect(localStorage.getItem(ACCESS_TOKEN_KEY)).toBeNull()
    expect(localStorage.getItem(REFRESH_TOKEN_KEY)).toBeNull()
    expect(localStorage.getItem(AUTH_STORE_KEY)).toBeNull()
    expect(useAuthStore.getState().isAuthenticated).toBe(false)

    // Subsequent loadUser does not restore stale state
    const meSpy = vi.spyOn(authApi, 'me')
    await useAuthStore.getState().loadUser()
    expect(meSpy).not.toHaveBeenCalled()
  })

  it('refreshes access token on 401 and retries original request once', async () => {
    setStoredTokens('expired-acc', 'valid-ref')
    useAuthStore.setState({ accessToken: 'expired-acc', refreshToken: 'valid-ref', isAuthenticated: true })

    const refreshSpy = vi.spyOn(authApi, 'refresh').mockResolvedValue({
      access_token: 'new-acc',
      refresh_token: 'new-ref',
      token_type: 'bearer',
      expires_in: 3600,
    })

    let calls = 0
    client.defaults.adapter = async (config) => {
      calls += 1
      if (calls === 1) {
        throw make401Error(config)
      }
      return {
        data: { ok: true },
        status: 200,
        statusText: 'OK',
        headers: {},
        config,
      }
    }

    const res = await client.get('/changes/')
    expect(res.data).toEqual({ ok: true })
    expect(refreshSpy).toHaveBeenCalledTimes(1)
    expect(refreshSpy).toHaveBeenCalledWith('valid-ref')
    expect(localStorage.getItem(ACCESS_TOKEN_KEY)).toBe('new-acc')
    expect(localStorage.getItem(REFRESH_TOKEN_KEY)).toBe('new-ref')
    expect(useAuthStore.getState().accessToken).toBe('new-acc')
    expect(useAuthStore.getState().refreshToken).toBe('new-ref')
  })

  it('coalesces simultaneous 401 responses into a single refresh request', async () => {
    setStoredTokens('expired-acc', 'valid-ref')

    let resolveRefresh!: (v: { access_token: string; refresh_token: string; token_type: string; expires_in: number }) => void
    const refreshSpy = vi.spyOn(authApi, 'refresh').mockImplementation(
      () =>
        new Promise((resolve) => {
          resolveRefresh = resolve
        })
    )

    client.defaults.adapter = async (config) => {
      if (config.headers?.Authorization === 'Bearer fresh-acc') {
        return { data: { url: config.url }, status: 200, statusText: 'OK', headers: {}, config }
      }
      throw make401Error(config)
    }

    const req1 = client.get('/dashboard/stats')
    const req2 = client.get('/changes/')
    const req3 = client.get('/passports/')

    await new Promise((r) => setTimeout(r, 10))
    expect(refreshSpy).toHaveBeenCalledTimes(1)

    resolveRefresh({
      access_token: 'fresh-acc',
      refresh_token: 'fresh-ref',
      token_type: 'bearer',
      expires_in: 3600,
    })

    const [r1, r2, r3] = await Promise.all([req1, req2, req3])
    expect(r1.data.url).toBe('/dashboard/stats')
    expect(r2.data.url).toBe('/changes/')
    expect(r3.data.url).toBe('/passports/')
    expect(refreshSpy).toHaveBeenCalledTimes(1)
  })

  it('clears all auth state and redirects when refresh fails without infinite retry loops', async () => {
    setStoredTokens('expired-acc', 'revoked-ref')
    localStorage.setItem(AUTH_STORE_KEY, JSON.stringify({ state: { isAuthenticated: true }, version: 0 }))
    useAuthStore.setState({ accessToken: 'expired-acc', refreshToken: 'revoked-ref', isAuthenticated: true })

    const refreshSpy = vi.spyOn(authApi, 'refresh').mockRejectedValue(
      make401Error({ headers: new AxiosHeaders(), url: '/auth/refresh' })
    )

    let adapterHits = 0
    client.defaults.adapter = async (config) => {
      adapterHits += 1
      throw make401Error(config)
    }

    await expect(client.get('/changes/')).rejects.toBeDefined()
    expect(refreshSpy).toHaveBeenCalledTimes(1)
    expect(adapterHits).toBe(1)
    expect(localStorage.getItem(ACCESS_TOKEN_KEY)).toBeNull()
    expect(localStorage.getItem(REFRESH_TOKEN_KEY)).toBeNull()
    expect(localStorage.getItem(AUTH_STORE_KEY)).toBeNull()
    expect(useAuthStore.getState().isAuthenticated).toBe(false)
    expect(window.location.href).toBe('/login')
  })

  it('never recursively triggers refresh when /auth/refresh itself returns 401 and stops repeated 401 loops', async () => {
    setStoredTokens('acc', 'bad-ref')

    let adapterCalls = 0
    client.defaults.adapter = async (config) => {
      adapterCalls += 1
      throw make401Error(config)
    }

    const refreshSpy = vi.spyOn(authApi, 'refresh')
    await expect(client.post('/auth/refresh', { refresh_token: 'bad-ref' })).rejects.toBeDefined()
    expect(adapterCalls).toBe(1)
    expect(refreshSpy).toHaveBeenCalledTimes(0)

    // Even if refresh succeeds, a second 401 on the retried request must not loop
    refreshSpy.mockResolvedValue({
      access_token: 'acc-2',
      refresh_token: 'ref-2',
      token_type: 'bearer',
      expires_in: 3600,
    })
    setStoredTokens('acc', 'valid-ref')
    adapterCalls = 0
    await expect(client.get('/changes/')).rejects.toBeDefined()
    expect(adapterCalls).toBe(2) // 1st attempt + 1 retry only
    expect(refreshSpy).toHaveBeenCalledTimes(1)
    expect(localStorage.getItem(ACCESS_TOKEN_KEY)).toBeNull()
  })
})
