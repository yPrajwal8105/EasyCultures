import { useEffect, useState } from 'react'
import {
  BarChart3, FlaskConical, LayoutDashboard, LibraryBig, Microscope,
  Settings, Search, Sprout, ClipboardCheck, FileText, Plus, Leaf,
  Bell, ChevronDown, ArrowUpRight, Download, SlidersHorizontal,
  CheckCircle2, Clock3, TrendingUp
} from 'lucide-react'
import {
  BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer,
  AreaChart, Area
} from 'recharts'

const nav = [
  { label: 'Dashboard', icon: LayoutDashboard },
  { label: 'New Analysis', icon: Plus },
  { label: 'Research Papers', icon: LibraryBig },
  { label: 'Formulation Comparison', icon: SlidersHorizontal },
  { label: 'Initiation', icon: Sprout },
  { label: 'Multiplication', icon: TrendingUp },
  { label: 'Rooting', icon: Microscope },
  { label: 'Experimental Validation', icon: ClipboardCheck },
  { label: 'My Formulations', icon: FlaskConical },
  { label: 'Reports', icon: FileText },
]

const chartData = [
  { name: 'W1', initiation: 42, multiplication: 58, rooting: 35 },
  { name: 'W2', initiation: 48, multiplication: 64, rooting: 41 },
  { name: 'W3', initiation: 55, multiplication: 71, rooting: 49 },
  { name: 'W4', initiation: 61, multiplication: 76, rooting: 57 },
  { name: 'W5', initiation: 68, multiplication: 82, rooting: 64 },
  { name: 'W6', initiation: 73, multiplication: 88, rooting: 69 },
]

const hormones = [
  { name: 'BAP', value: 72 },
  { name: 'Kinetin', value: 48 },
  { name: 'IBA', value: 64 },
  { name: 'NAA', value: 56 },
  { name: 'TDZ', value: 38 },
]

const recent = [
  { plant: 'Musa acuminata', explant: 'Shoot tip', stage: 'Multiplication', date: 'Dec 12, 2026', status: 'Analyzing' },
  { plant: 'Withania somnifera', explant: 'Nodal segment', stage: 'Rooting', date: 'Dec 10, 2026', status: 'Validated' },
  { plant: 'Oryza sativa', explant: 'Mature embryo', stage: 'Initiation', date: 'Dec 08, 2026', status: 'Complete' },
]

function App() {
  const [active, setActive] = useState('Dashboard')
  const [showModal, setShowModal] = useState(false)
  const [notice, setNotice] = useState('')
  const [form, setForm] = useState({ species: '', variety: '', explant: '', stage: 'Initiation', objective: '' })

  useEffect(() => {
    if (!notice) return
    const timer = setTimeout(() => setNotice(''), 3500)
    return () => clearTimeout(timer)
  }, [notice])

  async function createAnalysis(e) {
    e.preventDefault()
    try {
      const response = await fetch('http://localhost:8080/api/analyses', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(form),
      })
      if (!response.ok) throw new Error('Could not create analysis')
      setShowModal(false)
      setNotice('Analysis created — literature evidence is required before recommendations.')
    } catch (error) {
      setNotice(error.message)
    }
  }

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand"><div className="brand-mark"><Leaf size={21} /></div><span>EasyCultures</span></div>
        <div className="nav-label">WORKSPACE</div>
        <nav>
          {nav.map(({ label, icon: Icon }) => (
            <button key={label} className={`nav-item ${active === label ? 'active' : ''}`} onClick={() => setActive(label)}>
              <Icon size={18} /><span>{label}</span>
            </button>
          ))}
        </nav>
        <button className="nav-item settings"><Settings size={18} /><span>Settings</span></button>
        <div className="profile">
          <div className="avatar">PY</div>
          <div><strong>Prajwal Yadav</strong><small>Research account</small></div>
          <ChevronDown size={15} />
        </div>
      </aside>

      <main>
        <header className="topbar">
          <div className="search"><Search size={18} /><input aria-label="Search" placeholder="Search plants, papers or formulations..." /></div>
          <div className="top-actions"><button className="icon-btn" aria-label="Notifications"><Bell size={18} /><i /></button><button className="new-button" onClick={() => setShowModal(true)}><Plus size={17} /> New Analysis</button></div>
        </header>

        <div className="content">
          <div className="page-heading">
            <div><p className="eyebrow">RESEARCH WORKSPACE</p><h1>{active}</h1></div>
            <button className="outline-button"><Download size={16} /> Export report</button>
          </div>

          {active === 'Dashboard' ? <Dashboard onNew={() => setShowModal(true)} /> : (
            <SectionPlaceholder title={active} onNew={() => setShowModal(true)} />
          )}
        </div>
      </main>

      {showModal && (
        <div className="modal-backdrop" onMouseDown={() => setShowModal(false)}>
          <form className="modal" onMouseDown={(e) => e.stopPropagation()} onSubmit={createAnalysis}>
            <div className="modal-head"><div><p className="eyebrow">NEW PLANT ANALYSIS</p><h2>Research details</h2></div><button type="button" className="close" onClick={() => setShowModal(false)}>×</button></div>
            <label>Plant species / scientific name<input required value={form.species} onChange={e => setForm({...form, species:e.target.value})} placeholder="e.g. Musa acuminata" /></label>
            <div className="form-row"><label>Variety <small>(optional)</small><input value={form.variety} onChange={e => setForm({...form, variety:e.target.value})} placeholder="Variety" /></label><label>Explant type<select value={form.explant} onChange={e => setForm({...form, explant:e.target.value})}><option value="">Select explant</option><option>Shoot tip</option><option>Nodal segment</option><option>Leaf</option><option>Meristem</option><option>Mature embryo</option></select></label></div>
            <div className="form-row"><label>Micropropagation stage<select value={form.stage} onChange={e => setForm({...form, stage:e.target.value})}><option>Initiation</option><option>Multiplication</option><option>Rooting</option></select></label><label>Research objective<input value={form.objective} onChange={e => setForm({...form, objective:e.target.value})} placeholder="e.g. Improve shoot proliferation" /></label></div>
            <div className="modal-actions"><button type="button" className="outline-button" onClick={() => setShowModal(false)}>Cancel</button><button className="new-button" type="submit">Create & search literature</button></div>
          </form>
        </div>
      )}
      {notice && <div className="toast"><CheckCircle2 size={18} />{notice}</div>}
    </div>
  )
}

