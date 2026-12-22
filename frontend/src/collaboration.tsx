import { useState } from 'react'
import type { FormEvent } from 'react'
import { request, useResource } from './api'
import { priorities } from './logic.mjs'
import type { GlobalTask, Invitation, Member, Profile, Role, Team } from './types'
import { Brand, dateLabel, Empty, Icon, PageTitle, Panel, Status } from './ui'

export const roles: Record<Role, string> = { admin: 'Administrateur', manager: 'Manager', member: 'Membre' }
const invitationStatus = { pending: 'En attente', accepted: 'Acceptée', declined: 'Refusée', expired: 'Expirée' }
const jobs = ['Directeur général', 'Directeur technique', 'Manager', 'Chef de projet', 'Chef d’équipe',
  'Administrateur système', 'Administrateur réseau', 'Ingénieur logiciel', 'Ingénieur informatique', 'Ingénieur Data',
  'Data Scientist', 'Data Engineer', 'Développeur Full Stack', 'Développeur Backend', 'Développeur Frontend',
  'Technicien informatique', 'Technicien réseau', 'Analyste de données', 'Analyste financier', 'Responsable RH',
  'Comptable', 'Responsable marketing', 'Commercial', 'Consultant', 'Designer UX/UI', 'Assistant administratif',
  'Secrétaire', 'Responsable qualité', 'Responsable logistique', 'Responsable sécurité']

function useAction() {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [message, setMessage] = useState('')
  async function run(operation: () => Promise<void>, success = '') {
    setBusy(true); setError(''); setMessage('')
    try { await operation(); setMessage(success) }
    catch (failure) { setError((failure as Error).message) }
    finally { setBusy(false) }
  }
  return { busy, error, message, run }
}

function Feedback({ action }: { action: ReturnType<typeof useAction> }) {
  return <>{action.error && <Status error={action.error} />}{action.message && <div className="notice" role="status">{action.message}</div>}</>
}

export function AuthPage({ onLogin }: { onLogin: (profile: Profile) => void }) {
  const [register, setRegister] = useState(false)
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [firstName, setFirstName] = useState('')
  const [lastName, setLastName] = useState('')
  const action = useAction()
  function submit(event: FormEvent) {
    event.preventDefault()
    void action.run(async () => onLogin(await request<Profile>('/auth/' + (register ? 'register' : 'login'), 'POST',
      { email, password, ...(register ? { first_name: firstName, last_name: lastName } : {}) })))
  }
  return <main className="authWorkspace">
    <Brand />
    <PageTitle title={register ? 'Créer un compte' : 'Connexion'} description="Accédez à votre espace de réunions et de collaboration." />
    <Panel title={register ? 'Votre compte professionnel' : 'Bienvenue'}>
      <form className="contentForm" onSubmit={submit}>
        <fieldset className="contentFormFields" disabled={action.busy}>
          {register && <div className="formGrid">
            <label>Prénom<input required maxLength={100} value={firstName} onChange={e => setFirstName(e.target.value)} /></label>
            <label>Nom<input required maxLength={100} value={lastName} onChange={e => setLastName(e.target.value)} /></label>
          </div>}
          <label>Adresse e-mail<input type="email" required maxLength={254} value={email} autoComplete="email" onChange={e => setEmail(e.target.value)} /></label>
          <label>Mot de passe<input type="password" required minLength={8} maxLength={256} value={password} autoComplete={register ? 'new-password' : 'current-password'} onChange={e => setPassword(e.target.value)} /></label>
        </fieldset>
        <Feedback action={action} />
        <div className="formActions">
          <button className="textButton" type="button" onClick={() => setRegister(!register)}>{register ? 'Déjà un compte ?' : 'Créer un compte'}</button>
          <button className="button primary" disabled={action.busy}>{register ? 'S’inscrire' : 'Se connecter'}</button>
        </div>
      </form>
    </Panel>
  </main>
}

function Avatar({ person }: { person: Profile }) {
  return person.photo ? <img className="profileAvatar" src={person.photo} alt="" /> :
    <span className="smallIcon profileAvatar">{person.first_name[0]}{person.last_name[0]}</span>
}

