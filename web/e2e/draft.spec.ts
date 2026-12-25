// Writing a handoff: it saves itself, says what is missing, and is sent from one page.
import { expect, test, type Page } from '@playwright/test'
import { demoHandoffs, settled, startApp, type App } from './app'
import { inHours } from './make'

let app: App

test.beforeAll(async () => {
  test.setTimeout(180_000)
  app = await startApp()
})
test.afterAll(() => app?.stop())

/** What a date and time control takes, in the browser's own time zone. */
const localInput = (page: Page, iso: string) =>
  page.evaluate((value) => {
    const d = new Date(value)
    return new Date(d.getTime() - d.getTimezoneOffset() * 60_000).toISOString().slice(0, 16)
  }, iso)

const section = (page: Page, name: string) => page.getByRole('region', { name, exact: true })
const saved = (page: Page) =>
  expect(page.getByRole('status').filter({ hasText: /^Saved at/ })).toBeVisible()

test('a doctor writes a handoff, is told what is missing, and sends it', async ({
  page,
  context,
}) => {
  await app.signIn(context, 'doctor1')
  await page.goto(`${app.url}/handoffs/new`)
  await page.getByLabel('Patient').selectOption({ label: 'Synthetic Patient One (MRN DEMO-001)' })
  const receiver = page.getByLabel('Receiver', { exact: true })
  const nurse = receiver.locator('option', { hasText: 'demo.nurse@' })
  await receiver.selectOption((await nurse.getAttribute('value'))!)
  await page.getByLabel('Diagnosis summary').fill('Day three after a hip fracture repair.')
  await page.getByLabel('Follow-up deadline').fill(await localInput(page, inHours(30)))
  await page.getByRole('button', { name: 'Create draft' }).click()

  await expect(page).toHaveURL(/\/handoffs\/[0-9a-f-]{36}$/)
  await settled(page)
  // A problem leads to its field.
  await page.getByRole('button', { name: /Illness severity is not set/ }).click()
  await expect(page.getByRole('radio', { name: 'Stable', exact: true })).toBeFocused()
  await page.getByRole('radio', { name: 'Unstable' }).check()
  await saved(page)

  await section(page, 'Allergies').getByLabel('Allergy status').selectOption('NONE_KNOWN')
  const drugs = section(page, 'Medication changes')
  await drugs.getByRole('button', { name: 'Add medication' }).click()
  await drugs.getByLabel('Drug').fill('Enoxaparin')
  await drugs.getByLabel('Change').selectOption('START')
  await drugs.getByLabel('Dose').fill('40 mg')
  await drugs.getByLabel('Route').fill('subcutaneous')
  await drugs.getByLabel('Frequency').fill('once daily')
  await drugs.getByLabel('Reason').fill('Clot prevention')

  const plan = section(page, 'Contingency plan')
  await plan.getByRole('button', { name: 'Add plan' }).click()
  await plan.getByLabel('If this happens').fill('Calf swelling')
  await plan.getByLabel('Do this').fill('Request a Doppler scan')
  await plan.getByLabel('Do this').blur()
  await saved(page)

  await section(page, 'Tasks').getByRole('button', { name: 'Add task' }).click()
  const dialog = page.getByRole('dialog')
  await dialog.getByLabel('Title').fill('Check haemoglobin')
  await dialog.getByLabel('Type').selectOption('LAB_TEST')
  await dialog.getByLabel(/Due date/).fill(await localInput(page, inHours(6)))
  await dialog.getByRole('button', { name: 'Add task' }).click()
  await expect(section(page, 'Tasks')).toContainText('Check haemoglobin')

  // Nothing is lost by loading the page again.
  await expect(page.getByRole('status').filter({ hasText: 'Saving' })).toHaveCount(0)
  await page.reload()
  await expect(drugs.getByLabel('Drug')).toHaveValue('Enoxaparin')
  await expect(drugs.getByLabel('Dose')).toHaveValue('40 mg')
  await expect(plan.getByLabel('Do this')).toHaveValue('Request a Doppler scan')

  const panel = section(page, 'Check and send')
  const send = panel.getByRole('button', { name: /^Send/ })
  await expect(send).toBeEnabled()
  await expect(async () => {
    for (const box of await panel.getByRole('checkbox').all()) await box.check()
    for (const reason of await panel.getByRole('textbox').all()) await reason.fill('Test data')
  }).toPass()
  await send.click()
  await expect(page.getByRole('region', { name: 'Who is responsible' })).toContainText(
    'Takes over next',
  )
  await expect(page.getByText('Enoxaparin')).toBeVisible()
})

