// The history of a handoff as the server tells it, and the demo sign-in.
import { expect, test, type Page } from '@playwright/test'
import { openQuestion, settled, startApp, type App } from './app'
import { sentHandoff } from './make'

let app: App

test.beforeAll(async () => {
  test.setTimeout(180_000)
  app = await startApp()
})
test.afterAll(() => app?.stop())

interface Check {
  id: string
  status: string
  question: { id: string; prompt: string } | null
}

/** Answer the current question of the nurse's check through the API. */
async function answer(check: Check, right: boolean) {
  const { id, prompt } = check.question!
  const { type, body, options } = openQuestion(app, prompt)
  const wrong = type === 'CHOICE' ? { option_id: options.at(-1)!.id } : { not_sure: true }
  const answered = (await app.api('nurse', 'POST', `/checks/${check.id}/answers`, {
    question_id: id,
    ...(right ? body : wrong),
  })) as { check: Check }
  return answered.check
}

const startCheck = async (id: string) =>
  (await app.api('nurse', 'POST', `/handoffs/${id}/checks`, { timezone: 'Asia/Kolkata' })) as Check

async function signInByButton(page: Page, name: string) {
  await page.goto(`${app.url}/login`)
  await page.getByRole('button', { name: new RegExp(`^${name}, `) }).click()
  await expect(page).toHaveURL(`${app.url}/`)
}

const history = (page: Page) => page.getByRole('region', { name: 'History' })

test('returned, sent again, failed once, passed and accepted, in that order', async ({ page }) => {
  const id = await sentHandoff(app, 'doctor1', 'nurse', {})
  await app.api('nurse', 'POST', `/handoffs/${id}/return`, { reason: 'Wrong ward' })
  const { warnings } = (await app.api('doctor1', 'POST', `/handoffs/${id}/readiness-check`)) as {
    warnings: { code: string; field: string }[]
  }
  await app.api('doctor1', 'POST', `/handoffs/${id}/submit`, {
    acknowledgements: warnings.map(({ code, field }) => ({ code, field, reason: 'Test data' })),
  })
  // A check given up after a miss is a failed one.
  const missed = await answer(await startCheck(id), false)
  await app.api('nurse', 'POST', `/checks/${missed.id}/reopen`)
  let check = await startCheck(id)
  while (check.question) check = await answer(check, true)
  expect(check.status).toBe('PASSED')

  await signInByButton(page, 'Sunita Pawar')
  await page.goto(`${app.url}/handoffs/${id}`)
  const before = [
    /Draft created by Meera Iyer$/,
    /Sent by Meera Iyer$/,
    /Returned to the sender by Sunita Pawar$/,
    /Sent by Meera Iyer$/,
    // Closed before its last question, so it has no time.
    /Check not passed by Sunita Pawar$/,
    /Check passed by Sunita Pawar, took \d+ seconds?$/,
  ]
  await expect(history(page).getByRole('listitem')).toHaveText(before)

  // The history is read again after an action on the page.
  await page.getByRole('button', { name: 'Accept handoff' }).click()
  await expect(history(page).getByRole('listitem')).toHaveText([
    ...before,
    /Accepted by Sunita Pawar after passing the check$/,
  ])
  await expect(history(page)).not.toContainText('Wrong ward')

  // The sender sees the same times, and the middle one beside the facts that were missed.
  await page.evaluate(() => localStorage.clear())
  await signInByButton(page, 'Meera Iyer')
  await page.goto(`${app.url}/handoffs/${id}`)
  await expect(history(page)).toContainText(/Check passed by Sunita Pawar, took \d+ seconds?/)
  await page.goto(`${app.url}/missed-facts`)
  await expect(page.getByText(/^Median time for a check: \d+ seconds?, over 1 check\.$/)).toBeVisible()
  await page.goto(`${app.url}/handoffs/${id}`)
  // Full date and time.
  await expect(history(page).getByRole('listitem').first()).toContainText(
    /^\d{1,2} \w{3} \d{4}, \d{2}:\d{2} UTC\+05:30 /,
  )
})

test('a history that cannot be loaded says so, and the page still works', async ({
  page,
  context,
}) => {
  const id = await sentHandoff(app, 'doctor1', 'nurse', {})
  await app.signIn(context, 'doctor1')
  await page.route('**/history', (route) => route.abort())
  await page.goto(`${app.url}/handoffs/${id}`)

  await expect(history(page).getByRole('alert')).toContainText('The history could not be loaded')
  await expect(page.getByRole('region', { name: 'Who is responsible' })).toBeVisible()
  await expect(page.getByRole('region', { name: 'Summary' })).toContainText('pneumonia')

  await page.unroute('**/history')
  await history(page).getByRole('button', { name: 'Try again' }).click()
  await expect(history(page).getByRole('listitem')).toHaveCount(2)
  await expect(history(page).getByRole('alert')).toHaveCount(0)
})

test('the demo buttons fit a phone and are large enough to press', async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 740 })
  await page.goto(`${app.url}/login`)
  await expect(page.getByRole('heading', { name: 'Demo sign-in' })).toBeVisible()
  const buttons = page.getByRole('region', { name: 'Demo sign-in' }).getByRole('button')
  await expect(buttons).toHaveCount(6)
  await expect(buttons.first()).toHaveAccessibleName('Kiran Bhatt, admin')
  for (const button of await buttons.all()) {
    expect((await button.boundingBox())!.height).toBeGreaterThanOrEqual(44)
  }
  const over = await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  )
  expect(over).toBe(0)
})

test('without the demo sign-in the login page says nothing about it', async ({ page }) => {
  await page.route('**/api/demo/people', (route) =>
    route.fulfill({ status: 404, json: { error: 'NOT_FOUND', message: 'Not Found' } }),
  )
  await page.goto(`${app.url}/login`)
  await settled(page)

  await expect(page.getByRole('button', { name: 'Log in' })).toBeEnabled()
  await expect(page.getByText('Demo sign-in')).toHaveCount(0)
  await expect(page.getByRole('alert')).toHaveCount(0)
})

test('the login form does not wait for the demo people', async ({ page }) => {
  // Never answered.
  await page.route('**/api/demo/people', () => {})
  await page.goto(`${app.url}/login`)
  await page.getByLabel('Email').fill('demo.nurse@example.com')
  await page.getByLabel('Password').fill(app.password('nurse'))
  await page.keyboard.press('Enter')

  await expect(page).toHaveURL(`${app.url}/`)
})