export function ProfilePage({ profile, onChange }: { profile: Profile; onChange: (profile: Profile) => void }) {
  const [draft, setDraft] = useState(profile)
  const [job, setJob] = useState(jobs.includes(profile.professional_role || '') ? profile.professional_role! : profile.professional_role ? 'Autre' : '')
  const action = useAction()
  function change<K extends keyof Profile>(key: K, value: Profile[K]) { setDraft(current => ({ ...current, [key]: value })) }
  function save(event: FormEvent) {
    event.preventDefault()
    const { id, name, ...payload } = draft
    void action.run(async () => {
      const updated = await request<Profile>('/users/profile', 'PUT', { ...payload,
        professional_role: payload.professional_role?.trim() || null, department: payload.department?.trim() || null, skills: payload.skills?.trim() || null })
      onChange(updated)
    }, 'Profil enregistré.')
  }
  return <>
    <PageTitle title="Mon profil" description="Personnalisez vos informations professionnelles et vos compétences." />
    <Panel title="Informations professionnelles">
      <form className="contentForm" onSubmit={save}>
        <div className="profileLine"><Avatar person={draft} /><div><strong>{draft.first_name} {draft.last_name}</strong><p className="muted">{draft.professional_role || 'Poste à renseigner'}</p></div></div>
        <div className="formGrid">
          <label>Prénom<input required maxLength={100} value={draft.first_name} onChange={e => change('first_name', e.target.value)} /></label>
          <label>Nom<input required maxLength={100} value={draft.last_name} onChange={e => change('last_name', e.target.value)} /></label>
          <label className="wide">Adresse e-mail<input required type="email" maxLength={254} value={draft.email} onChange={e => change('email', e.target.value)} /></label>
          <label>Poste professionnel<select value={job} onChange={e => { setJob(e.target.value); change('professional_role', e.target.value === 'Autre' ? '' : e.target.value || null) }}>
            <option value="">Choisir un poste</option>{jobs.map(item => <option key={item}>{item}</option>)}<option>Autre</option>
          </select></label>
          {job === 'Autre' && <label>Votre intitulé personnalisé<input required maxLength={180} value={draft.professional_role || ''} onChange={e => change('professional_role', e.target.value)} /></label>}
          <label>Département ou service<input maxLength={180} value={draft.department || ''} onChange={e => change('department', e.target.value)} placeholder="Saisissez votre département" /></label>
          <label className="wide">Compétences<textarea rows={4} maxLength={4000} value={draft.skills || ''} onChange={e => change('skills', e.target.value)} /></label>
          <label className="wide">Photo de profil (facultative, 500 Kio maximum)<input type="file" accept="image/png,image/jpeg,image/webp" onChange={e => {
            const file = e.target.files?.[0]
            if (!file) return
            void action.run(async () => {
              if (file.size > 500 * 1024) throw new Error('La photo dépasse 500 Kio.')
              const reader = new FileReader()
              const image = await new Promise<string>((resolve, reject) => { reader.onload = () => resolve(String(reader.result)); reader.onerror = reject; reader.readAsDataURL(file) })
              change('photo', image)
            })
          }} /></label>
        </div>
        <p className="muted">Le poste est votre métier. Les rôles d’accès sont attribués par les administrateurs de chaque équipe.</p>
        <Feedback action={action} />
        <div className="formActions end">{draft.photo && <button className="button" type="button" onClick={() => change('photo', null)}>Retirer la photo</button>}
          <button className="button primary" disabled={action.busy}>Enregistrer le profil</button></div>
      </form>
    </Panel>
  </>
}

export function TeamSelect({ value, onChange, manage = false, label = 'Équipe' }: {
  value: string; onChange: (value: string) => void; manage?: boolean; label?: string
}) {
  const teams = useResource<Team[]>('/teams')
  return <label>{label}<select value={value} onChange={e => onChange(e.target.value)}>
    <option value="">{manage ? 'Espace personnel' : 'Toutes les équipes'}</option>
    {teams.data?.filter(team => !manage || team.role !== 'member').map(team => <option key={team.id} value={team.id}>{team.name}</option>)}
  </select>{teams.error && <small className="muted">{teams.error}</small>}</label>
}

