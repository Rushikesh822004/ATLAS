import { describe, it, expect, vi } from 'vitest'
import React from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import {
  CreateTenantUserForm,
  PASSWORD_REQUIREMENTS,
  executeCreateUserSubmission,
  parseCreateUserApiError,
  validateCreateUserInput,
  type CreateUserFieldErrors,
  type CreateUserFormValues,
} from '../pages/SettingsPage'
import { ErrorBoundary } from '../components/common/ErrorBoundary'
import { getApiErrorMessage } from '../utils'
import type { User } from '../types'

function renderForm(
  values: CreateUserFormValues,
  fieldErrors: CreateUserFieldErrors = {},
  formError: string | null = null
) {
  return renderToStaticMarkup(
    React.createElement(CreateTenantUserForm, {
      values,
      fieldErrors,
      formError,
      busy: false,
      onChangeField: () => {},
      onSubmit: () => {},
    })
  )
}

describe('SettingsPage Create Tenant User inline validation & error safety', () => {
  it('normalizes FastAPI HTTP 422 array errors into readable plain strings', () => {
    const fastapi422 = {
      response: {
        status: 422,
        data: {
          detail: [
            {
              type: 'value_error',
              loc: ['body', 'password'],
              msg: 'Value error, Password must include at least one uppercase letter',
              input: 'weakpass1',
            },
          ],
        },
      },
    }

    const msg = getApiErrorMessage(fastapi422, 'Fallback')
    expect(typeof msg).toBe('string')
    expect(msg).toBe('Password must include at least one uppercase letter')

    const parsed = parseCreateUserApiError(fastapi422)
    expect(parsed.fieldErrors.password).toBe('Password must include at least one uppercase letter')
    expect(parsed.formError).toBeNull()
  })

  it('displays password requirements checklist inside the Create Tenant User form', () => {
    const html = renderForm({
      full_name: 'Eng User',
      email: 'eng@atlas.local',
      password: '',
      role: 'engineer',
    })

    expect(html).toContain('data-testid="password-requirements"')
    for (const req of PASSWORD_REQUIREMENTS) {
      expect(html).toContain(req.label)
    }
    expect(html).toContain('Minimum 8 characters')
    expect(html).toContain('At least one uppercase letter')
    expect(html).toContain('At least one lowercase letter')
    expect(html).toContain('At least one digit')
  })

  it('shows password complexity errors directly below the Password field and preserves entered values', async () => {
    const createUser = vi.fn()
    const values: CreateUserFormValues = {
      full_name: 'Jane Engineer',
      email: 'jane@atlas.local',
      password: 'lowercase1',
      role: 'engineer',
    }

    const clientResult = await executeCreateUserSubmission(values, { createUser })
    expect(clientResult.ok).toBe(false)
    expect(clientResult.resetFields).toBe(false)
    expect(clientResult.fieldErrors.password).toContain('at least one uppercase letter')
    expect(createUser).not.toHaveBeenCalled()

    // Also verify backend 422 password array error maps directly below Password field
    const api422Values: CreateUserFormValues = {
      full_name: 'Jane Engineer',
      email: 'jane@atlas.local',
      password: 'ValidPassword1',
      role: 'engineer',
    }
    const api422Create = vi.fn().mockRejectedValue({
      response: {
        status: 422,
        data: {
          detail: [
            {
              type: 'value_error',
              loc: ['body', 'password'],
              msg: 'Value error, Password must include at least one digit',
            },
          ],
        },
      },
    })

    const apiResult = await executeCreateUserSubmission(api422Values, { createUser: api422Create })
    expect(apiResult.ok).toBe(false)
    expect(apiResult.resetFields).toBe(false)
    expect(apiResult.fieldErrors.password).toBe('Password must include at least one digit')

    const html = renderForm(api422Values, apiResult.fieldErrors, apiResult.formError)
    expect(html).not.toContain('[object Object]')
    expect(html).toContain('value="Jane Engineer"')
    expect(html).toContain('value="jane@atlas.local"')
    expect(html).toContain('value="ValidPassword1"')

    const pwInputIdx = html.indexOf('data-testid="input-new-user-password"')
    const pwErrIdx = html.indexOf('data-testid="error-new-user-password"')
    const roleIdx = html.indexOf('data-testid="select-new-user-role"')
    expect(pwInputIdx).toBeGreaterThan(-1)
    expect(pwErrIdx).toBeGreaterThan(pwInputIdx)
    expect(pwErrIdx).toBeLessThan(roleIdx)
    expect(html).toContain('Password must include at least one digit')
  })

  it('shows duplicate email error directly below the Email field and preserves form values', async () => {
    const values: CreateUserFormValues = {
      full_name: 'Existing Engineer',
      email: 'engineer@atlas.local',
      password: 'StrongPassword1',
      role: 'engineer',
    }
    const createUser = vi.fn().mockRejectedValue({
      response: {
        status: 409,
        data: { detail: 'Email already registered' },
      },
    })

    const result = await executeCreateUserSubmission(values, { createUser })
    expect(result.ok).toBe(false)
    expect(result.resetFields).toBe(false)
    expect(result.fieldErrors.email).toBe('Email already registered')
    expect(result.formError).toBeNull()

    const html = renderForm(values, result.fieldErrors, result.formError)
    expect(html).toContain('value="Existing Engineer"')
    expect(html).toContain('value="engineer@atlas.local"')

    const emailInputIdx = html.indexOf('data-testid="input-new-user-email"')
    const emailErrIdx = html.indexOf('data-testid="error-new-user-email"')
    const pwInputIdx = html.indexOf('data-testid="input-new-user-password"')
    expect(emailErrIdx).toBeGreaterThan(emailInputIdx)
    expect(emailErrIdx).toBeLessThan(pwInputIdx)
    expect(html).toContain('Email already registered')
  })

  it('shows missing name error directly below the Full Name field', async () => {
    const values: CreateUserFormValues = {
      full_name: '   ',
      email: 'new.eng@atlas.local',
      password: 'StrongPassword1',
      role: 'engineer',
    }

    const clientErrors = validateCreateUserInput(values)
    expect(clientErrors.full_name).toBe('Full name is required.')

    const html = renderForm(values, clientErrors, null)
    const nameInputIdx = html.indexOf('data-testid="input-new-user-name"')
    const nameErrIdx = html.indexOf('data-testid="error-new-user-name"')
    const emailInputIdx = html.indexOf('data-testid="input-new-user-email"')
    expect(nameErrIdx).toBeGreaterThan(nameInputIdx)
    expect(nameErrIdx).toBeLessThan(emailInputIdx)
    expect(html).toContain('Full name is required.')
  })

  it('shows unexpected API errors inside a readable form banner and preserves inputs', async () => {
    const values: CreateUserFormValues = {
      full_name: 'Ops User',
      email: 'ops@atlas.local',
      password: 'StrongPassword1',
      role: 'engineer',
    }
    const createUser = vi.fn().mockRejectedValue({
      response: {
        status: 403,
        data: { detail: 'Insufficient permissions for this action' },
      },
    })

    const result = await executeCreateUserSubmission(values, { createUser })
    expect(result.ok).toBe(false)
    expect(result.resetFields).toBe(false)
    expect(result.formError).toBe('Insufficient permissions for this action')

    const html = renderForm(values, result.fieldErrors, result.formError)
    const formStart = html.indexOf('data-testid="form-create-user"')
    const bannerIdx = html.indexOf('data-testid="create-user-form-error"')
    expect(bannerIdx).toBeGreaterThan(formStart)
    expect(html).toContain('Insufficient permissions for this action')
    expect(html).toContain('value="Ops User"')
    expect(html).toContain('value="ops@atlas.local"')
  })

  it('creates an Engineer cleanly, clears fields, displays a success message, and refreshes the user list', async () => {
    const createdUser: User = {
      id: '00000000-0000-0000-0000-000000000101',
      email: 'new.engineer@atlas.local',
      full_name: 'New Engineer',
      role: 'engineer',
      is_active: true,
      created_at: '2026-12-25T10:00:00Z',
      last_login_at: null,
    }
    const createUser = vi.fn().mockResolvedValue(createdUser)
    const refetchUsers = vi.fn().mockResolvedValue(undefined)

    const result = await executeCreateUserSubmission(
      {
        full_name: '  New Engineer  ',
        email: '  new.engineer@atlas.local  ',
        password: 'StrongPassword1',
        role: 'engineer',
      },
      { createUser, refetchUsers }
    )

    expect(createUser).toHaveBeenCalledWith({
      full_name: 'New Engineer',
      email: 'new.engineer@atlas.local',
      password: 'StrongPassword1',
      role: 'engineer',
    })
    expect(refetchUsers).toHaveBeenCalledTimes(1)
    expect(result.ok).toBe(true)
    expect(result.resetFields).toBe(true)
    expect(result.formError).toBeNull()
    expect(result.fieldErrors).toEqual({})
    expect(result.notice).toBe('Created user new.engineer@atlas.local with role "ENGINEER".')
  })
})

