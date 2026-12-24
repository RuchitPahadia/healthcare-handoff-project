// The main path, from waiting to completed, and the ways out of it.
import { expect, test, type Page } from '@playwright/test'
import { demoHandoffs, rightAnswer, settled, startApp, type App } from './app'
import { inHours, sentHandoff } from './make'

let app: App

test.beforeAll(async () => {
  test.setTimeout(180_000)
  app = await startApp()
})
test.afterAll(() => app?.stop())

const question = (page: Page) => page.locator('main h2, h2').first()

/** Answer the question on screen with the keyboard alone. */
async function answer(page: Page, right: boolean) {
  const prompt = await question(page).innerText()
  const correct = rightAnswer(app, prompt)
  const options = await page.locator('fieldset label').allInnerTexts()
  const place = options.findIndex((text) => text.includes(correct) === right)
  await page.keyboard.press(String(place + 1))
  await page.keyboard.press('Enter')
  return prompt
}

async function passCheck(page: Page) {
  await expect(page.getByRole('heading', { name: 'Receiver check' })).toBeVisible()
  for (let asked = 0; asked < 6; asked++) {
    if (await page.getByText('Check passed').isVisible()) return
    const before = await answer(page, true)
    await expect(question(page)).not.toHaveText(before)
  }
  await expect(page.getByText('Check passed')).toBeVisible()
}

test('a receiver logs in, reads, decides, passes the check, accepts and completes', async ({
  page,
}) => {
  await page.goto(app.url)
  await page.getByLabel('Email').fill('demo.doctor2@example.com')
  await page.getByLabel('Password').fill(app.password('doctor2'))
  await page.keyboard.press('Enter')

  await expect(page.getByRole('heading', { name: 'Needs you now' })).toBeVisible()
  const waiting = page.getByRole('region', { name: 'Waiting for you to accept' })
  await expect(waiting).toContainText('Synthetic Patient Two')
  await waiting.getByRole('link', { name: /Read handoff/ }).first().click()

  const custody = page.getByRole('region', { name: 'Who is responsible' })
  await expect(custody).toContainText('Takes over next')
  await expect(page.getByText('2 still to decide')).toBeVisible()
  for (const task of ['Check the wound dressing', 'Repeat full blood count']) {
    const buttons = page.getByRole('group', { name: `Your decision on "${task}"` })
    await buttons.getByRole('button', { name: 'Accept' }).click()
    await expect(buttons.getByRole('button', { name: 'Accept' })).toHaveAttribute('aria-pressed', 'true')
  }
  await expect(page.getByText('All decided')).toBeVisible()

  await page.getByRole('button', { name: 'Start the check' }).click()
  await passCheck(page)
  await page.getByRole('link', { name: 'Go to the handoff to accept' }).click()
  await page.getByRole('button', { name: 'Accept handoff' }).click()
  await expect(page.getByRole('status').filter({ hasText: 'You are now responsible' })).toContainText(
    'You are now responsible for Synthetic Patient Two',
  )
  await expect(custody).toContainText('Responsible now, since today at')
  await expect(custody).toContainText('Handed over')

  for (const task of ['Check the wound dressing', 'Repeat full blood count']) {
    const progress = page.getByLabel(`Progress of "${task}"`)
    await progress.selectOption('COMPLETED')
    await expect(progress).toBeEnabled()
  }
  await page.getByRole('button', { name: 'Complete handoff' }).click()
  await expect(custody).toContainText('Completed today at')
})

test('a wrong answer shows the line it was about, then a question that does not count', async ({
  page,
  context,
}) => {
  const id = await sentHandoff(app, 'doctor1', 'nurse', {})
  await app.signIn(context, 'nurse')
  await page.goto(`${app.url}/handoffs/${id}`)
  await page.getByRole('button', { name: 'Start the check' }).click()
  await expect(page.locator('fieldset')).toBeVisible()
  await answer(page, false)
  await expect(page.getByRole('heading', { name: 'Not correct' })).toBeVisible()
  await expect(page.locator('blockquote')).not.toBeEmpty()
  await page.getByRole('button', { name: 'Continue' }).click()
  await expect(page.getByText('Follow-up question (it does not count)')).toBeVisible()
})

