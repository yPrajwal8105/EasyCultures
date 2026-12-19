import { useEffect, useMemo, useState } from 'react'
import {
  Activity, BookOpen, CheckCircle2, ChevronLeft, Download, FileText,
  ExternalLink, FlaskConical, GraduationCap, Leaf, Microscope, Pencil,
  Plus, Search, SlidersHorizontal, Sparkles, Sprout
} from 'lucide-react'
import {
  Area, AreaChart, Bar, BarChart, CartesianGrid, ResponsiveContainer,
  Tooltip, XAxis, YAxis
} from 'recharts'

import AIResearchAssistant from './AIResearchAssistant.jsx'

const API_URL = '/api/research-projects'
const ACCOUNT_REQUESTS_URL = '/api/auth/account-requests'
const LITERATURE_URL = '/literature/search'
const LOCAL_DEMO_MODE = import.meta.env.DEV && import.meta.env.VITE_EASYCULTURES_DEMO_MODE === 'true'
const LOCAL_DEMO_AUTH = LOCAL_DEMO_MODE
  ? { username: 'local-demo', role: 'RESEARCHER', localDemo: true }
  : null

const emptyProject = {
  species: '',
  variety: '',
  explant: '',
  objective: '',
  initiationFindings: '',
  multiplicationFindings: '',
  rootingFindings: '',
  overallFindings: '',
  conclusion: '',
  citationNotes: '',
}

const learningResources = [
  {
    name: 'Google Scholar',
    shortName: 'GS',
    category: 'Scholarly search',
    description: 'Find scholarly articles, theses, books, and citation records across disciplines.',
    logoUrl: 'https://scholar.google.com/favicon.ico',
    buildUrl: (query) => `https://scholar.google.com/scholar?q=${encodeURIComponent(query)}`,
  },
  {
    name: 'PubMed',
    shortName: 'PM',
    category: 'Biomedical database',
    description: 'Search NLM-indexed biomedical and life-science literature.',
    logoUrl: 'https://pubmed.ncbi.nlm.nih.gov/favicon.ico',
    buildUrl: (query) => `https://pubmed.ncbi.nlm.nih.gov/?term=${encodeURIComponent(query)}`,
  },
  {
    name: 'ScienceDirect',
    shortName: 'SD',
    category: 'Publisher platform',
    description: 'Explore Elsevier scientific articles and book chapters; full text access may vary.',
    logoUrl: 'https://www.sciencedirect.com/favicon.ico',
    buildUrl: (query) => `https://www.sciencedirect.com/search?qs=${encodeURIComponent(query)}`,
  },
  {
    name: 'SpringerLink',
    shortName: 'SL',
    category: 'Publisher platform',
    description: 'Search Springer Nature journals, books, and research chapters.',
    logoUrl: 'https://link.springer.com/favicon.ico',
    buildUrl: (query) => `https://link.springer.com/search?query=${encodeURIComponent(query)}`,
  },
  {
    name: 'Plant Cell, Tissue and Organ Culture',
    shortName: 'PCTOC',
    category: 'Peer-reviewed journal',
    description: 'Springer Nature journal focused on plant cell, tissue culture, and organ formation.',
    logoUrl: 'https://link.springer.com/favicon.ico',
    buildUrl: () => 'https://link.springer.com/journal/11240',
  },
  {
    name: 'NCBI Bookshelf',
    shortName: 'NCBI',
    category: 'Scientific reference library',
    description: 'Read scientific books and reports hosted by the U.S. National Library of Medicine.',
    logoUrl: 'https://www.ncbi.nlm.nih.gov/favicon.ico',
    buildUrl: (query) => `https://www.ncbi.nlm.nih.gov/books/?term=${encodeURIComponent(query)}`,
  },
]

const learningTopics = [
  { title: 'Fundamentals of Plant Tissue Culture', description: 'Aseptic growth, totipotency, and laboratory principles.', query: 'plant tissue culture fundamentals' },
  { title: 'Explant Selection and Sterilization', description: 'Starting material, contamination control, and surface sterilization.', query: 'plant tissue culture explant selection surface sterilization' },
  { title: 'Culture Media Preparation (MS Medium)', description: 'Basal media, Murashige and Skoog salts, and medium preparation.', query: 'Murashige Skoog MS medium plant tissue culture' },
  { title: 'Plant Growth Regulators (Auxins and Cytokinins)', description: 'How auxins and cytokinins are studied in regeneration protocols.', query: 'plant tissue culture auxins cytokinins micropropagation' },
  { title: 'Initiation Stage', description: 'Establishing clean, viable explants in culture.', query: 'plant micropropagation culture initiation explant' },
  { title: 'Shoot Multiplication Stage', description: 'Shoot proliferation and multiplication in vitro.', query: 'plant micropropagation shoot multiplication proliferation' },
  { title: 'Rooting Stage', description: 'In-vitro root formation and plantlet development.', query: 'plant tissue culture in vitro rooting micropropagation' },
  { title: 'Acclimatization and Hardening', description: 'Moving plantlets from culture vessels to external growing conditions.', query: 'micropropagation acclimatization hardening plantlets' },
  { title: 'In-vitro Plant Regeneration', description: 'Organogenesis, somatic embryogenesis, and plant regeneration.', query: 'in vitro plant regeneration organogenesis somatic embryogenesis' },
  { title: 'Commercial Micropropagation', description: 'Scale-up, production systems, quality, and commercial practice.', query: 'commercial plant micropropagation production' },
]

const researchStages = [
  { value: 'initiation', label: 'Initiation', terms: ['initiation', 'establishment'] },
  { value: 'multiplication', label: 'Shoot multiplication', terms: ['multiplication', 'proliferation', 'shoot'] },
  { value: 'rooting', label: 'Rooting', terms: ['rooting', 'root formation'] },
]

function getPaperType(paper) {
  if (paper.publication_type) return paper.publication_type
  const types = (paper.publication_types || []).map((type) => type.toLowerCase())
  if (paper.source_code === 'PPR' || types.includes('preprint')) return 'Preprint'
  if (types.some((type) => type.includes('thesis'))) return 'Thesis'
  if (types.some((type) => type.includes('review'))) return 'Review'
  if (types.some((type) => type.includes('journal article'))) return 'Journal article'
  return 'Type not specified by index'
}

function getPaperId(paper) {
  return paper.doi || paper.pmid || paper.title
}

async function registerAccount(username, password, requestedRole) {
  const response = await fetch('/api/auth/register', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ username, password, requestedRole }),
  })
  if (!response.ok) {
    let detail = 'Could not create your account.'
    if (response.status === 409) {
      detail = 'That username is already in use. Sign in if it is your account, or choose another username to request Authority access.'
    }
    const responseText = await response.text()
    if (response.status !== 409) {
      try {
        const body = JSON.parse(responseText)
        detail = body.detail || body.message || body.error || detail
      } catch {
        if (responseText) detail = responseText
      }
    }
    if (response.status === 401 || response.status === 403) {
      detail = 'The server is not allowing account registration. Restart the backend with the latest Cultures Made Easy code.'
    }
    throw new Error(detail)
  }
  return response.json()
}

const stages = [
  { key: 'initiationFindings', label: 'Initiation', icon: Sprout },
  { key: 'multiplicationFindings', label: 'Multiplication', icon: FlaskConical },
  { key: 'rootingFindings', label: 'Rooting', icon: Microscope },
]

function projectFields(project) {
  return Object.fromEntries(Object.keys(emptyProject).map((field) => [field, project[field] ?? '']))
}

function projectProgress(project) {
  const completed = stages.filter(({ key }) => project[key]?.trim()).length
  return `${completed} of ${stages.length} stages documented`
}

function getFindingCount(project) {
  return [
    ...stages.map(({ key }) => project[key]),
    project.overallFindings,
    project.conclusion,
  ].filter((finding) => finding?.trim()).length
}

function getMonthlyProjects(projects) {
  const now = new Date()
  return Array.from({ length: 6 }, (_, index) => {
    const month = new Date(now.getFullYear(), now.getMonth() - 5 + index, 1)
    const count = projects.filter((project) => {
      if (!project.createdAt) return false
      const created = new Date(project.createdAt)
      return created.getFullYear() === month.getFullYear() && created.getMonth() === month.getMonth()
    }).length
    return { month: month.toLocaleDateString(undefined, { month: 'short' }), projects: count }
  })
}

function getRecentFindings(projects) {
  return projects.flatMap((project) => [
    ...stages.map(({ key, label }) => ({ project, label, finding: project[key] })),
    { project, label: 'Overall findings', finding: project.overallFindings },
    { project, label: 'Conclusion', finding: project.conclusion },
  ])
    .filter(({ finding }) => finding?.trim())
    .sort((a, b) => new Date(b.project.updatedAt || b.project.createdAt) - new Date(a.project.updatedAt || a.project.createdAt))
    .slice(0, 5)
}

function cleanResearchTitle(title) {
  return (title || 'Untitled paper')
    .replace(/&lt;/gi, '<')
    .replace(/&gt;/gi, '>')
    .replace(/&amp;/gi, '&')
    .replace(/<[^>]*>/g, '')
}

function formatCitation(paper) {
  const authorYear = [paper.authors, paper.year ? `(${paper.year})` : ''].filter(Boolean).join(' ')
  const journal = paper.journal ? ` ${paper.journal}.` : ''
  const doi = paper.doi ? ` DOI: https://doi.org/${paper.doi}` : ''
  return `${authorYear ? `${authorYear}. ` : ''}${cleanResearchTitle(paper.title)}.${journal}${doi}`.trim()
}

function authHeaders(auth, headers = {}) {
  if (auth.localDemo) return { ...headers }
  return {
    ...headers,
    Authorization: `Basic ${btoa(`${auth.username}:${auth.password}`)}`,
  }
}

