// docs/DEMO.md, step by step, on fresh demo data: two people in two browser windows.
import { expect, test, type Page } from '@playwright/test'
import { answer, checkIsOpen, passCheck, question, settled, startApp, type App } from './app'

let app: App

test.beforeAll(async () => {
  test.setTimeout(180_000)
  app = await startApp()
})
test.afterAll(() => app?.stop())

const signIn = async (page: Page, name: string) => {
  await page.goto(app.url)
  await page.getByRole('button', { name: new RegExp(`^${name}`) }).click()
  await expect(page.getByRole('heading', { name: 'Needs you now' })).toBeVisible()
}

test('the demo script works as written', async ({ browser }) => {
  test.setTimeout(170_000)
  const [meera, rohan] = await Promise.all(
    [0, 1].map(async () => (await browser.newContext()).newPage()),
  )
  // A step that does not work says so at once.
  for (const page of [meera, rohan]) page.setDefaultTimeout(10_000)
  const shot = async (page: Page, name: string) => {
    if (!process.env.SHOTS) return
    await settled(page)
    await page.screenshot({ path: `${process.env.SHOTS}/${name}.png`, fullPage: true })
  }

  await signIn(meera, 'Meera Iyer')
  await signIn(rohan, 'Rohan Kapadia')

  // 1. Send
  await shot(meera, '1a-meera-home')
  await meera.getByRole('link', { name: 'Edit draft for Synthetic Patient One' }).click()
  await expect(meera.getByText('Nothing stops sending.').first()).toBeVisible()
  await shot(meera, '1b-draft')
  await meera.getByRole('button', { name: 'Send for review' }).click()
  await expect(meera.getByText('Waiting for receiver').first()).toBeVisible()
  await shot(meera, '1c-sent')

  // 2. Fail
  await rohan.reload()
  await shot(rohan, '2a-rohan-home')
  await expect(rohan.getByText('Open the handoff to read it').first()).toBeVisible()
  await rohan.getByRole('link', { name: 'Read handoff for Synthetic Patient Two' }).first().click()
  await expect(rohan.getByRole('button', { name: 'Start the check' })).toBeVisible()
  await shot(rohan, '2b-handoff')
  await rohan.getByRole('button', { name: 'Start the check' }).click()
  await checkIsOpen(rohan)
  await shot(rohan, '2c-check')
  await answer(app, rohan, false)
  await expect(rohan.getByRole('heading', { name: 'Not correct' })).toBeVisible()
  await shot(rohan, '2d-missed')
  for (let n = 0; n < 8; n++) {
    if (await rohan.getByText('Check not passed').isVisible()) break
    const more = rohan.getByRole('button', { name: 'Continue' })
    if (await more.isVisible()) await more.click()
    else {
      const prompt = await question(rohan).innerText()
      await answer(app, rohan, true)
      await expect(question(rohan)).not.toHaveText(prompt)
    }
    await settled(rohan)
  }
  await shot(rohan, '2e-failed')
  await expect(rohan.getByText('Attempts left: 2.')).toBeVisible()

  // 3. Pass and accept
  await rohan.getByRole('link', { name: /handoff/i }).first().click()
  await rohan.getByRole('button', { name: 'Start the check' }).click()
  await passCheck(app, rohan)
  await shot(rohan, '3a-passed')
  await rohan.getByRole('link', { name: 'Go to the handoff to accept' }).click()
  for (const task of ['Check the wound dressing', 'Repeat full blood count']) {
    await rohan.getByRole('group', { name: `Your decision on "${task}"` }).getByRole('button', { name: 'Accept' }).click()
  }
  await expect(rohan.getByText('All decided')).toBeVisible()
  await rohan.getByRole('button', { name: 'Accept handoff' }).click()
  const custody = rohan.getByRole('region', { name: 'Who is responsible' })
  await expect(custody).toContainText('Responsible now, since today at')
  await shot(rohan, '3b-responsible')

  // 4. Override
  await rohan.goto(app.url)
  await rohan.getByRole('link', { name: 'Read handoff for Synthetic Patient One' }).first().click()
  await rohan.getByRole('button', { name: 'Emergency override' }).click()
  await rohan.getByLabel('Reason for the override').fill('The patient is on the way to theatre')
  await rohan.getByRole('button', { name: 'Override and accept' }).click()
  await expect(custody).toContainText('Responsible now, by emergency override')
  await shot(rohan, '4-override')

  // 5. Missed facts
  await meera.goto(`${app.url}/missed-facts`)
  await expect(meera.getByText('Checks taken: 2')).toBeVisible()
  await shot(meera, '5-missed-facts')
})
