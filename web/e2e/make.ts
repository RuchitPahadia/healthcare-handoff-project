// Handoffs made through the API, sent and waiting for their receiver.
import { storedQuestions, type App, type Person } from './app'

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
  await submit(app, from, id)
  return id
}

/** Send a draft, giving every warning a reason. */
export async function submit(app: App, from: Person, id: string) {
  const { warnings } = (await app.api(from, 'POST', `/handoffs/${id}/readiness-check`, {})) as {
    warnings: { code: string; field: string }[]
  }
  await app.api(from, 'POST', `/handoffs/${id}/submit`, {
    acknowledgements: warnings.map(({ code, field }) => ({ code, field, reason: 'Test data' })),
  })
}

/** Fill the empty draft of a shift handover through the API, and send it. */
export async function writeAndSend(app: App, from: Person, id: string, content: Content = {}) {
  const { version } = (await app.api(from, 'GET', `/handoffs/${id}`)) as { version: number }
  await app.api(from, 'PATCH', `/handoffs/${id}`, {
    expected_version: version,
    illness_severity: 'STABLE',
    allergy_status: 'NONE_KNOWN',
    diagnosis_summary: 'Recovering well after a community-acquired pneumonia.',
    follow_up_deadline: inHours(30),
    ...content,
  })
  await submit(app, from, id)
}

/** Pass the receiver check through the API, and accept. */
export async function checkAndAccept(app: App, to: Person, id: string) {
  interface Check {
    id: string
    status: string
    question: { id: string } | null
  }
  let check = (await app.api(to, 'POST', `/handoffs/${id}/checks`, {
    timezone: 'Asia/Kolkata',
  })) as Check
  while (check.status === 'OPEN' && check.question) {
    const [asked] = storedQuestions(app, 'c.id = ? AND q.id = ?', check.id, check.question.id)
    const answered = await app.api(to, 'POST', `/checks/${check.id}/answers`, {
      question_id: check.question.id,
      ...asked.body,
    })
    check = (answered as { check: Check }).check
  }
  const { version } = (await app.api(to, 'GET', `/handoffs/${id}`)) as { version: number }
  await app.api(to, 'POST', `/handoffs/${id}/accept`, { expected_version: version })
}

/** Start a check through the API and miss every question. Resolves to its id. */
export async function failCheck(app: App, to: Person, id: string) {
  interface Check {
    id: string
    status: string
    question: { id: string; options: { id: string }[] } | null
  }
  let check = (await app.api(to, 'POST', `/handoffs/${id}/checks`, {
    timezone: 'Asia/Kolkata',
  })) as Check
  while (check.question) {
    const { id: asked, options } = check.question
    const [{ body }] = storedQuestions(app, 'c.id = ? AND q.id = ?', check.id, asked)
    const wrong = options.find((option) => option.id !== body.option_id)
    const answered = await app.api(to, 'POST', `/checks/${check.id}/answers`, {
      question_id: asked,
      ...(wrong ? { option_id: wrong.id } : { not_sure: true }),
    })
    check = (answered as { check: Check }).check
  }
  return check.id
}
