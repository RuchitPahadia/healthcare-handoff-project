// A whole ward handed over: a nurse writes and sends, the next nurse accepts each patient
// on their own. With FULL=1 every handoff is written, sent, checked and accepted in the
// browser; without it, three are written there and the rest goes through the API.
import AxeBuilder from '@axe-core/playwright'
import { expect, test, type Page } from '@playwright/test'
import { checkIsOpen, closeChecks, passCheck, settled, startApp, type App, type Person } from './app'
import { checkAndAccept, inHours, writeAndSend } from './make'

const FULL = process.env.FULL === '1'
const PATIENTS = 21 // 20 at the start, one added late
const HAND = FULL ? PATIENTS : 3

let app: App

test.beforeAll(async () => {
  test.setTimeout(180_000)
  app = await startApp()
})
test.afterAll(() => app?.stop())

interface Entry {
  id: string
  patient_name: string
  status: string
  responsible_name: string
  returned: object | null
}

const read = async (who: Person, id: string) =>
  (await app.api(who, 'GET', `/shift-sessions/${id}`)) as { done: number; items: Entry[] }

/** The session page, read afresh, has the patients in the order the API gives them. */
async function inOrder(page: Page, who: Person, id: string) {
  await page.goto(`${app.url}/shifts/${id}`)
  await settled(page)
  const { items } = await read(who, id)
  const rows = page.locator('li[data-handoff]')
  await expect(rows).toHaveCount(items.length)
  expect(await rows.evaluateAll((all) => all.map((row) => row.getAttribute('data-handoff')))).toEqual(
    items.map((h) => h.id),
  )
}

/** Nothing serious for a screen reader, and no sideways scrolling on a phone. */
async function sound(page: Page) {
  const { violations } = await new AxeBuilder({ page }).analyze()
  const serious = violations.filter((v) => v.impact === 'serious' || v.impact === 'critical')
  expect(serious.map((v) => `${v.id}: ${v.nodes.map((n) => n.target).join(' | ')}`)).toEqual([])
  const size = page.viewportSize()!
  await page.setViewportSize({ width: 360, height: 740 })
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
    ),
  ).toBeLessThanOrEqual(0)
  await page.setViewportSize(size)
}

const openId = (page: Page) => new URL(page.url()).pathname.split('/').pop()!

const onDraft = (page: Page) =>
  expect(page.getByRole('region', { name: 'Check and send' })).toBeVisible()

/** Watcher and unstable patients move up the list, and need a plan. */
const severityOf = (n: number) => (n === 1 ? 'Watcher' : n === 4 ? 'Unstable' : 'Stable')

async function writeAndSendHere(page: Page, n: number) {
  await onDraft(page)
  await page.getByRole('radio', { name: severityOf(n), exact: true }).check()
  await page.getByLabel('Diagnosis summary').fill(`Settled overnight, note ${n}.`)
  const due = await page.evaluate((iso) => {
    const d = new Date(iso)
    return new Date(d.getTime() - d.getTimezoneOffset() * 60_000).toISOString().slice(0, 16)
  }, inHours(30))
  await page.getByLabel('Follow-up deadline').fill(due)
  // Saved when the field is left; choosing below does not move there.
  await page.getByLabel('Follow-up deadline').blur()
  await page.getByLabel('Allergy status').selectOption('NONE_KNOWN')
  if (severityOf(n) !== 'Stable') {
    const plan = page.getByRole('region', { name: 'Contingency plan' })
    await plan.getByRole('button', { name: 'Add plan' }).click()
    await plan.getByLabel('If this happens').fill('Pulse above 130')
    await plan.getByLabel('Do this').fill('Call the registrar')
    await plan.getByLabel('Do this').blur()
  }
  const panel = page.getByRole('region', { name: 'Check and send' })
  const send = panel.getByRole('button', { name: 'Send for review' })
  await expect(send).toBeEnabled()
  await expect(async () => {
    for (const reason of await panel.getByRole('textbox').all()) {
      await reason.fill('Nothing outstanding tonight')
    }
  }).toPass()
  await send.click()
  await expect(page.getByRole('region', { name: 'Who is responsible' })).toContainText(
    'Takes over next',
  )
}

async function checkAndAcceptHere(page: Page) {
  await page.getByRole('button', { name: 'Start the check' }).click()
  await checkIsOpen(page)
  await passCheck(app, page)
  await page.getByRole('link', { name: 'Go to the handoff to accept' }).click()
  await page.getByRole('button', { name: 'Accept handoff' }).click()
  // Said only once it is accepted: the sender's half reads "Responsible now" before.
  await expect(page.getByRole('region', { name: 'Who is responsible' })).toContainText(
    'Handed over',
  )
}

