// "Ask the sender": asked by the receiver, answered by the sender, hidden during a check.
import { expect, test, type Page } from '@playwright/test'
import { settled, startApp, type App } from './app'
import { sentHandoff, type Content } from './make'

let app: App

test.beforeAll(async () => {
  test.setTimeout(180_000)
  app = await startApp()
})
test.afterAll(() => app?.stop())

const CONTENT: Content = {
  allergy_status: 'HAS_ALLERGIES',
  facts: [
    { kind: 'ALLERGY', payload: { substance: 'Latex', reaction: 'Rash' } },
    { kind: 'MEDICATION', payload: { action: 'START', drug: 'Furosemide', dose: '40 mg' } },
  ],
}

const questions = (page: Page) => page.getByRole('region', { name: 'Questions to the sender' })

async function ask(page: Page, button: string | RegExp, label: string, text: string) {
  await page.getByRole('button', { name: button }).click()
  await expect(page.getByLabel(label)).toBeFocused()
  await page.keyboard.type(text)
  await page.getByRole('button', { name: 'Send the question' }).click()
  await expect(page.getByRole('status').filter({ hasText: 'Question sent' }).first()).toBeVisible()
}

test('a question is asked, seen first by the sender, answered, and read by both', async ({
  browser,
}) => {
  const id = await sentHandoff(app, 'doctor1', 'nurse', CONTENT)
  const open = async (who: 'doctor1' | 'nurse') => {
    const context = await browser.newContext({ timezoneId: 'Asia/Kolkata' })
    await app.signIn(context, who)
    return context.newPage()
  }
  const [sender, receiver] = [await open('doctor1'), await open('nurse')]

  await receiver.goto(`${app.url}/handoffs/${id}`)
  await expect(questions(receiver)).toContainText('No questions yet.')
  await ask(receiver, 'Ask the sender', 'Your question to the sender', 'Is a relative coming today?')
  await ask(receiver, /^Ask about this\s*: Furosemide$/, 'Your question about Furosemide', 'Before or after food?')
  await expect(questions(receiver).getByRole('listitem')).toHaveCount(2)
  await expect(questions(receiver)).toContainText('Not answered yet.')
  // An open question holds nothing up.
  await expect(receiver.getByRole('button', { name: 'Start the check' })).toBeEnabled()

  await sender.goto(app.url)
  await expect(sender.getByText('2 questions are waiting for your answer')).toBeVisible()
  const inbox = sender.getByRole('region', { name: 'Questions for you' })
  await expect(inbox.getByRole('listitem')).toHaveCount(2)
  await expect(inbox).toContainText('Is a relative coming today?')
  await sender.goto(`${app.url}/tasks`)
  await inbox.getByRole('link', { name: /^Answer/ }).first().click()

  // Above the content while something waits.
  const place = async (page: Page) =>
    (await questions(page).boundingBox())!.y <
    (await page.getByRole('region', { name: 'Summary' }).boundingBox())!.y
  expect(await place(sender)).toBe(true)
  await sender.getByLabel('Your answer to question 1').fill('Yes, a daughter at noon.')
  await sender.getByRole('button', { name: 'Send answer to question 1' }).click()
  await expect(questions(sender)).toContainText('Answer: Yes, a daughter at noon.')
  // The one without an answer now stands first.
  await expect(questions(sender).getByRole('listitem').first()).toContainText('Before or after food?')
  await expect(sender.getByLabel('Your answer to question 1')).toBeVisible()

  await receiver.reload()
  await expect(questions(receiver)).toContainText('Answer: Yes, a daughter at noon.')
  const history = receiver.getByRole('region', { name: 'History' })
  await expect(history).toContainText('Question to the sender from Sunita Pawar')
  await expect(history).toContainText('Question answered by Meera Iyer')
  await expect(history).not.toContainText('daughter')

  // This answer changes the handoff: it goes back to its sender as a draft.
  await sender.getByLabel('Your answer to question 1').fill('After food, and the dose is 20 mg.')
  await sender.getByRole('checkbox', { name: /^This changes the handoff/ }).check()
  await sender.getByRole('button', { name: 'Send answer to question 1' }).click()
  await expect(sender.getByRole('button', { name: 'Send for review' })).toBeVisible()
  expect(app.sql('SELECT status FROM handoffs WHERE id = ?', id)).toEqual([{ status: 'DRAFT' }])
})

