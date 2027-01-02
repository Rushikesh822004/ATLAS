import { describe, it, expect, vi } from 'vitest'
import React from 'react'
import { MemoryRouter } from 'react-router-dom'
import { renderToStaticMarkup } from 'react-dom/server'
import { ATLAS_GLOSSARY, TermTooltip } from '../components/common/TermTooltip'
import { ModuleGuide } from '../components/common/ModuleGuide'
import {
  formatHealthError,
  formatLoginError,
  isLoginDisabled,
  isTransientConnectionError,
  LoginPage,
  runStartupHealthCheck,
} from '../pages/LoginPage'
import {
  AUTH_LOGIN_TIMEOUT_MS,
  client,
  DEFAULT_API_TIMEOUT_MS,
  STARTUP_HEALTH_TIMEOUT_MS,
} from '../services/api'
import { getVisibleNavItems } from '../layouts/MainLayout'
import { computeTopologicalLayout } from '../components/graph/DependencyGraphView'
import { formatSecurityRulePort } from '../pages/SecurityPage'
import type { GraphNode } from '../types'
import {
  changeStatusConfig,
  experimentStatusConfig,
  formatLocalDateTime,
  getApiErrorMessage,
  severityBadgeClass,
  severityColor,
} from '../utils'

describe('ATLAS Frontend Utilities & Glossary Components', () => {
  it('renders plain-English TermTooltip labels and aria descriptions cleanly', () => {
    const html = renderToStaticMarkup(
      React.createElement(TermTooltip, { term: 'SPOF', label: 'Single Point of Failure' })
    )
    expect(html).toContain('Single Point of Failure')
    expect(html).toContain('aria-label="Explain SPOF"')
    expect(ATLAS_GLOSSARY.SPOF.simple.length).toBeGreaterThan(20)
    expect(ATLAS_GLOSSARY['Blast Radius'].simple).toContain('resources')
  })

  it('maps severity levels consistently to CSS classes and chart hex colors', () => {
    expect(severityBadgeClass('critical')).toBe('badge-critical')
    expect(severityBadgeClass('high')).toBe('badge-high')
    expect(severityBadgeClass('medium')).toBe('badge-medium')
    expect(severityBadgeClass('low')).toBe('badge-low')
    expect(severityBadgeClass('info')).toBe('badge-info')

    expect(severityColor('critical')).toBe('#ef4444')
    expect(severityColor('high')).toBe('#f97316')
    expect(severityColor('info')).toBe('#6b7280')
  })

  it('formats local datetimes and handles null/invalid inputs gracefully', () => {
    expect(formatLocalDateTime(null)).toBe('Unknown')
    expect(formatLocalDateTime('not-a-date')).toBe('Unknown')
    const formatted = formatLocalDateTime('2026-06-15T10:30:00Z')
    expect(formatted).toContain('2026')
    expect(formatted).toContain('Jun')
  })

  it('maps change and experiment statuses consistently', () => {
    expect(changeStatusConfig('approved').label).toBe('Approved')
    expect(changeStatusConfig('rejected').label).toBe('Rejected')
    expect(changeStatusConfig('pending').label).toBe('Pending')
    expect(experimentStatusConfig('completed').label).toBe('Completed')
  })

  it('renders ModuleGuide with What, Why, How and exact data basis badge', () => {
    const html = renderToStaticMarkup(
      React.createElement(ModuleGuide, {
        moduleLabel: 'Module 08 · Cost',
        basis: 'static_estimate',
        what: 'Estimates cost deltas.',
        why: 'Avoids billing spikes.',
        how: 'Pick a region.',
      })
    )
    expect(html).toContain('Module 08 · Cost')
    expect(html).toContain('STATIC CATALOG ESTIMATE (NOT LIVE BILLING)')
    expect(html).toContain('What it does')
    expect(html).toContain('Why it matters')
    expect(html).toContain('How to use it')
  })

  it('distinguishes login errors cleanly without hardcoded port 8080 messages', () => {
    expect(
      formatLoginError({ response: { status: 401, data: { detail: 'Incorrect email or password' } } })
    ).toBe('Incorrect email or password')
    expect(formatLoginError({ response: { status: 401, data: {} } })).toBe(
      'Invalid email or password.'
    )
    expect(
      formatLoginError({
        response: { status: 422, data: { detail: [{ msg: 'value is not a valid email address' }] } },
      })
    ).toBe('value is not a valid email address')
    expect(formatLoginError({ code: 'ECONNABORTED', message: 'timeout of 65000ms exceeded' })).toContain(
      'timed out'
    )
    expect(formatLoginError({ response: { status: 502, data: '' } })).toContain('waking up')
    expect(formatLoginError({ response: { status: 503, data: '' } })).toContain('HTTP 503')
    expect(formatLoginError({ response: { status: 500, data: '' } })).toContain('server error')
    expect(formatLoginError(new Error('Network Error'))).not.toContain('port 8080')
    expect(formatLoginError({ response: { status: 400, data: {} } })).toBe(
      'Login failed. Check your credentials.'
    )
  })

  it('renders login page immediately without blocking Sign In during background health checks', async () => {
    expect(DEFAULT_API_TIMEOUT_MS).toBe(30000)
    expect(client.defaults.timeout).toBe(30000)
    expect(STARTUP_HEALTH_TIMEOUT_MS).toBe(65000)
    expect(AUTH_LOGIN_TIMEOUT_MS).toBe(65000)

    // Only disables Sign In while an auth request is actively in flight
    expect(isLoginDisabled(false)).toBe(false)
    expect(isLoginDisabled(true)).toBe(true)

    expect(isTransientConnectionError({ code: 'ECONNABORTED' })).toBe(true)
    expect(isTransientConnectionError({ response: { status: 503 } })).toBe(true)
    expect(isTransientConnectionError({ response: { status: 401 } })).toBe(false)

    // Checking state shows subtle indicator while keeping form inputs and Sign In interactive
    const checkingHtml = renderToStaticMarkup(
      React.createElement(
        MemoryRouter,
        null,
        React.createElement(LoginPage, { initialBackendStatus: 'checking', skipAutoHealthCheck: true })
      )
    )
    expect(checkingHtml).toContain('Connecting...')
    expect(checkingHtml).not.toContain('Starting ATLAS backend...')
    expect(checkingHtml).toContain('Sign In')
    expect(checkingHtml).not.toContain('disabled=""')

    // Healthy backend displays subtle online indicator
    const healthyHtml = renderToStaticMarkup(
      React.createElement(
        MemoryRouter,
        null,
        React.createElement(LoginPage, { initialBackendStatus: 'healthy', skipAutoHealthCheck: true })
      )
    )
    expect(healthyHtml).toContain('Service online')
    expect(healthyHtml).not.toContain('disabled=""')

    // Unhealthy background health check shows compact retry control without blocking form submission
    const timeoutErrMsg = formatHealthError({ code: 'ECONNABORTED', message: 'timeout of 65000ms exceeded' })
    expect(timeoutErrMsg).toContain('timed out')
    expect(timeoutErrMsg).not.toContain('port 8080')
    const unhealthyHtml = renderToStaticMarkup(
      React.createElement(
        MemoryRouter,
        null,
        React.createElement(LoginPage, {
          initialBackendStatus: 'unhealthy',
          initialHealthError: timeoutErrMsg,
          skipAutoHealthCheck: true,
        })
      )
    )
    expect(unhealthyHtml).toContain('Retry check')
    expect(unhealthyHtml).not.toContain('disabled=""')

    // Retry transition: first call times out, second call returns healthy
    const mockHealthCheck = vi
      .fn()
      .mockRejectedValueOnce({ code: 'ECONNABORTED', message: 'timeout of 65000ms exceeded' })
      .mockResolvedValueOnce({ status: 'healthy' })
    const firstAttempt = await runStartupHealthCheck(mockHealthCheck)
    expect(firstAttempt.ok).toBe(false)
    if (!firstAttempt.ok) {
      expect(firstAttempt.error).toContain('timed out')
    }
    const retryAttempt = await runStartupHealthCheck(mockHealthCheck)
    expect(retryAttempt).toEqual({ ok: true })
    expect(mockHealthCheck).toHaveBeenCalledTimes(2)
    expect(mockHealthCheck).toHaveBeenCalledWith({
      timeout: STARTUP_HEALTH_TIMEOUT_MS,
      signal: undefined,
    })
  })

  it('filters Admin-only navigation items properly in getVisibleNavItems', () => {
    const adminPaths = getVisibleNavItems('admin').map((i) => i.to)
    const engineerPaths = getVisibleNavItems('engineer').map((i) => i.to)

    expect(adminPaths).toContain('/settings')
    expect(adminPaths).toContain('/dashboard')
    expect(adminPaths).toContain('/governance')

    expect(engineerPaths).not.toContain('/settings')
    expect(engineerPaths).toContain('/dashboard')
    expect(engineerPaths).toContain('/changes')
    expect(engineerPaths).toContain('/governance')
  })

  it('positions VPC at top tier, Subnets below VPC, and isolates standalone IAM roles on the right', () => {
    const mk = (id: string, type: string, category = 'network'): GraphNode => ({
      id,
      type,
      category,
      action: 'no-op',
      is_critical: type === 'aws_vpc' || type === 'aws_subnet',
      is_destructive: false,
      is_spof: type === 'aws_vpc',
    })
    const nodes: GraphNode[] = [
      mk('aws_vpc.main', 'aws_vpc'),
      mk('aws_subnet.sub-a', 'aws_subnet'),
      mk('aws_subnet.sub-b', 'aws_subnet'),
      mk('aws_route_table.rtb-1', 'aws_route_table'),
      mk('aws_iam_role.role-1', 'aws_iam_role', 'security'),
      mk('aws_iam_role.role-2', 'aws_iam_role', 'security'),
    ]
    const edges = [
      { source: 'aws_subnet.sub-a', target: 'aws_vpc.main' },
      { source: 'aws_subnet.sub-b', target: 'aws_vpc.main' },
      { source: 'aws_route_table.rtb-1', target: 'aws_vpc.main' },
    ]
    const { positions, standaloneRoleIds } = computeTopologicalLayout(nodes, edges)

    expect(standaloneRoleIds.has('aws_iam_role.role-1')).toBe(true)
    expect(standaloneRoleIds.has('aws_iam_role.role-2')).toBe(true)
    expect(standaloneRoleIds.has('aws_vpc.main')).toBe(false)

    // VPC sits strictly above Subnets and Route Table
    expect(positions['aws_vpc.main'].y).toBeLessThan(positions['aws_subnet.sub-a'].y)
    expect(positions['aws_vpc.main'].y).toBeLessThan(positions['aws_route_table.rtb-1'].y)

    // Standalone IAM roles sit to the right of all VPC infrastructure nodes
    const maxInfraX = Math.max(
      positions['aws_vpc.main'].x,
      positions['aws_subnet.sub-a'].x,
      positions['aws_subnet.sub-b'].x,
      positions['aws_route_table.rtb-1'].x
    )
    expect(positions['aws_iam_role.role-1'].x).toBeGreaterThan(maxInfraX)
  })

  it('preserves port 0 and port ranges in formatSecurityRulePort', () => {
    expect(formatSecurityRulePort({ rule: { from_port: 0, to_port: 0 } })).toBe('port 0')
    expect(formatSecurityRulePort({ rule: { from_port: 0, to_port: 65535 } })).toBe('port 0-65535')
    expect(formatSecurityRulePort({ port: 0 })).toBe('0')
    expect(formatSecurityRulePort({ rule: {} })).toBeNull()
  })

  it('extracts API error messages cleanly for frontend error states', () => {
    expect(getApiErrorMessage({ response: { data: { detail: 'Role requires Admin' } } }, 'Fallback')).toBe(
      'Role requires Admin'
    )
    expect(getApiErrorMessage({ response: { data: { detail: [{ msg: 'Invalid ARN format' }] } } }, 'Fallback')).toBe(
      'Invalid ARN format'
    )
    expect(getApiErrorMessage(new Error('Network timeout'), 'Fallback')).toBe('Network timeout')
    expect(getApiErrorMessage(null, 'Fallback message')).toBe('Fallback message')
  })
})