const nextPatient = async (page: Page) => {
  const before = page.url()
  await page.getByRole('button', { name: 'Next patient' }).click()
  await expect(page).not.toHaveURL(before)
}

const end = async (page: Page) => {
  await page.getByRole('button', { name: 'End the shift handover' }).click()
  const dialog = page.getByRole('dialog')
  await expect(dialog).toContainText('Who is responsible for each patient now')
  await dialog.getByRole('button', { name: 'End the shift handover' }).click()
  return dialog
}

test('a nurse hands over twenty patients, and one more added late', async ({
  page,
  context,
  browser,
}) => {
  test.setTimeout(FULL ? 1_200_000 : 300_000)
  for (let n = 1; n <= PATIENTS; n++) {
    const two = String(n).padStart(2, '0')
    await app.api('nurse', 'POST', '/patients', { mrn: `W-${two}`, name: `Ward Patient ${two}` })
  }
  await app.signIn(context, 'nurse')

  await page.goto(`${app.url}/shifts`)
  await sound(page)
  await page.getByRole('link', { name: 'Start a shift handover' }).click()
  const receiver = page.getByLabel('Receiver', { exact: true })
  const other = receiver.locator('option', { hasText: 'demo.nurse2' })
  await receiver.selectOption((await other.getAttribute('value'))!)
  // Those the nurse holds are ticked: the ones she added.
  await expect(page.getByText(`${PATIENTS} patients chosen`)).toBeVisible()
  const search = page.getByLabel('Search by name or MRN')
  const last = page.getByRole('checkbox', { name: new RegExp(`Ward Patient ${PATIENTS},`) })
  await search.fill(`Ward Patient ${PATIENTS}`)
  await expect(page.getByRole('checkbox')).toHaveCount(1)
  await last.uncheck()
  await search.fill('Ward Patient 01')
  await expect(page.getByRole('checkbox', { name: /Ward Patient 01,/ })).toBeChecked()
  await search.fill('')
  await expect(page.getByText(`${PATIENTS - 1} patients chosen`)).toBeVisible()
  await sound(page)
  await page.getByRole('button', { name: 'Start the shift handover' }).click()
  await expect(page).toHaveURL(/\/shifts\/[0-9a-f-]{36}$/)
  const session = openId(page)
  await expect(page.getByText(`0 of ${PATIENTS - 1} done`)).toBeVisible()
  await inOrder(page, 'nurse', session)

  await page.getByRole('button', { name: 'Add patients' }).click()
  const dialog = page.getByRole('dialog')
  await dialog.getByRole('checkbox', { name: new RegExp(`Ward Patient ${PATIENTS},`) }).check()
  await dialog.getByRole('button', { name: 'Add to the shift handover' }).click()
  await expect(page.getByText(`0 of ${PATIENTS} done`)).toBeVisible()
  await inOrder(page, 'nurse', session)
  await sound(page)

  // Save and next: what was just typed is on the server before the next one opens.
  await page.getByRole('link', { name: 'Next patient' }).click()
  await onDraft(page)
  await expect(page.getByRole('button', { name: 'Change receiver' })).toHaveCount(0)
  await expect(page.getByText('The receiver cannot be changed')).toBeVisible()
  const first = openId(page)
  await page.getByLabel('Additional notes').fill('Family will call at six.')
  await page.getByRole('button', { name: 'Save and next' }).click()
  await expect(page).not.toHaveURL(new RegExp(first))
  await onDraft(page)
  expect(await app.api('nurse', 'GET', `/handoffs/${first}`)).toMatchObject({
    additional_notes: 'Family will call at six.',
  })
  // "Next" goes on through the list, and not back to the first, which was never sent either.
  const second = openId(page)
  await page.getByRole('button', { name: 'Save and next' }).click()
  await expect(page).not.toHaveURL(new RegExp(second))
  expect(openId(page)).not.toBe(first)

  for (let n = 0; n < HAND; n++) {
    await writeAndSendHere(page, n)
    if (n < PATIENTS - 1) await nextPatient(page)
  }
  await inOrder(page, 'nurse', session)
  if (!FULL) {
    const drafts = (await read('nurse', session)).items.filter((h) => h.status === 'DRAFT')
    expect(drafts).toHaveLength(PATIENTS - HAND)
    for (const [index, { id }] of drafts.entries()) {
      const severity = severityOf(HAND + index).toUpperCase()
      await writeAndSend(app, 'nurse', id, {
        illness_severity: severity,
        ...(severity !== 'STABLE' && {
          facts: [
            { kind: 'CONTINGENCY', payload: { condition: 'Fever', action: 'Take cultures' } },
          ],
        }),
      })
    }
  }
  await inOrder(page, 'nurse', session)

  // The receiver, in a browser of their own.
  const theirs = await browser.newContext()
  await app.signIn(theirs, 'nurse2')
  const receiving = await theirs.newPage()
  await receiving.goto(`${app.url}/shifts/${session}`)
  await receiving.getByRole('link', { name: 'Next patient' }).click()
  await checkAndAcceptHere(receiving)
  await inOrder(receiving, 'nurse2', session)

  // One by emergency override.
  await receiving.getByRole('link', { name: 'Next patient' }).click()
  await receiving.getByRole('button', { name: 'Emergency override' }).click()
  const override = receiving.getByRole('dialog')
  await override.getByRole('textbox').fill('Cardiac arrest on the ward')
  await override.getByRole('button', { name: 'Override and accept' }).click()
  await expect(receiving.getByText('Accepted by emergency override', { exact: true })).toBeVisible()
  await inOrder(receiving, 'nurse2', session)

  // One returned.
  await receiving.getByRole('link', { name: 'Next patient' }).click()
  await receiving.getByText('Other actions').click()
  await receiving.getByRole('button', { name: 'Return to sender' }).click()
  const back = receiving.getByRole('dialog')
  await back.getByLabel('Reason for returning').fill('The weight is missing')
  await back.getByRole('button', { name: 'Return to sender' }).click()
  await expect(back).toHaveCount(0)
  await inOrder(receiving, 'nurse2', session)
  await expect(receiving.getByText(`3 of ${PATIENTS} done`)).toBeVisible()
  await expect(receiving.locator('li[data-handoff]').filter({ hasText: 'Returned' })).toHaveCount(1)

  // Compact rows on a desktop.
  for (const row of await receiving.locator('li[data-handoff]').all()) {
    expect((await row.boundingBox())!.height, await row.innerText()).toBeLessThanOrEqual(37)
  }
  await sound(receiving)

  // Not before every patient is accepted, overridden or returned.
  const refused = await end(receiving)
  await expect(refused.getByRole('alert')).toContainText(`${PATIENTS - 3} patients are left.`)
  await expect(refused.getByRole('alert')).toContainText('to accept or return it')
  await refused.getByRole('button', { name: 'Close' }).click()

  const waiting = (await read('nurse2', session)).items.filter((h) => h.status === 'PENDING_REVIEW')
  expect(waiting).toHaveLength(PATIENTS - 3)
  if (FULL) {
    await receiving.getByRole('link', { name: 'Next patient' }).click()
    for (let n = 0; n < waiting.length; n++) {
      await checkAndAcceptHere(receiving)
      if (n < waiting.length - 1) await nextPatient(receiving)
    }
  } else {
    for (const { id } of waiting) await checkAndAccept(app, 'nurse2', id)
  }
  await inOrder(receiving, 'nurse2', session)

  await end(receiving)
  await expect(receiving.getByRole('dialog')).toHaveCount(0)
  await expect(receiving.getByText(`${PATIENTS} of ${PATIENTS} done`)).toBeVisible()
  await expect(receiving.getByText(/^Took \d+ min/)).toBeVisible()
  await expect(receiving.getByRole('button', { name: 'End the shift handover' })).toHaveCount(0)
  // It says who is responsible for each patient.
  for (const { id, responsible_name: name } of (await read('nurse2', session)).items) {
    await expect(receiving.locator(`li[data-handoff="${id}"]`)).toContainText(name)
  }
  await theirs.close()
})

