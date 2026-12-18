import { useState } from 'react'
import {
  AlertTriangle, BookOpen, CheckCircle2, Download, ExternalLink,
  FlaskConical, Microscope, Plus, Search, Sparkles, Sprout
} from 'lucide-react'

const ASSISTANT_URL = 'http://localhost:8080/api/research-assistant/analyze'

function cleanTitle(title) {
  return (title || 'Untitled paper')
    .replace(/&lt;/gi, '<')
    .replace(/&gt;/gi, '>')
    .replace(/&amp;/gi, '&')
    .replace(/<[^>]*>/g, '')
}

function authHeaders(auth, headers = {}) {
  if (auth.localDemo) return { ...headers }
  return {
    ...headers,
    Authorization: `Basic ${btoa(`${auth.username}:${auth.password}`)}`,
  }
}

function friendlyError(error) {
  if (error instanceof TypeError && error.message === 'Failed to fetch') {
    return 'Cannot reach the EasyCultures backend at http://localhost:8080. Start the backend, then try again.'
  }
  return error.message
}

function CitationBlock({ citation, papersById }) {
  const paper = papersById.get(citation.paper_id)
  const link = paper?.url || paper?.record_url
  return (
    <blockquote>
      “{citation.quote}”
      <cite>
        {paper ? cleanTitle(paper.title) : citation.paper_id}
        {citation.section ? ` · ${citation.section}` : ''}
        {link && (
          <>
            {' · '}
            <a href={link} target="_blank" rel="noreferrer">Open source</a>
          </>
        )}
      </cite>
    </blockquote>
  )
}

