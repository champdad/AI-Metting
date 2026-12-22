import type { ReactNode } from 'react'
import type { MeetingRow, Origin, Task } from './types'
import { priorities, taskStatus } from './logic.mjs'

const paths: Record<string, string> = {
 logo: 'M3 10h3m2-4v8m4-12v16m4-13v10m3-5h2',
 grid: 'M3 3h7v7H3zm11 0h7v7h-7zm0 11h7v7h-7zM3 14h7v7H3z',
 tasks: 'm4 7 2 2 4-4m2 3h8M4 16l2 2 4-4m2 3h8',
 file: 'M6 3h8l4 4v14H6zM14 3v5h4M9 12h6m-6 4h6',
 chart: 'M4 3v17h17M8 15l4-4 3 2 5-6', plus:'M12 5v14M5 12h14',
 arrow:'M4 12h15m-6-6 6 6-6 6', upload:'M12 16V3m-5 5 5-5 5 5M4 15v6h16v-6',
 moon:'M19.5 15a8 8 0 0 1-11-11 8.5 8.5 0 1 0 11 11Z',
 sun:'M12 2v2m0 16v2M2 12h2m16 0h2M5 5l2 2m10 10 2 2M5 19l2-2M17 7l2-2M12 7a5 5 0 1 0 0 10 5 5 0 0 0 0-10Z',
 check:'m5 12 5 5 9-10', clock:'M12 7v5l3 2m6-2a9 9 0 1 1-18 0 9 9 0 0 1 18 0Z',
 spark:'m12 2 2.5 7.5L22 12l-7.5 2.5L12 22l-2.5-7.5L2 12l7.5-2.5L12 2Z',
 menu:'M4 6h16M4 12h16M4 18h16', trash:'M4 6h16M9 6V3h6v3M6 6l1 15h10l1-15M10 10v7m4-7v7',
 search:'M16 16l5 5M18 10a8 8 0 1 1-16 0 8 8 0 0 1 16 0Z',
 users:'M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2M13 7a4 4 0 1 1-8 0 4 4 0 0 1 8 0m9 14v-2a4 4 0 0 0-3-4m-1-12a4 4 0 0 1 0 8',
 user:'M20 21v-2a5 5 0 0 0-5-5H9a5 5 0 0 0-5 5v2M16 7a4 4 0 1 1-8 0 4 4 0 0 1 8 0',
 mic:'M9 3h6v11H9zM5 10v2a7 7 0 0 0 14 0v-2m-7 9v3m-4 0h8'
}
export function Icon({name, size=20}: {name: string; size?: number}) {
 return <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.65" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={paths[name] || paths.file}/></svg>
}
export function Brand() {
 return <a className="brand" href="#/"><span className="mark"><Icon name="logo"/></span><span>Meeting<span className="brandAccent">Assistant</span></span></a>
}
export function Panel({title, action, children}: {title: string; action?: ReactNode; children: ReactNode}) {
 return <section className="panel"><div className="panelHead"><h2>{title}</h2>{action}</div>{children}</section>
}
export function PageTitle({title, description, children}: {title: string; description: string; children?: ReactNode}) {
 return <header className="pageTitle"><div><h1>{title}</h1><p>{description}</p></div>{children}</header>
}
export function Empty({children}: {children: ReactNode}) {return <div className="empty">{children}</div>}
export function Status({error, retry}: {error?: string; retry?: () => void}) {
 return error ? <div className="notice error" role="alert">
  <span>{error}</span>{retry && <button className="button" type="button" onClick={retry}>Réessayer</button>}
 </div> : <div className="notice muted" role="status">Chargement…</div>
}
export function dateLabel(value: string) {return new Intl.DateTimeFormat('fr-FR', {day:'numeric',month:'short',year:'numeric',timeZone:'UTC'}).format(new Date(value))}
export function Rows({rows}: {rows: MeetingRow[]}) {
 return rows.length ? <div className="rows">{rows.map(row => <a className="meetingRow" href={'#/meetings/'+row.id} key={row.id}>
  <span className="smallIcon"><Icon name="file" size={17}/></span><span className="rowTitle">{row.title}<small>{dateLabel(row.meeting_date)} · {row.task_count} tâche(s)</small></span>
  <span className={'badge ' + (row.status === 'validated' ? 'green' : '')}>{row.status === 'validated' ? 'Validé' : 'Brouillon'}</span><Icon name="arrow" size={16}/>
 </a>)}</div> : <Empty>Aucune réunion dans cette vue.</Empty>
}
export function originLabel(origin: Origin) { return {generated:'Généré',edited:'Corrigé',manual:'Ajout manuel'}[origin] }
export function Evidence({source, confidence, origin}: {source?: string | null; confidence?: number | null; origin: Origin}) {
 return <div className="evidence"><span className="badge">{originLabel(origin)}</span>{confidence != null && <small>Score du modèle {Math.round(confidence*100)} %</small>}{source && <blockquote>{source}</blockquote>}</div>
}
export function TaskEditor({task, onChange}: {task: Task; onChange: (task: Task)=>void}) {
 return <div className="formGrid">
  <label className="wide">Description<input required maxLength={4000} value={task.description} onChange={e=>onChange({...task,description:e.target.value})}/></label>
  <label>Responsable<input maxLength={180} placeholder="Non spécifié" value={task.owner || ''} onChange={e=>onChange({...task,owner:e.target.value})}/></label>
  <label>Échéance<input maxLength={180} placeholder="Non spécifié" value={task.deadline || ''} onChange={e=>onChange({...task,deadline:e.target.value})}/></label>
  <label>Priorité<select value={task.priority} onChange={e=>onChange({...task,priority:e.target.value as Task['priority']})}>{Object.entries(priorities).map(([k,v])=><option key={k} value={k}>{v}</option>)}</select></label>
  <label>Statut<select value={task.status} onChange={e=>onChange({...task,status:e.target.value as Task['status']})}>{Object.entries(taskStatus).map(([k,v])=><option key={k} value={k}>{v}</option>)}</select></label>
 </div>
}
