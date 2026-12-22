import { useEffect, useRef, useState } from 'react'
import { base, request, useResource } from './api'
import { TeamSelect } from './collaboration'
import type { AudioRecording, Meeting, Segment } from './types'
import { dateLabel, Empty, Icon, PageTitle, Panel, Status } from './ui'

const maxSize = 100 * 1024 * 1024
const maxDuration = 7200
const statuses: Record<AudioRecording['status'], string> = {
  uploaded: 'Importé', queued: 'En file d’attente', transcribing: 'Transcription en cours',
  transcribed: 'À vérifier', validated: 'Transcription validée', analyzed: 'Analysé', failed: 'Échec',
}

function timeLabel(seconds: number) {
  return [Math.floor(seconds / 3600), Math.floor(seconds / 60) % 60, Math.floor(seconds) % 60]
    .map(value => String(value).padStart(2, '0')).join(':')
}

function localDate() {
  const date = new Date()
  return new Date(date.getTime() - date.getTimezoneOffset() * 60000).toISOString().slice(0, 10)
}

function AudioCapture({ complete }: { complete: (recording: AudioRecording) => void }) {
  const [consent, setConsent] = useState(false)
  const [team, setTeam] = useState('')
  const [language, setLanguage] = useState('auto')
  const [state, setState] = useState<'idle' | 'recording' | 'paused'>('idle')
  const [seconds, setSeconds] = useState(0)
  const [level, setLevel] = useState(0)
  const [file, setFile] = useState<File>()
  const [url, setUrl] = useState('')
  const [duration, setDuration] = useState<number | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const recorder = useRef<MediaRecorder | null>(null)
  const stream = useRef<MediaStream | null>(null)
  const chunks = useRef<Blob[]>([])
  const active = useRef(true)
  const elapsed = useRef(0)
  const started = useRef(0)
  const context = useRef<AudioContext | null>(null)
  const analyser = useRef<AnalyserNode | null>(null)

  useEffect(() => {
    active.current = true
    return () => {
      active.current = false
      if (recorder.current && recorder.current.state !== 'inactive') recorder.current.stop()
      stream.current?.getTracks().forEach(track => track.stop())
      void context.current?.close().catch(() => undefined)
    }
  }, [])

  useEffect(() => {
    if (!file) { setUrl(''); return }
    const next = URL.createObjectURL(file)
    setUrl(next)
    return () => URL.revokeObjectURL(next)
  }, [file])

  useEffect(() => {
    if (state !== 'recording') return
    const interval = window.setInterval(() => {
      const current = elapsed.current + (performance.now() - started.current) / 1000
      setSeconds(current)
      if (analyser.current) {
        const samples = new Uint8Array(analyser.current.fftSize)
        analyser.current.getByteTimeDomainData(samples)
        const rms = Math.sqrt(samples.reduce((sum, sample) => sum + ((sample - 128) / 128) ** 2, 0) / samples.length)
        setLevel(Math.min(1, rms * 4))
      }
      if (current >= maxDuration) stop()
    }, 250)
    return () => window.clearInterval(interval)
  }, [state])

  function stop() {
    if (!recorder.current || recorder.current.state === 'inactive') return
    if (recorder.current.state === 'recording') elapsed.current += (performance.now() - started.current) / 1000
    setBusy(true)
    recorder.current.stop()
  }

  async function start() {
    setError('')
    if (!consent) { setError('Confirmez le consentement des participants.'); return }
    if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === 'undefined') {
      setError('Le microphone nécessite un navigateur compatible, sur localhost ou HTTPS.'); return
    }
    setBusy(true)
    try {
      const input = await navigator.mediaDevices.getUserMedia({ audio: true })
      if (!active.current) { input.getTracks().forEach(track => track.stop()); return }
      stream.current = input
      const mimeType = ['audio/webm;codecs=opus', 'audio/webm', 'audio/mp4'].find(type => MediaRecorder.isTypeSupported(type))
      if (!mimeType) throw new Error('Aucun format d’enregistrement compatible.')
      const media = new MediaRecorder(input, { mimeType })
      if (typeof AudioContext !== 'undefined') {
        try {
          context.current = new AudioContext()
          analyser.current = context.current.createAnalyser()
          context.current.createMediaStreamSource(input).connect(analyser.current)
        } catch { analyser.current = null }
      }
      recorder.current = media
      chunks.current = []
      elapsed.current = 0
      started.current = performance.now()
      setSeconds(0); setFile(undefined); setDuration(null)
      media.ondataavailable = event => { if (event.data.size) chunks.current.push(event.data) }
      media.onerror = () => { setError('Erreur du microphone.'); stop() }
      media.onstop = () => {
        input.getTracks().forEach(track => track.stop())
        void context.current?.close().catch(() => undefined)
        context.current = null; analyser.current = null
        if (active.current) {
          const extension = mimeType.includes('mp4') ? '.m4a' : '.webm'
          const recorded = new File(chunks.current, 'reunion-' + Date.now() + extension, { type: media.mimeType })
          setFile(recorded); setDuration(elapsed.current); setSeconds(elapsed.current); setState('idle'); setBusy(false); setLevel(0)
        }
      }
      media.start(1000)
      setState('recording')
    } catch (failure) {
      stream.current?.getTracks().forEach(track => track.stop())
      setError('Impossible d’utiliser le microphone. ' + (failure as Error).message)
    } finally { setBusy(false) }
  }

  function pause() {
    recorder.current?.pause()
    elapsed.current += (performance.now() - started.current) / 1000
    setSeconds(elapsed.current); setState('paused'); setLevel(0)
  }
  function resume() {
    recorder.current?.resume(); started.current = performance.now(); setState('recording')
  }
  function importFile(next?: File) {
    if (!next) return
    if (!/\.(wav|mp3|m4a|webm)$/i.test(next.name) || next.size > maxSize || next.size === 0) {
      setError('Choisissez un fichier WAV, MP3, M4A ou WEBM de 100 Mio maximum.'); return
    }
    setFile(next); setError(''); setDuration(null)
  }

  async function upload(transcribe: boolean) {
    if (!file || !consent) return
    if (file.size > maxSize || (duration !== null && duration > maxDuration)) { setError('Limite : 100 Mio et 120 minutes.'); return }
    setBusy(true); setError('')
    try {
      const form = new FormData()
      form.set('file', file)
      form.set('consent', 'true')
      if (team) form.set('team_id', team)
      const recording = await request<AudioRecording>('/audio/upload', 'POST', form)
      setFile(undefined); setDuration(null)
      complete(recording)
      if (transcribe) await request('/audio/' + recording.id + '/transcribe', 'POST', { language })
      complete(recording)
    } catch (failure) { setError((failure as Error).message) }
    finally { setBusy(false) }
  }

  return <Panel title="Enregistrer ou importer un audio">
    <div className="contentForm">
      <div className="formGrid">
        <TeamSelect value={team} onChange={setTeam} manage label="Espace de la réunion" />
        <label>Langue de reconnaissance<select value={language} onChange={e => setLanguage(e.target.value)}>
          <option value="auto">Détection automatique</option><option value="fr">Français</option><option value="en">Anglais</option><option value="ar">Arabe</option>
        </select></label>
      </div>
      <label className="checkLine"><input type="checkbox" checked={consent} disabled={state !== 'idle'}
        onChange={e => setConsent(e.target.checked)} /> Je confirme que les participants ont été informés et ont consenti à l’enregistrement et à son traitement.</label>
      <div className="audioControls">
        {state === 'idle' ? <button className="button primary" type="button" disabled={busy || !consent} onClick={() => void start()}><Icon name="mic" /> Enregistrer une réunion</button> :
          <><span className="recordingIndicator" role="status">{state === 'recording' ? '● Enregistrement' : 'En pause'} · {timeLabel(seconds)}</span>
            <button className="button" type="button" disabled={busy} onClick={state === 'recording' ? pause : resume}>{state === 'recording' ? 'Pause' : 'Reprendre'}</button>
            <button className="button danger" type="button" disabled={busy} onClick={stop}>Arrêter</button></>}
        <label className="fileInput"><Icon name="upload" size={19} /><span>Importer un fichier audio<small>WAV, MP3, M4A, WEBM · 100 Mio · 120 min</small></span>
          <input type="file" aria-label="Importer un fichier audio" accept=".wav,.mp3,.m4a,.webm" disabled={state !== 'idle' || busy}
            onChange={e => { importFile(e.currentTarget.files?.[0]); e.currentTarget.value = '' }} /></label>
      </div>
      {state !== 'idle' && <meter aria-label="Niveau du microphone" min={0} max={1} value={level} />}
      {file && <div className="reportCard">
        <strong>{file.name}</strong><p className="muted">{(file.size / 1024 / 1024).toFixed(2)} Mio {duration !== null && ' · ' + timeLabel(duration)}</p>
        {url && <audio controls src={url} onLoadedMetadata={e => {
          if (Number.isFinite(e.currentTarget.duration)) setDuration(e.currentTarget.duration)
        }} />}
        <div className="formActions end">
          <button className="button" disabled={busy || !consent} onClick={() => void upload(false)}>Conserver l’audio</button>
          <button className="button primary" disabled={busy || !consent} onClick={() => void upload(true)}>Lancer la transcription</button>
        </div>
      </div>}
      {busy && <p className="muted" role="status">Traitement…</p>}
      {error && <Status error={error} />}
    </div>
  </Panel>
}

