import { useState } from 'react'
import type { FormEvent, ReactNode } from 'react'
import { request, useResource } from './api'
import { priorities, taskStatus } from './logic.mjs'
import type { Experiment, GlobalTask, Meeting, MeetingRow, Stats, TaskStatus } from './types'
import { Empty, Icon, PageTitle, Panel, Rows, Status } from './ui'
import { AssigneeSelect, TaskCollaboration, TeamSelect } from './collaboration'

const pageSize = 25
const taskOptions = Object.entries(taskStatus)
const priorityOptions = Object.entries(priorities)
const percentage = new Intl.NumberFormat('fr-FR', { style: 'percent', maximumFractionDigits: 1 })

function NewLink() {
  return <a className="button primary" href="#/new"><Icon name="plus" size={18} /> Nouvelle réunion</a>
}

function Pagination({ page, hasMore, change }: { page: number; hasMore: boolean; change: (page: number) => void }) {
  if (!page && !hasMore) return null
  return <nav className="pagination" aria-label="Pagination">
    <button className="button" type="button" disabled={page === 0} onClick={() => change(page - 1)}>Précédent</button>
    <span>Page {page + 1}</span>
    <button className="button" type="button" disabled={!hasMore} onClick={() => change(page + 1)}>Suivant</button>
  </nav>
}

function Options({ values }: { values: [string, string][] }) {
  return <>{values.map(([value, label]) => <option key={value} value={value}>{label}</option>)}</>
}

export function Dashboard() {
  const { data, error, reload } = useResource<Stats>('/dashboard')
  const metrics = [
    { label: 'Réunions', value: data?.total, icon: 'file', className: 'teal' },
    { label: 'Tâches à faire / en attente', value: (data?.statuses.Pending ?? 0) + (data?.statuses.Waiting ?? 0), icon: 'clock', className: 'amber' },
    { label: 'Tâches en cours', value: data?.statuses['In Progress'] ?? 0, icon: 'tasks', className: 'blue' },
    { label: 'Tâches terminées', value: data?.statuses.Completed ?? 0, icon: 'check', className: 'green' },
  ]
  return <>
    <PageTitle title="Tableau de bord" description="Retrouvez vos comptes rendus et suivez les actions décidées en réunion."><NewLink /></PageTitle>
    {data ? <>
      <div className="metrics">{metrics.map(item => <div className="metric" key={item.label}>
        <span className={'smallIcon ' + item.className}><Icon name={item.icon} size={19} /></span>
        <strong>{item.value}</strong><span>{item.label}</span>
      </div>)}</div>
      <div className="dashboardPanels">
        <Panel title="Réunions récentes" action={<a href="#/meetings">Voir toutes</a>}><Rows rows={data.recent} /></Panel>
        <Panel title="Dernières décisions">{data.decisions.length ? <ul className="decisionList">
          {data.decisions.map((item, index) => <li key={index}>
            <span className="smallIcon"><Icon name="check" size={16} /></span>
            <div>{item.text}<a href={'#/meetings/' + item.meeting_id}>{item.title}</a></div>
          </li>)}
        </ul> : <Empty>Les décisions extraites apparaîtront ici.</Empty>}</Panel>
      </div>
      {data.total === 0 && <section className="onboarding"><span className="smallIcon teal"><Icon name="spark" /></span>
        <div><h2>Analysez votre première réunion</h2><p>Importez une transcription ou utilisez un exemple pour générer un compte rendu.</p></div>
        <a className="button" href="#/new">Commencer <Icon name="arrow" size={16} /></a>
      </section>}
    </> : <Status error={error} retry={reload} />}
  </>
}

function today() {
  const date = new Date()
  return new Date(date.getTime() - date.getTimezoneOffset() * 60_000).toISOString().slice(0, 10)
}