test('a draft can be taken out, and the page names it', async ({ page, context }) => {
  const patient = (await app.api('nurse', 'POST', '/patients', {
    mrn: 'W-OUT',
    name: 'Ward Patient Out',
  })) as { id: string }
  const [receiver] = app.sql("SELECT id FROM users WHERE email = 'demo.nurse2@example.com'")
  const { id } = (await app.api('nurse', 'POST', '/shift-sessions', {
    receiver_id: receiver.id,
    patient_ids: [patient.id],
  })) as { id: string }
  await app.signIn(context, 'nurse')
  await page.goto(`${app.url}/shifts/${id}`)
  await page.getByRole('button', { name: 'Take a patient out' }).click()
  const dialog = page.getByRole('dialog')
  await dialog.getByLabel('Patient to take out').selectOption({ label: 'Ward Patient Out, MRN W-OUT' })
  await dialog.getByRole('button', { name: 'Take out' }).click()
  const out = page.getByRole('region', { name: 'Taken out' })
  await expect(out).toContainText('Ward Patient Out')
  // An ordinary draft again: its receiver may be changed.
  await out.getByRole('link', { name: 'Ward Patient Out' }).click()
  await expect(page.getByRole('button', { name: 'Change receiver' })).toBeVisible()
  await expect(page.getByText('Shift handover:')).toHaveCount(0)
})

