export type Priority = 'High' | 'Medium' | 'Low'
export type TaskStatus = 'Pending' | 'In Progress' | 'Waiting' | 'Completed'
export type Origin = 'generated' | 'edited' | 'manual'
export type State = 'draft' | 'validated'
export type TaskFields = { description: string; owner: string | null; deadline: string | null; status: TaskStatus; priority: Priority }
export type Task = TaskFields & { id: string | null; source?: string | null; confidence?: number | null; origin: Origin;
  title?: string; created_at?: string; due_date?: string | null; assignee_id?: string | null; assignee_name?: string | null;
  suggested_id?: string | null; suggested_name?: string | null; suggestion_reason?: string | null; review?: 'proposed' | 'accepted' | 'rejected';
  related_decisions?: string[] }
export type GlobalTask = Task & { id: string; meeting_id: string; meeting_title: string; version: number; meeting_status: State;
  team_id: string | null; can_manage: boolean }
export type Decision = { id: string | null; text: string; context: string | null; participants: string[]; source?: string | null; confidence?: number | null; origin: Origin }
export type MeetingRow = { id: string; title: string; meeting_date: string; status: State; task_count: number }
export type Sections = Record<'topics' | 'key_points' | 'blockers' | 'questions', string[]>
export type Meeting = MeetingRow & {
  version: number; transcript: string; filename: string | null; language: 'fr' | 'en';
  summary: string; summary_origin: Origin; participants: string[]; sections: Sections;
  tasks: Task[]; decisions: Decision[]; models: Record<string, string>; validated_at: string | null
  team_id: string | null; can_manage: boolean; audio_id?: string | null
}
export type Stats = { total: number; statuses: Partial<Record<TaskStatus, number>>; recent: MeetingRow[]; decisions: {text: string; meeting_id: string; title: string}[] }
export type Experiment = { name: string; dataset: string; task: string; rows: number; meetings?: number; metrics: Record<string, Record<string, number>> }
export type Role = 'admin' | 'manager' | 'member'
export type Profile = { id: string; name: string; first_name: string; last_name: string; email: string;
  professional_role: string | null; department: string | null; skills: string | null; photo: string | null }
export type Member = Profile & { role: Role }
export type Team = { id: string; name: string; description: string | null; role: Role }
export type Invitation = { id: string; team_id: string; team_name: string; email: string; role: Role;
  status: 'pending' | 'accepted' | 'declined' | 'expired'; expires_at: string }
export type Segment = { start: number; end: number; text: string; speaker: string | null }
export type AudioRecording = { id: string; filename: string; size: number; duration: number; created_at: string; expires_at: string;
  consent_confirmed_at: string;
  deleted: boolean; team_id: string | null; meeting_id: string | null; status: 'uploaded' | 'queued' | 'transcribing' | 'transcribed' | 'validated' | 'analyzed' | 'failed';
  progress: number; language: string | null; segments: Segment[]; transcript: string | null; error: string | null;
  validated_at: string | null; can_manage: boolean }