function TranscriptionEditor({ audio, reload }: { audio: AudioRecording; reload: () => void }) {
  const [transcript, setTranscript] = useState(audio.transcript || '')
  const [segments, setSegments] = useState<Segment[]>(audio.segments)
  const [title, setTitle] = useState(audio.filename.replace(/\.[^.]+$/, '').slice(0, 180))
  const [date, setDate] = useState(localDate)
  const [language, setLanguage] = useState(audio.language === 'en' ? 'en' : 'fr')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [segmentChanged, setSegmentChanged] = useState(false)

  function changeSegment(index: number, segment: Segment) {
    setSegments(current => current.map((item, i) => i === index ? segment : item))
    setSegmentChanged(true)
  }
  function applySegments() {
    setTranscript(segments.map(segment => (segment.speaker ? segment.speaker + ': ' : '') + segment.text).join('\n'))
    setSegmentChanged(false)
  }
  async function save(validate: boolean) {
    setBusy(true); setError('')
    try {
      await request('/audio/' + audio.id + '/transcription', 'PUT', { transcript, segments, validate_transcript: validate })
      reload()
    } catch (failure) { setError((failure as Error).message) }
    finally { setBusy(false) }
  }
  async function analyze() {
    setBusy(true); setError('')
    try {
      const meeting = await request<Meeting>('/audio/' + audio.id + '/analyze', 'POST', { title, meeting_date: date, language })
      window.location.hash = '/meetings/' + meeting.id
    } catch (failure) { setError((failure as Error).message) }
    finally { setBusy(false) }
  }
  const editable = audio.can_manage && audio.status !== 'analyzed'
  const dirty = transcript !== audio.transcript || JSON.stringify(segments) !== JSON.stringify(audio.segments)
  return <div className="contentForm">
    <p className="muted">Langue détectée : {({ fr: 'Français', en: 'Anglais', ar: 'Arabe' } as Record<string, string>)[audio.language || ''] || audio.language || 'Inconnue'}</p>
    <label>Texte complet<textarea rows={12} maxLength={150000} value={transcript} readOnly={!editable}
      onChange={e => setTranscript(e.target.value)} /></label>
    <details><summary>Segments horodatés ({segments.length})</summary>
      <div className="segmentList">
        {segments.map((segment, index) => <div className="reportCard" key={index}>
          <span className="badge">{timeLabel(segment.start)} – {timeLabel(segment.end)}</span>
          <label>Intervenant<input value={segment.speaker || ''} placeholder="Non identifié" readOnly={!editable} maxLength={180}
            onChange={e => changeSegment(index, { ...segment, speaker: e.target.value || null })} /></label>
          <label>Texte<textarea rows={2} value={segment.text} readOnly={!editable} onChange={e => changeSegment(index, { ...segment, text: e.target.value })} /></label>
        </div>)}
      </div>
      {editable && <button className="button" type="button" onClick={applySegments}>Reporter les segments dans le texte complet</button>}
    </details>
    {segmentChanged && <p className="notice muted">Reportez les segments modifiés dans le texte complet avant de valider.</p>}
    {editable && <><div className="formActions end">
      <button className="button" disabled={busy || !transcript.trim() || segmentChanged} onClick={() => void save(false)}>Enregistrer les corrections</button>
      <button className="button primary" disabled={busy || !transcript.trim() || segmentChanged} onClick={() => void save(true)}><Icon name="check" size={17} /> Valider la transcription</button>
    </div>
    {audio.status === 'validated' && !dirty && <form className="contentFormFields" onSubmit={e => { e.preventDefault(); void analyze() }}>
      <div className="formGrid"><label className="wide">Titre de la réunion<input required maxLength={180} value={title} onChange={e => setTitle(e.target.value)} /></label>
        <label>Date<input type="date" required value={date} onChange={e => setDate(e.target.value)} /></label>
        <label>Langue du modèle d’analyse<select value={language} onChange={e => setLanguage(e.target.value)}><option value="fr">Français</option><option value="en">Anglais</option></select></label></div>
      {audio.language !== 'fr' && audio.language !== 'en' && <p className="notice muted">La transcription peut être en arabe. Les modèles d’analyse existants ont été entraînés en français et en anglais. Traduisez le texte avant de lancer l’analyse pour obtenir des résultats fiables.</p>}
      <button className="button primary" disabled={busy}><Icon name="spark" size={18} /> Analyser la réunion</button>
    </form>}</>}
    {audio.meeting_id && <a className="button" href={'#/meetings/' + audio.meeting_id}>Ouvrir le compte rendu</a>}
    {error && <Status error={error} />}
  </div>
}