test('an admin makes a ward and puts a person and a patient in it', async ({ page, context }) => {
  await app.signIn(context, 'admin')
  await page.goto(`${app.url}/wards`)
  await page.getByRole('button', { name: 'New ward' }).click()
  await page.getByRole('dialog').getByLabel('Name of the ward').fill('Ward 9')
  await page.getByRole('button', { name: 'Make the ward' }).click()
  const ward = page.getByRole('region', { name: 'Ward 9' })
  await expect(ward).toContainText('Nobody is in this ward.')

  await ward.getByRole('button', { name: 'Add a person' }).click()
  const dialog = page.getByRole('dialog')
  const person = dialog.getByLabel('Person', { exact: true })
  const intern = person.locator('option', { hasText: 'demo.intern' })
  await person.selectOption((await intern.getAttribute('value'))!)
  await dialog.getByRole('button', { name: 'Add to the ward' }).click()
  await expect(ward).toContainText('demo.intern@example.com')
  await expect(page.getByRole('region', { name: 'Ward 4' })).not.toContainText('demo.intern@')
  await sound(page)

  await page.goto(`${app.url}/patients?q=DEMO-001`)
  await page.getByRole('button', { name: /^Change ward/ }).click()
  await page.getByRole('dialog').getByLabel('Ward').selectOption({ label: 'Ward 9' })
  await page.getByRole('button', { name: 'Save the ward' }).click()
  await expect(page.getByRole('listitem').filter({ hasText: 'DEMO-001' })).toContainText('Ward 9')
})

/** A shift handover from the nurse to the next one, of patients made for one test. */
async function handover(mrn: string, names: string[]) {
  const patients: string[] = []
  for (const [n, name] of names.entries()) {
    const made = await app.api('nurse', 'POST', '/patients', { mrn: `${mrn}-${n + 1}`, name })
    patients.push((made as { id: string }).id)
  }
  const [receiver] = app.sql("SELECT id FROM users WHERE email = 'demo.nurse2@example.com'")
  return (await app.api('nurse', 'POST', '/shift-sessions', {
    receiver_id: receiver.id,
    patient_ids: patients,
  })) as { id: string; items: Entry[] }
}

const numbered = (name: string, count: number) =>
  Array.from({ length: count }, (_, n) => `${name} ${n + 1}`)

test('"Save and next" reaches every draft once while severities move them', async ({
  page,
  context,
}) => {
  const { id } = await handover('WALK', numbered('Walk Patient', 5))
  await app.signIn(context, 'nurse')
  await page.goto(`${app.url}/shifts/${id}`)
  await page.getByRole('link', { name: 'Next patient' }).click()
  const visited: string[] = []
  for (const severity of ['Stable', 'Watcher', 'Unstable', 'Stable', 'Watcher']) {
    await onDraft(page)
    const here = openId(page)
    visited.push(here)
    await page.getByRole('radio', { name: severity, exact: true }).check()
    await page.getByLabel('Diagnosis summary').fill(`Seen, ${visited.length}.`)
    await page.getByRole('button', { name: 'Save and next' }).click()
    await expect(page).not.toHaveURL(new RegExp(here))
  }
  expect(new Set(visited).size).toBe(5)
})

test('a lost reply to the start leads to the shift handover that was made', async ({
  page,
  context,
}) => {
  await app.api('nurse', 'POST', '/patients', { mrn: 'LOST-1', name: 'Lost Reply Patient' })
  await app.signIn(context, 'nurse')
  await page.goto(`${app.url}/shifts/new`)
  const receiver = page.getByLabel('Receiver', { exact: true })
  const other = receiver.locator('option', { hasText: 'demo.nurse2' })
  await receiver.selectOption((await other.getAttribute('value'))!)
  await expect(page.getByRole('checkbox', { name: /Lost Reply Patient/ })).toBeChecked()
  let lose = true
  await page.route('**/api/shift-sessions', async (route) => {
    if (route.request().method() !== 'POST' || !lose) return route.continue()
    lose = false
    await route.fetch()
    await route.abort('connectionreset')
  })
  const start = page.getByRole('button', { name: 'Start the shift handover' })
  await start.click()
  await expect(page.getByRole('alert')).toContainText('Cannot reach the server')
  await start.click()
  await page.getByRole('link', { name: 'another open shift handover' }).click()
  await expect(page.getByRole('region', { name: 'Patients' })).toContainText('Lost Reply Patient')
})