test('text typed just before leaving the page is saved', async ({ page, context }) => {
  const { DRAFT } = await demoHandoffs(app)
  await app.signIn(context, 'doctor1')
  await page.goto(`${app.url}/handoffs/${DRAFT.id}`)
  await page.getByLabel('Additional notes').fill('Family will call at six.')
  await page.getByRole('link', { name: 'Home' }).first().click()
  await expect(page.getByRole('heading', { name: 'Needs you now' })).toBeVisible()
  await expect
    .poll(() => app.sql('SELECT additional_notes AS n FROM handoffs WHERE id = ?', DRAFT.id)[0].n)
    .toBe('Family will call at six.')
})

test('logging out saves what was typed, and says what was not complete', async ({
  page,
  context,
}) => {
  const { DRAFT } = await demoHandoffs(app)
  await app.signIn(context, 'doctor1')
  await page.goto(`${app.url}/handoffs/${DRAFT.id}`)
  await settled(page)

  await page.getByRole('button', { name: 'Change receiver' }).click()
  await expect(page.getByLabel('Search receiver by name or email')).toBeFocused()

  const drugs = section(page, 'Medication changes')
  await drugs.getByRole('button', { name: 'Add medication' }).click()
  await drugs.getByLabel('Drug').last().fill('Unfinished')
  // Slow answers: the save is still waiting when the button is pressed.
  await page.route('**/api/handoffs/**', async (route) => {
    await new Promise((resolve) => setTimeout(resolve, 400))
    await route.continue()
  })
  await page.getByLabel('Diagnosis summary').fill('Breathing better today.')
  await page.getByLabel('Additional notes').fill('Typed last.')
  await page.getByRole('button', { name: 'Log out' }).click()
  await expect(page.getByRole('heading', { name: 'Log in' })).toBeVisible()
  await expect(page.getByText('Part of the draft was not saved')).toBeVisible()
  const [row] = app.sql(
    'SELECT diagnosis_summary AS summary, additional_notes AS notes FROM handoffs WHERE id = ?',
    DRAFT.id,
  )
  expect(row).toMatchObject({ summary: 'Breathing better today.', notes: 'Typed last.' })
})

test('a risky way to write a dose is pointed out and never changed', async ({ page, context }) => {
  const { DRAFT } = await demoHandoffs(app)
  await app.signIn(context, 'doctor1')
  await page.goto(`${app.url}/handoffs/${DRAFT.id}`)
  const drugs = section(page, 'Medication changes')
  await drugs.getByRole('button', { name: 'Add medication' }).click()
  const dose = drugs.getByLabel('Dose').last()
  await dose.fill('5.0 mg')
  await expect(dose).toHaveAccessibleDescription(/5 mg/)
  await dose.blur()
  await expect(dose).toHaveValue('5.0 mg')
  // The entry has no drug yet, so it is not saved, and that is said.
  await expect(drugs).toContainText('Not saved until Drug')
})

test('a change by someone else stops saving and keeps what was typed', async ({
  page,
  context,
}) => {
  const { DRAFT } = await demoHandoffs(app)
  await app.signIn(context, 'doctor1')
  await page.goto(`${app.url}/handoffs/${DRAFT.id}`)
  await settled(page)
  const { version } = (await app.api('doctor1', 'GET', `/handoffs/${DRAFT.id}`)) as {
    version: number
  }
  await app.api('doctor1', 'PATCH', `/handoffs/${DRAFT.id}`, {
    expected_version: version,
    pending_tests: 'Written in another window',
  })
  const notes = page.getByLabel('Additional notes')
  await notes.fill('Typed here')
  await notes.blur()
  await expect(page.getByText('Someone else changed this draft', { exact: true })).toBeVisible()
  await expect(notes).toHaveValue('Typed here')
  await page.getByRole('button', { name: 'Load the newest version' }).click()
  await expect(page.getByLabel('Notes on pending tests')).toHaveValue('Written in another window')
})