function buildConsolidatedMarkdown(result) {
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

  const top5Md = (result.results || []).map((p, idx) => [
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
    `## 2. Top 5 Most Relevant Research Papers`,
    '',
    top5Md || 'No qualifying papers found.',
    '',
    `## 3. Cross-Paper Scientific Analysis`,
    '',
    a.summary || a.message,
    '',
    formatCiteLines(a.summary_citations || []),
    '',
    cpa.hormone_comparison_reasoning ? `### Hormone & Condition Reconciliation\n${cpa.hormone_comparison_reasoning}` : '',
    cpa.comparability_assessment ? `### Study Comparability\n${cpa.comparability_assessment}` : '',
    '',
    `## 4. Hormone Concentration Comparison`,
    '',
    '| Paper | Species | Cultivar | Explant | Stage | Basal Medium | Hormone | Concentration | Outcome |',
    '|---|---|---|---|---|---|---|---|---|',
    hormoneRowsMd || '| — | — | — | — | — | — | — | — | — |',
    '',
    `## 5. Recommended Micropropagation Protocol`,
    '',
    '| Stage | Recommended Medium | Hormones & Concentrations | Conditions | Supporting Paper |',
    '|---|---|---|---|---|',
    tableRowsMd || '| Initiation / Multiplication / Rooting / Acclimatization | Not established by retrieved evidence | Not established by retrieved evidence | Not established by retrieved evidence | — |',
    '',
    `## 6. Commercial Production Strategy`,
    '',
    cs.multiplication_efficiency_analysis || '',
    cs.labor_and_cost_drivers || '',
    cs.temporary_immersion_and_automation ? `**TIS / Automation:** ${cs.temporary_immersion_and_automation}` : '',
    cs.theoretical_output_estimate ? `**Theoretical Output Estimate:** ${cs.theoretical_output_estimate}` : '',
    cs.output_assumptions_and_disclaimer ? `> ${cs.output_assumptions_and_disclaimer}` : '',
    '',
    `## 7. Experimental Validation Plan`,
    '',
    vp.priority_sequence || '',
    ...(vp.experiments || []).map((ex) => `- **${ex.title}** (${ex.factor_tested}): Compare ${(ex.treatments_to_compare || []).join(', ')} vs Control (${ex.control_treatment}). Outcomes: ${(ex.measurable_outcomes || []).join(', ')}.`),
    '',
    `## 8. Research Gaps and Limitations`,
    '',
    ...(rg.missing_parameters || []).map((g) => `- Missing parameter: ${g}`),
    ...(rg.conflicting_findings || []).map((g) => `- Conflict: ${g}`),
    ...(rg.cultivar_and_scale_gaps || []).map((g) => `- Cultivar/Scale gap: ${g}`),
    ...(rg.economic_and_reproducibility_limitations || []).map((g) => `- Economic/Reproducibility: ${g}`),
    '',
    `## 9. References`,
    '',
    ...(result.references || []).map((ref, idx) => `${idx + 1}. ${ref.authors || 'Authors not indexed'} (${ref.year || 'n.d.'}). ${cleanTitle(ref.title)}. ${ref.journal || ''}. ${ref.doi ? `DOI: https://doi.org/${ref.doi}` : ref.url || ref.record_url || ''}`),
  ].filter((line) => line !== undefined).join('\n')
}

export default function AIResearchAssistant({ auth, projects, onSaveCitation, onSaveEvidence, canSaveCitation }) {
  const firstEditableProject = projects.find((project) => ['DRAFT', 'REJECTED'].includes(project.approvalStatus))
  const [selectedProjectId, setSelectedProjectId] = useState(String(firstEditableProject?.id ?? ''))
  const [form, setForm] = useState(() => ({
    species: firstEditableProject?.species || '',
    common_name: '',
    variety: firstEditableProject?.variety || '',
    explant: firstEditableProject?.explant || '',
    stage: 'COMPLETE',
    objective: firstEditableProject?.objective || '',
  }))
  const [result, setResult] = useState(null)
  const [searching, setSearching] = useState(false)
  const [error, setError] = useState('')
  const [activeProtocolTab, setActiveProtocolTab] = useState('table')

  const editableProjects = canSaveCitation
    ? projects.filter((project) => ['DRAFT', 'REJECTED'].includes(project.approvalStatus))
    : []
  const activeProjectId = editableProjects.some((project) => String(project.id) === selectedProjectId)
    ? selectedProjectId
    : String(editableProjects[0]?.id ?? '')
  const selectedProject = editableProjects.find((project) => String(project.id) === activeProjectId)

  function chooseProject(event) {
    const projectId = event.target.value
    setSelectedProjectId(projectId)
    const project = projects.find((item) => String(item.id) === projectId)
    if (!project) {
      setForm({ species: '', common_name: '', variety: '', explant: '', stage: 'COMPLETE', objective: '' })
      return
    }
    setForm({
      species: project.species || '',
      common_name: '',
      variety: project.variety || '',
      explant: project.explant || '',
      stage: 'COMPLETE',
      objective: project.objective || '',
    })
  }

  function updateField(event) {
    setForm((current) => ({ ...current, [event.target.name]: event.target.value }))
  }

  async function searchScientificLiterature(event) {
    event.preventDefault()
    setSearching(true)
    setError('')
    setResult(null)
    try {
      const response = await fetch(ASSISTANT_URL, {
        method: 'POST',
        headers: authHeaders(auth, { 'Content-Type': 'application/json' }),
        body: JSON.stringify(form),
      })
      if (!response.ok) {
        let detail = `The research service returned HTTP ${response.status}.`
        let parsedDetail = null
        try {
          const body = await response.json()
          if (body.detail) parsedDetail = body.detail
        } catch {
          parsedDetail = null
        }
        if (parsedDetail) {
          detail = parsedDetail
        } else if (response.status === 401) {
          detail = 'Your login session is no longer valid (HTTP 401). Please click Sign out in the sidebar and sign back in.'
        }
        throw new Error(detail)
      }
      const data = await response.json()
      if (!Array.isArray(data.results) || !data.analysis) {
        throw new Error('The research service returned an unexpected response.')
      }
      setResult(data)
      setActiveProtocolTab('table')
    } catch (searchError) {
      setError(friendlyError(searchError))
    } finally {
      setSearching(false)
    }
  }

  function downloadConsolidatedReport() {
    if (!result) return
    const content = buildConsolidatedMarkdown(result)
    const filename = `${result.plant.species}-commercial-micropropagation-report`
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, '-')
      .replace(/^-|-$/g, '')
    const url = URL.createObjectURL(new Blob([content], { type: 'text/markdown;charset=utf-8' }))
    const link = document.createElement('a')
    link.href = url
    link.download = `${filename || 'plant-evidence-report'}.md`
    link.click()
    URL.revokeObjectURL(url)
  }

  const papersById = new Map((result?.results || []).map((p) => [p.id, p]))
  const analysis = result?.analysis || {}
  const cpa = analysis.cross_paper_analysis
  const evClass = analysis.evidence_classification
  const protocol = analysis.protocol
  const commercial = analysis.commercial_strategy
  const validation = analysis.validation_plan
  const gaps = analysis.research_gaps
  const selectionSummary = result?.selection_summary || {}

  return (
    <div className="assistant-workspace">
      <section className="assistant-form-card">
        <div className="assistant-intro">
          <div className="assistant-icon"><Sparkles size={21} /></div>
          <div>
            <p className="panel-kicker">PLANT-SPECIFIC RAG PROTOCOL ARCHITECT</p>
            <h2>Search &amp; synthesize scientific literature</h2>
            <p>
              Discovers literature across Europe PMC, PubMed, OpenAlex, Crossref, and Semantic Scholar,
              ranks candidates via hybrid semantic + scientific retrieval, selects the Top 5 papers,
              extracts exact hormone &amp; medium parameters, and synthesizes a commercial micropropagation protocol.
            </p>
          </div>
        </div>
        <label className="assistant-record-select">Start from an existing editable plant record
          <select aria-label="Select an existing plant record" value={activeProjectId} onChange={chooseProject}>
            <option value="">Enter plant details manually</option>
            {editableProjects.map((project) => (
              <option key={project.id} value={project.id}>
                {project.species}{project.variety ? ` — ${project.variety}` : ''}
              </option>
            ))}
          </select>
        </label>
        <form className="assistant-form" onSubmit={searchScientificLiterature}>
          <div className="assistant-field-grid">
            <label>Scientific plant name <em>Required</em>
              <input name="species" required minLength={2} maxLength={120} value={form.species} onChange={updateField} placeholder="e.g. Musa acuminata" />
            </label>
            <label>Common name <small>Optional</small>
              <input name="common_name" maxLength={120} value={form.common_name} onChange={updateField} placeholder="e.g. banana" />
            </label>
            <label>Cultivar or variety <small>Optional</small>
              <input name="variety" maxLength={120} value={form.variety} onChange={updateField} placeholder="e.g. Grand Nain" />
            </label>
            <label>Explant <small>Optional</small>
              <input name="explant" maxLength={120} value={form.explant} onChange={updateField} placeholder="e.g. shoot tip, nodal segment" />
            </label>
            <label>Micropropagation stage
              <select name="stage" value={form.stage} onChange={updateField}>
                <option value="COMPLETE">Complete protocol overview</option>
                <option value="INITIATION">Explant / initiation &amp; sterilization</option>
                <option value="MULTIPLICATION">Shoot multiplication</option>
                <option value="ROOTING">Rooting</option>
                <option value="ACCLIMATIZATION">Acclimatization / hardening</option>
                <option value="REGENERATION">In-vitro regeneration</option>
              </select>
            </label>
            <label className="assistant-objective">Research objective <small>Optional</small>
              <input name="objective" maxLength={500} value={form.objective} onChange={updateField} placeholder="e.g. Develop a commercially viable in-vitro micropropagation protocol" />
            </label>
          </div>
          <button type="submit" className="primary-button" disabled={searching}>
            {searching ? 'Retrieving, extracting & synthesizing…' : <><Search size={16} /> Run RAG literature synthesis</>}
          </button>
        </form>
        {error && <p className="literature-error" role="alert">{error}</p>}
      </section>

      <div className="assistant-safeguard">
        <CheckCircle2 size={17} />
        <span>
          Open-access Methods, Results, and Tables are retrieved from PMC BioC &amp; Europe PMC XML when available;
          other papers use indexed abstracts only. Every recommendation traces to its source paper; missing
          experimental details are marked as not established rather than fabricated.
        </span>
      </div>

      {result && (
        <section className="assistant-results">
          <div className="assistant-results-heading">
            <div>
              <p className="panel-kicker">1. RESEARCH OVERVIEW</p>
              <h2>{result.plant.species}{result.plant.variety ? ` (${result.plant.variety})` : ''} · {result.plant.stage.toLowerCase()}</h2>
              <p>{result.retrieval_method}</p>
            </div>
            <div className="assistant-result-actions">
              <button className="outline-button" type="button" onClick={downloadConsolidatedReport}>
                <Download size={15} /> Download consolidated report
              </button>
              {canSaveCitation && selectedProject && result.results.length > 0 && (
                <button className="primary-button small-button" type="button" onClick={() => onSaveEvidence(selectedProject, result)}>
                  <Plus size={14} /> Save findings &amp; citations to plant
                </button>
              )}
            </div>
          </div>

          {/* 1. Research Overview Metadata Grid */}
          <div className="rag-overview-grid">
            <div><span>Scientific Plant</span><strong>{result.query_context?.scientific_name || result.plant.species}</strong></div>
            <div><span>Cultivar / Variety</span><strong>{result.plant.variety || 'Not specified'}</strong></div>
            <div><span>Explant</span><strong>{result.plant.explant || 'All explants evaluated'}</strong></div>
            <div><span>Target Stage</span><strong>{result.plant.stage}</strong></div>
            <div><span>Candidates &rarr; Top 5</span><strong>{selectionSummary.total_candidates_retrieved ?? result.count} &rarr; {result.count} papers</strong></div>
            <div><span>Direct Species Match</span><strong>{selectionSummary.exact_species_count ?? result.count} direct · {selectionSummary.related_species_count ?? 0} related</strong></div>
          </div>
          {result.plant.objective && (
            <p className="rag-objective-banner"><strong>Research objective:</strong> {result.plant.objective}</p>
          )}
          {selectionSummary.limitation && (
            <div className="rag-limitation-banner">
              <AlertTriangle size={15} />
              <span>{selectionSummary.limitation}</span>
            </div>
          )}

          {/* AI Synthesis Status Banner */}
          <div className={`assistant-model-status ${analysis.status === 'generated' ? 'configured' : analysis.status === 'provider_error' ? 'error' : ''}`}>
            <Sparkles size={16} />
            <div>
              <strong>
                {analysis.status === 'generated'
                  ? `Cross-paper AI synthesis complete (${analysis.model})`
                  : analysis.status === 'provider_error'
                    ? 'AI synthesis error (literature retrieval succeeded)'
                    : analysis.status === 'no_evidence'
                      ? 'Insufficient matching literature'
                      : 'AI synthesis not configured — retrieval & extraction only'}
              </strong>
              <p>{analysis.message}</p>
            </div>
          </div>

          {/* 2. TOP 5 MOST RELEVANT RESEARCH PAPERS */}
          <section className="rag-section">
            <div className="assistant-section-heading">
              <div>
                <p className="panel-kicker">2. EVIDENCE POOL</p>
                <h3>Top {result.results.length} Most Relevant Research Papers</h3>
              </div>
              <span>Ranked across 10 scientific &amp; commercial criteria</span>
            </div>
            {result.results.length > 0 ? (
              <div className="rag-top5-list">
                {result.results.map((paper, idx) => {
                  const articleUrl = paper.url || (paper.doi ? `https://doi.org/${paper.doi}` : null)
                  return (
                    <article className="paper-card rag-paper-card" key={`${paper.id}-${idx}`}>
                      <div className="paper-card-heading">
                        <span className="rag-rank-badge">#{paper.rank || idx + 1}</span>
                        <span className={`rag-species-badge ${paper.species_match_tier === 'related_species' ? 'related' : 'exact'}`}>
                          {paper.species_match}
                        </span>
                        <span className="paper-type-badge">{paper.publication_type || 'Publication'}</span>
                        <span className={paper.full_text_examined ? 'open-access-badge' : 'access-status-badge'}>
                          {paper.full_text_examined ? 'Full text examined' : 'Abstract only'}
                        </span>
                        {paper.year && <span className="paper-year">{paper.year}</span>}
                      </div>

                      <h3>
                        {articleUrl
                          ? <a href={articleUrl} target="_blank" rel="noreferrer">{cleanTitle(paper.title)}</a>
                          : cleanTitle(paper.title)}
                      </h3>
                      <p className="paper-authors">{paper.authors || 'Authors not indexed'}</p>
                      <p className="paper-journal">
                        {paper.journal || 'Journal not indexed'}
                        {paper.doi ? ` · DOI: ${paper.doi}` : ''}
                        {paper.sources_found_in?.length ? ` · Indexed in: ${paper.sources_found_in.join(', ')}` : ''}
                      </p>

                      <div className="rag-paper-meta-grid">
                        <div><strong>Plant studied:</strong> {paper.scientific_plant_studied}</div>
                        <div><strong>Explant:</strong> {paper.explant_used}</div>
                        <div><strong>Stage:</strong> {paper.relevant_stage}</div>
                        <div><strong>Methodology:</strong> {paper.methodology_availability}</div>
                      </div>

                      {paper.why_selected && (
                        <p className="rag-why-selected"><strong>Why selected:</strong> {paper.why_selected}</p>
                      )}
                      {paper.relevant_findings && (
                        <p className="rag-relevant-findings"><strong>Extracted findings:</strong> {paper.relevant_findings}</p>
                      )}

                      <details className="paper-reference-evidence">
                        <summary>Supporting passages &amp; abstract ({paper.evidence_passages?.length || 0} excerpts)</summary>
                        {paper.abstract && <p className="paper-abstract">{paper.abstract}</p>}
                        {paper.full_text_evidence?.length > 0 && (
                          <div className="paper-source-passages">
                            <strong>Full-text Methods, Results &amp; Table excerpts</strong>
                            {paper.full_text_evidence.slice(0, 6).map((passage, pIdx) => (
                              <blockquote key={`${passage.section}-${pIdx}`}>
                                <span>{passage.section}</span>
                                <p>{passage.quote}</p>
                              </blockquote>
                            ))}
                          </div>
                        )}
                      </details>

                      <div className="paper-card-actions">
                        {articleUrl && (
                          <a className="outline-button" href={articleUrl} target="_blank" rel="noreferrer">
                            Original publication <ExternalLink size={14} />
                          </a>
                        )}
                        {paper.record_url && (
                          <a className="text-link-button" href={paper.record_url} target="_blank" rel="noreferrer">
                            Index record <ExternalLink size={13} />
                          </a>
                        )}
                        {paper.full_text_url && (
                          <a className="text-link-button" href={paper.full_text_url} target="_blank" rel="noreferrer">
                            PMC full text <ExternalLink size={13} />
                          </a>
                        )}
                        {canSaveCitation && editableProjects.length > 0 && (
                          <button
                            className="primary-button small-button"
                            type="button"
                            onClick={() => onSaveCitation(editableProjects.find((p) => String(p.id) === activeProjectId), paper)}
                          >
                            <Plus size={14} /> Add citation
                          </button>
                        )}
                      </div>
                    </article>
                  )
                })}
              </div>
            ) : (
              <div className="paper-empty"><BookOpen size={19} /><p>No qualifying papers found for this plant query.</p></div>
            )}
          </section>

          {/* 3. CROSS-PAPER SCIENTIFIC ANALYSIS */}
          {(analysis.summary || cpa) && (
            <section className="assistant-synthesis-summary">
              <div className="assistant-synthesis-heading">
                <div>
                  <p className="panel-kicker">3. CROSS-PAPER SCIENTIFIC ANALYSIS</p>
                  <h3>Collective Evidence Synthesis</h3>
                </div>
                <span>{result.count} papers reconciled</span>
              </div>
              {analysis.summary && <p className="assistant-synthesis-text">{analysis.summary}</p>}

              {cpa && (
                <div className="rag-qa-grid">
                  {cpa.promising_practices && <div><strong>Most promising practices</strong><p>{cpa.promising_practices}</p></div>}
                  {cpa.explant_comparison && <div><strong>Explant suitability</strong><p>{cpa.explant_comparison}</p></div>}
                  {cpa.sterilization_synthesis && <div><strong>Sterilization synthesis</strong><p>{cpa.sterilization_synthesis}</p></div>}
                  {cpa.basal_medium_synthesis && <div><strong>Basal medium</strong><p>{cpa.basal_medium_synthesis}</p></div>}
                  {cpa.hormone_comparison_reasoning && <div className="full-span"><strong>Cross-paper hormone &amp; condition comparison</strong><p>{cpa.hormone_comparison_reasoning}</p></div>}
                  {cpa.comparability_assessment && <div className="full-span"><strong>Study comparability</strong><p>{cpa.comparability_assessment}</p></div>}
                </div>
              )}

              {evClass && (
                <div className="rag-evidence-tiers">
                  {evClass.established_findings?.length > 0 && (
                    <div className="tier-box established">
                      <strong>Established findings (multi-study support)</strong>
                      <ul>
                        {evClass.established_findings.map((item, i) => (
                          <li key={i}>{item.claim}</li>
                        ))}
                      </ul>
                    </div>
                  )}
                  {evClass.promising_approaches?.length > 0 && (
                    <div className="tier-box promising">
                      <strong>Promising approaches (limited evidence)</strong>
                      <ul>
                        {evClass.promising_approaches.map((item, i) => (
                          <li key={i}>{item.claim}</li>
                        ))}
                      </ul>
                    </div>
                  )}
                  {evClass.experimental_suggestions?.length > 0 && (
                    <div className="tier-box suggestion">
                      <strong>Experimental suggestions (for lab validation)</strong>
                      <ul>
                        {evClass.experimental_suggestions.map((item, i) => (
                          <li key={i}>{item.claim}{item.rationale ? ` — ${item.rationale}` : ''}</li>
                        ))}
                      </ul>
                    </div>
                  )}
                </div>
              )}

              {analysis.insights?.length > 0 && (
                <div className="assistant-insights">
                  {analysis.insights.map((insight, idx) => (
                    <article className="assistant-insight-card" key={`${insight.category}-${idx}`}>
                      <span>{insight.stage} · {insight.category.replaceAll('_', ' ')}</span>
                      <p>{insight.claim}</p>
                      {insight.citations.map((c, cIdx) => (
                        <CitationBlock key={`${c.paper_id}-${cIdx}`} citation={c} papersById={papersById} />
                      ))}
                    </article>
                  ))}
                </div>
              )}
            </section>
          )}

          {/* 4. HORMONE CONCENTRATION COMPARISON */}
          {result.hormone_comparison?.length > 0 && (
            <section className="rag-section">
              <div className="assistant-section-heading">
                <div>
                  <p className="panel-kicker">4. EXTRACTED EXPERIMENTAL MATRIX</p>
                  <h3>Hormone Concentration &amp; Medium Comparison</h3>
                </div>
                <span>Deterministically extracted from retrieved abstracts &amp; full text</span>
              </div>
              <div className="rag-table-wrap">
                <table className="rag-table">
                  <thead>
                    <tr>
                      <th>Paper</th>
                      <th>Species / Cultivar</th>
                      <th>Explant</th>
                      <th>Stage</th>
                      <th>Basal Medium</th>
                      <th>Hormone &amp; Conc.</th>
                      <th>Combination</th>
                      <th>Outcome</th>
                    </tr>
                  </thead>
                  <tbody>
                    {result.hormone_comparison.map((row, idx) => (
                      <tr key={idx}>
                        <td><strong>#{row.paper_rank}</strong> ({row.year || 'n.d.'})</td>
                        <td>{row.species}{row.cultivar && row.cultivar !== 'Not specified' ? ` (${row.cultivar})` : ''}</td>
                        <td>{row.explant}</td>
                        <td>{row.stage}</td>
                        <td>{row.basal_medium}</td>
                        <td><strong>{row.hormone}</strong> {row.concentration !== 'Not established' ? `· ${row.concentration}` : ''}</td>
                        <td>{row.combination}</td>
                        <td>{row.outcome}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          )}

          {/* 5. RECOMMENDED MICROPROPAGATION PROTOCOL */}
          {protocol && (
            <section className="rag-section">
              <div className="assistant-section-heading">
                <div>
                  <p className="panel-kicker">5. STAGE-WISE GUIDANCE</p>
                  <h3>Recommended Micropropagation Protocol</h3>
                </div>
                <span>Unsupported parameters explicitly marked</span>
              </div>

              <div className="rag-tabs" role="tablist">
                {[
                  { id: 'table', label: 'Consolidated Table', icon: CheckCircle2 },
                  { id: 'initiation', label: 'Initiation & Sterilization', icon: Sprout },
                  { id: 'multiplication', label: 'Shoot Multiplication', icon: FlaskConical },
                  { id: 'rooting', label: 'Rooting', icon: Microscope },
                  { id: 'acclimatization', label: 'Acclimatization', icon: BookOpen },
                ].map(({ id, label, icon: Icon }) => (
                  <button
                    key={id}
                    type="button"
                    role="tab"
                    aria-selected={activeProtocolTab === id}
                    className={`rag-tab-btn ${activeProtocolTab === id ? 'active' : ''}`}
                    onClick={() => setActiveProtocolTab(id)}
                  >
                    <Icon size={14} /> {label}
                  </button>
                ))}
              </div>

              {activeProtocolTab === 'table' && (
                <div className="rag-table-wrap">
                  <table className="rag-table">
                    <thead>
                      <tr>
                        <th>Stage</th>
                        <th>Recommended Medium</th>
                        <th>Hormones &amp; Concentrations</th>
                        <th>Conditions</th>
                        <th>Supporting Paper</th>
                      </tr>
                    </thead>
                    <tbody>
                      {(protocol.consolidated_table || []).map((row, idx) => (
                        <tr key={idx}>
                          <td><strong>{row.stage}</strong></td>
                          <td>{row.recommended_medium}</td>
                          <td>{row.hormones_and_concentrations}</td>
                          <td>{row.conditions}</td>
                          <td>{row.supporting_paper}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}

              {activeProtocolTab === 'initiation' && protocol.initiation && (
                <div className="rag-stage-card">
                  <div className="rag-kv-grid">
                    <div><strong>Recommended explant</strong><p>{protocol.initiation.recommended_explant}</p></div>
                    <div><strong>Collection &amp; preparation</strong><p>{protocol.initiation.collection_and_preparation}</p></div>
                    <div><strong>Surface sterilization</strong><p>{protocol.initiation.surface_sterilization}</p></div>
                    <div><strong>Sterilizing agents</strong><p>{protocol.initiation.sterilizing_agents}</p></div>
                    <div><strong>Exposure duration</strong><p>{protocol.initiation.exposure_duration}</p></div>
                    <div><strong>Washing procedure</strong><p>{protocol.initiation.washing_procedure}</p></div>
                    <div><strong>Basal medium</strong><p>{protocol.initiation.basal_medium}</p></div>
                    <div><strong>Hormone combinations</strong><p>{protocol.initiation.hormone_combinations}</p></div>
                    <div><strong>Initiation conditions</strong><p>{protocol.initiation.initiation_conditions}</p></div>
                    <div><strong>Expected outcomes</strong><p>{protocol.initiation.expected_outcomes}</p></div>
                  </div>
                </div>
              )}

              {activeProtocolTab === 'multiplication' && protocol.multiplication && (
                <div className="rag-stage-card">
                  <div className="rag-kv-grid">
                    <div><strong>Recommended medium</strong><p>{protocol.multiplication.recommended_medium}</p></div>
                    <div><strong>Basal composition</strong><p>{protocol.multiplication.basal_medium_composition}</p></div>
                    <div><strong>Recommended cytokinin</strong><p>{protocol.multiplication.recommended_cytokinin}</p></div>
                    <div><strong>Recommended auxin</strong><p>{protocol.multiplication.recommended_auxin}</p></div>
                    <div><strong>Reported concentrations</strong><p>{protocol.multiplication.reported_concentrations}</p></div>
                    <div><strong>Hormone combinations</strong><p>{protocol.multiplication.hormone_combinations}</p></div>
                    <div><strong>Subculture interval</strong><p>{protocol.multiplication.subculture_interval}</p></div>
                    <div><strong>Culture conditions</strong><p>{protocol.multiplication.culture_conditions}</p></div>
                    <div><strong>Multiplication rate</strong><p>{protocol.multiplication.multiplication_rate}</p></div>
                    <div><strong>Shoot quality &amp; abnormalities</strong><p>{protocol.multiplication.shoot_quality} {protocol.multiplication.physiological_abnormalities}</p></div>
                    <div className="full-span"><strong>Strongest candidate rationale</strong><p>{protocol.multiplication.strongest_candidate_rationale}</p></div>
                  </div>
                </div>
              )}

              {activeProtocolTab === 'rooting' && protocol.rooting && (
                <div className="rag-stage-card">
                  <div className="rag-kv-grid">
                    <div><strong>Recommended medium</strong><p>{protocol.rooting.recommended_medium}</p></div>
                    <div><strong>MS strength</strong><p>{protocol.rooting.ms_strength}</p></div>
                    <div><strong>Auxin selection</strong><p>{protocol.rooting.auxin_selection}</p></div>
                    <div><strong>Reported concentrations</strong><p>{protocol.rooting.reported_concentrations}</p></div>
                    <div><strong>Rooting duration</strong><p>{protocol.rooting.rooting_duration}</p></div>
                    <div><strong>Rooting percentage</strong><p>{protocol.rooting.rooting_percentage}</p></div>
                    <div><strong>Root development</strong><p>{protocol.rooting.root_development}</p></div>
                    <div><strong>Expected results</strong><p>{protocol.rooting.expected_results}</p></div>
                  </div>
                </div>
              )}

              {activeProtocolTab === 'acclimatization' && protocol.acclimatization && (
                <div className="rag-stage-card">
                  <div className="rag-kv-grid">
                    <div><strong>Recommended substrate</strong><p>{protocol.acclimatization.recommended_substrate}</p></div>
                    <div><strong>Substrate composition</strong><p>{protocol.acclimatization.substrate_composition}</p></div>
                    <div><strong>Humidity management</strong><p>{protocol.acclimatization.humidity_management}</p></div>
                    <div><strong>Temperature</strong><p>{protocol.acclimatization.temperature}</p></div>
                    <div><strong>Light conditions</strong><p>{protocol.acclimatization.light_conditions}</p></div>
                    <div><strong>Water management</strong><p>{protocol.acclimatization.water_management}</p></div>
                    <div><strong>Hardening duration</strong><p>{protocol.acclimatization.hardening_duration}</p></div>
                    <div><strong>Survival percentage</strong><p>{protocol.acclimatization.survival_percentage}</p></div>
                    <div className="full-span"><strong>Post-transfer care</strong><p>{protocol.acclimatization.post_transfer_care}</p></div>
                  </div>
                </div>
              )}
            </section>
          )}

          {/* 6. COMMERCIAL PRODUCTION STRATEGY */}
          {(commercial || analysis.business_recommendations?.length > 0) && (
            <section className="assistant-business-section">
              <div className="assistant-section-heading">
                <div>
                  <p className="panel-kicker">6. COMMERCIAL PRODUCTION STRATEGY</p>
                  <h3>Scale-Up Feasibility, Bottlenecks &amp; Pilot Actions</h3>
                </div>
                <span>Theoretical projections require local validation</span>
              </div>

              {commercial && (
                <div className="rag-qa-grid">
                  {commercial.multiplication_efficiency_analysis && <div><strong>Multiplication efficiency</strong><p>{commercial.multiplication_efficiency_analysis}</p></div>}
                  {commercial.cycle_time_and_subculture && <div><strong>Cycle time &amp; subculture</strong><p>{commercial.cycle_time_and_subculture}</p></div>}
                  {commercial.labor_and_cost_drivers && <div><strong>Labor, media, PGR &amp; vessel drivers</strong><p>{commercial.labor_and_cost_drivers}</p></div>}
                  {commercial.contamination_and_fidelity_risks && <div><strong>Contamination &amp; somaclonal fidelity</strong><p>{commercial.contamination_and_fidelity_risks}</p></div>}
                  {commercial.temporary_immersion_and_automation && <div><strong>Temporary immersion (TIS) &amp; automation</strong><p>{commercial.temporary_immersion_and_automation}</p></div>}
                  {commercial.production_bottlenecks?.length > 0 && (
                    <div>
                      <strong>Production bottlenecks</strong>
                      <ul className="rag-bullet-list">
                        {commercial.production_bottlenecks.map((b, i) => <li key={i}>{b}</li>)}
                      </ul>
                    </div>
                  )}
                  {commercial.theoretical_output_estimate && (
                    <div className="full-span">
                      <strong>Theoretical output estimate (model projection, not measured yield)</strong>
                      <p>{commercial.theoretical_output_estimate}</p>
                      {commercial.output_assumptions_and_disclaimer && <small className="rag-disclaimer-inline">{commercial.output_assumptions_and_disclaimer}</small>}
                    </div>
                  )}
                </div>
              )}

              {analysis.business_recommendations?.length > 0 && (
                <div className="assistant-business-grid">
                  {analysis.business_recommendations.map((rec, idx) => (
                    <article className="assistant-business-card" key={`${rec.title}-${idx}`}>
                      <h4>{rec.title}</h4>
                      <p><strong>Action to test</strong>{rec.action}</p>
                      <p><strong>Business rationale</strong>{rec.business_rationale}</p>
                      <p><strong>Small pilot</strong>{rec.pilot}</p>
                      <div className="assistant-business-metrics">
                        <strong>Metrics to track</strong>
                        <ul>{rec.metrics_to_track.map((m, mIdx) => <li key={mIdx}>{m}</li>)}</ul>
                      </div>
                      <div className="assistant-business-citations">
                        {rec.citations.map((c, cIdx) => (
                          <CitationBlock key={`${c.paper_id}-${cIdx}`} citation={c} papersById={papersById} />
                        ))}
                      </div>
                    </article>
                  ))}
                </div>
              )}
            </section>
          )}

          {/* 7. EXPERIMENTAL VALIDATION PLAN */}
          {validation && (
            <section className="rag-section">
              <div className="assistant-section-heading">
                <div>
                  <p className="panel-kicker">7. EXPERIMENTAL VALIDATION PLAN</p>
                  <h3>Laboratory Trials Before Commercial Adoption</h3>
                </div>
                <span>Recommended factorial comparisons &amp; controls</span>
              </div>
              {validation.priority_sequence && <p className="rag-lead-note">{validation.priority_sequence}</p>}
              <div className="rag-validation-grid">
                {(validation.experiments || []).map((ex, idx) => (
                  <article className="rag-validation-card" key={idx}>
                    <h4>{ex.title}</h4>
                    <p><strong>Factor:</strong> {ex.factor_tested}</p>
                    <p><strong>Treatments:</strong> {(ex.treatments_to_compare || []).join(' · ')}</p>
                    <p><strong>Control:</strong> {ex.control_treatment}</p>
                    <p><strong>Design &amp; replication:</strong> {ex.replication_design}</p>
                    <p><strong>Measurable outcomes:</strong> {(ex.measurable_outcomes || []).join(', ')}</p>
                    <p><strong>Statistics:</strong> {ex.statistical_analysis}</p>
                  </article>
                ))}
              </div>
            </section>
          )}

          {/* 8. RESEARCH GAPS */}
          {gaps && (
            <section className="rag-section">
              <div className="assistant-section-heading">
                <div>
                  <p className="panel-kicker">8. RESEARCH GAPS &amp; LIMITATIONS</p>
                  <h3>Missing Parameters &amp; Unresolved Questions</h3>
                </div>
              </div>
              <div className="rag-qa-grid">
                {gaps.missing_parameters?.length > 0 && (
                  <div><strong>Missing experimental parameters</strong><ul className="rag-bullet-list">{gaps.missing_parameters.map((g, i) => <li key={i}>{g}</li>)}</ul></div>
                )}
                {gaps.conflicting_findings?.length > 0 && (
                  <div><strong>Conflicting findings</strong><ul className="rag-bullet-list">{gaps.conflicting_findings.map((g, i) => <li key={i}>{g}</li>)}</ul></div>
                )}
                {gaps.cultivar_and_scale_gaps?.length > 0 && (
                  <div><strong>Cultivar &amp; commercial scale gaps</strong><ul className="rag-bullet-list">{gaps.cultivar_and_scale_gaps.map((g, i) => <li key={i}>{g}</li>)}</ul></div>
                )}
                {gaps.economic_and_reproducibility_limitations?.length > 0 && (
                  <div><strong>Economic &amp; reproducibility caveats</strong><ul className="rag-bullet-list">{gaps.economic_and_reproducibility_limitations.map((g, i) => <li key={i}>{g}</li>)}</ul></div>
                )}
              </div>
            </section>
          )}

          {/* 9. REFERENCES */}
          {result.references?.length > 0 && (
            <section className="rag-section">
              <div className="assistant-section-heading">
                <div>
                  <p className="panel-kicker">9. REFERENCES</p>
                  <h3>Complete Traceable Bibliography</h3>
                </div>
                <span>Open original publications to verify complete methods</span>
              </div>
              <ol className="rag-reference-list">
                {result.references.map((ref, idx) => (
                  <li key={ref.paper_id || idx}>
                    <span>{ref.authors || 'Authors not indexed'} ({ref.year || 'n.d.'}). <strong>{cleanTitle(ref.title)}</strong>. {ref.journal || 'Journal not listed'}.</span>
                    <div className="rag-ref-links">
                      {ref.doi && <span>DOI: {ref.doi}</span>}
                      {ref.url && <a href={ref.url} target="_blank" rel="noreferrer">Original publication <ExternalLink size={12} /></a>}
                      {ref.record_url && ref.record_url !== ref.url && <a href={ref.record_url} target="_blank" rel="noreferrer">Index record <ExternalLink size={12} /></a>}
                    </div>
                  </li>
                ))}
              </ol>
            </section>
          )}

          <p className="assistant-fulltext-note">{result.full_text_note}</p>
        </section>
      )}
    </div>
  )
}