test('a refused end is in view, and an open check comes before ending', async ({
  page,
  context,
}) => {
  const { id, items } = await handover('END', numbered('End Patient', 20))
  for (const { id: handoff } of items) await writeAndSend(app, 'nurse', handoff)
  await app.signIn(context, 'nurse2')
  await page.goto(`${app.url}/shifts/${id}`)
  const dialog = await end(page)
  const refusal = dialog.getByRole('alert')
  await expect(refusal).toContainText('20 patients are left.')
  await expect(refusal.getByText('cannot end yet')).toBeInViewport()
  await expect(refusal).toBeFocused()
  const list = dialog.getByText('Who is responsible for each patient now')
  expect((await refusal.boundingBox())!.y).toBeLessThan((await list.boundingBox())!.y)

  await app.api('nurse2', 'POST', `/handoffs/${items[0].id}/checks`, { timezone: 'Asia/Kolkata' })
  await page.goto(`${app.url}/shifts/${id}`)
  await expect(page.getByRole('button', { name: 'End the shift handover' })).toBeDisabled()
  await expect(page.getByText('Finish your open check before ending')).toBeVisible()
  closeChecks(app)
})

test('after accepting, "Next patient" is the filled button and has the focus', async ({
  page,
  context,
}) => {
  const { id, items } = await handover('ACC', numbered('Accept Patient', 3))
  for (const { id: handoff } of items) await writeAndSend(app, 'nurse', handoff)
  await app.signIn(context, 'nurse2')
  await page.goto(`${app.url}/shifts/${id}`)
  await page.getByRole('link', { name: 'Next patient' }).click()
  await checkAndAcceptHere(page)
  const next = page.getByRole('button', { name: 'Next patient' })
  await expect(next).toBeFocused()
  await expect(next).toHaveClass(/bg-accent/)
  await expect(page.getByRole('button', { name: 'Complete handoff' })).not.toHaveClass(/bg-accent/)

  // The same after an emergency override.
  await next.click()
  await page.getByRole('button', { name: 'Emergency override' }).click()
  const override = page.getByRole('dialog')
  await override.getByRole('textbox').fill('Cardiac arrest on the ward')
  await override.getByRole('button', { name: 'Override and accept' }).click()
  await expect(override).toHaveCount(0)
  await expect(next).toBeFocused()
})

test('patients are told apart by their MRN, in rows of 36 px', async ({ page, context }) => {
  const { id } = await handover('TWIN', [
    'Ramesh Patil',
    'Ramesh Patil',
    'Mohammed Ansari',
    'Harpreet Kaur',
  ])
  await app.signIn(context, 'nurse')
  await page.goto(`${app.url}/shifts/${id}`)
  const rows = page.locator('li[data-handoff]')
  await expect(rows.filter({ hasText: 'MRN TWIN-1' })).toHaveCount(1)
  await expect(rows.filter({ hasText: 'MRN TWIN-2' })).toHaveCount(1)
  await settled(page)
  for (const row of await rows.all()) {
    expect((await row.boundingBox())!.height, await row.innerText()).toBeLessThanOrEqual(37)
  }
  await page.getByRole('button', { name: 'End the shift handover' }).click()
  const dialog = page.getByRole('dialog')
  await expect(dialog).toContainText('Ramesh Patil, MRN TWIN-2')
  await dialog.getByRole('button', { name: 'Close' }).click()
  await page.getByRole('button', { name: 'Take a patient out' }).click()
  await dialog
    .getByLabel('Patient to take out')
    .selectOption({ label: 'Ramesh Patil, MRN TWIN-2' })
  await dialog.getByRole('button', { name: 'Take out' }).click()
  await expect(page.getByRole('region', { name: 'Taken out' })).toContainText(
    'Ramesh Patil, MRN TWIN-2',
  )
})

test('a handoff of an open shift handover leads back to it', async ({ page, context }) => {
  const { id, items } = await handover('BACK', ['Back Patient'])
  await app.signIn(context, 'nurse')
  const main = page.getByRole('navigation', { name: 'Main' })
  const lit = main.locator('[aria-current="page"]')
  await page.goto(`${app.url}/handoffs/${items[0].id}`)
  await expect(lit).toHaveText('Shift handover')
  await page.setViewportSize({ width: 360, height: 740 })
  await expect(main.getByRole('link', { name: 'Handoffs' })).not.toHaveAttribute('aria-current')
  await page.locator('header').getByRole('link', { name: 'Shift handover' }).click()
  await expect(page).toHaveURL(new RegExp(`/shifts/${id}$`))
})