function RecordingDetail({ id, changed }: { id: string; changed: () => void }) {
  const resource = useResource<AudioRecording>('/audio/' + id)
  const [language, setLanguage] = useState('auto')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const audio = resource.data
  const processing = audio?.status === 'queued' || audio?.status === 'transcribing'
  useEffect(() => {
    if (!processing) return
    const timer = window.setTimeout(resource.reload, 1200)
    return () => window.clearTimeout(timer)
  }, [processing, audio?.progress, audio?.status, resource.reload])
  async function run(operation: () => Promise<unknown>) {
    setBusy(true); setError('')
    try { await operation(); resource.reload(); changed() }
    catch (failure) { setError((failure as Error).message) }
    finally { setBusy(false) }
  }
  return <Panel title="Enregistrement et transcription">
    {audio ? <>
      <div className="contentForm">
        <div className="collabRow"><strong className="grow">{audio.filename}</strong><span className="badge">{statuses[audio.status]}</span></div>
        <p className="muted">{timeLabel(audio.duration)} · {(audio.size / 1024 / 1024).toFixed(2)} Mio · Conservation jusqu’au {dateLabel(audio.expires_at)}</p>
        <p className="muted">Consentement confirmé le {dateLabel(audio.consent_confirmed_at)}</p>
        {!audio.deleted ? <audio controls src={base + '/audio/' + id + '/file'} /> : <p className="muted">Le fichier audio a été supprimé. Le texte reste disponible.</p>}
        {processing && <div className="contentFormFields"><progress max={100} value={audio.progress} /><p role="status">{statuses[audio.status]} · {audio.progress}%</p></div>}
        {audio.error && <Status error={audio.error} />}
        {audio.can_manage && !audio.deleted && !processing && ['uploaded', 'failed', 'transcribed'].includes(audio.status) &&
          <div className="formGrid"><label>Langue<select value={language} onChange={e => setLanguage(e.target.value)}>
            <option value="auto">Automatique</option><option value="fr">Français</option><option value="en">Anglais</option><option value="ar">Arabe</option>
          </select></label><div className="formActions"><button className="button primary" disabled={busy} onClick={() => void run(() => request('/audio/' + id + '/transcribe', 'POST', { language }))}>Lancer la transcription</button></div></div>}
        {audio.can_manage && !audio.deleted && <button className="button danger" disabled={busy || processing} onClick={() => {
          if (window.confirm('Supprimer définitivement le fichier audio ?')) void run(() => request('/audio/' + id, 'DELETE'))
        }}>Supprimer le fichier audio</button>}
        {error && <Status error={error} />}
      </div>
      {audio.transcript && <TranscriptionEditor key={audio.id + audio.status} audio={audio} reload={() => { resource.reload(); changed() }} />}
    </> : <Status error={resource.error} retry={resource.reload} />}
  </Panel>
}