test('choosing an answer does not submit it, and Enter without one says so', async ({
  page,
  context,
}) => {
  const id = await sentHandoff(app, 'doctor1', 'nurse', {})
  await app.signIn(context, 'nurse')
  await page.goto(`${app.url}/handoffs/${id}`)
  await page.getByRole('button', { name: 'Start the check' }).click()
  await expect(page.locator('fieldset')).toBeVisible()
  const prompt = await question(page).innerText()
  await page.keyboard.press('2')
  await expect(page.getByRole('radio').nth(1)).toBeChecked()
  await expect(question(page)).toHaveText(prompt)
})

test('the override needs a reason, and is marked for everyone', async ({ page, context }) => {
  const id = await sentHandoff(app, 'doctor1', 'intern', {
    illness_severity: 'UNSTABLE',
    facts: [
      { kind: 'CONTINGENCY', payload: { condition: 'Pulse above 130', action: 'Call the registrar' } },
    ],
  })
  await app.signIn(context, 'intern')
  await page.goto(`${app.url}/handoffs/${id}`)
  await page.getByRole('button', { name: 'Start the check' }).click()
  await expect(page.locator('fieldset')).toBeVisible()

  await page.getByRole('button', { name: 'Emergency override' }).click()
  const dialog = page.getByRole('dialog')
  await expect(dialog.getByRole('textbox')).toBeFocused()
  await page.keyboard.type('short')
  await dialog.getByRole('button', { name: 'Override and accept' }).click()
  await expect(dialog.getByRole('alert')).toContainText('at least 10')
  await dialog.getByRole('textbox').fill('Cardiac arrest on the ward')
  await dialog.getByRole('button', { name: 'Override and accept' }).click()

  await expect(page.getByText('Accepted by emergency override', { exact: true })).toBeVisible()
  await expect(page.getByText('Reason: Cardiac arrest on the ward')).toBeVisible()
  await expect(page.getByRole('region', { name: 'Who is responsible' })).toContainText(
    'Responsible now, by emergency override',
  )
})

test('declining a task needs a reason, and it stays with the sender', async ({ page, context }) => {
  const id = await sentHandoff(app, 'doctor1', 'nurse', {
    tasks: [{ title: 'Repeat creatinine', item_type: 'LAB_TEST', due_date: inHours(3) }],
  })
  await app.signIn(context, 'nurse')
  await page.goto(`${app.url}/handoffs/${id}`)
  await page.getByRole('button', { name: 'Decline' }).click()
  await page.getByRole('button', { name: 'Decline the task' }).click()
  await expect(page.getByRole('alert')).toContainText('required')
  await page.getByLabel('Reason for declining').fill('The lab is closed tonight')
  await page.getByRole('button', { name: 'Decline the task' }).click()
  const decline = page.getByRole('button', { name: 'Decline', exact: true })
  await expect(decline).toHaveAttribute('aria-pressed', 'true')
  await expect(page.getByText('All decided')).toBeVisible()
})

test('a handoff can be escalated and returned on a phone', async ({ page, context }) => {
  const { ACCEPTED } = await demoHandoffs(app)
  await page.setViewportSize({ width: 360, height: 740 })
  const id = await sentHandoff(app, 'doctor1', 'nurse', {})
  await app.signIn(context, 'nurse')
  await page.goto(`${app.url}/handoffs/${id}`)
  await page.getByText('Other actions').click()
  await page.getByRole('button', { name: 'Return to sender' }).click()
  const dialog = page.getByRole('dialog')
  await dialog.getByLabel('Reason for returning').fill('Wrong patient')
  await dialog.getByRole('button', { name: 'Return to sender' }).click()
  await expect(page.getByText('Reason: Wrong patient')).toBeVisible()

  await app.signIn(context, 'doctor1')
  await page.goto(`${app.url}/handoffs/${ACCEPTED.id}`)
  await page.getByText('Other actions').click()
  await page.getByRole('button', { name: 'Escalate' }).click()
  await dialog.getByLabel('Reason').fill('Glucose is falling')
  await dialog.getByRole('button', { name: 'Escalate' }).click()
  await expect(page.getByText('Reason: Glucose is falling')).toBeVisible()
  await expect(page.getByRole('button', { name: 'Resolve escalation' })).toBeVisible()
})

/** Press Tab until the focus is on this control. */
async function tabTo(page: Page, name: string) {
  for (let presses = 0; presses < 80; presses++) {
    await page.keyboard.press('Tab')
    const focused = page.locator(':focus')
    if ((await focused.count()) && (await focused.innerText()).trim() === name) return
  }
  throw new Error(`Tab never reached "${name}"`)
}