function friendlyErrorMessage(error) {
  if (error instanceof TypeError && error.message === 'Failed to fetch') {
    return 'Cannot reach the Cultures Made Easy backend. Check that the backend service is running, then try again.'
  }
  return error.message
}

function workspaceNavigation(role) {
  const common = [
    { label: 'Dashboard', icon: Activity },
    { label: 'Learn & Explore', icon: GraduationCap },
    { label: 'AI Research Assistant', icon: Sparkles },
  ]
  if (role === 'RESEARCHER') {
    return [...common, { label: 'My research', icon: BookOpen }, { label: 'Research library', icon: Search }, { label: 'Reports', icon: FileText }]
  }
  if (role === 'REVIEWER') {
    return [...common, { label: 'Review queue', icon: CheckCircle2 }, { label: 'Research library', icon: Search }]
  }
  return [...common, { label: 'Study records', icon: BookOpen }, { label: 'Research library', icon: Search }, { label: 'Reports', icon: FileText }]
}

function roleLabel(role) {
  return { RESEARCHER: 'Researcher', REVIEWER: 'Authority', STUDENT: 'Student' }[role] || 'Research'
}

function roleDescription(role) {
  return {
    RESEARCHER: 'Record findings, add evidence, and submit work for approval.',
    REVIEWER: 'Review submitted findings and record decisions.',
    STUDENT: 'Study approved findings and published literature. Read-only access.',
  }[role] || ''
}

function downloadReport(project) {
  const stageSections = stages.map(({ key, label }) => (
    `## ${label}\n\n${project[key]?.trim() || 'No findings added yet.'}`
  ))
  const report = [
    `# Plant research report: ${project.species}`,
    '',
    `**Created:** ${project.createdAt ? new Date(project.createdAt).toLocaleDateString() : 'Not recorded'}`,
    `**Variety:** ${project.variety || 'Not specified'}`,
    `**Explant:** ${project.explant || 'Not specified'}`,
    `**Research objective:** ${project.objective || 'Not specified'}`,
    '',
    ...stageSections.flatMap((section) => [section, '']),
    '## Overall findings',
    '',
    project.overallFindings?.trim() || 'No overall findings added yet.',
    '',
    '## Conclusion',
    '',
    project.conclusion?.trim() || 'No conclusion added yet.',
    '',
    '## References and citations',
    '',
    project.citationNotes?.trim() || 'No references added yet.',
    '',
    project.approvalStatus === 'APPROVED'
      ? `> Status: APPROVED by ${project.reviewedBy || 'a research authority'} on ${project.reviewedAt ? new Date(project.reviewedAt).toLocaleDateString() : 'date not recorded'}. This approval applies to the submitted record.`
      : `> Status: ${project.approvalStatus || 'DRAFT'}. This is not approved research and must not be presented as validated.`,
    '> Cultures Made Easy does not publish to a journal.',
  ].join('\n')
  const filename = `${project.species || 'plant-research'}-report`
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-|-$/g, '')
  const url = URL.createObjectURL(new Blob([report], { type: 'text/markdown;charset=utf-8' }))
  const link = document.createElement('a')
  link.href = url
  link.download = `${filename || 'plant-research'}-report.md`
  link.click()
  URL.revokeObjectURL(url)
}

