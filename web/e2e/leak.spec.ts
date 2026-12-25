// While a check is open, nothing on screen, in the network, on paper or behind the Back
// button may say anything about the handoff. And every right answer of a check must be on
// the handoff page in the same words.
import { chromium, expect, test, type Page } from '@playwright/test'
import {
  checkIsOpen, closeChecks, demoHandoffs, settled, startApp, storedQuestions, type App,
} from './app'
import { failCheck, inHours, sentHandoff, writeAndSend, type Content } from './make'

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
  await expect(page.getByText('Metronidazole', { exact: true })).toBeVisible()
  await page.emulateMedia({ media: 'print' })
  expect(await text(page)).toContain('Printing is possible after you have accepted')
  expect(await text(page)).not.toContain('Metronidazole')
  await page.emulateMedia({ media: 'screen' })

  // Tabs opened before the check: this handoff, another one of the patient, and a list.
  const patient = app
    .sql('SELECT id FROM handoffs WHERE patient_id = ? ORDER BY id', handoff.patient_id)
    .map((row) => row.id as string)
  const sibling = patient.find((id) => id !== handoff.id)!
  const tabs = []
  for (const path of [`/handoffs/${handoff.id}`, `/handoffs/${sibling}`, '/handoffs']) {
    const tab = await context.newPage()
    await tab.goto(app.url + path)
    await expect(tab.getByText('Synthetic Patient Two').first()).toBeVisible()
    await expect(tab.getByText('Hidden while your check is open')).toHaveCount(0)
    tabs.push(tab)
  }

  await page.getByRole('button', { name: 'Start the check' }).click()
  await expect(page.locator('form')).toBeVisible()
  // They load again by themselves, and then show the check or a locked row.
  await expect(tabs[0]).toHaveURL(/\/checks\//)
  await expect(tabs[1]).toHaveURL(/\/checks\//)
  await expect(tabs[2].getByText('Hidden while your check is open')).toBeVisible()
  const list = await text(tabs[2])
  expect(SECRETS.filter((word) => list.includes(word))).toEqual([])
  for (const tab of tabs) await tab.close()
  expect(await page.title()).toBe('Receiver check')
  await page.emulateMedia({ media: 'print' })
  expect((await text(page)).trim()).toBe('Printing is off during the receiver check.')
  await page.emulateMedia({ media: 'screen' })

  const locked: string[] = []
  // Where GET /handoffs put the entries of this patient.
  const places = new Set<string>()
  page.on('response', async (response) => {
    const { pathname } = new URL(response.url())
    if (!pathname.startsWith('/api/') || pathname.startsWith('/api/checks/')) return
    const body = await response.json().catch(() => null)
    // Handoffs of other patients stay readable and may share a word, so each list is
    // searched for the entries of this patient.
    const entries = [body, body?.items, body?.locked, body?.owned, body?.proposed]
      .flat()
      .filter(Boolean)
    for (const entry of entries) {
      if (![entry.id, entry.handoff_id].some((id) => patient.includes(id))) continue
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
  // One row for the check, however many handoffs it hides.
  await page.goto(`${app.url}/handoffs`)
  const row = page.getByRole('region', { name: 'Continue your check' }).getByRole('listitem')
  await expect(row).toHaveCount(1)
  await expect(row).toContainText(/\d handoffs/)

  app.sql(
    `UPDATE handoffs SET illness_severity = 'UNSTABLE', priority = 'CRITICAL',
     follow_up_deadline = '2020-01-01 00:00:00' WHERE id = ?`,
    handoff.id,
  )
  expect(await readLists(page, now)).toEqual(before)

  // The address of every handoff of the patient leads back to the check.
  for (const id of patient) {
    await page.goto(`${app.url}/handoffs/${id}`)
    await expect(page).toHaveURL(/\/checks\//)
  }
})

test('before a receiver opens a handoff, the lists show nothing of what it says', async ({
  page,
  context,
}) => {
  const words = ['Quokka', 'Narwhal', 'Critical priority']
  const id = await sentHandoff(app, 'doctor1', 'intern', {
    illness_severity: 'UNSTABLE',
    priority: 'CRITICAL',
    diagnosis_summary: 'Quokka fever, watched overnight.',
    facts: [{ kind: 'CONTINGENCY', payload: { condition: 'Fever', action: 'Take cultures' } }],
    tasks: [{ title: 'Repeat Narwhal level', item_type: 'LAB_TEST', due_date: inHours(5) }],
  })
  await app.signIn(context, 'intern')
  const answers: string[] = []
  page.on('response', async (response) => {
    const { pathname } = new URL(response.url())
    if (pathname.startsWith('/api/')) answers.push(await response.text().catch(() => ''))
  })
  const paths = ['/', '/handoffs', '/handoffs?filter=waiting&sort=newest', '/tasks']
  const read = async () => {
    const seen: string[] = []
    for (const path of paths) {
      await page.goto(app.url + path)
      await settled(page)
      seen.push(await text(page))
    }
    return seen.join('\n')
  }

  const before = await read()
  expect(before).toContain('Open the handoff to read it')
  expect(before).toContain('Unstable')
  expect(words.filter((word) => before.includes(word))).toEqual([])

  // The page of a check that is over has not shown the handoff either.
  const checkId = await failCheck(app, 'intern', id)
  await page.goto(`${app.url}/checks/${checkId}`)
  await expect(page.getByText('Attempts left: 2.')).toBeVisible()
  expect(await read()).toBe(before)
  const sent = answers.join('\n')
  expect(sent).toContain(id)
  expect(['Quokka', 'Narwhal', 'CRITICAL'].filter((word) => sent.includes(word))).toEqual([])

  await page.goto(`${app.url}/handoffs/${id}`)
  await expect(page.getByText('Quokka fever, watched overnight.')).toBeVisible()
  const after = await read()
  expect(words.filter((word) => !after.includes(word))).toEqual([])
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
    await context.addInitScript(() => {
      addEventListener('pageshow', (e) => {
        if (e.persisted) sessionStorage.setItem('restored', 'yes')
      })
      // A channel between tabs can keep a page out of this memory. Not in every browser,
      // so the page is tried without one.
      window.BroadcastChannel = class {
        postMessage() {}
        close() {}
      } as unknown as typeof BroadcastChannel
    })
    await page.goto(app.url)
    await expect(page.getByText('Watcher')).toBeVisible()
    const check = (await app.api('intern', 'POST', `/handoffs/${id}/checks`, {
      timezone: 'Asia/Kolkata',
    })) as { id: string }
    await page.evaluate((path) => location.assign(path), `/checks/${check.id}`)
    await checkIsOpen(page)

    // Why the browser did not keep the page, if it did not.
    const why: string[] = []
    const devtools = await context.newCDPSession(page)
    await devtools.send('Page.enable')
    devtools.on('Page.backForwardCacheNotUsed', ({ notRestoredExplanations }) =>
      why.push(...notRestoredExplanations.map(({ reason }) => reason)),
    )
    await page.goBack({ waitUntil: 'commit' })
    await expect(page.getByText('Continue your check')).toBeVisible()
    await expect(page.getByText('Watcher')).toHaveCount(0)
    // Without this the test would prove nothing. A laptop short of memory drops the page
    // whatever the app does: the run then says "skipped", not "passed".
    test.skip(
      why.length > 0 && why.every((reason) => reason.endsWith('MemoryPressure')),
      'Not verified: the browser dropped the page because the computer is short of memory',
    )
    expect(await page.evaluate(() => sessionStorage.getItem('restored')), why.join()).toBe('yes')
  } finally {
    await browser.close()
  }
})

const pick = <T>(list: T[], n: number) => list[n % list.length]

/** Different on purpose: every kind of fact, with and without its optional parts. */
function generated(n: number): Content {
  // The last one is too long to be asked by name, so its dose is.
  const fluid = 'Sodium chloride 0.9% with potassium chloride 20 mmol'
  const drug = pick(['Amoxicillin', 'Furosemide', 'Metformin', 'Warfarin', fluid], n)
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
  const types = new Set<string>()
  for (let n = 0; n < 20; n++) {
    const id = await sentHandoff(app, 'doctor1', 'nurse', generated(n))
    await page.goto(`${app.url}/handoffs/${id}`)
    await expect(page.getByRole('button', { name: 'Start the check' })).toBeVisible()
    const shown = await text(page)
    await app.api('nurse', 'POST', `/handoffs/${id}/checks`, { timezone: 'Asia/Kolkata' })
    for (const { type, prompt, right } of storedQuestions(app, 'c.handoff_id = ?', id)) {
      for (const text of right) expect(shown, `${prompt} Answer: ${text}`).toContain(text)
      types.add(type)
      checked++
    }
    closeChecks(app)
  }
  expect(checked).toBeGreaterThan(40)
  expect([...types].sort()).toEqual(['CHOICE', 'DOSE', 'NAME', 'PERSON', 'TIME'])
})

test('an open check shows nothing of it on the shift handover pages', async ({
  page,
  context,
}) => {
  test.setTimeout(150_000)
  const patients: string[] = []
  for (const name of ['Leak Patient A', 'Leak Patient B']) {
    const mrn = name.replaceAll(' ', '-')
    const made = (await app.api('nurse', 'POST', '/patients', { mrn, name })) as { id: string }
    patients.push(made.id)
  }
  const [receiver] = app.sql("SELECT id FROM users WHERE email = 'demo.nurse2@example.com'")
  const session = (await app.api('nurse', 'POST', '/shift-sessions', {
    receiver_id: receiver.id,
    patient_ids: patients,
  })) as { id: string; items: { id: string; patient_name: string }[] }
  const id = (name: string) => session.items.find((h) => h.patient_name === name)!.id
  const [hidden, open] = [id('Leak Patient A'), id('Leak Patient B')]
  await writeAndSend(app, 'nurse', hidden, {
    illness_severity: 'UNSTABLE',
    diagnosis_summary: 'Quokka fever, watched overnight.',
    facts: [
      { kind: 'MEDICATION', payload: { drug: 'Gentamicin', action: 'HOLD', dose: '80 mg' } },
      { kind: 'CONTINGENCY', payload: { condition: 'Narwhal sign', action: 'Call the registrar' } },
    ],
  })
  await writeAndSend(app, 'nurse', open)
  const words = ['Quokka', 'Gentamicin', 'Narwhal', 'registrar', 'Unstable']

  await app.signIn(context, 'nurse2')
  await app.api('nurse2', 'POST', `/handoffs/${hidden}/checks`, { timezone: 'Asia/Kolkata' })

  // The handoffs of the hidden patient, wherever an answer names them.
  const named: string[] = []
  page.on('response', async (response) => {
    const { pathname } = new URL(response.url())
    if (!pathname.startsWith('/api/') || pathname.startsWith('/api/checks/')) return
    const body = await response.json().catch(() => null)
    for (const key of ['items', 'locked', 'owned', 'proposed']) {
      for (const entry of body?.[key] ?? []) {
        if (entry.id === hidden || entry.handoff_id === hidden) {
          named.push(`${key}: ${Object.keys(entry).sort().join()}`)
        }
      }
    }
  })

  // Opened before the first reading: a row fills in once its handoff has been opened.
  await app.api('nurse2', 'GET', `/handoffs/${open}`)
  const paths = [`/shifts/${session.id}`, '/shifts', '/', '/shifts/new']
  const at = new Date()
  await page.clock.setFixedTime(at)
  const read = async () => {
    const seen: Record<string, string> = {}
    for (const path of paths) {
      await page.goto(app.url + path)
      await settled(page)
      seen[path] = await text(page)
      expect(words.filter((word) => seen[path].includes(word)), path).toEqual([])
    }
    return seen
  }
  const before = await read()
  expect(before[`/shifts/${session.id}`]).toContain('Hidden while your check is open')
  expect(before['/']).toContain('Continue your check')

  // The page of another patient of the same handover reads the session too.
  await page.goto(`${app.url}/handoffs/${open}`)
  await expect(page.getByText('Shift handover: 0 of 2 done')).toBeVisible()
  await settled(page)
  const sibling = await text(page)
  expect(words.filter((word) => sibling.includes(word))).toEqual([])
  // My tasks hold the same reduced entry, whether or not a task was offered there.
  const reduced = 'check_id,id,locked,patient_name,status'
  expect(new Set(named)).toEqual(new Set([`locked: ${reduced}`, `proposed: ${reduced}`]))

  app.sql(
    `UPDATE handoffs SET illness_severity = 'STABLE', priority = 'CRITICAL',
     follow_up_deadline = '2020-01-01 00:00:00' WHERE id = ?`,
    hidden,
  )
  expect(await read()).toEqual(before)

  // The check page itself asks nothing about shift handovers.
  const asked: string[] = []
  page.on('request', (request) => asked.push(new URL(request.url()).pathname))
  const [check] = app.sql(
    "SELECT id FROM receiver_checks WHERE handoff_id = ? AND status = 'OPEN'",
    hidden,
  )
  await page.goto(`${app.url}/checks/${check.id}`)
  await checkIsOpen(page)
  await settled(page)
  expect(asked.filter((path) => path.startsWith('/api/shift-sessions'))).toEqual([])
  closeChecks(app)
})