export function NewMeeting() {
  const [title, setTitle] = useState('')
  const [meetingDate, setMeetingDate] = useState(today)
  const [language, setLanguage] = useState<Meeting['language']>('fr')
  const [team, setTeam] = useState('')
  const [transcript, setTranscript] = useState('')
  const [filename, setFilename] = useState<string | null>(null)
  const [busy, setBusy] = useState('')
  const [error, setError] = useState('')

  async function run(message: string, operation: () => Promise<void>) {
    setError('')
    setBusy(message)
    try { await operation() }
    catch (failure) { setError(String((failure as Error).message)) }
    finally { setBusy('') }
  }

  function importFile(file?: File) {
    if (!file) return
    void run('Import de la transcription…', async () => {
      const form = new FormData()
      form.set('file', file)
      const imported = await request<{ transcript: string; filename: string }>('/meetings/upload', 'POST', form)
      setTitle(current => current || imported.filename.replace(/\.[^.]+$/, '').slice(0, 180))
      setTranscript(imported.transcript)
      setFilename(imported.filename)
    })
  }

  function loadExample() {
    void run('Chargement de l’exemple…', async () => {
      const example = await request<{ transcript: string }>('/samples/' + language)
      setTitle(current => current || (language === 'fr' ? 'Lancement du portail client' : 'Customer portal launch'))
      setTranscript(example.transcript)
      setFilename(null)
    })
  }

  function analyze(event: FormEvent) {
    event.preventDefault()
    if (!title.trim() || !transcript.trim()) {
      setError('Saisissez un titre et une transcription.')
      return
    }
    void run('Analyse de la réunion…', async () => {
      const meeting = await request<Meeting>('/meetings/analyze', 'POST', {
        title: title.trim(), meeting_date: meetingDate, language, transcript, filename, team_id: team || null,
      })
      window.location.hash = '/meetings/' + meeting.id
    })
  }

  return <>
    <PageTitle title="Nouvelle réunion" description="Générez un compte rendu à partir d’une transcription.">
      <a className="button" href="#/audio"><Icon name="mic" size={18} /> Enregistrer une réunion</a>
    </PageTitle>
    <Panel title="Informations et transcription">
      <form className="contentForm" onSubmit={analyze} aria-busy={Boolean(busy)}>
        <fieldset disabled={Boolean(busy)}>
          <div className="formGrid">
            <label className="wide">Titre de la réunion<input required value={title} maxLength={180}
              placeholder="Ex. Point de suivi du projet" onChange={event => setTitle(event.target.value)} /></label>
            <label>Date de la réunion<input type="date" required value={meetingDate} onChange={event => setMeetingDate(event.target.value)} /></label>
            <label>Langue de la transcription<select value={language} onChange={event => setLanguage(event.target.value as Meeting['language'])}>
              <option value="fr">Français</option><option value="en">Anglais</option>
            </select></label>
            <TeamSelect value={team} onChange={setTeam} manage label="Espace de la réunion" />
          </div>
          <div className="importBar">
            <label className="fileInput"><Icon name="upload" size={19} />
              <span>Importer un fichier <small>TXT, PDF ou DOCX · 8 Mio maximum</small></span>
              <input type="file" aria-label="Importer un fichier" accept=".txt,.pdf,.docx" onChange={event => {
                importFile(event.currentTarget.files?.[0])
                event.currentTarget.value = ''
              }} />
            </label>
            <button type="button" className="button" onClick={loadExample}><Icon name="file" size={17} /> Charger un exemple</button>
          </div>
          {filename && <p className="muted uploadName">Fichier importé <strong>{filename}</strong></p>}
          <label>Transcription<textarea required rows={12} value={transcript} maxLength={150000} placeholder="Collez le texte de votre réunion…"
            onChange={event => setTranscript(event.target.value)} /></label>
        </fieldset>
        <div className="formActions">
          <span className="muted" role="status">{busy || `${transcript.length.toLocaleString('fr-FR')} caractères`}</span>
          <button className="button primary" disabled={Boolean(busy)}><Icon name="spark" size={18} /> Analyser la réunion</button>
        </div>
        {error && <Status error={error} />}
      </form>
    </Panel>
  </>
}

function useFilters<T extends Record<string, string>>(endpoint: string, defaults: T) {
  const [filters, setFilters] = useState(defaults)
  const [applied, setApplied] = useState(defaults)
  const [page, setPage] = useState(0)
  const query = new URLSearchParams({ offset: String(page * pageSize), limit: String(pageSize + 1) })
  Object.entries(applied).forEach(([key, value]) => { if (value.trim()) query.set(key, value.trim()) })

  function apply(event: FormEvent) {
    event.preventDefault()
    setApplied(filters)
    setPage(0)
  }
  function reset() {
    setFilters(defaults)
    setApplied(defaults)
    setPage(0)
  }
  return { filters, setFilters, apply, reset, page, setPage, route: endpoint + '?' + query.toString() }
}

