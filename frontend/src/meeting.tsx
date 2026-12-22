import { useState } from 'react'
import type { FormEvent, ReactNode } from 'react'
import { base, request, useResource } from './api'
import { priorities, revision, taskStatus } from './logic.mjs'
import type { Decision, Meeting, Sections, Task } from './types'
import { dateLabel, Empty, Evidence, Icon, originLabel, PageTitle, Panel, Status, TaskEditor } from './ui'
import { TeamSelect } from './collaboration'

const sectionNames: Record<keyof Sections, string> = {
  topics: 'Sujets abordés', key_points: 'Points importants', blockers: 'Blocages', questions: 'Questions ouvertes',
}
const sectionKeys = Object.keys(sectionNames) as (keyof Sections)[]
const exportFormats = { pdf: 'PDF', docx: 'Word', md: 'Markdown', json: 'JSON' }
const newTask: Task = { id: null, description: '', owner: null, deadline: null, priority: 'Medium', status: 'Pending', origin: 'manual' }
const newDecision: Decision = { id: null, text: '', context: null, participants: [], origin: 'manual' }

function changeItem<T>(items: T[], index: number, item: T) {
  return items.map((current, position) => position === index ? item : current)
}

function Lines({ label, items, change }: { label: string; items: string[]; change: (items: string[]) => void }) {
  return <label>{label}<textarea rows={Math.max(2, Math.min(8, items.length))} value={items.join('\n')}
    onChange={event => change(event.target.value.split('\n'))} /></label>
}

function List({ items }: { items: string[] }) {
  return items.length ? <ul className="plainList">{items.map((item, index) => <li key={index}>{item}</li>)}</ul> : <p className="muted">Aucun élément.</p>
}

function DecisionCard({ decision }: { decision: Decision }) {
  return <article className="reportCard">
    <h3>{decision.text}</h3>
    {decision.context && <p>{decision.context}</p>}
    {decision.participants.length > 0 && <p className="muted">{decision.participants.join(', ')}</p>}
    <Evidence {...decision} />
  </article>
}

function TaskCard({ task }: { task: Task }) {
  return <article className="reportCard">
    <h3>{task.description}</h3>
    <div className="tagRow">
      <span className="badge">{taskStatus[task.status]}</span>
      <span className="badge">Priorité {priorities[task.priority].toLowerCase()}</span>
      {task.owner && <span className="badge">{task.owner}</span>}
      {task.review === 'proposed' && <span className="badge amber">Proposition · {task.suggested_name || 'Responsable à confirmer'}</span>}
      {task.review === 'rejected' && <span className="badge">Proposition refusée</span>}
      {task.deadline && <span className="badge">Échéance {task.deadline}</span>}
    </div>
    <Evidence {...task} />
  </article>
}

function Report({ meeting }: { meeting: Meeting }) {
  return <div className="report">
    <Panel title="Résumé" action={<span className="badge">{originLabel(meeting.summary_origin)}</span>}>
      <div className="panelContent"><p className="reportText">{meeting.summary}</p>
        <h3>Participants</h3>
        {meeting.participants.length ? <div className="tagRow">
          {meeting.participants.map((person, index) => <span key={index} className="badge">{person}</span>)}
        </div> : <p className="muted">Aucun participant identifié.</p>}
      </div>
    </Panel>
    <div className="reportSections">{sectionKeys.map(key => <Panel key={key} title={sectionNames[key]}>
      <div className="panelContent"><List items={meeting.sections[key]} /></div>
    </Panel>)}</div>
    <Panel title="Décisions">
      {meeting.decisions.length ? <div className="reportCards">{meeting.decisions.map((decision, index) =>
        <DecisionCard key={decision.id ?? index} decision={decision} />)}</div> : <Empty>Aucune décision relevée.</Empty>}
    </Panel>
    <Panel title="Actions à suivre" action={meeting.team_id && <a href="#/tasks">Gérer les attributions</a>}>
      {meeting.tasks.length ? <div className="reportCards">{meeting.tasks.map((task, index) =>
        <TaskCard key={task.id ?? index} task={task} />)}</div> : <Empty>Aucune action relevée.</Empty>}
    </Panel>
  </div>
}

