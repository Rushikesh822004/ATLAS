import { describe, it, expect } from 'vitest'
import React from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { ATLAS_GLOSSARY, TermTooltip } from '../components/common/TermTooltip'
import { ModuleGuide } from '../components/common/ModuleGuide'
import {
  changeStatusConfig,
  experimentStatusConfig,
  formatLocalDateTime,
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
})

