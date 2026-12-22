import assert from 'node:assert/strict'
import { test } from 'node:test'
import { revision, taskFields } from '../src/logic.mjs'

test('a task update omits generated evidence and clears blank optional fields', () => {
  const task = { id: 'task-id', origin: 'generated', source: 'citation', confidence: 0.9,
    description: ' Suivre le pilote ', owner: ' ', deadline: ' vendredi ', status: 'Pending', priority: 'High' }
  assert.deepEqual(taskFields(task), {
    description: 'Suivre le pilote', owner: null, deadline: 'vendredi', status: 'Pending', priority: 'High',
  })
})

test('report revision preserves versions and IDs and sends editable fields only', () => {
  const meeting = {
    version: 4, title: 'Pilote', meeting_date: '2026-12-16', summary: 'Résumé révisé',
    participants: [' Alice ', ' ', 'Sam'], sections: { topics: [' sujet ', ''], key_points: [], blockers: [], questions: [] },
    decisions: [{ id: 'decision-id', text: 'Accord', context: '', participants: [' Alice '], source: 'citation' }],
    tasks: [{ id: null, description: 'Assurer le suivi', owner: null, deadline: null, status: 'Pending', priority: 'Medium', origin: 'manual' }],
  }
  assert.deepEqual(revision(meeting, true), {
    version: 4, title: 'Pilote', meeting_date: '2026-12-16', summary: 'Résumé révisé',
    participants: ['Alice', 'Sam'], sections: { topics: ['sujet'], key_points: [], blockers: [], questions: [] },
    decisions: [{ id: 'decision-id', text: 'Accord', context: null, participants: ['Alice'] }],
    tasks: [{ id: null, description: 'Assurer le suivi', owner: null, deadline: null, status: 'Pending', priority: 'Medium' }],
    validate_report: true,
  })
})