export function AudioPage({ initialId = '' }: { initialId?: string }) {
  const recordings = useResource<AudioRecording[]>('/audio')
  const [selected, setSelected] = useState(initialId)
  const [revision, setRevision] = useState(0)
  return <>
    <PageTitle title="Enregistrements audio" description="Enregistrez une réunion, vérifiez sa transcription et générez le compte rendu." />
    <div className="report">
      <AudioCapture complete={audio => { setSelected(audio.id); setRevision(value => value + 1); recordings.reload() }} />
      {selected && <RecordingDetail key={selected + ':' + revision} id={selected} changed={recordings.reload} />}
      <Panel title="Historique audio">{recordings.data ? recordings.data.length ?
        <ul className="decisionList">{recordings.data.map(audio => <li className="collabRow" key={audio.id}>
          <div className="grow"><strong>{audio.filename}</strong><p className="muted">{dateLabel(audio.created_at)} · {timeLabel(audio.duration)}</p></div>
          <span className="badge">{audio.deleted ? 'Audio supprimé' : statuses[audio.status]}</span>
          <button className="button" onClick={() => setSelected(audio.id)}>Ouvrir</button>
        </li>)}</ul> : <Empty>Aucun enregistrement.</Empty> : <Status error={recordings.error} retry={recordings.reload} />}</Panel>
    </div>
  </>
}