function ReportEditor({ draft, change, cancel, save, busy, error }: {
  draft: Meeting
  change: (draft: Meeting) => void
  cancel: () => void
  save: (validate: boolean) => void
  busy: boolean
  error: string
}) {
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const button = (event.nativeEvent as SubmitEvent).submitter as HTMLButtonElement | null
    save(button?.value === 'validate')
  }

  return <form className="report" onSubmit={submit} aria-busy={busy}>
    <fieldset className="report" disabled={busy}>
      <Panel title="Modifier le compte rendu">
        <div className="contentForm">
          <div className="formGrid">
            <label>Titre<input required maxLength={180} value={draft.title} onChange={event => change({ ...draft, title: event.target.value })} /></label>
            <label>Date<input type="date" required value={draft.meeting_date} onChange={event => change({ ...draft, meeting_date: event.target.value })} /></label>
          </div>
          <label>Résumé<textarea required rows={6} maxLength={150000} value={draft.summary} onChange={event => change({ ...draft, summary: event.target.value })} /></label>
          <Lines label="Participants (un par ligne)" items={draft.participants} change={participants => change({ ...draft, participants })} />
          <div className="formGrid">{sectionKeys.map(key => <Lines key={key} label={sectionNames[key] + ' (un élément par ligne)'}
            items={draft.sections[key]} change={items => change({ ...draft, sections: { ...draft.sections, [key]: items } })} />)}</div>
        </div>
      </Panel>
      <Panel title="Décisions" action={<button className="button" type="button" disabled={draft.decisions.length >= 300}
        onClick={() => change({ ...draft, decisions: [...draft.decisions, newDecision] })}><Icon name="plus" size={17} /> Ajouter</button>}>
        {draft.decisions.length ? <div className="reportCards">{draft.decisions.map((decision, index) => {
          const update = (item: Decision) => change({ ...draft, decisions: changeItem(draft.decisions, index, item) })
          return <article className="reportCard editorCard" key={decision.id ?? index}>
            <div className="cardHeading"><h3>Décision {index + 1}</h3><button className="iconButton danger" type="button"
              aria-label={`Retirer la décision ${index + 1}`} onClick={() => change({ ...draft, decisions: draft.decisions.filter((_, position) => position !== index) })}>
              <Icon name="trash" size={18} /></button></div>
            <label>Décision<textarea rows={2} required maxLength={4000} value={decision.text} onChange={event => update({ ...decision, text: event.target.value })} /></label>
            <label>Contexte<textarea rows={2} maxLength={4000} value={decision.context ?? ''} onChange={event => update({ ...decision, context: event.target.value })} /></label>
            <Lines label="Participants à la décision (un par ligne)" items={decision.participants} change={participants => update({ ...decision, participants })} />
            <Evidence {...decision} />
          </article>
        })}</div> : <Empty>Aucune décision relevée.</Empty>}
      </Panel>
      <Panel title="Actions à suivre" action={<button className="button" type="button" disabled={draft.tasks.length >= 300}
        onClick={() => change({ ...draft, tasks: [...draft.tasks, newTask] })}><Icon name="plus" size={17} /> Ajouter</button>}>
        {draft.tasks.length ? <div className="reportCards">{draft.tasks.map((task, index) => <article className="reportCard editorCard" key={task.id ?? index}>
          <div className="cardHeading"><h3>Action {index + 1}</h3><button className="iconButton danger" type="button"
            aria-label={`Retirer l’action ${index + 1}`} onClick={() => change({ ...draft, tasks: draft.tasks.filter((_, position) => position !== index) })}>
            <Icon name="trash" size={18} /></button></div>
          <TaskEditor task={task} onChange={item => change({ ...draft, tasks: changeItem(draft.tasks, index, item) })} />
          <Evidence {...task} />
        </article>)}</div> : <Empty>Aucune action relevée.</Empty>}
      </Panel>
      <div className="formActions end">
        <button className="button" type="button" onClick={cancel}>Annuler</button>
        <button className="button" type="submit" value="draft">Enregistrer le brouillon</button>
        <button className="button primary" type="submit" value="validate"><Icon name="check" size={17} /> Valider le compte rendu</button>
      </div>
    </fieldset>
    {busy && <div className="notice muted" role="status">Enregistrement…</div>}
    {error && <Status error={error} />}
  </form>
}

