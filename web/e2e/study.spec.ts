// A whole session of study mode, from the consent tick to the exported files. The browser
// plays the participant to test the app: this is not a participant, and its file is deleted.
import AxeBuilder from '@axe-core/playwright'
import { expect, test, type Page } from '@playwright/test'
import { mkdtempSync, readdirSync, readFileSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join, resolve } from 'node:path'
import { answer, checkIsOpen, passCheck, question, settled, startApp, type App } from './app'

interface Case {
  id: string
  patient: { name: string }
  handoff: { diagnosis_summary: string; additional_notes: string }
  facts: { question: string; record: string; sent: string }[]
}

const CASES: Case[] = JSON.parse(
  readFileSync(resolve(import.meta.dirname, '..', '..', 'study', 'cases.json'), 'utf8'),
).scored

let app: App
let folder = ''

test.beforeAll(async () => {
  test.setTimeout(180_000)
  app = await startApp(['--study', '--conditions', '3'])
  folder = mkdtempSync(join(tmpdir(), 'study-e2e-'))
})
test.afterAll(() => {
  app?.stop()
  if (folder) rmSync(folder, { recursive: true, force: true })
})

const title = (page: Page) => page.locator('main h2').first()
const button = (page: Page, name: string) => page.getByRole('button', { name, exact: true })

const checked = new Set<string>()

/** Once for each kind of page: axe finds nothing, and nothing is wider than the screen. */
async function lookAt(page: Page, screen: string) {
  if (checked.has(screen)) return
  checked.add(screen)
  await settled(page)
  const { violations } = await new AxeBuilder({ page }).analyze()
  expect(violations.map((v) => `${screen}: ${v.id} ${v.nodes[0].target}`)).toEqual([])
  const wide = await page.evaluate(() => document.documentElement.scrollWidth > innerWidth)
  expect(wide, `${screen} scrolls sideways`).toBe(false)
}

/** Nothing on screen that only a handoff says. */
async function nothingOfAHandoff(page: Page) {
  const text = await page.locator('body').innerText()
  for (const { handoff } of CASES) {
    expect(text).not.toContain(handoff.diagnosis_summary)
    expect(text).not.toContain(handoff.additional_notes)
  }
}

async function acceptPresentHandoff(page: Page) {
  await lookAt(page, 'ready')
  await nothingOfAHandoff(page)
  await button(page, 'Open the handoff').click()
  await expect(page.getByRole('heading', { name: 'Medication changes' })).toBeVisible()

  if (await button(page, 'Start the check').isVisible()) {
    await lookAt(page, 'read, with the check')
    await button(page, 'Start the check').click()
    await checkIsOpen(page)
    expect(page.url()).toBe(`${app.url}/study/check`)
    await lookAt(page, 'check')
    await nothingOfAHandoff(page)
    await passCheck(app, page)
    await page.getByRole('link', { name: 'Go on to accept' }).click()
    await expect(title(page)).toHaveText('Check passed')
    await lookAt(page, 'accept')
    await nothingOfAHandoff(page)
  } else if (await page.getByLabel(/^Said back/).isVisible()) {
    await lookAt(page, 'read, and say it back')
    await button(page, 'Accept').click()
    await expect(page.getByText('Tick that the handoff was said back first.')).toBeVisible()
    await page.getByLabel(/^Said back/).check()
  } else {
    await lookAt(page, 'read')
  }
  const before = await title(page).innerText()
  await button(page, 'Accept').click()
  await expect(title(page)).not.toHaveText(before)
}