function App() {
  const [auth, setAuth] = useState(LOCAL_DEMO_AUTH)
  const [projects, setProjects] = useState([])
  const [accountRequests, setAccountRequests] = useState([])
  const [screen, setScreen] = useState('list')
  const [activeView, setActiveView] = useState('Dashboard')
  const [projectId, setProjectId] = useState(null)
  const [form, setForm] = useState(emptyProject)
  const [search, setSearch] = useState('')
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')

  useEffect(() => {
    if (!auth) return
    let active = true
    fetch(API_URL, { headers: authHeaders(auth) })
      .then(async (response) => {
        if (!response.ok) throw new Error('Could not load your research projects.')
        return response.json()
      })
      .then((data) => {
        if (active) setProjects(data)
      })
      .catch((loadError) => {
        if (active) setError(`${loadError.message} Check that the backend is running.`)
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => { active = false }
  }, [auth])

  useEffect(() => {
    if (auth?.role !== 'REVIEWER') return undefined
    let active = true
    fetch(ACCOUNT_REQUESTS_URL, { headers: authHeaders(auth) })
      .then(async (response) => {
        if (!response.ok) throw new Error('Could not load Authority account requests.')
        return response.json()
      })
      .then((data) => {
        if (active) setAccountRequests(data)
      })
      .catch((loadError) => {
        if (active) setError(`${loadError.message} Check that the backend is running.`)
      })
    return () => { active = false }
  }, [auth])

  useEffect(() => {
    if (!notice) return
    const timer = setTimeout(() => setNotice(''), 3500)
    return () => clearTimeout(timer)
  }, [notice])

  const filteredProjects = useMemo(() => {
    const query = search.trim().toLowerCase()
    if (!query) return projects
    return projects.filter((project) => (
      [project.species, project.variety, project.explant, project.objective]
        .some((value) => value?.toLowerCase().includes(query))
    ))
  }, [projects, search])

  function startProject() {
    setProjectId(null)
    setForm({ ...emptyProject })
    setError('')
    setScreen('editor')
  }

  function editProject(project) {
    setProjectId(project.id)
    setForm(projectFields(project))
    setError('')
    setScreen('editor')
  }

  async function saveProject(event) {
    event.preventDefault()
    setSaving(true)
    setError('')
    try {
      const response = await fetch(projectId ? `${API_URL}/${projectId}` : API_URL, {
        method: projectId ? 'PUT' : 'POST',
        headers: authHeaders(auth, { 'Content-Type': 'application/json' }),
        body: JSON.stringify(form),
      })
      if (!response.ok) {
        const detail = await response.text()
        throw new Error(detail || 'Could not save your research.')
      }
      const savedProject = await response.json()
      setProjects((current) => [
        savedProject,
        ...current.filter((project) => project.id !== savedProject.id),
      ].sort((a, b) => new Date(b.updatedAt) - new Date(a.updatedAt)))
      setActiveView('My research')
      setScreen('list')
      setNotice('Research saved. You can return to add more findings any time.')
    } catch (saveError) {
      setError(`${saveError.message} Your entries are still here; try saving again.`)
    } finally {
      setSaving(false)
    }
  }

  async function saveCitation(project, paper) {
    const citation = formatCitation(paper)
    const existing = project.citationNotes?.trim() || ''
    if (existing.split('\n').some((line) => line.trim() === citation)) {
      setNotice('That citation is already in this plant record.')
      return
    }
    try {
      const response = await fetch(`${API_URL}/${project.id}`, {
        method: 'PUT',
        headers: authHeaders(auth, { 'Content-Type': 'application/json' }),
        body: JSON.stringify({
          ...projectFields(project),
          citationNotes: [existing, citation].filter(Boolean).join('\n'),
        }),
      })
      if (!response.ok) throw new Error('Could not save this citation.')
      const updatedProject = await response.json()
      setProjects((current) => current.map((item) => item.id === updatedProject.id ? updatedProject : item))
      setNotice(`Citation added to ${updatedProject.species}.`)
    } catch (saveError) {
      setError(`${saveError.message} Please try again.`)
    }
  }

  async function saveAssistantEvidence(project, assistantResult) {
    if (!project || !['DRAFT', 'REJECTED'].includes(project.approvalStatus)) {
      setError('Choose an editable draft or rejected plant record to save evidence.')
      return
    }
    const papersById = new Map(assistantResult.results.map((paper) => [paper.id, paper]))
    const summaryNotes = assistantResult.analysis.summary
      ? [
          `[Cross-paper literature summary] ${assistantResult.analysis.summary}`,
          ...assistantResult.analysis.summary_citations.map((citation) => {
            const paper = papersById.get(citation.paper_id)
            if (!paper) return ''
            return `Reference: ${paper.title || 'Untitled paper'} (${paper.year || 'year not indexed'}), ${paper.url || paper.record_url || 'source link unavailable'}\nExact ${citation.section || 'source'} passage: "${citation.quote}"`
          }).filter(Boolean),
        ]
      : []
    const insightNotes = assistantResult.analysis.insights.map((insight) => {
      const evidence = insight.citations.map((citation) => {
        const paper = papersById.get(citation.paper_id)
        if (!paper) return ''
        return `Source: ${paper.title || 'Untitled paper'} (${paper.year || 'year not indexed'}), ${paper.url || paper.record_url || 'source link unavailable'}\nExact ${citation.section || 'source'} passage: "${citation.quote}"`
      }).filter(Boolean)
      return [`[${insight.stage} · ${insight.category}] ${insight.claim}`, ...evidence].join('\n')
    })
    const businessRecommendationNotes = (assistantResult.analysis.business_recommendations || []).map((recommendation) => {
      const evidence = recommendation.citations.map((citation) => {
        const paper = papersById.get(citation.paper_id)
        if (!paper) return ''
        return `Source: ${paper.title || 'Untitled paper'} (${paper.year || 'year not indexed'}), ${paper.url || paper.record_url || 'source link unavailable'}\nExact ${citation.section || 'source'} passage: "${citation.quote}"`
      }).filter(Boolean)
      return [
        `[Evidence-informed business action] ${recommendation.title}`,
        `Action: ${recommendation.action}`,
        `Business rationale: ${recommendation.business_rationale}`,
        `Pilot: ${recommendation.pilot}`,
        `Metrics to track: ${recommendation.metrics_to_track.join(', ')}`,
        ...evidence,
      ].join('\n')
    })
    const protocolRows = (assistantResult.analysis.protocol?.consolidated_table || []).map(
      (row) => `[Protocol · ${row.stage}] Medium: ${row.recommended_medium} | Hormones: ${row.hormones_and_concentrations} | Conditions: ${row.conditions} | Source: ${row.supporting_paper}`,
    )
    const referenceLines = (assistantResult.references || []).map(
      (ref) => `Ref: ${ref.authors || 'Authors not indexed'} (${ref.year || 'n.d.'}). ${ref.title || 'Untitled'}. ${ref.doi ? `https://doi.org/${ref.doi}` : ref.url || ''}`,
    )
    const notes = [...summaryNotes, ...protocolRows, ...insightNotes, ...businessRecommendationNotes, ...referenceLines]
    if (!notes.length) {
      setNotice('No AI-generated evidence notes are available to save. You can save individual paper citations.')
      return
    }
    const note = [
      `AI-assisted literature notes (${new Date().toISOString().slice(0, 10)}). References and excerpts are for traceability only, not experimental results or Authority approval.`,
      ...notes,
    ].join('\n\n')
    const existing = project.citationNotes?.trim() || ''
    if (existing.includes(note)) {
      setNotice('These assistant notes are already saved in this plant record.')
      return
    }
    try {
      const response = await fetch(`${API_URL}/${project.id}`, {
        method: 'PUT',
        headers: authHeaders(auth, { 'Content-Type': 'application/json' }),
        body: JSON.stringify({
          ...projectFields(project),
          citationNotes: [existing, note].filter(Boolean).join('\n\n'),
        }),
      })
      if (!response.ok) throw new Error('Could not save the assistant evidence notes.')
      const updatedProject = await response.json()
      setProjects((current) => current.map((item) => item.id === updatedProject.id ? updatedProject : item))
      setNotice('Source-linked assistant notes saved under references, not experimental findings.')
    } catch (saveError) {
      setError(`${friendlyErrorMessage(saveError)} Please try again.`)
    }
  }

  async function submitProject(project) {
    setError('')
    try {
      const response = await fetch(`${API_URL}/${project.id}/submit`, {
        method: 'POST',
        headers: authHeaders(auth),
      })
      if (!response.ok) throw new Error('Could not submit this research for review.')
      const updatedProject = await response.json()
      setProjects((current) => current.map((item) => item.id === updatedProject.id ? updatedProject : item))
      setNotice('Submitted to the authority for review.')
    } catch (submitError) {
      setError(`${submitError.message} Please try again.`)
    }
  }

  async function reviewProject(project, decision, comments) {
    setError('')
    try {
      const response = await fetch(`${API_URL}/${project.id}/review`, {
        method: 'POST',
        headers: authHeaders(auth, { 'Content-Type': 'application/json' }),
        body: JSON.stringify({ decision, comments }),
      })
      if (!response.ok) throw new Error('Could not save this review.')
      const updatedProject = await response.json()
      setProjects((current) => current.map((item) => item.id === updatedProject.id ? updatedProject : item))
      setNotice(decision === 'APPROVE' ? 'Research approved.' : 'Research returned to the researcher with comments.')
    } catch (reviewError) {
      setError(`${reviewError.message} Please try again.`)
    }
  }

  async function decideAccountRequest(username, decision, comments = '') {
    setError('')
    try {
      const body = decision === 'reject' ? JSON.stringify({ comments }) : undefined
      const response = await fetch(
        `${ACCOUNT_REQUESTS_URL}/${encodeURIComponent(username)}/${decision}`,
        {
          method: 'POST',
          headers: authHeaders(auth, body ? { 'Content-Type': 'application/json' } : {}),
          body,
        },
      )
      if (!response.ok) throw new Error(`Could not ${decision} this Authority account request.`)
      const updatedRequest = await response.json()
      setAccountRequests((current) => current.filter((request) => request.username !== updatedRequest.username))
      setNotice(decision === 'approve'
        ? `${updatedRequest.username} can now sign in as an Authority.`
        : `Authority account request from ${updatedRequest.username} was rejected.`)
    } catch (requestError) {
      setError(`${requestError.message} Please try again.`)
    }
  }

  function approveAccountRequest(username) {
    return decideAccountRequest(username, 'approve')
  }

  function rejectAccountRequest(username, comments) {
    return decideAccountRequest(username, 'reject', comments)
  }

  async function getReviewHistory(project) {
    const response = await fetch(`${API_URL}/${project.id}/review-history`, { headers: authHeaders(auth) })
    if (!response.ok) throw new Error('Could not load the review history.')
    return response.json()
  }

  const isDashboard = activeView === 'Dashboard'
  const isLearnExplore = activeView === 'Learn & Explore'
  const isAssistant = activeView === 'AI Research Assistant'
  const isReports = activeView === 'Reports'
  const isLibrary = activeView === 'Research library'
  const isReviewQueue = activeView === 'Review queue'
  const isStudyRecords = activeView === 'Study records'

  async function signIn(event, username, password, requestedRole) {
    event.preventDefault()
    setError('')
    try {
      const response = await fetch('/api/session', {
        headers: { Authorization: `Basic ${btoa(`${username}:${password}`)}` },
      })
      if (!response.ok) throw new Error('Sign-in failed. Check your username and password.')
      const account = await response.json()
      if (account.role !== requestedRole) {
        throw new Error(`This account belongs to the ${roleLabel(account.role)} workspace. Choose ${roleLabel(account.role)} to sign in.`)
      }
      setAccountRequests([])
      setAuth({ username: account.username, password, role: account.role })
      setActiveView('Dashboard')
      setScreen('list')
      setLoading(true)
    } catch (signInError) {
      setError(friendlyErrorMessage(signInError))
    }
  }

  function navigateTo(label) {
    if (screen === 'editor' && !window.confirm('Leave this form? Unsaved changes will be lost.')) return
    if (auth?.role === 'STUDENT' && !['Dashboard', 'Learn & Explore', 'AI Research Assistant', 'Study records', 'Research library', 'Reports'].includes(label)) return
    if (auth?.role === 'REVIEWER' && !['Dashboard', 'Learn & Explore', 'AI Research Assistant', 'Review queue', 'Research library'].includes(label)) return
    setActiveView(label)
    setScreen('list')
    setError('')
  }

  if (!auth) return <LoginScreen onSignIn={signIn} onRegister={registerAccount} error={error} />

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-mark"><Leaf size={21} /></div>
          <span>Cultures Made Easy</span>
        </div>
        <p className="nav-label">YOUR WORKSPACE</p>
        <nav aria-label="Main navigation">
          {workspaceNavigation(auth.role).map(({ label, icon: Icon }) => (
            <button
              key={label}
              className={`nav-item ${activeView === label && screen === 'list' ? 'active' : ''}`}
              onClick={() => navigateTo(label)}
            >
              <Icon size={18} /><span>{label}</span>
            </button>
          ))}
        </nav>
        <div className="sidebar-help">
          <div className="help-icon"><Sprout size={17} /></div>
          <strong>{roleLabel(auth.role)} workspace</strong>
          <p>{auth.localDemo ? 'Local demo data is separate from signed-in accounts.' : roleDescription(auth.role)}</p>
          {!auth.localDemo && (
            <button className="sign-out-button" onClick={() => { setAuth(null); setProjects([]); setAccountRequests([]); setActiveView('Dashboard'); setError('') }}>Sign out</button>
          )}
        </div>
      </aside>

      <main>
        <header className="topbar">
          <div className="topbar-title"><span>PLANT MICROPROPAGATION</span><strong>Research workspace</strong></div>
          {auth.localDemo && <span className="demo-mode-badge">Local demo</span>}
          {screen === 'list' && auth.role === 'RESEARCHER' && (
            <button className="primary-button" onClick={startProject}><Plus size={17} /> New plant research</button>
          )}
        </header>

        <div className="content">
          {screen === 'editor' ? (
            <ResearchEditor
              form={form}
              setForm={setForm}
              projectId={projectId}
              saving={saving}
              error={error}
              onSave={saveProject}
              onCancel={() => { setScreen('list'); setError('') }}
            />
          ) : (
            <>
              <div className="page-heading">
                <div>
                  <p className="eyebrow">{isDashboard ? auth.role === 'STUDENT' ? 'APPROVED STUDY MATERIAL' : auth.role === 'REVIEWER' ? 'RESEARCH QUALITY REVIEW' : 'YOUR RESEARCH AT A GLANCE' : isLearnExplore ? 'LEARNING AND SCIENTIFIC DISCOVERY' : isAssistant ? 'PLANT-SPECIFIC EVIDENCE REVIEW' : isReports ? 'SHARE YOUR WORK' : isLibrary ? 'LITERATURE DISCOVERY' : isReviewQueue ? 'AUTHORITY WORKSPACE' : auth.role === 'STUDENT' ? 'APPROVED STUDY MATERIAL' : 'YOUR PLANT RECORDS'}</p>
                  <h1>{isDashboard ? auth.role === 'STUDENT' ? 'Study dashboard' : 'Dashboard' : isLearnExplore ? 'Learn & Explore' : isAssistant ? 'AI Research Assistant' : isReports ? 'Research reports' : isLibrary ? 'Research library' : isReviewQueue ? 'Review queue' : isStudyRecords ? 'Approved plant studies' : 'My plant research'}</h1>
                  <p className="page-description">
                    {isDashboard
                      ? auth.role === 'STUDENT'
                        ? 'Study findings that have been reviewed and approved by an authority.'
                        : auth.role === 'REVIEWER'
                          ? 'Review submissions, leave comments, and approve reliable research.'
                          : 'See what you have recorded, what is happening across stages, and your latest findings.'
                      : isReports
                        ? 'Download approved research or draft reports with their review status visible.'
                        : isLearnExplore
                          ? 'Explore plant tissue culture topics, trusted scientific websites, and indexed research publications.'
                            : isAssistant
                              ? 'Gather traceable plant-specific evidence and compare reported protocols without treating AI output as validated research.'
                          : isLibrary
                            ? 'Search open-access plant research and add useful citations to a plant record.'
                            : isReviewQueue
                              ? 'Only submitted research appears here. Your decision and comments are recorded.'
                              : isStudyRecords
                                ? 'Browse and study findings approved by a research authority.'
                                : 'Keep plant details, stage-by-stage findings, and references together.'}
                  </p>
                </div>
                {!isDashboard && !isLearnExplore && !isAssistant && !isReports && !isLibrary && !isReviewQueue && !isStudyRecords && ['RESEARCHER', 'STUDENT'].includes(auth.role) && (
                  <label className="search-box">
                    <Search size={17} />
                    <input
                      aria-label="Search plant research"
                      placeholder="Search your plants..."
                      value={search}
                      onChange={(event) => setSearch(event.target.value)}
                    />
                  </label>
                )}
              </div>

              {error && <div className="error-message" role="alert">{error}</div>}
              {loading ? (
                <div className="message-card">Loading your saved research…</div>
              ) : isDashboard ? (
                <Dashboard
                  projects={projects}
                  accountRequests={accountRequests}
                  onNew={startProject}
                  onEdit={auth.role === 'STUDENT'
                    ? () => navigateTo('Study records')
                    : auth.role === 'REVIEWER'
                      ? () => navigateTo('Review queue')
                      : (project) => ['DRAFT', 'REJECTED'].includes(project.approvalStatus) ? editProject(project) : navigateTo('My research')}
                  role={auth.role}
                  onApproveAccountRequest={approveAccountRequest}
                  onRejectAccountRequest={rejectAccountRequest}
                />
              ) : isLearnExplore ? (
                <LearnExplore
                  projects={projects}
                  onSaveCitation={saveCitation}
                  canSaveCitation={auth.role === 'RESEARCHER'}
                />
              ) : isAssistant ? (
                <AIResearchAssistant
                  auth={auth}
                  projects={projects}
                  onSaveCitation={saveCitation}
                  onSaveEvidence={saveAssistantEvidence}
                  canSaveCitation={auth.role === 'RESEARCHER'}
                />
              ) : isLibrary ? (
                <ResearchLibrary
                  projects={projects}
                  onSaveCitation={saveCitation}
                  onCreateProject={startProject}
                  canSaveCitation={auth.role === 'RESEARCHER'}
                  canCreateProject={auth.role === 'RESEARCHER'}
                />
              ) : isReviewQueue ? (
                <ReviewQueue
                  projects={projects.filter((project) => project.approvalStatus === 'SUBMITTED')}
                  onReview={reviewProject}
                  onHistory={getReviewHistory}
                />
              ) : isStudyRecords ? (
                filteredProjects.length ? (
                  <section className="project-list" aria-label="Approved plant studies">
                    {filteredProjects.map((project) => (
                      <ProjectCard key={project.id} project={project} isReport={false} canEdit={false} />
                    ))}
                  </section>
                ) : (
                  <div className="empty-card"><div className="empty-illustration"><BookOpen size={25} /></div><h2>No approved studies yet</h2><p>Studies will appear here after a research authority approves them.</p></div>
                )
              ) : filteredProjects.length ? (
                <section className="project-list" aria-label="Saved plant research">
                  {filteredProjects.map((project) => (
                    <ProjectCard
                      key={project.id}
                      project={project}
                      isReport={isReports}
                      onEdit={() => editProject(project)}
                      onSubmit={() => submitProject(project)}
                      canEdit={auth.role === 'RESEARCHER'}
                    />
                  ))}
                </section>
              ) : (
                <div className="empty-card">
                  <div className="empty-illustration"><Sprout size={27} /></div>
                  <h2>{search ? 'No matching plants' : isReviewQueue ? 'Nothing waiting for review' : auth.role === 'STUDENT' ? 'No approved research yet' : 'Start a plant research record'}</h2>
                  <p>
                    {search
                      ? 'Try another plant name or clear your search.'
                      : isReviewQueue
                        ? 'Submitted plant research will appear here for authority review.'
                        : auth.role === 'STUDENT'
                          ? 'Only records approved by a research authority are available in the student workspace.'
                          : 'Create one record for a plant, then add findings for Initiation, Multiplication, and Rooting in the same place.'}
                  </p>
                  {!search && auth.role === 'RESEARCHER' && <button className="primary-button" onClick={startProject}><Plus size={17} /> Add your first plant</button>}
                </div>
              )}
              {!loading && !error && !projects.length && !isDashboard && !isLearnExplore && !isAssistant && !isLibrary && !isReviewQueue && !isStudyRecords && auth.role === 'RESEARCHER' && (
                <p className="data-note">Your saved records will appear here. Reports are drafts for your review, not published research.</p>
              )}
            </>
          )}
        </div>
      </main>

      {notice && <div className="toast" role="status"><CheckCircle2 size={18} />{notice}</div>}
    </div>
  )
}

function LoginScreen({ onSignIn, onRegister, error }) {
  const [mode, setMode] = useState('login')
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')
  const [selectedRole, setSelectedRole] = useState('RESEARCHER')
  const [requestedRole, setRequestedRole] = useState('RESEARCHER')
  const [accountCreated, setAccountCreated] = useState(false)
  const [registrationResult, setRegistrationResult] = useState(null)
  const [formError, setFormError] = useState('')

  async function submitRegistration(event) {
    event.preventDefault()
    setFormError('')
    if (password !== confirmPassword) {
      setFormError('The passwords do not match.')
      return
    }
    try {
      const result = await onRegister(username, password, requestedRole)
      setRegistrationResult(result)
      setAccountCreated(true)
      setPassword('')
      setConfirmPassword('')
    } catch (registrationError) {
      setFormError(friendlyErrorMessage(registrationError))
    }
  }

  return (
    <main className="login-page">
      <div className="login-card">
        <div className="login-brand"><span className="brand-mark"><Leaf size={21} /></span><strong>Cultures Made Easy</strong></div>
        <p className="eyebrow">SECURE RESEARCH WORKSPACE</p>
        {mode === 'login' ? (
          <form onSubmit={(event) => onSignIn(event, username, password, selectedRole)}>
            <h1>Sign in to continue</h1>
            <p className="login-description">To add or edit plant details, sign in as a Researcher. Choose Authority to review submissions; your account permissions are verified by the server.</p>
            {error && <div className="error-message" role="alert">{error}</div>}
            <div className="role-picker" role="group" aria-label="Choose a sign-in workspace">
              {[
                { role: 'RESEARCHER', label: 'Researcher', description: 'Record and submit plant findings.' },
                { role: 'REVIEWER', label: 'Authority', description: 'Review submissions and approve research.' },
              ].map(({ role, label, description }) => (
                <button
                  key={role}
                  type="button"
                  className={`role-option ${selectedRole === role ? 'selected' : ''}`}
                  aria-pressed={selectedRole === role}
                  onClick={() => setSelectedRole(role)}
                >
                  <strong>{label}</strong>
                  <span>{description}</span>
                </button>
              ))}
            </div>
            <label className="login-field">Username
              <input required autoComplete="username" value={username} onChange={(event) => setUsername(event.target.value)} />
            </label>
            <label className="login-field">Password
              <input required type="password" autoComplete="current-password" value={password} onChange={(event) => setPassword(event.target.value)} />
            </label>
            <button type="submit" className="primary-button login-submit">Sign in as {roleLabel(selectedRole)}</button>
            <p className="login-security-note">Researcher accounts are available immediately for manual plant entry. Authority access requires approval.</p>
            <button className="login-link" type="button" onClick={() => { setMode('register'); setFormError(''); setAccountCreated(false) }}>Create an account</button>
          </form>
        ) : (
          <form onSubmit={submitRegistration}>
            <h1>Create an account</h1>
            <p className="login-description">Researcher accounts are ready immediately. Authority accounts require approval by an existing Authority.</p>
            {accountCreated ? (
              <div className="registration-success" role="status">
                <CheckCircle2 size={22} />
                <strong>{registrationResult?.status === 'PENDING' ? 'Authority request submitted' : 'Account created'}</strong>
                <p>{registrationResult?.message || 'Your account is ready. Sign in with your username and password.'}</p>
                <button className="login-link" type="button" onClick={() => { setMode('login'); setFormError(''); setAccountCreated(false); setRegistrationResult(null) }}>Back to sign in</button>
              </div>
            ) : (
              <>
                {(error || formError) && <div className="error-message" role="alert">{formError || error}</div>}
                <label className="login-field">Account type
                  <select value={requestedRole} onChange={(event) => setRequestedRole(event.target.value)}>
                    <option value="RESEARCHER">Researcher — add and submit findings</option>
                    <option value="REVIEWER">Authority — requires approval</option>
                  </select>
                </label>
                <label className="login-field">Username
                  <input required minLength="3" maxLength="50" pattern="(?:[A-Za-z0-9._]|-)+" autoComplete="username" value={username} onChange={(event) => setUsername(event.target.value)} />
                </label>
                <label className="login-field">Password <small>At least 12 characters</small>
                  <input required minLength="12" maxLength="72" type="password" autoComplete="new-password" value={password} onChange={(event) => setPassword(event.target.value)} />
                </label>
                <label className="login-field">Confirm password
                  <input required type="password" autoComplete="new-password" value={confirmPassword} onChange={(event) => setConfirmPassword(event.target.value)} />
                </label>
                <button type="submit" className="primary-button login-submit">Create account</button>
                <button className="login-link" type="button" onClick={() => { setMode('login'); setFormError('') }}>Already have an account? Sign in</button>
              </>
            )}
          </form>
        )}
      </div>
    </main>
  )
}

function Dashboard({
  projects,
  accountRequests,
  onNew,
  onEdit,
  role,
  onApproveAccountRequest,
  onRejectAccountRequest,
}) {
  if (role === 'REVIEWER') {
    return (
      <AuthorityDashboard
        projects={projects}
        accountRequests={accountRequests}
        onOpenQueue={onEdit}
        onApproveAccountRequest={onApproveAccountRequest}
        onRejectAccountRequest={onRejectAccountRequest}
      />
    )
  }

  const totalFindings = projects.reduce((total, project) => total + getFindingCount(project), 0)
  const totalStageFindings = stages.reduce(
    (total, { key }) => total + projects.filter((project) => project[key]?.trim()).length,
    0,
  )
  const totalCitations = projects.reduce(
    (total, project) => total + (project.citationNotes?.split('\n').filter((line) => line.trim()).length ?? 0),
    0,
  )
  const stageData = stages.map(({ key, label }) => ({
    stage: label,
    plants: projects.filter((project) => project[key]?.trim()).length,
  }))
  const monthlyData = getMonthlyProjects(projects)
  const recentFindings = getRecentFindings(projects)

  return (
    <div className="dashboard-content">
      <section className="metric-grid" aria-label="Research summary">
        <MetricCard label={role === 'STUDENT' ? 'Approved plants' : 'Plant records'} value={projects.length} detail={role === 'STUDENT' ? 'Available for study' : 'Saved research workspaces'} icon={Leaf} />
        <MetricCard label="Findings recorded" value={totalFindings} detail="Stage notes, summaries, and conclusions" icon={BookOpen} />
        <MetricCard label="Stage findings" value={totalStageFindings} detail="Plant records with stage notes" icon={Sprout} />
        <MetricCard label={role === 'REVIEWER' ? 'Awaiting review' : 'References added'} value={role === 'REVIEWER' ? projects.filter((project) => project.approvalStatus === 'SUBMITTED').length : totalCitations} detail={role === 'REVIEWER' ? 'Submitted by researchers' : 'Citation lines across your records'} icon={FileText} />
      </section>

      <section className="dashboard-charts" aria-label="Research charts">
        <div className="chart-card">
          <div className="chart-heading">
            <div><p className="panel-kicker">STAGE COVERAGE</p><h2>Findings by growing stage</h2></div>
            <span>Plant records with notes</span>
          </div>
          {projects.length ? (
            <div className="dashboard-chart">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={stageData} margin={{ top: 12, right: 12, left: -20, bottom: 4 }}>
                  <CartesianGrid stroke="#edf0ea" strokeDasharray="3 3" vertical={false} />
                  <XAxis dataKey="stage" axisLine={false} tickLine={false} tick={{ fill: '#778377', fontSize: 10 }} />
                  <YAxis allowDecimals={false} axisLine={false} tickLine={false} tick={{ fill: '#9aa49a', fontSize: 10 }} />
                  <Tooltip cursor={{ fill: '#f5f8f4' }} />
                  <Bar dataKey="plants" name="Plant records" fill="#6ba77a" radius={[5, 5, 0, 0]} barSize={34} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          ) : <ChartEmpty />}
        </div>

        <div className="chart-card">
          <div className="chart-heading">
            <div><p className="panel-kicker">ACTIVITY</p><h2>New plant records</h2></div>
            <span>Last six months</span>
          </div>
          {projects.length ? (
            <div className="dashboard-chart">
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={monthlyData} margin={{ top: 12, right: 12, left: -20, bottom: 4 }}>
                  <defs>
                    <linearGradient id="recordFill" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="5%" stopColor="#5c9a70" stopOpacity={0.22} />
                      <stop offset="95%" stopColor="#5c9a70" stopOpacity={0} />
                    </linearGradient>
                  </defs>
                  <CartesianGrid stroke="#edf0ea" strokeDasharray="3 3" vertical={false} />
                  <XAxis dataKey="month" axisLine={false} tickLine={false} tick={{ fill: '#778377', fontSize: 10 }} />
                  <YAxis allowDecimals={false} axisLine={false} tickLine={false} tick={{ fill: '#9aa49a', fontSize: 10 }} />
                  <Tooltip />
                  <Area type="monotone" dataKey="projects" name="New records" stroke="#5c9a70" strokeWidth={2.5} fill="url(#recordFill)" />
                </AreaChart>
              </ResponsiveContainer>
            </div>
          ) : <ChartEmpty />}
        </div>
      </section>

      <section className="recent-findings">
        <div className="recent-heading">
          <div><p className="panel-kicker">RECENTLY UPDATED</p><h2>{role === 'STUDENT' ? 'Approved findings to study' : 'Recent findings'}</h2></div>
          {projects.length > 0 && <span>{recentFindings.length} latest notes</span>}
        </div>
        {recentFindings.length ? (
          <div className="finding-list">
            {recentFindings.map(({ project, label, finding }) => (
              <article className="finding-row" key={`${project.id}-${label}`}>
                <div className="finding-marker"><CheckCircle2 size={16} /></div>
                <div className="finding-content">
                  <div className="finding-title"><strong>{label}</strong><span>{project.species}</span></div>
                  <p>{finding.trim().replace(/\s+/g, ' ').slice(0, 180)}{finding.trim().length > 180 ? '…' : ''}</p>
                  <small>Updated {new Date(project.updatedAt || project.createdAt).toLocaleDateString()}</small>
                </div>
                <button className="outline-button" onClick={() => onEdit(project)}>{role === 'STUDENT' ? 'Study record' : 'Open plant record'}</button>
              </article>
            ))}
          </div>
        ) : (
          <div className="recent-empty">
            <p>Your saved stage findings, summaries, and conclusions will appear here.</p>
            {role === 'RESEARCHER'
              ? <button className="primary-button" onClick={onNew}><Plus size={16} /> Add your first plant</button>
              : <span>{role === 'STUDENT' ? 'Approved study materials will appear after review.' : 'No findings have been recorded yet.'}</span>}
          </div>
        )}
      </section>
    </div>
  )
}

function AuthorityDashboard({
  projects,
  accountRequests,
  onOpenQueue,
  onApproveAccountRequest,
  onRejectAccountRequest,
}) {
  const awaitingReview = projects.filter((project) => project.approvalStatus === 'SUBMITTED')
  const approved = projects.filter((project) => project.approvalStatus === 'APPROVED')
  const returned = projects.filter((project) => project.approvalStatus === 'REJECTED')
  const recentSubmissions = awaitingReview
    .slice()
    .sort((a, b) => new Date(b.submittedAt || b.updatedAt) - new Date(a.submittedAt || a.updatedAt))
    .slice(0, 5)

  return (
    <div className="dashboard-content">
      <section className="metric-grid authority-metric-grid" aria-label="Authority review summary">
        <MetricCard label="All plant records" value={projects.length} detail="Research visible to Authority" icon={Leaf} />
        <MetricCard label="Awaiting review" value={awaitingReview.length} detail="Submitted by researchers" icon={FileText} />
        <MetricCard label="Account requests" value={accountRequests.length} detail="Authority access awaiting approval" icon={Activity} />
        <MetricCard label="Approved" value={approved.length} detail="Research cleared for study" icon={CheckCircle2} />
        <MetricCard label="Returned" value={returned.length} detail="Needs researcher updates" icon={Activity} />
      </section>

      <section className="recent-findings" aria-label="Submissions awaiting review">
        <div className="recent-heading">
          <div><p className="panel-kicker">REVIEW WORKFLOW</p><h2>Submissions awaiting review</h2></div>
          <button className="outline-button" type="button" onClick={onOpenQueue}>Open review queue</button>
        </div>
        {recentSubmissions.length ? (
          <div className="finding-list">
            {recentSubmissions.map((project) => (
              <article className="finding-row" key={project.id}>
                <div className="finding-marker"><FileText size={16} /></div>
                <div className="finding-content">
                  <div className="finding-title"><strong>{project.species}</strong><span>{project.variety || 'Variety not specified'}</span></div>
                  <p>{project.objective || project.explant || 'Plant research submitted for review.'}</p>
                  <small>Submitted {new Date(project.submittedAt || project.updatedAt || project.createdAt).toLocaleDateString()}</small>
                </div>
                <button className="outline-button" type="button" onClick={onOpenQueue}>Review submissions</button>
              </article>
            ))}
          </div>
        ) : (
          <div className="recent-empty">
            <p>No plant research is waiting for Authority review.</p>
            <span>New submissions will appear here.</span>
          </div>
        )}
      </section>

      <section className="recent-findings" aria-label="Authority account requests">
        <div className="recent-heading">
          <div><p className="panel-kicker">ACCOUNT WORKFLOW</p><h2>Authority access requests</h2></div>
          <span>{accountRequests.length} waiting</span>
        </div>
        {accountRequests.length ? (
          <div className="review-queue">
            {accountRequests.map((request) => (
              <AuthorityAccountRequest
                key={request.username}
                request={request}
                onApprove={onApproveAccountRequest}
                onReject={onRejectAccountRequest}
              />
            ))}
          </div>
        ) : (
          <div className="recent-empty">
            <p>No Authority account requests are waiting for approval.</p>
            <span>New requests from the sign-up page will appear here.</span>
          </div>
        )}
      </section>
    </div>
  )
}

function AuthorityAccountRequest({ request, onApprove, onReject }) {
  const [comments, setComments] = useState('')

  function submitRejection(event) {
    event.preventDefault()
    if (comments.trim()) onReject(request.username, comments.trim())
  }

  return (
    <article className="review-card">
      <div className="review-card-heading">
        <div>
          <p className="panel-kicker">AUTHORITY ACCESS</p>
          <h2>{request.username}</h2>
          <p>Requested {request.createdAt ? new Date(request.createdAt).toLocaleDateString() : 'date unavailable'}</p>
        </div>
        <span className="approval-badge submitted">PENDING</span>
      </div>
      <form onSubmit={submitRejection}>
        <label className="review-comment-field">Reason for rejection (required to reject)
          <textarea
            required
            rows={2}
            value={comments}
            onChange={(event) => setComments(event.target.value)}
            placeholder="Explain why this Authority request cannot be approved."
          />
          {!comments.trim() && <span className="review-reject-hint">Enter a reason above to enable Reject request.</span>}
        </label>
        <div className="review-actions">
          <span>Approval grants Authority review permissions.</span>
          <div>
            <button className="primary-button" type="button" onClick={() => onApprove(request.username)}>Approve Authority</button>
            <button className="reject-button" type="submit" disabled={!comments.trim()}>Reject request</button>
          </div>
        </div>
      </form>
    </article>
  )
}

function ResourceLogo({ resource }) {
  const [unavailable, setUnavailable] = useState(false)
  return (
    <span className="resource-logo" aria-hidden="true">
      {unavailable
        ? <span>{resource.shortName}</span>
        : <img src={resource.logoUrl} alt="" loading="lazy" onError={() => setUnavailable(true)} />}
    </span>
  )
}

function PaperResultList({ papers, projects, activeProjectId, onSaveCitation, canSaveCitation, comparedIds = [], onToggleCompare, referenceOnly = false }) {
  if (!papers.length) return null
  return (
    <div className="paper-results">
      {papers.map((paper, index) => {
        const articleUrl = paper.url || (paper.doi ? `https://doi.org/${paper.doi}` : null)
        const authors = paper.authors || 'Authors not listed by the index'
        const sourceEvidence = (
          <>
            {paper.abstract && <p className="paper-abstract">{paper.abstract}</p>}
            {paper.full_text_examined && paper.full_text_evidence?.length > 0 && (
              <div className="paper-source-passages">
                <strong>Retrieved PMC open-access excerpts</strong>
                {paper.full_text_evidence.map((passage, passageIndex) => (
                  <blockquote key={`${passage.section}-${passageIndex}`}>
                    <span>{passage.section}</span>
                    <p>{passage.quote}</p>
                  </blockquote>
                ))}
              </div>
            )}
            {paper.full_text_examined && paper.full_text_evidence?.length === 0 && (
              <p className="paper-fulltext-status">PMC open-access full text was retrieved, but no matching stage or hormone passages were selected.</p>
            )}
            {paper.full_text_status && !['not_attempted', 'examined'].includes(paper.full_text_status) && (
              <p className="paper-fulltext-status">Full text could not be retrieved for analysis ({paper.full_text_status.replaceAll('_', ' ')}); this record was evaluated from its indexed abstract only.</p>
            )}
          </>
        )
        return (
          <article className="paper-card" key={`${paper.doi || paper.pmid || paper.title}-${index}`}>
            <div className="paper-card-heading">
              <span className={paper.open_access ? 'open-access-badge' : 'access-status-badge'}>
                {paper.open_access ? <><CheckCircle2 size={13} /> Open access in index</> : 'Publisher access may require a subscription'}
              </span>
              <span className="paper-type-badge">{getPaperType(paper)}</span>
              {paper.year && <span className="paper-year">{paper.year}</span>}
            </div>
            <h3>{articleUrl ? <a href={articleUrl} target="_blank" rel="noreferrer">{cleanResearchTitle(paper.title)}</a> : cleanResearchTitle(paper.title)}</h3>
            <p className="paper-authors">{authors}</p>
            <p className="paper-journal">{paper.journal || 'Journal not listed'}{paper.source ? ` · ${paper.source}` : ''}</p>
            {referenceOnly ? (
              <details className="paper-reference-evidence">
                <summary>View abstract and retrieved excerpts</summary>
                {sourceEvidence}
              </details>
            ) : sourceEvidence}
            {paper.doi && <p className="paper-doi">DOI: {paper.doi}</p>}
            <p className="paper-verification-note">{paper.peer_review_status || 'Peer-review status has not been independently verified.'}</p>
            <div className="paper-card-actions">
              {articleUrl && <a className="outline-button" href={articleUrl} target="_blank" rel="noreferrer">Original publication <ExternalLink size={14} /></a>}
              {paper.record_url && <a className="text-link-button" href={paper.record_url} target="_blank" rel="noreferrer">{paper.source?.startsWith('PubMed') ? 'PubMed record' : 'Europe PMC record'} <ExternalLink size={13} /></a>}
              {paper.full_text_url && <a className="text-link-button" href={paper.full_text_url} target="_blank" rel="noreferrer">Full text <ExternalLink size={13} /></a>}
              {onToggleCompare && (
                <button className="text-link-button" type="button" aria-pressed={comparedIds.includes(getPaperId(paper))} onClick={() => onToggleCompare(paper)}>
                  {comparedIds.includes(getPaperId(paper)) ? 'Remove from comparison' : 'Compare paper'}
                </button>
              )}
              {canSaveCitation && projects.length > 0 && (
                <button className="primary-button small-button" onClick={() => onSaveCitation(projects.find((project) => String(project.id) === activeProjectId), paper)}>
                  <Plus size={14} /> Add citation to plant
                </button>
              )}
            </div>
          </article>
        )
      })}
    </div>
  )
}


function LearnExplore({ projects, onSaveCitation, canSaveCitation }) {
  const [query, setQuery] = useState('')
  const [selectedTopic, setSelectedTopic] = useState('')
  const [selectedProjectId, setSelectedProjectId] = useState('')
  const [papers, setPapers] = useState([])
  const [searching, setSearching] = useState(false)
  const [searched, setSearched] = useState(false)
  const [error, setError] = useState('')
  const [yearFilter, setYearFilter] = useState('all')
  const [speciesFilter, setSpeciesFilter] = useState('')
  const [stageFilter, setStageFilter] = useState('all')
  const [typeFilter, setTypeFilter] = useState('all')
  const [comparedIds, setComparedIds] = useState([])
  const [compareMessage, setCompareMessage] = useState('')

  const activeProjectId = projects.some((project) => String(project.id) === selectedProjectId)
    ? selectedProjectId
    : String(projects[0]?.id ?? '')

  async function searchLiterature(searchTerm) {
    const term = searchTerm.trim()
    if (term.length < 2) {
      setError('Enter at least two characters to search.')
      return
    }

    setSearching(true)
    setError('')
    setSearched(true)
    setYearFilter('all')
    setSpeciesFilter('')
    setStageFilter('all')
    setTypeFilter('all')
    setComparedIds([])
    setCompareMessage('')
    try {
      const params = new URLSearchParams({ q: term, page_size: '25' })
      const response = await fetch(`${LITERATURE_URL}?${params}`)
      if (!response.ok) throw new Error(`The literature service returned HTTP ${response.status}. Please try again later.`)
      const data = await response.json()
      if (!Array.isArray(data.results)) throw new Error('The literature service returned an unexpected response.')
      setPapers(data.results)
    } catch (searchError) {
      setPapers([])
      setError(searchError.message === 'Failed to fetch'
        ? 'Cannot reach the local literature service. Check that it is running on port 8000.'
        : searchError.message)
    } finally {
      setSearching(false)
    }
  }

  function submitSearch(event) {
    event.preventDefault()
    setSelectedTopic('')
    searchLiterature(query)
  }

  function searchTopic(topic) {
    setSelectedTopic(topic.title)
    setQuery(topic.query)
    searchLiterature(topic.query)
  }

  function toggleComparison(paper) {
    const id = getPaperId(paper)
    setComparedIds((current) => {
      if (current.includes(id)) return current.filter((item) => item !== id)
      if (current.length >= 3) {
        setCompareMessage('Compare up to three papers at a time.')
        return current
      }
      setCompareMessage('')
      return [...current, id]
    })
  }

  const yearOptions = useMemo(
    () => [...new Set(papers.map((paper) => paper.year).filter(Boolean))].sort((a, b) => Number(b) - Number(a)),
    [papers],
  )
  const typeOptions = useMemo(
    () => [...new Set(papers.map(getPaperType))].sort(),
    [papers],
  )
  const visiblePapers = useMemo(() => papers.filter((paper) => {
    const searchableText = `${paper.title || ''} ${paper.abstract || ''}`.toLowerCase()
    if (yearFilter !== 'all' && String(paper.year) !== yearFilter) return false
    if (speciesFilter.trim() && !searchableText.includes(speciesFilter.trim().toLowerCase())) return false
    if (stageFilter !== 'all') {
      const stage = researchStages.find((item) => item.value === stageFilter)
      if (stage && !stage.terms.some((term) => searchableText.includes(term))) return false
    }
    if (typeFilter !== 'all' && getPaperType(paper) !== typeFilter) return false
    return true
  }), [papers, yearFilter, speciesFilter, stageFilter, typeFilter])
  const comparedPapers = papers.filter((paper) => comparedIds.includes(getPaperId(paper)))

  const resourceQuery = query.trim() || 'plant tissue culture'

  return (
    <div className="learn-explore">
      <section className="learn-search-panel">
        <div className="learn-search-copy">
          <div className="learn-search-icon"><GraduationCap size={22} /></div>
          <div>
            <p className="panel-kicker">LEARN FROM TRUSTED SOURCES</p>
            <h2>Explore plant tissue culture</h2>
            <p>Search indexed publications by plant, common or scientific name, stage, growth regulator, or topic.</p>
          </div>
        </div>
        <form className="literature-search-form" onSubmit={submitSearch}>
          <label className="literature-search-input">
            <Search size={18} />
            <input
              aria-label="Search learning topics and research papers"
              minLength={2}
              placeholder="e.g. Banana micropropagation"
              value={query}
              onChange={(event) => setQuery(event.target.value)}
            />
          </label>
          <button type="submit" className="primary-button" disabled={searching}>{searching ? 'Searching…' : 'Search literature'}</button>
        </form>
        {error && <p className="literature-error" role="alert">{error}</p>}
        <p className="source-note">Paper metadata is retrieved from Europe PMC, with official PubMed fallback if it is unavailable. Search results are not an endorsement; check each original publication and its methods.</p>
      </section>

      <section className="learning-section">
        <div className="learning-section-heading">
          <div><p className="panel-kicker">START WITH A SUBJECT</p><h2>Topic-based learning</h2></div>
          {selectedTopic && <span>Searching: {selectedTopic}</span>}
        </div>
        <div className="learning-topic-grid">
          {learningTopics.map((topic, index) => (
            <button className={`learning-topic-card ${selectedTopic === topic.title ? 'selected' : ''}`} key={topic.title} type="button" onClick={() => searchTopic(topic)}>
              <span className="topic-number">{String(index + 1).padStart(2, '0')}</span>
              <strong>{topic.title}</strong>
              <span>{topic.description}</span>
              <span className="topic-action">Find related papers <ExternalLink size={13} /></span>
            </button>
          ))}
        </div>
      </section>

      <section className="learning-section">
        <div className="learning-section-heading">
          <div><p className="panel-kicker">OFFICIAL SCIENTIFIC PLATFORMS</p><h2>Trusted places to explore</h2></div>
        </div>
        <div className="learning-resource-grid">
          {learningResources.map((resource) => (
            <article className="learning-resource-card" key={resource.name}>
              <div className="resource-card-heading">
                <ResourceLogo resource={resource} />
                <span className="resource-category">{resource.category}</span>
              </div>
              <h3>{resource.name}</h3>
              <p>{resource.description}</p>
              <a className="outline-button" href={resource.buildUrl(resourceQuery)} target="_blank" rel="noreferrer">
                Visit Website <ExternalLink size={14} />
              </a>
            </article>
          ))}
        </div>
      </section>

      <section className="learn-results-section">
        <div className="learning-section-heading">
          <div><p className="panel-kicker">PAPER DISCOVERY</p><h2>Research publications</h2></div>
          {canSaveCitation && projects.length > 0 && (
            <label className="save-reference-select">
              <span>Save citations to</span>
              <select aria-label="Choose a plant record for citations" value={activeProjectId} onChange={(event) => setSelectedProjectId(event.target.value)}>
                {projects.map((project) => <option key={project.id} value={project.id}>{project.species}</option>)}
              </select>
            </label>
          )}
        </div>
        <div className="learning-search-integrity">
          <SlidersHorizontal size={16} />
          <span>Results come from Europe PMC or PubMed (NCBI) records. Publication type is shown as indexed; peer-review status is not independently verified. Stage and species filters match title/abstract text only.</span>
        </div>
        {papers.length > 0 && (
          <div className="learning-filters" aria-label="Filter research papers">
            <label>Year
              <select value={yearFilter} onChange={(event) => setYearFilter(event.target.value)}>
                <option value="all">Any year</option>
                {yearOptions.map((year) => <option key={year} value={String(year)}>{year}</option>)}
              </select>
            </label>
            <label>Plant or species
              <input value={speciesFilter} onChange={(event) => setSpeciesFilter(event.target.value)} placeholder="Filter title or abstract" />
            </label>
            <label>Research stage
              <select value={stageFilter} onChange={(event) => setStageFilter(event.target.value)}>
                <option value="all">Any stage</option>
                {researchStages.map((stage) => <option key={stage.value} value={stage.value}>{stage.label}</option>)}
              </select>
            </label>
            <label>Publication type
              <select value={typeFilter} onChange={(event) => setTypeFilter(event.target.value)}>
                <option value="all">Any type</option>
                {typeOptions.map((type) => <option key={type} value={type}>{type}</option>)}
              </select>
            </label>
          </div>
        )}
        {papers.length > 0 && (
          <div className="paper-results-heading">
            <div><p className="panel-kicker">EUROPE PMC RESULTS</p><h3>{visiblePapers.length} of {papers.length} {papers.length === 1 ? 'publication' : 'publications'}</h3></div>
          </div>
        )}
        {compareMessage && <p className="literature-error" role="status">{compareMessage}</p>}
        {comparedPapers.length > 0 && (
          <section className="paper-comparison" aria-label="Compare selected research papers">
            <div className="comparison-heading">
              <div><p className="panel-kicker">SOURCE-BASED COMPARISON</p><h3>Compare selected papers</h3></div>
              <button className="text-link-button" type="button" onClick={() => setComparedIds([])}>Clear comparison</button>
            </div>
            <p className="comparison-caveat">Compare the indexed abstracts and open each original paper for experimental methods. Hormone concentrations are not automatically extracted or inferred here.</p>
            <div className="comparison-grid">
              {comparedPapers.map((paper) => (
                <article className="comparison-card" key={getPaperId(paper)}>
                  <span>{paper.year || 'Year not indexed'} · {getPaperType(paper)}</span>
                  <h4>{cleanResearchTitle(paper.title)}</h4>
                  <p>{paper.authors || 'Authors not listed by the index'}</p>
                  <p>{paper.journal || 'Journal not listed'}</p>
                  <div className="comparison-abstract">{paper.abstract || 'No abstract provided by the index.'}</div>
                  {paper.url && <a href={paper.url} target="_blank" rel="noreferrer">Open original source <ExternalLink size={13} /></a>}
                </article>
              ))}
            </div>
          </section>
        )}
        <PaperResultList
          papers={visiblePapers}
          projects={projects}
          activeProjectId={activeProjectId}
          onSaveCitation={onSaveCitation}
          canSaveCitation={canSaveCitation}
          comparedIds={comparedIds}
          onToggleCompare={toggleComparison}
        />
        {searched && !searching && !error && visiblePapers.length === 0 && (
          <div className="paper-empty"><BookOpen size={19} /><p>{papers.length ? 'No papers match these filters. Adjust or clear a filter.' : 'No indexed papers found. Try a broader plant name or topic.'}</p></div>
        )}
        {!searched && <div className="paper-empty"><Search size={19} /><p>Search for a plant or choose a topic to load real publication records. No sample papers are shown.</p></div>}
        {papers.length > 0 && <p className="learning-hormone-note">Compare hormone concentrations and experimental results in the original article. This app does not infer or generate experimental values.</p>}
      </section>
    </div>
  )
}

function ResearchLibrary({ projects, onSaveCitation, onCreateProject, canSaveCitation, canCreateProject }) {
  const [query, setQuery] = useState('')
  const [selectedProjectId, setSelectedProjectId] = useState('')
  const [papers, setPapers] = useState([])
  const [searching, setSearching] = useState(false)
  const [searched, setSearched] = useState(false)
  const [error, setError] = useState('')

  const activeProjectId = projects.some((project) => String(project.id) === selectedProjectId)
    ? selectedProjectId
    : String(projects[0]?.id ?? '')

  async function searchLiterature(event) {
    event.preventDefault()
    const searchTerm = query.trim()
    if (searchTerm.length < 2) {
      setError('Enter at least two characters to search.')
      return
    }

    setSearching(true)
    setError('')
    setSearched(true)
    try {
      const params = new URLSearchParams({ q: searchTerm, page_size: '15' })
      const response = await fetch(`${LITERATURE_URL}?${params}`)
      if (!response.ok) throw new Error(`The literature service returned HTTP ${response.status}. Please try again later.`)
      const data = await response.json()
      setPapers(data.results)
    } catch (searchError) {
      setPapers([])
      setError(searchError.message === 'Failed to fetch'
        ? 'Cannot reach the local literature service. Check that it is running on port 8000.'
        : searchError.message)
    } finally {
      setSearching(false)
    }
  }

  return (
    <section className="literature-library">
      <div className="literature-search-card">
        <div className="literature-intro">
          <div className="literature-icon"><BookOpen size={20} /></div>
          <div><h2>Find published plant studies</h2><p>Search scientific literature indexed by Europe PMC, with a PubMed fallback when that service is unavailable.</p></div>
        </div>
        <form className="literature-search-form" onSubmit={searchLiterature}>
          <label className="literature-search-input">
            <Search size={18} />
            <input
              aria-label="Search research papers"
              minLength={2}
              placeholder="e.g. Musa acuminata micropropagation"
              value={query}
              onChange={(event) => setQuery(event.target.value)}
            />
          </label>
          <button type="submit" className="primary-button" disabled={searching}>{searching ? 'Searching…' : 'Search papers'}</button>
        </form>
        {error && <p className="literature-error" role="alert">{error}</p>}
        <p className="source-note">Results are provided by Europe PMC or PubMed (NCBI). Publication type and access details reflect indexed metadata; peer-review status is not independently verified. Always review the original paper.</p>
      </div>

      {papers.length > 0 && (
        <div className="paper-results-heading">
          <div><p className="panel-kicker">LITERATURE SEARCH</p><h2>{papers.length} indexed {papers.length === 1 ? 'publication' : 'publications'}</h2></div>
          {canSaveCitation && projects.length > 0 && (
            <label className="save-reference-select">
              <span>Save citations to</span>
              <select aria-label="Choose a plant record for citations" value={activeProjectId} onChange={(event) => setSelectedProjectId(event.target.value)}>
                {projects.map((project) => <option key={project.id} value={project.id}>{project.species}</option>)}
              </select>
            </label>
          )}
        </div>
      )}

      {papers.length > 0 ? (
        <PaperResultList papers={papers} projects={projects} activeProjectId={activeProjectId} onSaveCitation={onSaveCitation} canSaveCitation={canSaveCitation} />
      ) : searched && !searching && !error ? (
        <div className="paper-empty"><BookOpen size={19} /><p>No papers found. Try a broader plant name or research topic.</p></div>
      ) : !searched ? (
        <div className="paper-empty"><Search size={19} /><p>Search to see related studies here. Your results will not be treated as proof for your own experiment.</p></div>
      ) : null}

      {!projects.length && canCreateProject && (
        <div className="library-project-hint">
          <span>Want to keep a paper with your own plant findings?</span>
          <button className="outline-button" onClick={onCreateProject}>Create a plant record</button>
        </div>
      )}
    </section>
  )
}

function MetricCard({ label, value, detail, icon: Icon }) {
  return (
    <article className="metric-card">
      <span className="metric-icon"><Icon size={19} /></span>
      <div><p>{label}</p><strong>{value}</strong><small>{detail}</small></div>
    </article>
  )
}

function ChartEmpty() {
  return (
    <div className="chart-empty">
      <Sprout size={19} />
      <span>Save plant records to see real research data here.</span>
    </div>
  )
}

function ReviewQueue({ projects, onReview, onHistory }) {
  if (!projects.length) {
    return (
      <div className="empty-card">
        <div className="empty-illustration"><CheckCircle2 size={26} /></div>
        <h2>Nothing waiting for review</h2>
        <p>Research appears here after its author submits it. Decisions and reviewer notes are recorded in the audit history.</p>
      </div>
    )
  }
  return <section className="review-queue">{projects.map((project) => <ReviewCard key={project.id} project={project} onReview={onReview} onHistory={onHistory} />)}</section>
}

function ReviewCard({ project, onReview, onHistory }) {
  const [comments, setComments] = useState('')
  const [history, setHistory] = useState(null)
  const [historyError, setHistoryError] = useState('')
  const [loadingHistory, setLoadingHistory] = useState(false)

  async function toggleHistory() {
    if (history) {
      setHistory(null)
      return
    }
    setLoadingHistory(true)
    setHistoryError('')
    try {
      setHistory(await onHistory(project))
    } catch (error) {
      setHistoryError(error.message)
    } finally {
      setLoadingHistory(false)
    }
  }

  return (
    <article className="review-card">
      <div className="review-card-heading">
        <div><p className="panel-kicker">SUBMITTED FOR APPROVAL</p><h2>{project.species}</h2><p>{project.variety || 'Variety not specified'} · {project.explant} · Researcher: {project.ownerUsername}</p></div>
        <span className="approval-badge submitted">SUBMITTED</span>
      </div>
      {project.objective && <p className="review-objective"><strong>Research objective</strong>{project.objective}</p>}
      <div className="review-stage-grid">
        {stages.map(({ key, label }) => (
          <section key={key}><h3>{label}</h3><p>{project[key]?.trim() || 'No findings provided for this stage.'}</p></section>
        ))}
      </div>
      {project.overallFindings && <section className="review-extra"><h3>Overall findings</h3><p>{project.overallFindings}</p></section>}
      {project.conclusion && <section className="review-extra"><h3>Conclusion</h3><p>{project.conclusion}</p></section>}
      {project.citationNotes && <section className="review-extra"><h3>References provided</h3><p>{project.citationNotes}</p></section>}
      <label className="review-comment-field">Reviewer comments<textarea value={comments} onChange={(event) => setComments(event.target.value)} rows="3" placeholder="Leave actionable feedback. A reason is required to reject." /></label>
      <div className="review-actions">
        <button className="outline-button" type="button" onClick={toggleHistory} disabled={loadingHistory}>{loadingHistory ? 'Loading history…' : history ? 'Hide audit history' : 'View audit history'}</button>
        <div>
          <button className="reject-button" type="button" onClick={() => onReview(project, 'REJECT', comments)} disabled={!comments.trim()}>Return with comments</button>
          <button className="primary-button" type="button" onClick={() => onReview(project, 'APPROVE', comments)}>Approve research</button>
        </div>
      </div>
      {historyError && <p className="literature-error" role="alert">{historyError}</p>}
      {history && (
        <ol className="audit-history">
          {history.map((event) => (
            <li key={event.id}><strong>{event.action}</strong><span>{event.actorUsername} · {new Date(event.occurredAt).toLocaleString()}</span>{event.comments && <p>{event.comments}</p>}</li>
          ))}
        </ol>
      )}
    </article>
  )
}

function ProjectCard({ project, isReport, onEdit, onSubmit, canEdit }) {
  const approvalStatus = project.approvalStatus || 'DRAFT'
  return (
    <article className="project-card">
      <div className="project-card-top">
        <div className="project-plant-icon"><Leaf size={19} /></div>
        <div className="project-title">
          <h2>{project.species}</h2>
          <p>{project.variety || 'Variety not specified'} <span>·</span> {project.explant}</p>
        </div>
        <span className={`approval-badge ${approvalStatus.toLowerCase()}`}>{approvalStatus.replace('_', ' ')}</span>
      </div>
      {project.objective && <p className="project-objective">{project.objective}</p>}
      <div className="stage-progress">
        {stages.map(({ key, label, icon: Icon }) => (
          <span className={project[key]?.trim() ? 'stage-done' : ''} key={key}>
            <Icon size={15} />{label}
            {project[key]?.trim() && <CheckCircle2 size={13} />}
          </span>
        ))}
      </div>
      {project.reviewerComments && (
        <div className="reviewer-feedback"><strong>Authority feedback</strong><p>{project.reviewerComments}</p></div>
      )}
      {!canEdit && (
        <details className="study-details">
          <summary>Read findings, conclusion, and references</summary>
          {stages.map(({ key, label }) => project[key]?.trim() && (
            <section key={key}><h3>{label}</h3><p>{project[key]}</p></section>
          ))}
          {project.overallFindings && <section><h3>Overall findings</h3><p>{project.overallFindings}</p></section>}
          {project.conclusion && <section><h3>Conclusion</h3><p>{project.conclusion}</p></section>}
          {project.citationNotes && <section><h3>References</h3><p>{project.citationNotes}</p></section>}
          {approvalStatus === 'APPROVED' && <p className="approved-by">Approved by {project.reviewedBy || 'research authority'}{project.reviewedAt ? ` on ${new Date(project.reviewedAt).toLocaleDateString()}` : ''}</p>}
        </details>
      )}
      <div className="project-card-bottom">
        <span>{projectProgress(project)} <span className="separator">·</span> Updated {new Date(project.updatedAt || project.createdAt).toLocaleDateString()}</span>
        <div className="card-actions">
          {canEdit && approvalStatus !== 'SUBMITTED' && approvalStatus !== 'APPROVED' && (
            <button className="outline-button" onClick={onEdit}><Pencil size={15} /> Add or edit findings</button>
          )}
          {isReport && (
            <button className="primary-button small-button" onClick={() => downloadReport(project)}>
              <Download size={15} /> Download {approvalStatus === 'APPROVED' ? 'approved' : 'draft'} report
            </button>
          )}
          {canEdit && approvalStatus !== 'SUBMITTED' && approvalStatus !== 'APPROVED' && onSubmit && (
            <button className="primary-button small-button" onClick={onSubmit}><CheckCircle2 size={14} /> Submit for authority review</button>
          )}
        </div>
      </div>
    </article>
  )
}

function ResearchEditor({ form, setForm, projectId, saving, error, onSave, onCancel }) {
  function updateField(event) {
    setForm((current) => ({ ...current, [event.target.name]: event.target.value }))
  }

  return (
    <form className="research-form" onSubmit={onSave}>
      <div className="editor-heading">
        <button type="button" className="back-button" onClick={onCancel}><ChevronLeft size={17} /> Back to research</button>
        <p className="eyebrow">{projectId ? 'CONTINUE YOUR RECORD' : 'NEW PLANT RECORD'}</p>
        <h1>{projectId ? `Research: ${form.species}` : 'Keep all your findings together'}</h1>
        <p className="page-description">Add what you know now and save. You can come back to this plant record as your work progresses.</p>
      </div>

      {error && <div className="error-message" role="alert">{error}</div>}

      <section className="form-section">
        <div className="section-heading"><span>1</span><div><h2>Plant details</h2><p>Identify the plant and what you are studying.</p></div></div>
        <div className="field-grid">
          <label>Plant species <em>Required</em><input name="species" required value={form.species} onChange={updateField} placeholder="e.g. Musa acuminata" /></label>
          <label>Variety <small>Optional</small><input name="variety" value={form.variety} onChange={updateField} placeholder="e.g. Grand Nain" /></label>
          <label>Starting plant sample (explant) <em>Required</em>
            <select name="explant" required value={form.explant} onChange={updateField}>
              <option value="">Choose a sample type</option><option>Shoot tip</option><option>Nodal segment</option><option>Leaf</option><option>Meristem</option><option>Mature embryo</option><option>Other</option>
            </select>
          </label>
          <label>Research objective <small>Optional</small><input name="objective" value={form.objective} onChange={updateField} placeholder="What are you trying to learn?" /></label>
        </div>
      </section>

      <section className="form-section">
        <div className="section-heading"><span>2</span><div><h2>Findings at each stage</h2><p>All three stages belong to this plant record. Leave a stage blank until you have results.</p></div></div>
        <div className="stage-fields">
          {stages.map(({ key, label, icon: Icon }, index) => (
            <label className="stage-field" key={key}>
              <span className="stage-field-title"><span className="stage-icon"><Icon size={17} /></span><span>{index + 1}. {label}</span><small>Optional</small></span>
              <textarea name={key} value={form[key]} onChange={updateField} rows="4" placeholder={`Record your ${label.toLowerCase()} method, conditions, observations, and results…`} />
            </label>
          ))}
        </div>
      </section>

      <section className="form-section">
        <div className="section-heading"><span>3</span><div><h2>Summary and references</h2><p>Capture your overall findings and where the supporting information came from.</p></div></div>
        <label className="full-field">Overall findings<textarea name="overallFindings" value={form.overallFindings} onChange={updateField} rows="4" placeholder="What did you observe across the stages?" /></label>
        <label className="full-field">Conclusion<textarea name="conclusion" value={form.conclusion} onChange={updateField} rows="3" placeholder="What can you conclude from your work so far?" /></label>
        <label className="full-field">References and citations<textarea name="citationNotes" value={form.citationNotes} onChange={updateField} rows="3" placeholder="Add paper titles, authors, DOI links, or other sources (one per line)." /></label>
      </section>

      <div className="save-bar">
        <p><BookOpen size={16} /> Saved to your plant research workspace. This creates a draft record, not a journal publication.</p>
        <div><button type="button" className="outline-button" onClick={onCancel}>Cancel</button><button type="submit" className="primary-button" disabled={saving}>{saving ? 'Saving…' : <><CheckCircle2 size={16} /> Save research</>}</button></div>
      </div>
    </form>
  )
}

export default App
