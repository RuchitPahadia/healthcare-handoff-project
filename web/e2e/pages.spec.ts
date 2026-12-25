// Every page, in both themes and at three widths: no serious accessibility problem and
// no sideways scrolling. With PICTURES=<folder> it also saves a picture of each page.
import { join } from 'node:path'
import AxeBuilder from '@axe-core/playwright'
import { expect, test, type Page } from '@playwright/test'
import { demoHandoffs, settled, startApp, type App, type DemoHandoff, type Person } from './app'

let app: App
let demo: Record<string, DemoHandoff>
let shift = ''

test.beforeAll(async () => {
  test.setTimeout(180_000)
  app = await startApp()
  demo = await demoHandoffs(app)
  // A doctor's, so that the nurse's lists stay empty.
  const patient = (await app.api('doctor1', 'POST', '/patients', {
    mrn: 'PAGES-1',
    name: 'Synthetic Patient With A Rather Long Name',
  })) as { id: string }
  const [receiver] = app.sql("SELECT id FROM users WHERE email = 'demo.nurse2@example.com'")
  const made = await app.api('doctor1', 'POST', '/shift-sessions', {
    receiver_id: receiver.id,
    patient_ids: [patient.id],
  })
  shift = (made as { id: string }).id
})
test.afterAll(() => app?.stop())

// The check comes last: from then on the receiver may not open that handoff.
const PAGES: [name: string, who: Person | null, path: () => string][] = [
  ['login', null, () => '/login'],
  ['signup', null, () => '/signup'],
  ['home-receiver', 'doctor2', () => '/'],
  ['home-sender', 'doctor1', () => '/'],
  ['home-empty', 'intern', () => '/'],
  ['handoffs', 'doctor1', () => '/handoffs'],
  ['handoffs-empty', 'nurse', () => '/handoffs'],
  ['handoff-receiver', 'doctor2', () => `/handoffs/${demo.PENDING_REVIEW.id}`],
  ['handoff-sender', 'doctor1', () => `/handoffs/${demo.PENDING_REVIEW.id}`],
  ['handoff-accepted', 'doctor1', () => `/handoffs/${demo.ACCEPTED.id}`],
  ['handoff-escalated', 'doctor1', () => `/handoffs/${demo.ESCALATED.id}`],
  ['handoff-completed', 'doctor2', () => `/handoffs/${demo.COMPLETED.id}`],
  ['handoff-admin', 'admin', () => `/handoffs/${demo.ACCEPTED.id}`],
  ['draft', 'doctor1', () => `/handoffs/${demo.DRAFT.id}`],
  ['new-handoff', 'doctor1', () => '/handoffs/new'],
  ['patients', 'doctor1', () => '/patients'],
  ['tasks', 'doctor1', () => '/tasks'],
  ['missed-facts', 'doctor1', () => '/missed-facts'],
  ['settings', 'doctor1', () => '/settings'],
  ['more', 'doctor1', () => '/more'],
  ['shifts', 'doctor1', () => '/shifts'],
  ['shift', 'doctor1', () => `/shifts/${shift}`],
  ['shift-new', 'doctor1', () => '/shifts/new'],
  ['wards', 'admin', () => '/wards'],
  ['not-found', 'doctor1', () => '/no-such-page'],
  ['check', 'doctor2', () => `/checks/${check}`],
]
let check = ''

const PICTURES = process.env.PICTURES
const SIZES = [
  { width: 1366, height: 768 },
  { width: 768, height: 1024 },
  { width: 390, height: 844 },
  { width: 360, height: 740 },
]

// As tall as the page: a control half hidden behind the fixed bar at the bottom would
// count as too small, though scrolling brings it out.
async function resize(page: Page, size: { width: number; height: number }) {
  await page.setViewportSize(size)
  const height = await page.evaluate(() => document.documentElement.scrollHeight)
  await page.setViewportSize({ width: size.width, height: Math.max(size.height, height) })
}

/** What is wrong with the page as it stands, in both themes and at every width. */
async function problemsOf(page: Page) {
  const problems: string[] = []
  for (const size of SIZES) {
    await resize(page, size)
    const over = await page.evaluate(
      () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
    )
    if (over > 0) problems.push(`${size.width}px: ${over}px too wide`)
    if (size.width === 390) continue
    for (const theme of ['light', 'dark']) {
      await page.evaluate((t) => (document.documentElement.dataset.theme = t), theme)
      const axe = new AxeBuilder({ page })
      // A theme changes colours only.
      if (theme === 'dark') axe.withRules(['color-contrast'])
      else axe.withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa', 'best-practice'])
      const { violations } = await axe.analyze()
      for (const v of violations) {
        if (v.impact !== 'serious' && v.impact !== 'critical') continue
        problems.push(`${size.width}px ${theme}: ${v.id}, ${v.nodes.map((n) => n.target).join(' | ')}`)
      }
    }
  }
  return problems
}

for (const [name, who, path] of PAGES) {
  test(name, async ({ page, context }) => {
    // No transitions: a colour measured halfway between two themes means nothing.
    await page.emulateMedia({ reducedMotion: 'reduce' })
    if (name === 'check') {
      const opened = await app.api('doctor2', 'POST', `/handoffs/${demo.PENDING_REVIEW.id}/checks`, {
        timezone: 'Asia/Kolkata',
      })
      check = (opened as { id: string }).id
    }
    if (who) await app.signIn(context, who)
    await page.goto(app.url + path())
    await settled(page)

    if (PICTURES) {
      for (const size of [SIZES[0], SIZES[2]]) {
        await resize(page, size)
        const file = join(PICTURES, `${name}-${size.width}.jpg`)
        await page.screenshot({ path: file, type: 'jpeg', quality: 70, fullPage: true })
      }
      return
    }

    expect(await problemsOf(page)).toEqual([])
  })
}

// Which kind of question comes first is up to the check, so the one that is open is made
// into each kind in turn. With its error message, which is part of the page.
for (const type of ['NAME', 'DOSE', 'TIME', 'PERSON', 'CHOICE']) {
  test(`check: ${type}`, async ({ page, context }) => {
    test.skip(!!PICTURES)
    await page.emulateMedia({ reducedMotion: 'reduce' })
    const { items } = (await app.api('doctor2', 'GET', '/handoffs')) as { items: DemoHandoff[] }
    const waiting = items.find((h) => h.id === demo.PENDING_REVIEW.id)
    if (waiting) {
      const opened = await app.api('doctor2', 'POST', `/handoffs/${waiting.id}/checks`, {})
      check = (opened as { id: string }).id
    }
    app.sql(
      `UPDATE receiver_check_questions SET answer_type = ?, options = ?
       WHERE check_id = ? AND asked_at IS NOT NULL`,
      type,
      JSON.stringify(
        type === 'CHOICE'
          ? ['Rash', 'Wheeze', 'Swelling of the face and lips', 'Hives', 'I am not sure'].map(
              (text, n) => ({ id: String(n), text }),
            )
          : [],
      ),
      check,
    )
    await app.signIn(context, 'doctor2')
    await page.goto(`${app.url}/checks/${check}`)
    await settled(page)
    const control = page.getByRole(type === 'CHOICE' ? 'radio' : type === 'PERSON' ? 'combobox' : 'textbox')
    if (type !== 'TIME') await expect(control.first()).toBeVisible()
    await page.getByRole('button', { name: 'Submit answer' }).click()
    await expect(page.getByRole('alert')).toBeVisible()
    expect(await problemsOf(page)).toEqual([])
  })
}