test('a whole session, from the consent tick to the export', async ({ page, context }) => {
  test.setTimeout(300_000)

  // Every address leads here, and nothing starts without a number and the consent.
  await page.goto(`${app.url}/handoffs`)
  await expect(title(page)).toHaveText('Start a session')
  expect(page.url()).toBe(`${app.url}/study`)
  await lookAt(page, 'start')
  await button(page, 'Start the session').click()
  await expect(page.getByText('Enter the participant number from the list.')).toBeVisible()
  await page.getByLabel('Participant number').fill('1')
  await button(page, 'Start the session').click()
  await expect(page.getByText('Tick that the consent form is signed.')).toBeVisible()
  await page.getByLabel(/signed the consent form/).check()
  await page.getByLabel('Year of study').selectOption('3')
  await button(page, 'Start the session').click()

  // Practice: a missed question, then the handoff again, in two tabs.
  await expect(title(page)).toHaveText('Practice handoff')
  await expect(page.getByText('Participant 1, step 1 of 15')).toBeVisible()
  await button(page, 'Open the handoff').click()
  await expect(page.getByText('Attempts left: 3.')).toBeVisible()
  const other = await context.newPage()
  await other.goto(`${app.url}/study`)
  await expect(other.getByRole('heading', { name: 'Medication changes' })).toBeVisible()
  await button(page, 'Start the check').click()
  await checkIsOpen(page)
  await expect(other).toHaveURL(`${app.url}/study/check`)
  await expect(other.getByRole('heading', { name: 'Medication changes' })).toHaveCount(0)
  await other.close()
  await answer(app, page, false)
  await expect(question(page)).toHaveText('Not correct')
  await button(page, 'Read the handoff again').click()
  await expect(page.getByText('Attempts left: 2.')).toBeVisible()
  await button(page, 'Start the check').click()
  await passCheck(app, page)
  await page.getByRole('link', { name: 'Go on to accept' }).click()
  await button(page, 'Accept').click()

  // Six handoffs, two in each way. The page can be loaded again at any point.
  for (let number = 1; number <= 6; number++) {
    await expect(title(page)).toHaveText(`Handoff ${number} of 6`)
    if (number === 2) await page.reload()
    await acceptPresentHandoff(page)
  }

  // The break: the server keeps the time, and a click cannot shorten it.
  await expect(title(page)).toHaveText('Break')
  await expect(page.getByText(/Time left: 4 min/)).toBeVisible()
  await expect(button(page, 'Go on')).toHaveCount(0)
  await lookAt(page, 'break')
  await nothingOfAHandoff(page)
  await page.locator('main input').fill('1')
  await page.keyboard.press('Enter')
  await expect(page.getByText(/^(Right\.|It was \d+\.)$/)).toBeVisible()
  const tooEarly = await page.request.post(`${app.url}/api/study/end-break`, { data: { step: 8 } })
  expect(tooEarly.status()).toBe(409)
  // Only a test can do this, in the database. The app has no switch for a shorter break.
  app.sql(
    `UPDATE study_steps SET opened_at = strftime('%Y-%m-%d %H:%M:%f', opened_at, '-5 minutes')
     WHERE kind = 'BREAK'`,
  )
  await page.reload()
  await button(page, 'Go on').click()

  // From memory. What was typed goes to the server only.
  for (let number = 1; number <= 6; number++) {
    await expect(page.getByText(`Patient ${number} of 6.`)).toBeVisible()
    await nothingOfAHandoff(page)
    const name = (await title(page).innerText()).replace('Questions about ', '')
    const { facts } = CASES.find((c) => c.patient.name === name)!
    for (const [index, fact] of facts.entries()) {
      const field = page.getByLabel(`${index + 1}. ${fact.question}`)
      if (index === 0) await expect(field).toBeEmpty()
      await field.fill(fact.sent)
    }
    await lookAt(page, 'recall')
    await button(page, 'Save and go on').click()
  }

  await expect(title(page)).toHaveText('Three last questions')
  await lookAt(page, 'ratings')
  await page.getByRole('group', { name: 'How demanding' }).getByLabel('5', { exact: true }).check()
  await page.getByRole('group', { name: 'How annoying' }).getByLabel('1, Not at all').check()
  await page.getByRole('group', { name: 'Would you use' }).getByLabel('7, Certainly').check()
  await button(page, 'Save and finish').click()

  // Only now is it said what was wrong.
  await expect(title(page)).toHaveText('Thank you')
  await lookAt(page, 'end')
  for (const { patient } of CASES) {
    await expect(page.getByRole('rowheader', { name: patient.name })).toBeVisible()
  }
  const kept = await page.evaluate(() => [
    ...Object.keys(localStorage),
    ...Object.keys(sessionStorage),
    document.cookie,
  ])
  expect(kept.filter(Boolean)).toEqual([])
  await button(page, 'Close this session').click()
  await expect(title(page)).toHaveText('Start a session')

  // The export, as docs/STUDY_MODE.md says it is called.
  app.python('-m', 'app.study', 'export', '--out', join(folder, 'out'))
  expect(readdirSync(join(folder, 'out')).sort()).toEqual([
    'answers.csv', 'export.json', 'participants.csv', 'ratings.csv', 'score_a.csv', 'score_b.csv',
    'steps.csv',
  ])
  const lines = (file: string) =>
    readFileSync(join(folder, 'out', file), 'utf8').trim().split(/\r?\n/)
  expect(lines('answers.csv')).toHaveLength(1 + 48)
  expect(lines('score_a.csv')).toHaveLength(1 + 48)
  expect(lines('ratings.csv')[1]).toBe('1,5,1,7')
  expect(lines('participants.csv')[1]).toMatch(/^1,3,3,finished,,/)
})

test('stopping, and a number that was used', async ({ page }) => {
  await page.goto(`${app.url}/study`)
  const start = async (number: string) => {
    await page.getByLabel('Participant number').fill(number)
    await page.getByLabel(/signed the consent form/).check()
    await button(page, 'Start the session').click()
  }
  await start('1')
  await expect(page.getByText('This number was used already.')).toBeVisible()
  await start('2')
  await expect(title(page)).toHaveText('Practice handoff')
  await button(page, 'Open the handoff').click()
  await button(page, 'Start the check').click()
  await checkIsOpen(page)

  // Also from within the check, and only after a second click.
  await button(page, 'Stop the session').click()
  const dialog = page.getByRole('dialog', { name: 'Stop the session' })
  await dialog.getByLabel('The participant wants to stop').check()
  await dialog.getByRole('button', { name: 'Stop the session' }).click()

  await expect(title(page)).toHaveText('Thank you')
  await expect(page.getByText('The session was stopped.')).toBeVisible()
  await button(page, 'Close this session').click()
  await expect(title(page)).toHaveText('Start a session')
})

test('the consent form is a page to print', async ({ page }) => {
  await page.goto(`${app.url}/api/study/consent-form`)
  await expect(page.getByRole('heading', { name: 'Who runs this' })).toBeVisible()
  await lookAt(page, 'consent form')
})
