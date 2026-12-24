// While a check is open, nothing on screen, in the network, on paper or behind the Back
// button may say anything about the handoff. And every right answer of a check must be on
// the handoff page in the same words.
import { chromium, expect, test, type Page } from '@playwright/test'
import { demoHandoffs, settled, startApp, type App } from './app'
import { inHours, sentHandoff, type Content } from './make'

let app: App

test.beforeAll(async () => {
  test.setTimeout(180_000)
  app = await startApp()
})
test.afterAll(() => app?.stop())

const SECRETS = [
  'appendicectomy', 'Metronidazole', 'Ibuprofen', 'Penicillin', 'creatinine', 'registrar',
  'wound dressing', 'blood count', 'Watcher', 'WATCHER',
]

const LISTS = [
  '/',
  '/handoffs',
  '/handoffs?filter=waiting',
  '/handoffs?filter=sent',
  '/handoffs?filter=escalated',
  '/handoffs?filter=completed',
  '/handoffs?sort=newest',
  '/handoffs?q=Two',
  '/handoffs?q=nobody',
  '/handoffs?filter=waiting&q=Two&sort=newest&offset=25',
  '/tasks',
  '/patients',
  '/patients?q=Two',
  '/missed-facts',
]

const text = (page: Page) => page.locator('body').innerText()

/** The text of each list, with the clock stopped so that "40 min" cannot change. */
async function readLists(page: Page, at: Date) {
  await page.clock.setFixedTime(at)
  const seen: Record<string, string> = {}
  for (const path of LISTS) {
    await page.goto(app.url + path)
    await settled(page)
    seen[path] = await text(page)
  }
  return seen
}