describe('ErrorBoundary fallback recovery', () => {
  it('catches unexpected React rendering errors and renders a recoverable Reload Page screen', () => {
    const derived = ErrorBoundary.getDerivedStateFromError(new Error('Simulated React crash'))
    expect(derived.hasError).toBe(true)
    expect(derived.error?.message).toBe('Simulated React crash')

    const onReload = vi.fn()
    const boundary = new ErrorBoundary({ children: React.createElement('div', null, 'Safe UI'), onReload })
    boundary.state = derived

    const fallbackHtml = renderToStaticMarkup(boundary.render() as React.ReactElement)
    expect(fallbackHtml).toContain('data-testid="error-boundary-fallback"')
    expect(fallbackHtml).toContain('Something went wrong')
    expect(fallbackHtml).toContain('Simulated React crash')
    expect(fallbackHtml).toContain('Reload Page')

    boundary.handleReload()
    expect(onReload).toHaveBeenCalledTimes(1)
  })

  it('renders normal children and validation UI without triggering ErrorBoundary', () => {
    const html = renderToStaticMarkup(
      React.createElement(
        ErrorBoundary,
        null,
        React.createElement(CreateTenantUserForm, {
          values: {
            full_name: '',
            email: 'bad-email',
            password: 'weak',
            role: 'engineer',
          },
          fieldErrors: {
            full_name: 'Full name is required.',
            email: 'Enter a valid email address.',
            password: 'Password must include: at least one uppercase letter.',
          },
          formError: null,
          busy: false,
          onChangeField: () => {},
          onSubmit: () => {},
        })
      )
    )

    expect(html).not.toContain('data-testid="error-boundary-fallback"')
    expect(html).toContain('data-testid="form-create-user"')
    expect(html).toContain('Full name is required.')
    expect(html).toContain('Enter a valid email address.')
  })
})
