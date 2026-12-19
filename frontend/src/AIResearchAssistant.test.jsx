// Runtime validation coverage for answer-first reports and the five-paper cap.
import { describe, expect, it } from 'vitest'
import { buildConsolidatedMarkdown, topFiveRelevantPapers } from './researchReport.js'
import { resolveActiveProjectId } from './researchAssistantState.js'

describe('AI research results', () => {
  const papers = Array.from({ length: 7 }, (_, index) => ({
    id: `paper-${index + 1}`,
    rank: index + 1,
    title: `Research paper ${index + 1}`,
    authors: 'Researcher A',
    year: '2024',
    journal: 'Plant Studies',
    doi: `10.1234/paper-${index + 1}`,
    url: `https://doi.org/10.1234/paper-${index + 1}`,
  }))

  it('keeps only the five highest-ranked papers in their ranked order', () => {
    expect(topFiveRelevantPapers(papers).map((paper) => paper.id)).toEqual([
      'paper-1',
      'paper-2',
      'paper-3',
      'paper-4',
      'paper-5',
    ])
  })

  it('keeps manual plant entry selected instead of falling back to a saved record', () => {
    const editableProjects = [
      { id: 12, species: 'Musa acuminata', approvalStatus: 'DRAFT' },
    ]

    expect(resolveActiveProjectId('', editableProjects)).toBe('')
    expect(resolveActiveProjectId('12', editableProjects)).toBe('12')
    expect(resolveActiveProjectId('removed', editableProjects)).toBe('12')
  })

  it('places the AI answer before the top-five papers and references in the report', () => {
    const report = buildConsolidatedMarkdown({
      plant: { species: 'Musa acuminata', stage: 'COMPLETE' },
      query_context: {},
      selection_summary: {},
      count: 5,
      reference_note: 'Research synthesis only.',
      results: papers,
      references: papers,
      hormone_comparison: [],
      analysis: { summary: 'Cross-study summary and practical guidance.' },
    })

    const answerPosition = report.indexOf('## 2. Cross-Paper Scientific Analysis')
    const papersPosition = report.indexOf('## 8. Top 5 Most Relevant Research Papers')
    const referencesPosition = report.indexOf('## 9. References')

    expect(answerPosition).toBeGreaterThanOrEqual(0)
    expect(answerPosition).toBeLessThan(papersPosition)
    expect(papersPosition).toBeLessThan(referencesPosition)
    expect(report).toContain('Research paper 5')
    expect(report).not.toContain('Research paper 6')
  })
})
