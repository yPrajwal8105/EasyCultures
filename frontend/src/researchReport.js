export function cleanTitle(title) {
  return (title || 'Untitled paper')
    .replace(/&lt;/gi, '<')
    .replace(/&gt;/gi, '>')
    .replace(/&amp;/gi, '&')
    .replace(/<[^>]*>/g, '')
}

export function topFiveRelevantPapers(papers = []) {
  return papers.slice(0, 5)
}

export function buildConsolidatedMarkdown(result) {
  const a = result.analysis || {}
  const papersById = new Map((result.results || []).map((p) => [p.id, p]))
  const qCtx = result.query_context || {}
  const sel = result.selection_summary || {}

  const formatCiteLines = (citations = []) =>
    citations.map((c) => {
      const p = papersById.get(c.paper_id)
      const link = p?.url || p?.record_url || ''
      return `> "${c.quote}" (${p?.title || c.paper_id}${c.section ? ` · ${c.section}` : ''}${link ? ` · ${link}` : ''})`
    }).join('\n')

  const top5Md = topFiveRelevantPapers(result.results).map((p, idx) => [
    `### ${idx + 1}. ${cleanTitle(p.title)}`,
    `- **Authors:** ${p.authors || 'Not indexed'} (${p.year || 'n.d.'})`,
    `- **Journal:** ${p.journal || 'Not indexed'} · **DOI:** ${p.doi || 'Not indexed'}`,
    `- **Original URL:** ${p.url || p.record_url || 'Unavailable'}`,
    `- **Scientific plant studied:** ${p.scientific_plant_studied || 'Not specified'} (${p.species_match || ''})`,
    `- **Explant used:** ${p.explant_used || 'Not stated'} · **Relevant stage:** ${p.relevant_stage || 'General'}`,
    `- **Methodology availability:** ${p.methodology_availability || 'Abstract only'}`,
    `- **Why selected:** ${p.why_selected || ''}`,
    `- **Relevant findings:** ${p.relevant_findings || ''}`,
  ].join('\n')).join('\n\n')

  const hormoneRowsMd = (result.hormone_comparison || []).map((r) =>
    `| #${r.paper_rank || '-'} | ${r.species || '-'} | ${r.cultivar || '-'} | ${r.explant || '-'} | ${r.stage || '-'} | ${r.basal_medium || '-'} | ${r.hormone || '-'} | ${r.concentration || '-'} (${r.combination || '-'}) | ${r.outcome || '-'} |`
  ).join('\n')

  const proto = a.protocol || {}
  const tableRowsMd = (proto.consolidated_table || []).map((row) =>
    `| ${row.stage} | ${row.recommended_medium} | ${row.hormones_and_concentrations} | ${row.conditions} | ${row.supporting_paper} |`
  ).join('\n')

  const cpa = a.cross_paper_analysis || {}
  const cs = a.commercial_strategy || {}
  const vp = a.validation_plan || {}
  const rg = a.research_gaps || {}

  return [
    `# Commercial Micropropagation Research Report: ${result.plant.species}`,
    '',
    `## 1. Research Overview`,
    `- **Scientific plant:** ${qCtx.scientific_name || result.plant.species}`,
    `- **Common name:** ${qCtx.common_name || 'Not specified'}`,
    `- **Cultivar / Variety:** ${qCtx.variety || 'Not specified'}`,
    `- **Explant:** ${qCtx.explant || 'Not specified'}`,
    `- **Stage:** ${result.plant.stage}`,
    `- **Research objective:** ${result.plant.objective || 'Complete commercially viable micropropagation protocol'}`,
    `- **Literature coverage:** ${sel.total_candidates_retrieved ?? result.count} candidates retrieved -> Top ${result.count} selected (${sel.exact_species_count ?? result.count} direct species, ${sel.related_species_count ?? 0} related genus)`,
    `- **Generated:** ${new Date().toLocaleString()}`,
    '',
    `> Safeguard notice: ${result.reference_note}`,
    '',
    `## 2. Cross-Paper Scientific Analysis`,
    '',
    a.summary || a.message,
    '',
    formatCiteLines(a.summary_citations || []),
    '',
    cpa.hormone_comparison_reasoning ? `### Hormone & Condition Reconciliation\n${cpa.hormone_comparison_reasoning}` : '',
    cpa.comparability_assessment ? `### Study Comparability\n${cpa.comparability_assessment}` : '',
    '',
    `## 3. Hormone Concentration Comparison`,
    '',
    '| Paper | Species | Cultivar | Explant | Stage | Basal Medium | Hormone | Concentration | Outcome |',
    '|---|---|---|---|---|---|---|---|---|',
    hormoneRowsMd || '| — | — | — | — | — | — | — | — | — |',
    '',
    `## 4. Recommended Micropropagation Protocol`,
    '',
    '| Stage | Recommended Medium | Hormones & Concentrations | Conditions | Supporting Paper |',
    '|---|---|---|---|---|',
    tableRowsMd || '| Initiation / Multiplication / Rooting / Acclimatization | Not established by retrieved evidence | Not established by retrieved evidence | Not established by retrieved evidence | — |',
    '',
    `## 5. Commercial Production Strategy`,
    '',
    cs.multiplication_efficiency_analysis || '',
    cs.labor_and_cost_drivers || '',
    cs.temporary_immersion_and_automation ? `**TIS / Automation:** ${cs.temporary_immersion_and_automation}` : '',
    cs.theoretical_output_estimate ? `**Theoretical Output Estimate:** ${cs.theoretical_output_estimate}` : '',
    cs.output_assumptions_and_disclaimer ? `> ${cs.output_assumptions_and_disclaimer}` : '',
    '',
    `## 6. Experimental Validation Plan`,
    '',
    vp.priority_sequence || '',
    ...(vp.experiments || []).map((ex) => `- **${ex.title}** (${ex.factor_tested}): Compare ${(ex.treatments_to_compare || []).join(', ')} vs Control (${ex.control_treatment}). Outcomes: ${(ex.measurable_outcomes || []).join(', ')}.`),
    '',
    `## 7. Research Gaps and Limitations`,
    '',
    ...(rg.missing_parameters || []).map((g) => `- Missing parameter: ${g}`),
    ...(rg.conflicting_findings || []).map((g) => `- Conflict: ${g}`),
    ...(rg.cultivar_and_scale_gaps || []).map((g) => `- Cultivar/Scale gap: ${g}`),
    ...(rg.economic_and_reproducibility_limitations || []).map((g) => `- Economic/Reproducibility: ${g}`),
    '',
    `## 8. Top 5 Most Relevant Research Papers`,
    '',
    top5Md || 'No qualifying papers found.',
    '',
    `## 9. References`,
    '',
    ...topFiveRelevantPapers(result.references).map((ref, idx) => `${idx + 1}. ${ref.authors || 'Authors not indexed'} (${ref.year || 'n.d.'}). ${cleanTitle(ref.title)}. ${ref.journal || ''}. ${ref.doi ? `DOI: https://doi.org/${ref.doi}` : ref.url || ref.record_url || ''}`),
  ].filter((line) => line !== undefined).join('\n')
}