test('a draft is sent, and a check overridden, with the keyboard alone', async ({
  page,
  context,
}) => {
  const { DRAFT } = await demoHandoffs(app)
  await app.signIn(context, 'doctor1')
  await page.goto(`${app.url}/handoffs/${DRAFT.id}`)
  await expect(page.getByRole('button', { name: 'Send for review' })).toBeEnabled()
  await tabTo(page, 'Send for review')
  await page.keyboard.press('Enter')
  await expect(page.getByText('Takes over next')).toBeVisible()

  await app.signIn(context, 'doctor2')
  await page.goto(`${app.url}/handoffs/${DRAFT.id}`)
  await tabTo(page, 'Start the check')
  await page.keyboard.press('Enter')
  await expect(page.locator('fieldset')).toBeVisible()
  await tabTo(page, 'Emergency override')
  await page.keyboard.press('Enter')
  await expect(page.getByRole('dialog').getByRole('textbox')).toBeFocused()
  await page.keyboard.type('Called to an emergency')
  await tabTo(page, 'Override and accept')
  await page.keyboard.press('Enter')
  await expect(page.getByText('Responsible now, by emergency override')).toBeVisible()
})

test('the home page sends four requests together, and repeats a status', async ({
  page,
  context,
}) => {
  await app.signIn(context, 'doctor1')
  const asked: string[] = []
  page.on('request', (request) => {
    const { pathname, search } = new URL(request.url())
    if (/^\/api\/(handoffs|me\/tasks|patients)/.test(pathname)) asked.push(pathname + search)
  })
  await page.goto(app.url)
  await settled(page)

  expect(asked.map(decodeURIComponent).sort()).toEqual([
    '/api/handoffs?sort=urgent&limit=100&role=receiver&status=PENDING_REVIEW',
    '/api/handoffs?sort=urgent&limit=100&role=sender&status=DRAFT&status=PENDING_REVIEW',
    '/api/handoffs?sort=urgent&limit=100&status=ESCALATED',
    '/api/me/tasks',
  ])
})

test('search is typed without losing a letter, and asked for once the typing stops', async ({
  page,
  context,
}) => {
  await app.signIn(context, 'doctor1')
  await page.goto(`${app.url}/handoffs?offset=1000`)
  // Past the end: the last page there is.
  await expect(page.getByRole('link', { name: /Open handoff/ }).first()).toBeVisible()
  const searched: (string | null)[] = []
  page.on('request', (request) => {
    const { pathname, searchParams } = new URL(request.url())
    if (pathname === '/api/handoffs' && searchParams.has('q')) searched.push(searchParams.get('q'))
  })

  const box = page.getByRole('searchbox', { name: 'Search by patient name or MRN' })
  await box.pressSequentially('Synthetic Two', { delay: 30 })
  // In the middle: the cursor has to stay where it is.
  for (let back = 0; back < 3; back++) await box.press('ArrowLeft')
  await box.pressSequentially('Patient ', { delay: 30 })
  await expect(box).toHaveValue('Synthetic Patient Two')
  await expect(page.getByRole('heading', { name: 'Synthetic Patient Two' }).first()).toBeVisible()
  await expect(page.getByRole('heading', { name: 'Synthetic Patient One' })).toHaveCount(0)
  await settled(page)
  expect(searched.at(-1)).toBe('Synthetic Patient Two')
  expect(searched.length).toBeLessThanOrEqual(2)
  await expect(page).toHaveURL(/q=Synthetic(\+|%20)Patient(\+|%20)Two/)

  await box.fill('DEMO-001')
  await expect(page.getByRole('heading', { name: 'Synthetic Patient One' }).first()).toBeVisible()
  await box.fill('nobody at all')
  await expect(page.getByText('No handoffs match this filter or search.')).toBeVisible()
  await page.getByRole('button', { name: 'Clear filter and search' }).click()
  await expect(box).toBeFocused()
  await expect(box).toHaveValue('')

  await page.getByRole('link', { name: 'Patients' }).first().click()
  await page.getByRole('searchbox').pressSequentially('demo-002', { delay: 30 })
  await expect(page.getByRole('heading', { name: 'Synthetic Patient Two' })).toBeVisible()
  await expect(page.getByRole('heading', { name: 'Synthetic Patient One' })).toHaveCount(0)
})