function FilterButtons({ reset }: { reset: () => void }) {
  return <div className="filterButtons">
    <button className="button"><Icon name="search" size={17} /> Filtrer</button>
    <button className="textButton" type="button" onClick={reset}>Réinitialiser</button>
  </div>
}

function Results<T>({ resource, page, setPage, children }: {
  resource: ReturnType<typeof useResource<T[]>>
  page: number
  setPage: (page: number) => void
  children: (items: T[]) => ReactNode
}) {
  if (!resource.data) return <Status error={resource.error} retry={resource.reload} />
  return <>{children(resource.data.slice(0, pageSize))}
    <Pagination page={page} hasMore={resource.data.length > pageSize} change={setPage} />
  </>
}

export function History() {
  const { filters, setFilters, apply, reset, page, setPage, route } = useFilters('/meetings', { q: '', status: '', start: '', end: '', team_id: '' })
  const resource = useResource<MeetingRow[]>(route)
  return <>
    <PageTitle title="Réunions" description="Recherchez vos réunions et ouvrez leurs comptes rendus."><NewLink /></PageTitle>
    <Panel title="Historique des réunions">
      <form className="filters" onSubmit={apply}>
        <label>Titre<input type="search" maxLength={180} value={filters.q} onChange={event => setFilters({ ...filters, q: event.target.value })} /></label>
        <label>Statut<select value={filters.status} onChange={event => setFilters({ ...filters, status: event.target.value })}>
          <option value="">Tous les statuts</option><option value="draft">Brouillon</option><option value="validated">Validé</option>
        </select></label>
        <label>Du<input type="date" value={filters.start} max={filters.end || undefined} onChange={event => setFilters({ ...filters, start: event.target.value })} /></label>
        <label>Au<input type="date" value={filters.end} min={filters.start || undefined} onChange={event => setFilters({ ...filters, end: event.target.value })} /></label>
        <TeamSelect value={filters.team_id} onChange={team_id => setFilters({ ...filters, team_id })} />
        <FilterButtons reset={reset} />
      </form>
      <Results resource={resource} page={page} setPage={setPage}>{items => <Rows rows={items} />}</Results>
    </Panel>
  </>
}

