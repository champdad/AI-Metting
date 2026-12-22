import { useEffect, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { Dashboard, History, Models, NewMeeting, Tasks } from './pages'
import { MeetingPage } from './meeting'
import { AuthPage, ProfilePage, TeamsPage } from './collaboration'
import { AudioPage } from './audio'
import { request } from './api'
import type { Profile } from './types'
import { Brand, Icon, PageTitle, Status } from './ui'
import './styles.css'

const navigation = [
  { path: '/', icon: 'grid', label: 'Tableau de bord' },
  { path: '/meetings', icon: 'file', label: 'Réunions' },
  { path: '/tasks', icon: 'tasks', label: 'Tâches' },
  { path: '/teams', icon: 'users', label: 'Équipes' },
  { path: '/audio', icon: 'mic', label: 'Enregistrements' },
  { path: '/profile', icon: 'user', label: 'Mon profil' },
  { path: '/models', icon: 'chart', label: 'Modèles' },
]

function currentPath() {
  return window.location.hash.slice(1) || '/'
}

function App() {
  const [path, setPath] = useState(currentPath)
  const [dark, setDark] = useState(() => localStorage.getItem('meeting-theme') === 'dark')
  const [menuOpen, setMenuOpen] = useState(false)
  const [profile, setProfile] = useState<Profile | null | undefined>(undefined)
  const [error, setError] = useState('')
  const meetingId = /^\/meetings\/([\da-f-]{36})$/i.exec(path)?.[1]
  const audioId = /^\/audio\/([\da-f-]{36})$/i.exec(path)?.[1]
  const activePath = meetingId || path === '/new' ? '/meetings' : audioId ? '/audio' : path

  useEffect(() => {
    function onNavigate() {
      setPath(currentPath())
      setMenuOpen(false)
      window.scrollTo(0, 0)
    }
    window.addEventListener('hashchange', onNavigate)
    return () => window.removeEventListener('hashchange', onNavigate)
  }, [])

  useEffect(() => {
    document.documentElement.dataset.theme = dark ? 'dark' : 'light'
    localStorage.setItem('meeting-theme', dark ? 'dark' : 'light')
  }, [dark])

  useEffect(() => {
    request<Profile>('/users/profile').then(setProfile).catch(() => setProfile(null))
    const expired = () => setProfile(null)
    window.addEventListener('meeting-session-expired', expired)
    return () => window.removeEventListener('meeting-session-expired', expired)
  }, [])

  async function logout() {
    try { await request('/auth/logout', 'POST'); setProfile(null); window.location.hash = '/' }
    catch (failure) { setError((failure as Error).message) }
  }

  if (profile === undefined) return <main className="workspace"><Status /></main>
  if (!profile) return <AuthPage onLogin={setProfile} />

  let content
  if (meetingId) content = <MeetingPage key={meetingId} id={meetingId} />
  else if (path === '/') content = <Dashboard />
  else if (path === '/new') content = <NewMeeting />
  else if (path === '/meetings') content = <History />
  else if (path === '/tasks') content = <Tasks />
  else if (path === '/teams') content = <TeamsPage />
  else if (path === '/audio' || audioId) content = <AudioPage key={audioId || 'audio'} initialId={audioId} />
  else if (path === '/profile') content = <ProfilePage profile={profile} onChange={setProfile} />
  else if (path === '/models') content = <Models />
  else content = <PageTitle title="Page introuvable" description="Retrouvez vos réunions depuis le tableau de bord."><a className="button" href="#/">Accueil</a></PageTitle>

  return <div className="shell">
    <aside className="sidebar">
      <div className="sidebarHeader">
        <Brand />
        <button type="button" className="iconButton mobileMenu" aria-label="Menu" aria-expanded={menuOpen}
          aria-controls="navigation" onClick={() => setMenuOpen(!menuOpen)}><Icon name="menu" /></button>
      </div>
      <div className={menuOpen ? 'sidebarBody open' : 'sidebarBody'} id="navigation">
        <nav aria-label="Navigation principale">
          {navigation.map(item => <a key={item.path} href={'#' + item.path}
            aria-current={activePath === item.path ? 'page' : undefined}>
            <Icon name={item.icon} size={18} />{item.label}
          </a>)}
        </nav>
        <div>
          <p className="sidebarProfile muted">{profile.name}</p>
          <button type="button" className="themeButton" onClick={() => setDark(!dark)}>
            <Icon name={dark ? 'sun' : 'moon'} size={18} />{dark ? 'Thème clair' : 'Thème sombre'}
          </button>
          <button className="themeButton" type="button" onClick={() => void logout()}><Icon name="arrow" size={18} /> Déconnexion</button>
        </div>
      </div>
    </aside>
    <main className="workspace" id="main-content">{error && <Status error={error} />}{content}</main>
  </div>
}

createRoot(document.getElementById('root')!).render(<App />)