function MeetingDetail({ initial }: { initial: Meeting }) {
  const [meeting, setMeeting] = useState(initial)
  const [draft, setDraft] = useState<Meeting>()
  const [sourceVisible, setSourceVisible] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [message, setMessage] = useState('')
  const [shareTeam, setShareTeam] = useState('')

  async function share(event: FormEvent) {
    event.preventDefault()
    if (!shareTeam) return
    setBusy(true); setError('')
    try {
      setMeeting(await request<Meeting>('/meetings/' + meeting.id + '/share', 'POST', { team_id: shareTeam, version: meeting.version }))
      setMessage('Réunion partagée avec l’équipe.')
    } catch (failure) { setError((failure as Error).message) }
    finally { setBusy(false) }
  }

  async function save(next: Meeting, validate: boolean) {
    setBusy(true)
    setError('')
    setMessage('')
    try {
      setMeeting(await request<Meeting>('/meetings/' + meeting.id, 'PUT', revision(next, validate)))
      setDraft(undefined)
      setMessage(validate ? 'Compte rendu validé.' : 'Brouillon enregistré.')
    } catch (failure) { setError((failure as Error).message) }
    finally { setBusy(false) }
  }

  async function remove() {
    if (!window.confirm(`Supprimer la réunion « ${meeting.title} » et ses tâches ?`)) return
    setBusy(true)
    setError('')
    try {
      await request('/meetings/' + meeting.id, 'DELETE')
      window.location.hash = '/meetings'
    } catch (failure) { setError((failure as Error).message) }
    finally { setBusy(false) }
  }

  return <>
    <a className="backLink" href="#/meetings">← Toutes les réunions</a>
    <PageTitle title={meeting.title} description={`${dateLabel(meeting.meeting_date)} · Transcription en ${meeting.language === 'fr' ? 'français' : 'anglais'}`}>
      <span className={'badge ' + (meeting.status === 'validated' ? 'green' : 'amber')}>{meeting.status === 'validated' ? 'Validé' : 'Brouillon'}</span>
    </PageTitle>
    {draft ? <ReportEditor draft={draft} change={setDraft} cancel={() => { setDraft(undefined); setError('') }}
      save={validate => void save(draft, validate)} busy={busy} error={error} /> : <>
      <div className="reportToolbar">
        <div className="segmented" aria-label="Vue du document">
          <button type="button" aria-pressed={!sourceVisible} onClick={() => setSourceVisible(false)}>Compte rendu</button>
          <button type="button" aria-pressed={sourceVisible} onClick={() => setSourceVisible(true)}>Transcription</button>
        </div>
        <div className="toolbarActions">
          <details className="exportMenu">
            <summary className="button">Exporter</summary>
            <div>{Object.entries(exportFormats).map(([format, name]) =>
              <a key={format} href={`${base}/meetings/${meeting.id}/export?format=${format}`} download>{name}</a>)}</div>
          </details>
          {meeting.can_manage && <button type="button" className="button" disabled={busy} onClick={() => { setDraft(meeting); setError(''); setMessage('') }}>Modifier</button>}
          {meeting.can_manage && meeting.status === 'draft' && <button type="button" className="button primary" disabled={busy} onClick={() => void save(meeting, true)}>
            <Icon name="check" size={17} /> Valider
          </button>}
        </div>
      </div>
      {message && <div className="notice" role="status">{message}</div>}
      {error && <Status error={error} />}
      {meeting.can_manage && !meeting.team_id && <details className="panel shareMeeting">
        <summary>Partager cette réunion avec une équipe</summary>
        <form className="contentForm" onSubmit={share}>
          <TeamSelect value={shareTeam} onChange={setShareTeam} manage />
          <button className="button primary" disabled={busy || !shareTeam}>Partager le compte rendu</button>
        </form>
      </details>}
      {sourceVisible ? <Panel title="Transcription source" action={meeting.filename && <span className="badge">{meeting.filename}</span>}>
        <div className="panelContent">{meeting.audio_id && <a className="button" href={'#/audio/' + meeting.audio_id}>Ouvrir l’enregistrement</a>}
          <p className="reportText">{meeting.transcript}</p></div>
      </Panel> : <Report meeting={meeting} />}
      {meeting.can_manage && <div className="formActions end"><button className="button danger" type="button" disabled={busy} onClick={() => void remove()}>
        <Icon name="trash" size={17} /> Supprimer la réunion
      </button></div>}
    </>}
  </>
}

export function MeetingPage({ id }: { id: string }) {
  const { data, error, reload } = useResource<Meeting>('/meetings/' + id)
  return data ? <MeetingDetail initial={data} /> : <>
    <a className="backLink" href="#/meetings">← Toutes les réunions</a>
    <Status error={error} retry={reload} />
  </>
}