export function Tasks() {
  const { filters, setFilters, apply, reset, page, setPage, route } = useFilters('/tasks', {
    owner: '', status: '', priority: '', team_id: '', assignee_id: '', due_before: '', overdue: '',
  })
  const resource = useResource<GlobalTask[]>(route)
  const appliedTeam = new URLSearchParams(route.split('?')[1]).get('team_id')
  const progress = useResource<{ accepted: number; completed: number; proposed: number; rejected: number; overdue: number }>(
    '/tasks/progress' + (appliedTeam ? '?team_id=' + appliedTeam : ''))
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [message, setMessage] = useState('')

  async function update(task: GlobalTask, status: TaskStatus) {
    setBusy(true)
    setError('')
    setMessage('')
    try {
      await request('/tasks/' + task.id + '/status', 'PATCH', { status, version: task.version })
      setMessage('Statut de la tâche enregistré.')
      resource.reload()
      progress.reload()
    } catch (failure) { setError((failure as Error).message) }
    finally { setBusy(false) }
  }

  return <>
    <PageTitle title="Tâches" description="Suivez les responsables, les échéances et l’avancement des actions." />
    <Panel title="Suivi des actions">
      <form className="filters" onSubmit={apply}>
        <label>Responsable<input type="search" maxLength={180} value={filters.owner} onChange={event => setFilters({ ...filters, owner: event.target.value })} /></label>
        <label>Statut<select value={filters.status} onChange={event => setFilters({ ...filters, status: event.target.value })}>
          <option value="">Tous les statuts</option><Options values={taskOptions} />
        </select></label>
        <label>Priorité<select value={filters.priority} onChange={event => setFilters({ ...filters, priority: event.target.value })}>
          <option value="">Toutes les priorités</option><Options values={priorityOptions} />
        </select></label>
        <TeamSelect value={filters.team_id} onChange={team_id => setFilters({ ...filters, team_id, assignee_id: '' })} />
        {filters.team_id && <AssigneeSelect filter teamId={filters.team_id} value={filters.assignee_id} change={assignee_id => setFilters({ ...filters, assignee_id })} />}
        <label>Échéance au plus tard<input type="date" value={filters.due_before} onChange={e => setFilters({ ...filters, due_before: e.target.value })} /></label>
        <label>Échéances<select value={filters.overdue} onChange={e => setFilters({ ...filters, overdue: e.target.value })}><option value="">Toutes</option><option value="true">En retard</option></select></label>
        <FilterButtons reset={reset} />
      </form>
      {progress.data && <div className="panelContent">
        <div className="collabRow"><strong className="grow">Progression {appliedTeam ? 'de l’équipe' : 'des tâches accessibles'}</strong>
          <span className="badge green">{progress.data.completed}/{progress.data.accepted} terminées</span>
          <span className="badge amber">{progress.data.overdue} en retard</span><span className="badge">{progress.data.proposed} à valider</span></div>
        <progress value={progress.data.completed} max={progress.data.accepted || 1} />
      </div>}
      {error && <Status error={error} retry={() => { setError(''); resource.reload() }} />}
      {message && <div className="notice" role="status">{message}</div>}
      <Results resource={resource} page={page} setPage={setPage}>{items => items.length ? <ul className="taskList">
        {items.map(task => <li key={task.id}>
          <div><strong>{task.title || task.description}</strong><a href={'#/meetings/' + task.meeting_id}>{task.meeting_title}</a></div>
          <div className="taskMeta"><span>{task.assignee_name || task.owner || 'Responsable à confirmer'}</span><span>{task.due_date || task.deadline || 'Sans échéance'}</span>
            {task.due_date && task.due_date < today() && task.status !== 'Completed' && task.review === 'accepted' && <span className="badge amber">En retard</span>}</div>
          <span className="badge">{priorities[task.priority]}</span>
          <select aria-label={'Statut · ' + task.description} value={task.status} disabled={busy || (task.review != null && task.review !== 'accepted')}
            onChange={event => void update(task, event.target.value as TaskStatus)}><Options values={taskOptions} /></select>
          <TaskCollaboration key={task.id + ':' + task.version} task={task} reload={() => { resource.reload(); progress.reload() }} />
        </li>)}
      </ul> : <Empty>Aucune tâche dans cette vue.</Empty>}</Results>
    </Panel>
  </>
}

export function Models() {
  const { data, error, reload } = useResource<{ active: Record<string, string>; experiments: Experiment[] }>('/models')
  return <>
    <PageTitle title="Modèles" description="Consultez les méthodes utilisées pour analyser les transcriptions." />
    {data ? <div className="dashboardPanels">
      <Panel title="Méthodes actives">
        <dl className="definitionList">
          <div><dt>Résumé</dt><dd>{data.active.summary}</dd></div>
          <div><dt>Actions et décisions</dt><dd>{data.active.actions}</dd></div>
        </dl>
      </Panel>
      <Panel title="Rapports d’évaluation">
        {data.experiments.length ? <ul className="decisionList">{data.experiments.map((experiment, index) => <li key={index}>
          <div className="experiment"><strong>{experiment.name}</strong>
            <p>{experiment.dataset} · {experiment.meetings != null && `${experiment.meetings} réunions · `}{experiment.rows} phrases testées</p>
            <details>
              <summary>Voir les scores et les références</summary>
              <dl>
                {Object.entries(experiment.metrics).map(([group, metrics]) => <div key={group}>
                  <dt>{group}</dt><dd>{Object.entries(metrics).map(([key, value]) =>
                    `${key} ${/^(F1|Précision|Rappel)/.test(key) && value >= 0 && value <= 1 ? percentage.format(value) : value}`
                  ).join(' · ')}</dd>
                </div>)}
              </dl>
            </details>
          </div>
        </li>)}</ul> : <Empty>Aucun rapport d’évaluation disponible.</Empty>}
      </Panel>
    </div> : <Status error={error} retry={reload} />}
  </>
}