function Dashboard({ onNew }) {
  return (
    <>
      <section className="stats-grid">
        <Stat label="Papers analysed" value="24" trend="+8 this month" icon={LibraryBig} tone="green" />
        <Stat label="Formulations" value="68" trend="+12 extracted" icon={FlaskConical} tone="blue" />
        <Stat label="Plant species" value="16" trend="Across 3 stages" icon={Leaf} tone="amber" />
        <Stat label="Validated tests" value="9" trend="+3 this week" icon={ClipboardCheck} tone="violet" />
      </section>

      <section className="dashboard-grid">
        <div className="panel performance">
          <div className="panel-head"><div><p className="panel-kicker">PERFORMANCE</p><h3>Stage success trends</h3></div><select><option>Last 6 weeks</option></select></div>
          <div className="legend"><span><i className="dot green" />Initiation</span><span><i className="dot blue" />Multiplication</span><span><i className="dot orange" />Rooting</span></div>
          <div className="chart"><ResponsiveContainer width="100%" height="100%"><AreaChart data={chartData}><defs><linearGradient id="green" x1="0" y1="0" x2="0" y2="1"><stop offset="5%" stopColor="#39a96b" stopOpacity={.22}/><stop offset="95%" stopColor="#39a96b" stopOpacity={0}/></linearGradient></defs><CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#edf0ec"/><XAxis dataKey="name" axisLine={false} tickLine={false} tick={{fill:'#8b9487',fontSize:12}}/><YAxis axisLine={false} tickLine={false} tick={{fill:'#8b9487',fontSize:12}}/><Tooltip/><Area type="monotone" dataKey="multiplication" stroke="#58a7a0" strokeWidth={2.5} fill="url(#green)"/><Area type="monotone" dataKey="initiation" stroke="#73b98c" strokeWidth={2.5} fill="transparent"/><Area type="monotone" dataKey="rooting" stroke="#dfad67" strokeWidth={2.5} fill="transparent"/></AreaChart></ResponsiveContainer></div>
        </div>
        <div className="panel hormone">
          <div className="panel-head"><div><p className="panel-kicker">FORMULATION INSIGHTS</p><h3>Hormone frequency</h3></div><button className="dots">•••</button></div>
          <div className="hormone-chart"><ResponsiveContainer width="100%" height="100%"><BarChart data={hormones} layout="vertical"><CartesianGrid strokeDasharray="3 3" horizontal={false} stroke="#edf0ec"/><XAxis type="number" hide/><YAxis type="category" dataKey="name" axisLine={false} tickLine={false} width={58} tick={{fill:'#687067',fontSize:12}}/><Tooltip/><Bar dataKey="value" fill="#7eb09a" radius={[0,5,5,0]} barSize={13}/></BarChart></ResponsiveContainer></div>
        </div>
      </section>

      <section className="panel recent">
        <div className="panel-head"><div><p className="panel-kicker">ACTIVITY</p><h3>Recent plant analyses</h3></div><button className="text-button" onClick={onNew}>View all <ArrowUpRight size={14}/></button></div>
        <table><thead><tr><th>Plant</th><th>Explant</th><th>Stage</th><th>Created</th><th>Status</th><th></th></tr></thead><tbody>
          {recent.map((row, i) => <tr key={i}><td><div className="plant-cell"><div className="plant-icon"><Sprout size={15}/></div><em>{row.plant}</em></div></td><td>{row.explant}</td><td>{row.stage}</td><td>{row.date}</td><td><span className={`status ${row.status.toLowerCase()}`}><i />{row.status}</span></td><td><button className="row-button">View</button></td></tr>)}
        </tbody></table>
      </section>
    </>
  )
}

function Stat({ label, value, trend, icon: Icon, tone }) {
  return <div className="stat-card"><div className={`stat-icon ${tone}`}><Icon size={20}/></div><div><p>{label}</p><strong>{value}</strong><small>{trend}</small></div></div>
}

function SectionPlaceholder({ title, onNew }) {
  return <div className="empty-state"><div className="empty-icon"><Microscope size={28}/></div><h2>{title}</h2><p>This workspace is ready for evidence-backed plant analysis. Create a new analysis to begin literature discovery.</p><button className="new-button" onClick={onNew}><Plus size={17}/>Create new analysis</button></div>
}

export default App
