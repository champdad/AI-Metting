export const taskStatus = { Pending: 'À faire', 'In Progress': 'En cours', Waiting: 'En attente', Completed: 'Terminée' }
export const priorities = { High: 'Haute', Medium: 'Moyenne', Low: 'Basse' }
export const taskFields = ({description, owner, deadline, status, priority}) => ({
  description: description.trim(), owner: owner?.trim() || null, deadline: deadline?.trim() || null, status, priority
})
export function revision(meeting, validate) {
  return {
    version: meeting.version, title: meeting.title, meeting_date: meeting.meeting_date,
    summary: meeting.summary, participants: meeting.participants.map(value => value.trim()).filter(Boolean),
    sections: Object.fromEntries(Object.entries(meeting.sections).map(([key, values]) => [key, values.map(v => v.trim()).filter(Boolean)])),
    decisions: meeting.decisions.map(({id, text, context, participants}) => ({
      id, text, context: context?.trim() || null, participants: participants.map(v => v.trim()).filter(Boolean)
    })),
    tasks: meeting.tasks.map(t => ({ id: t.id, ...taskFields(t) })),
    validate_report: validate
  }
}