test('an open check hides everything, and nothing changes with the severity', async ({
  page,
  context,
}) => {
  test.setTimeout(150_000)
  const { PENDING_REVIEW: handoff } = await demoHandoffs(app)
  await app.signIn(context, 'doctor2')

  // Paper would defeat the check, so nothing of an unaccepted handoff is printed.
  for (const path of ['/', '/handoffs', '/tasks']) {
    await page.goto(app.url + path)
    await expect(page.getByText('Synthetic Patient Two').first()).toBeVisible()
    await page.emulateMedia({ media: 'print' })
    expect((await text(page)).trim()).toMatch(/^Lists are not printed\.[^\n]*$/)
    await page.emulateMedia({ media: 'screen' })
  }

  await page.goto(app.url)
  await page.getByRole('link', { name: /Read handoff/ }).first().click()
  await expect(page.getByText('Metronidazole')).toBeVisible()
  await page.emulateMedia({ media: 'print' })
  expect(await text(page)).toContain('Printing is possible after you have accepted')
  expect(await text(page)).not.toContain('Metronidazole')
  await page.emulateMedia({ media: 'screen' })

  await page.getByRole('button', { name: 'Start the check' }).click()
  await expect(page.locator('fieldset')).toBeVisible()
  expect(await page.title()).toBe('Receiver check')
  await page.emulateMedia({ media: 'print' })
  expect((await text(page)).trim()).toBe('Printing is off during the receiver check.')
  await page.emulateMedia({ media: 'screen' })

  const locked: string[] = []
  // Where GET /handoffs put the entries of this handoff.
  const places = new Set<string>()
  page.on('response', async (response) => {
    const { pathname } = new URL(response.url())
    if (!pathname.startsWith('/api/') || pathname.startsWith('/api/checks/')) return
    const body = await response.json().catch(() => null)
    // Another handoff of the same patient stays readable and may share an allergy, so each
    // list is searched for the entries of this handoff only.
    const entries = [body, body?.items, body?.locked, body?.owned, body?.proposed]
      .flat()
      .filter(Boolean)
    for (const entry of entries) {
      if (![entry.id, entry.handoff_id].includes(handoff.id)) continue
      if (pathname === '/api/handoffs') {
        places.add(body.locked?.includes(entry) ? 'locked' : 'elsewhere')
      }
      locked.push(`${pathname}: ${Object.keys(entry).sort().join()}`)
    }
  })
  await page.goBack()
  await settled(page)
  const back = await text(page)

  const now = new Date()
  const before = await readLists(page, now)
  for (const [path, seen] of [['Back', back], ...Object.entries(before)]) {
    expect(SECRETS.filter((word) => seen.includes(word)), path).toEqual([])
  }
  const allowed = 'check_id,id,locked,patient_name,status'
  expect(new Set(locked)).toEqual(new Set([`/api/handoffs: ${allowed}`, `/api/me/tasks: ${allowed}`]))
  expect(places).toEqual(new Set(['locked']))
  expect(before['/']).toContain('Continue your check')
  expect(before['/handoffs?q=nobody']).toContain('Synthetic Patient Two')

  app.sql(
    `UPDATE handoffs SET illness_severity = 'UNSTABLE', priority = 'CRITICAL',
     follow_up_deadline = '2020-01-01 00:00:00' WHERE id = ?`,
    handoff.id,
  )
  expect(await readLists(page, now)).toEqual(before)

  // The address of the handoff leads back to the check.
  await page.goto(`${app.url}/handoffs/${handoff.id}`)
  await expect(page).toHaveURL(/\/checks\//)
})

test('Back does not bring the old page out of the memory of the browser', async ({ channel }) => {
  // Playwright turns this memory off, but real browsers have it.
  const browser = await chromium.launch({
    channel,
    ignoreDefaultArgs: ['--disable-back-forward-cache'],
  })
  try {
    const context = await browser.newContext()
    const page = await context.newPage()
    const id = await sentHandoff(app, 'doctor1', 'intern', {
      illness_severity: 'WATCHER',
      facts: [{ kind: 'CONTINGENCY', payload: { condition: 'Fever', action: 'Take cultures' } }],
    })
    await app.signIn(context, 'intern')
    await context.addInitScript(() =>
      addEventListener('pageshow', (e) => {
        if (e.persisted) sessionStorage.setItem('restored', 'yes')
      }),
    )
    await page.goto(app.url)
    await expect(page.getByText('Watcher')).toBeVisible()
    const check = (await app.api('intern', 'POST', `/handoffs/${id}/checks`, {
      timezone: 'Asia/Kolkata',
    })) as { id: string }
    await page.evaluate((path) => location.assign(path), `/checks/${check.id}`)
    await expect(page.locator('fieldset')).toBeVisible()

    await page.goBack({ waitUntil: 'commit' })
    await expect(page.getByText('Continue your check')).toBeVisible()
    await expect(page.getByText('Watcher')).toHaveCount(0)
    // Without this the test would prove nothing.
    expect(await page.evaluate(() => sessionStorage.getItem('restored'))).toBe('yes')
  } finally {
    await browser.close()
  }
})

const pick = <T>(list: T[], n: number) => list[n % list.length]

/** Different on purpose: every kind of fact, with and without its optional parts. */
function generated(n: number): Content {
  const drug = pick(['Amoxicillin', 'Furosemide', 'Metformin', 'Warfarin', 'Salbutamol'], n)
  const severity = pick(['STABLE', 'WATCHER', 'UNSTABLE'], n)
  const allergic = n % 2 === 0
  return {
    illness_severity: severity,
    priority: pick(['LOW', 'MEDIUM', 'HIGH', 'CRITICAL'], n),
    allergy_status: allergic ? 'HAS_ALLERGIES' : 'NONE_KNOWN',
    facts: [
      {
        kind: 'MEDICATION',
        payload: {
          drug,
          action: pick(['START', 'STOP', 'INCREASE', 'DECREASE', 'HOLD'], n),
          dose: pick(['500 mg', '40 mg', '1 g', '2.5 mg', '2 puffs'], n),
          route: pick(['oral', 'IV', 'inhaled'], n),
          frequency: pick(['twice daily', '8 hourly', 'PRN'], n),
          reason: pick(['Rising creatinine', 'Fluid overload', 'Raised glucose'], n),
        },
      },
      ...(allergic
        ? [
            {
              kind: 'ALLERGY',
              payload: {
                substance: pick(['Latex', 'Codeine', 'Peanuts'], n),
                reaction: pick(['Rash', 'Wheeze'], n),
                ...(n % 4 === 0 && { severity: pick(['MILD', 'SEVERE'], n / 4) }),
              },
            },
          ]
        : []),
      {
        kind: 'CONTINGENCY',
        payload: {
          condition: pick(['Temperature above 38.5 C', 'Pulse above 130', 'Saturation below 90%'], n),
          action: pick(['Take blood cultures', 'Call the registrar', 'Start oxygen'], n),
        },
      },
    ],
    tasks: [{ title: `Repeat potassium ${n}`, item_type: 'LAB_TEST', due_date: inHours(5 + n) }],
  }
}

test('every right answer is on the handoff page, letter for letter', async ({ page, context }) => {
  test.setTimeout(170_000)
  await app.signIn(context, 'nurse')
  let checked = 0
  for (let n = 0; n < 20; n++) {
    const id = await sentHandoff(app, 'doctor1', 'nurse', generated(n))
    await page.goto(`${app.url}/handoffs/${id}`)
    await expect(page.getByRole('button', { name: 'Start the check' })).toBeVisible()
    const shown = await text(page)
    await app.api('nurse', 'POST', `/handoffs/${id}/checks`, { timezone: 'Asia/Kolkata' })
    const rows = app.sql(
      `SELECT q.prompt, q.options, q.correct_option_id AS id FROM receiver_check_questions q
       JOIN receiver_checks c ON c.id = q.check_id WHERE c.handoff_id = ?`,
      id,
    )
    for (const row of rows) {
      const options = JSON.parse(row.options as string) as { id: string; text: string }[]
      const right = options.find((o) => o.id === row.id)!.text
      expect(shown, `${row.prompt} Answer: ${right}`).toContain(right)
      checked++
    }
  }
  expect(checked).toBeGreaterThan(40)
})