test('a question that is still being sent does not take the focus from the next one', async ({
  page,
  context,
}) => {
  const id = await sentHandoff(app, 'doctor1', 'nurse', CONTENT)
  await app.signIn(context, 'nurse')
  await page.goto(`${app.url}/handoffs/${id}`)
  await settled(page)
  let answered = () => {}
  const slow = new Promise<void>((resolve) => (answered = resolve))
  await page.route(`**/api/handoffs/${id}/questions`, async (route) => {
    if (route.request().method() === 'POST') await slow
    await route.continue()
  })

  await page.getByRole('button', { name: 'Ask the sender' }).click()
  await page.getByLabel('Your question to the sender').fill('Is a relative coming today?')
  await page.getByRole('button', { name: 'Send the question' }).click()
  await page.getByRole('button', { name: /^Ask about this\s*: Furosemide$/ }).click()
  const next = page.getByLabel('Your question about Furosemide')
  await expect(next).toBeFocused()

  answered()
  await expect(page.getByLabel('Your question to the sender')).toHaveCount(0)
  await settled(page)
  await expect(next).toBeFocused()
  await page.keyboard.type('Before food?')
  await expect(next).toHaveValue('Before food?')
})

test('questions and answers are hidden while a check of the patient is open', async ({
  page,
  context,
}) => {
  // Two handoffs of one patient; the check is on the other one.
  const id = await sentHandoff(app, 'doctor1', 'doctor2', CONTENT)
  const other = await sentHandoff(app, 'doctor1', 'doctor2', {})
  // One that the same doctor sent, with a question waiting for them.
  const mine = await sentHandoff(app, 'doctor2', 'doctor1', CONTENT)
  await app.api('doctor1', 'POST', `/handoffs/${mine}/questions`, { text: 'Is the furosemide new?' })
  const { id: asked } = (await app.api('doctor2', 'POST', `/handoffs/${id}/questions`, {
    text: 'Is the latex allergy certain?',
  })) as { id: string }
  await app.api('doctor1', 'POST', `/handoffs/${id}/questions/${asked}/answer`, {
    text: 'Yes, latex, seen in 2019.',
  })

  await app.signIn(context, 'doctor2')
  await page.goto(app.url)
  await expect(page.getByRole('region', { name: 'Questions for you' })).toContainText('furosemide')

  await app.api('doctor2', 'POST', `/handoffs/${other}/checks`, { timezone: 'Asia/Kolkata' })
  const seen: string[] = []
  page.on('response', async (response) => {
    if (new URL(response.url()).pathname.startsWith('/api/')) seen.push(await response.text().catch(() => ''))
  })
  for (const path of ['/', '/tasks', '/handoffs', '/missed-facts']) {
    await page.goto(app.url + path)
    await settled(page)
    expect((await page.locator('body').innerText()).toLowerCase()).not.toMatch(/latex|furosemide/)
    await expect(page.getByRole('region', { name: 'Questions for you' })).toHaveCount(0)
  }
  expect(seen.length).toBeGreaterThan(4)
  expect(seen.join('\n').toLowerCase()).not.toMatch(/latex|furosemide/)
  for (const locked of [id, mine]) {
    await expect(app.api('doctor2', 'GET', `/handoffs/${locked}/questions`)).rejects.toThrow(
      'CHECK_IN_PROGRESS',
    )
    // The handoff's own address leads to the check.
    await page.goto(`${app.url}/handoffs/${locked}`)
    await expect(page).toHaveURL(/\/checks\//)
  }
})