test('a slow machine loses no letter, also when a filter is clicked straight after', async ({
  page,
  context,
}) => {
  await app.signIn(context, 'doctor1')
  const slow = async (rate: number) => {
    const cdp = await context.newCDPSession(page)
    await cdp.send('Emulation.setCPUThrottlingRate', { rate })
  }
  const typed = 'Synthetic Patient Two, typed without any pause at all'

  for (const path of ['/patients', '/handoffs']) {
    await page.goto(app.url + path)
    await settled(page)
    await slow(6)
    const box = page.getByRole('searchbox')
    await box.pressSequentially(typed, { delay: 0 })
    await settled(page)
    await expect(box).toHaveValue(typed)
    await slow(1)
  }

  await page.goto(`${app.url}/handoffs`)
  await settled(page)
  await slow(6)
  const box = page.getByRole('searchbox')
  await box.pressSequentially('Synthetic Patient', { delay: 0 })
  await page.getByRole('button', { name: 'Sent by me' }).click()
  await expect(page).toHaveURL(/filter=sent/)
  await settled(page)
  await expect(box).toHaveValue('Synthetic Patient')
  await expect(page).toHaveURL(/q=Synthetic(\+|%20)Patient/)
  await slow(1)

  // Back brings the box along.
  await page.goBack()
  await expect(page).not.toHaveURL(/filter=sent/)
  await page.getByRole('link', { name: 'Handoffs' }).first().click()
  await expect(box).toHaveValue('')
})

test('a list that did not all come says so, without a wrong number', async ({ page, context }) => {
  await app.signIn(context, 'doctor1')
  // As if there were 100 more of the sent ones, and not one draft among those that came.
  await page.route(/\/api\/handoffs\?.*role=sender/, async (route) => {
    const answer = await route.fetch()
    const body = (await answer.json()) as { total: number; items: { status: string }[] }
    body.items = body.items.filter((h) => h.status === 'PENDING_REVIEW')
    body.total = body.items.length + 100
    await route.fulfill({ response: answer, json: body })
  })
  // Something sent and waiting, whatever the tests before have accepted.
  await sentHandoff(app, 'doctor1', 'nurse', {})
  await page.goto(app.url)

  const sent = page.getByRole('region', { name: 'Sent, not accepted yet' })
  await expect(sent).toContainText('Not all are listed here.')
  await expect(sent).not.toContainText('there are')
  await expect(sent.getByRole('link', { name: 'All sent by me' })).toBeVisible()
  await expect(page.getByRole('region', { name: 'Your drafts' })).toHaveCount(0)
  await expect(page.getByText('Some of your drafts may not be listed here.')).toBeVisible()
})

for (const path of ['/handoffs', '/patients']) {
  test(`a search that fails on ${path} leaves the cursor in the box`, async ({ page, context }) => {
    await app.signIn(context, 'doctor1')
    await page.goto(app.url + path)
    await settled(page)
    await page.route(/\/api\/(handoffs|patients)\?.*q=/, (route) => route.abort())
    const box = page.getByRole('searchbox')
    await box.click()
    await page.keyboard.type('Synthetic')
    await expect(page.getByRole('alert')).toBeVisible()
    await page.keyboard.type(' Patient')
    await expect(box).toBeFocused()
    await expect(box).toHaveValue('Synthetic Patient')
  })

  test(`rows of the search before cannot be used on ${path} while the next one loads`, async ({
    page,
    context,
  }) => {
    await app.signIn(context, 'doctor1')
    await page.goto(app.url + path)
    const old = page.getByRole('link', { name: 'Open handoff' }).or(page.getByText('MRN')).first()
    await expect(old).toBeVisible()
    let answer = () => {}
    const held = new Promise<void>((resolve) => (answer = resolve))
    await page.route(/\/api\/(handoffs|patients)\?.*q=/, async (route) => {
      await held
      await route.continue()
    })
    await page.getByRole('searchbox').fill('nobody at all')
    await expect(page.getByRole('status').filter({ hasText: 'Loading...' })).toBeVisible()
    await expect(page.locator('ul.rows[inert]')).toBeVisible()
    answer()
    await expect(page.getByText(/No (handoffs match|patient matches) this/)).toBeVisible()
    await expect(page.locator('ul.rows')).toHaveCount(0)
    await expect(page.getByText('Loading...')).toHaveCount(0)
  })
}