function Roles({ value, change }: { value: Role; change: (role: Role) => void }) {
  return <select value={value} aria-label="Rôle d’accès" onChange={e => change(e.target.value as Role)}>
    {Object.entries(roles).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
  </select>
}

function TeamForm({ initial, save, action }: { initial?: Team; save: (name: string, description: string | null) => Promise<void>; action: ReturnType<typeof useAction> }) {
  const [name, setName] = useState(initial?.name || '')
  const [description, setDescription] = useState(initial?.description || '')
  return <form className="contentForm" onSubmit={e => { e.preventDefault(); void action.run(() => save(name.trim(), description.trim() || null), 'Équipe enregistrée.') }}>
    <label>Nom de l’équipe<input value={name} maxLength={180} required onChange={e => setName(e.target.value)} /></label>
    <label>Description<textarea value={description} rows={3} maxLength={4000} onChange={e => setDescription(e.target.value)} /></label>
    <button className="button primary" disabled={action.busy}>{initial ? 'Enregistrer' : 'Créer une équipe'}</button>
  </form>
}

function TeamInvitations({ team }: { team: Team }) {
  const resource = useResource<Invitation[]>('/teams/' + team.id + '/invitations')
  const [email, setEmail] = useState('')
  const [role, setRole] = useState<Role>('member')
  const [code, setCode] = useState('')
  const action = useAction()
  return <Panel title="Invitations">
    <form className="contentForm" onSubmit={e => {
      e.preventDefault()
      void action.run(async () => {
        const invitation = await request<Invitation & { code: string }>('/teams/' + team.id + '/invitations', 'POST', { email, role })
        setCode(invitation.code); setEmail(''); resource.reload()
      }, 'Invitation disponible dans le compte du destinataire.')
    }}>
      <div className="formGrid"><label>Adresse e-mail<input type="email" required value={email} onChange={e => setEmail(e.target.value)} /></label>
        <label>Rôle d’accès<Roles value={role} change={setRole} /></label></div>
      <button className="button primary" disabled={action.busy}>Inviter un membre</button>
      {code && <label>Code à communiquer au destinataire (affiché à la création)<input readOnly value={code} onFocus={e => e.currentTarget.select()} /></label>}
      <Feedback action={action} />
    </form>
    {resource.data ? resource.data.length ? <ul className="decisionList">{resource.data.map(invite => <li key={invite.id} className="collabRow">
      <div><strong>{invite.email}</strong><p className="muted">{roles[invite.role]} · Jusqu’au {dateLabel(invite.expires_at)}</p></div>
      <span className="badge">{invitationStatus[invite.status]}</span>
      {invite.status === 'pending' && <button className="button" disabled={action.busy} onClick={() => void action.run(async () => {
        await request('/teams/' + team.id + '/invitations/' + invite.id, 'DELETE'); resource.reload()
      })}>Annuler</button>}
    </li>)}</ul> : <Empty>Aucune invitation.</Empty> : <Status error={resource.error} retry={resource.reload} />}
  </Panel>
}

function TeamDetail({ team, reload }: { team: Team; reload: () => void }) {
  const resource = useResource<Member[]>('/teams/' + team.id + '/members')
  const action = useAction()
  const admin = team.role === 'admin'
  return <div className="report">
    {admin && <Panel title="Paramètres de l’équipe"><TeamForm initial={team} action={action} save={async (name, description) => {
      await request('/teams/' + team.id, 'PUT', { name, description }); reload()
    }} /></Panel>}
    <Panel title="Membres" action={<span className="badge">{roles[team.role]}</span>}>
      {resource.data ? <ul className="decisionList">{resource.data.map(person => <li key={person.id} className="collabRow">
        <Avatar person={person} /><div className="grow"><strong>{person.name}</strong><p>{person.professional_role || 'Poste non renseigné'}{person.department && ' · ' + person.department}</p>
          <small className="muted">{person.email}</small>{person.skills && <p className="muted">{person.skills}</p>}</div>
        {admin ? <><Roles value={person.role} change={role => void action.run(async () => {
          await request('/teams/' + team.id + '/members/' + person.id, 'PUT', { role }); resource.reload(); reload()
        }, 'Rôle mis à jour.')} /><button className="button danger" disabled={action.busy} onClick={() => {
          if (window.confirm('Retirer ce membre de l’équipe ?')) void action.run(async () => {
            await request('/teams/' + team.id + '/members/' + person.id, 'DELETE'); resource.reload(); reload()
          })
        }}>Retirer</button></> : <span className="badge">{roles[person.role]}</span>}
      </li>)}</ul> : <Status error={resource.error} retry={resource.reload} />}
      <Feedback action={action} />
    </Panel>
    {admin && <><TeamInvitations team={team} /><div className="formActions end">
      <button className="button danger" onClick={() => {
        if (window.confirm('Archiver cette équipe ? Les comptes rendus et tâches seront conservés.')) void action.run(async () => {
          await request('/teams/' + team.id, 'DELETE'); reload()
        })
      }}>Supprimer l’équipe</button>
    </div></>}
  </div>
}

export function TeamsPage() {
  const resource = useResource<Team[]>('/teams')
  const inbox = useResource<Invitation[]>('/invitations')
  const [selected, setSelected] = useState('')
  const [codes, setCodes] = useState<Record<string, string>>({})
  const action = useAction()
  const team = resource.data?.find(item => item.id === selected)
  return <>
    <PageTitle title="Équipes" description="Gérez vos espaces de collaboration, les membres et les invitations." />
    <div className="report">
      <Panel title="Mes invitations">
        {inbox.data ? inbox.data.length ? <ul className="decisionList">{inbox.data.map(item => <li key={item.id} className="collabRow">
          <div className="grow"><strong>{item.team_name}</strong><p className="muted">{roles[item.role]}</p></div><span className="badge">{invitationStatus[item.status]}</span>
          {item.status === 'pending' && <><label>Code reçu<input value={codes[item.id] || ''} onChange={e => setCodes(current => ({ ...current, [item.id]: e.target.value }))} /></label>
            {[true, false].map(accept => <button key={String(accept)} className={'button ' + (accept ? 'primary' : '')}
            disabled={action.busy || (codes[item.id] || '').trim().length < 16} onClick={() => void action.run(async () => {
              await request('/invitations/' + item.id + '/respond', 'POST', { accept, code: codes[item.id].trim() }); inbox.reload(); resource.reload()
            })}>{accept ? 'Accepter' : 'Refuser'}</button>)}</>}
        </li>)}</ul> : <Empty>Aucune invitation reçue.</Empty> : <Status error={inbox.error} retry={inbox.reload} />}
      </Panel>
      <div className="dashboardPanels">
        <Panel title="Mes équipes">{resource.data ? resource.data.length ? <ul className="decisionList">{resource.data.map(item =>
          <li key={item.id} className="collabRow"><div className="grow"><strong>{item.name}</strong><p>{item.description}</p><span className="badge">{roles[item.role]}</span></div>
            <button className="button" onClick={() => setSelected(item.id)}>Gérer <Icon name="arrow" size={16} /></button></li>)}</ul> :
          <Empty>Créez une équipe ou acceptez une invitation.</Empty> : <Status error={resource.error} retry={resource.reload} />}</Panel>
        <Panel title="Nouvelle équipe"><TeamForm action={action} save={async (name, description) => {
          const created = await request<Team>('/teams', 'POST', { name, description }); setSelected(created.id); resource.reload()
        }} /></Panel>
      </div>
      <Feedback action={action} />
      {team && <><PageTitle title={team.name} description={team.description || 'Gestion de l’équipe'} />
        <TeamDetail key={team.id} team={team} reload={resource.reload} /></>}
    </div>
  </>
}

export function AssigneeSelect({ teamId, value, change, filter = false }: { teamId: string; value: string; change: (id: string) => void; filter?: boolean }) {
  const members = useResource<Member[]>('/teams/' + teamId + '/members')
  return <label>Responsable<select value={value} onChange={e => change(e.target.value)}>
    <option value="">{filter ? 'Tous les membres' : 'Responsable à confirmer'}</option>{members.data?.map(person => <option key={person.id} value={person.id}>{person.name}{person.professional_role && ' · ' + person.professional_role}</option>)}
  </select>{members.error && <small className="muted">{members.error}</small>}</label>
}

function TaskComments({ task }: { task: GlobalTask }) {
  const resource = useResource<{ id: string; content: string; author: string; created_at: string }[]>('/tasks/' + task.id + '/comments')
  const [content, setContent] = useState('')
  const action = useAction()
  return <div className="contentFormFields">
    <h3>Commentaires</h3>
    {resource.data ? resource.data.map(comment => <div className="reportCard" key={comment.id}><strong>{comment.author}</strong> <small className="muted">{dateLabel(comment.created_at)}</small><p>{comment.content}</p></div>) : <Status error={resource.error} retry={resource.reload} />}
    <form className="contentFormFields" onSubmit={e => {
      e.preventDefault()
      void action.run(async () => { await request('/tasks/' + task.id + '/comments', 'POST', { content }); setContent(''); resource.reload() })
    }}><label>Avancement ou commentaire<textarea required rows={2} maxLength={4000} value={content} onChange={e => setContent(e.target.value)} /></label>
      <button className="button" disabled={action.busy}>Ajouter un commentaire</button></form>
    <Feedback action={action} />
  </div>
}

export function TaskCollaboration({ task, reload }: { task: GlobalTask; reload: () => void }) {
  const [expanded, setExpanded] = useState(false)
  const [assignee, setAssignee] = useState(task.assignee_id || task.suggested_id || '')
  const [title, setTitle] = useState(task.title || task.description.slice(0, 180))
  const [due, setDue] = useState(task.due_date || '')
  const [priority, setPriority] = useState(task.priority)
  const action = useAction()
  function assign(review: 'accepted' | 'rejected') {
    void action.run(async () => {
      await request('/tasks/' + task.id + '/assign', 'PUT', { assignee_id: assignee || null, title, due_date: due || null, priority, review, version: task.version })
      reload()
    }, 'Attribution enregistrée.')
  }
  return <div className="taskCollab">
    <button type="button" className="textButton" onClick={() => setExpanded(!expanded)} aria-expanded={expanded}>{expanded ? 'Masquer les détails' : 'Détails et commentaires'}</button>
    {task.review === 'proposed' && <span className="badge amber">Proposition · {task.suggested_name || 'Responsable à confirmer'}</span>}
    {task.review === 'rejected' && <span className="badge">Proposition refusée</span>}
    {expanded && <div className="contentFormFields">
      {task.created_at && <p className="muted">Créée le {dateLabel(task.created_at)}{task.due_date && ' · Échéance ' + dateLabel(task.due_date)}</p>}
      {task.title && task.title !== task.description && <p>{task.description}</p>}
      {!!task.related_decisions?.length && <div><h3>Décisions associées</h3><ul className="plainList">{task.related_decisions.map(decision => <li key={decision}>{decision}</li>)}</ul></div>}
      {task.team_id && task.can_manage && <form className="contentFormFields" onSubmit={e => { e.preventDefault(); assign('accepted') }}>
        {task.suggestion_reason && <p className="muted">{task.suggestion_reason}</p>}
        <div className="formGrid">
          <label className="wide">Titre<input required maxLength={180} value={title} onChange={e => setTitle(e.target.value)} /></label>
          <AssigneeSelect teamId={task.team_id} value={assignee} change={setAssignee} />
          <label>Échéance<input type="date" value={due} onChange={e => setDue(e.target.value)} /></label>
          <label>Priorité<select value={priority} onChange={e => setPriority(e.target.value as GlobalTask['priority'])}>{Object.entries(priorities).map(([key, value]) => <option key={key} value={key}>{value}</option>)}</select></label>
        </div>
        <div className="formActions"><button className="button" type="button" disabled={action.busy} onClick={() => assign('rejected')}>Refuser la proposition</button>
          <button className="button primary" disabled={action.busy}>Valider l’attribution</button></div>
      </form>}
      <Feedback action={action} />
      <TaskComments task={task} />
    </div>}
  </div>
}
