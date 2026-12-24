// Handoffs made through the API, sent and waiting for their receiver.
import type { App, Person } from './app'

export interface Content {
  illness_severity?: string
  priority?: string
  diagnosis_summary?: string
  allergy_status?: string
  facts?: { kind: string; payload: Record<string, string> }[]
  tasks?: { title: string; item_type: string; due_date?: string }[]
}

export const inHours = (hours: number) => new Date(Date.now() + hours * 3_600_000).toISOString()

/** Create and send a handoff. Resolves to its id. */
export async function sentHandoff(app: App, from: Person, to: Person, content: Content) {
  const { tasks = [], ...fields } = content
  const [receiver] = app.sql('SELECT id FROM users WHERE email = ?', `demo.${to}@example.com`)
  const [patient] = app.sql("SELECT id FROM patients WHERE mrn = 'DEMO-001'")
  const { id } = (await app.api(from, 'POST', '/handoffs', {
    patient_id: patient.id,
    assigned_to: receiver.id,
    priority: 'MEDIUM',
    illness_severity: 'STABLE',
    allergy_status: 'NONE_KNOWN',
    diagnosis_summary: 'Recovering well after a community-acquired pneumonia.',
    follow_up_deadline: inHours(30),
    facts: [],
    ...fields,
  })) as { id: string }
  for (const task of tasks) await app.api(from, 'POST', `/handoffs/${id}/items`, task)
  const { warnings } = (await app.api(from, 'POST', `/handoffs/${id}/readiness-check`, {})) as {
    warnings: { code: string; field: string }[]
  }
  await app.api(from, 'POST', `/handoffs/${id}/submit`, {
    acknowledgements: warnings.map(({ code, field }) => ({ code, field, reason: 'Test data' })),
  })
  return id
}
