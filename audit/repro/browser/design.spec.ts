// Audit, part G: every page measured against DESIGN.md, without axe and without the
// measurements of pages.spec.ts. Prints what it finds; nothing is asserted here.
import { writeFileSync } from 'node:fs'
import { test, type Page } from '@playwright/test'
import { checkIsOpen, demoHandoffs, settled, startApp, type App, type Person } from './app'

let app: App
test.beforeAll(async () => {
  test.setTimeout(180_000)
  app = await startApp()
})
test.afterAll(() => app?.stop())
const OUT = process.env.AUDIT_OUT!

/** Runs in the page. Colours are drawn on a canvas, so that any notation is read. */
function measure(narrow: boolean) {
  const found: string[] = []
  const canvas = document.createElement('canvas')
  canvas.width = canvas.height = 1
  const draw = canvas.getContext('2d', { willReadFrequently: true })!
  const rgba = (colour: string) => {
    draw.clearRect(0, 0, 1, 1)
    draw.fillStyle = colour
    draw.fillRect(0, 0, 1, 1)
    const [r, g, b, a] = draw.getImageData(0, 0, 1, 1).data
    return [r, g, b, a / 255]
  }
  const over = (top: number[], under: number[]) =>
    [0, 1, 2].map((i) => top[i] * top[3] + under[i] * (1 - top[3])).concat(1)
  const behind = (el: Element | null): number[] => {
    if (!el) return [255, 255, 255, 1]
    const own = rgba(getComputedStyle(el).backgroundColor)
    return own[3] === 1 ? own : over(own, behind(el.parentElement))
  }
  const light = (c: number[]) => {
    const [r, g, b] = c.map((v) => v / 255).map((v) => (v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b
  }
  const contrast = (a: number[], b: number[]) => {
    const [x, y] = [light(a), light(b)].sort((p, q) => q - p)
    return (x + 0.05) / (y + 0.05)
  }
  const name = (el: Element) =>
    `${el.tagName.toLowerCase()} "${(el.getAttribute('aria-label') ?? el.textContent ?? '').trim().replace(/\s+/g, ' ').slice(0, 40)}"`
  const visible = (el: Element) => {
    const box = el.getBoundingClientRect()
    const style = getComputedStyle(el)
    return box.width > 1 && box.height > 1 && style.visibility !== 'hidden' && !el.closest('.sr-only, [aria-hidden=true]') && style.clipPath === 'none'
  }
  const opacity = (el: Element | null): number =>
    el ? Number(getComputedStyle(el).opacity) * opacity(el.parentElement) : 1
  const all = [...document.querySelectorAll('body *')].filter(visible)
  const add = (kind: string, text: string) => found.push(`${kind}: ${text}`)

  if (document.documentElement.scrollWidth > innerWidth) add('scrolls sideways', `${document.documentElement.scrollWidth} > ${innerWidth}`)
  for (const el of all) {
    const style = getComputedStyle(el)
    const text = [...el.childNodes].some((n) => n.nodeType === 3 && n.textContent!.trim())
    const off = el.closest(':disabled, [aria-disabled=true]')
    if (text) {
      const size = parseFloat(style.fontSize)
      if (size < 14) add('text under 14 px', `${size} ${name(el)}`)
      if (!['400', '600'].includes(style.fontWeight)) add('weight', `${style.fontWeight} ${name(el)}`)
      if (!style.fontFamily.includes('IBM Plex Sans')) add('font', `${style.fontFamily.slice(0, 40)} ${name(el)}`)
      if (style.textTransform !== 'none') add('text-transform', `${style.textTransform} ${name(el)}`)
      const ground = behind(el)
      const ink = rgba(style.color)
      ink[3] *= opacity(el)
      const ratio = contrast(over(ink, ground), ground)
      if (ratio < 4.5 && !off) add('text contrast', `${ratio.toFixed(2)} ${name(el)}`)
      const words = (el.textContent ?? '').match(/\b(safe|safer|verified understanding|compliant|production-ready)\b/i)
      if (words) add('forbidden word', `${words[0]} in ${name(el)}`)
      if (/[A-Z]{5,}/.test(el.textContent!.replace(/MRN|DEMO|PAGES/g, ''))) add('all capitals', name(el))
      if (/[·•|]/.test(el.textContent!)) add('dots between text', name(el))
    }
    if (/^(INPUT|SELECT|TEXTAREA|BUTTON)$/.test(el.tagName) && parseFloat(style.borderTopWidth) > 0 && !off) {
      const ratio = contrast(over(rgba(style.borderTopColor), behind(el.parentElement)), behind(el.parentElement))
      const fill = contrast(behind(el), behind(el.parentElement))
      if (ratio < 3 && fill < 3) add('control border contrast', `${ratio.toFixed(2)} ${name(el)}`)
    }
    if (style.boxShadow !== 'none' && !/rgba?\(0, 0, 0, 0\)/.test(style.boxShadow) && !el.closest('dialog, [role=dialog], [role=status], [role=alert]')) add('shadow', `${style.boxShadow.slice(0, 50)} ${name(el)}`)
    if (style.backgroundImage.includes('gradient')) add('gradient', name(el))
    const corner = parseFloat(style.borderTopLeftRadius)
    if (corner && ![4, 6, 8].includes(corner) && !(el.tagName === 'INPUT' && /radio|checkbox/.test((el as HTMLInputElement).type))) add('corner', `${style.borderTopLeftRadius} ${name(el)}`)
    const sides = ['Left', 'Right', 'Top', 'Bottom'].map((s) => parseFloat(style.getPropertyValue(`border-${s.toLowerCase()}-width`)))
    if (Math.max(...sides) >= 3 && new Set(sides).size > 1) add('stripe on one side', `${sides} ${name(el)}`)
    if (el.matches('a[href], button, input:not([type=hidden]), select, textarea, summary, [tabindex="0"]')) {
      const label = el.closest('label')
      const box = (label && /radio|checkbox/.test((el as HTMLInputElement).type) ? label : el).getBoundingClientRect()
      const inline = el.tagName === 'A' && getComputedStyle(el).display === 'inline'
      if (narrow && box.height < 43.5 && !off) add(inline ? 'small target (link in text)' : 'small target', `${Math.round(box.width)}x${Math.round(box.height)} ${name(el)}`)
      if (!(el.getAttribute('aria-label') || el.textContent?.trim() || (el as HTMLInputElement).labels?.length || el.getAttribute('aria-labelledby') || el.getAttribute('title'))) add('no name', el.outerHTML.slice(0, 90))
    }
  }
  const accent = rgba(getComputedStyle(document.documentElement).getPropertyValue('--color-accent') || '#0E5A8A').join()
  const main = document.querySelector('main') ?? document.body
  const filled = [...main.querySelectorAll('a, button')].filter((el) => visible(el) && rgba(getComputedStyle(el).backgroundColor).join() === accent)
  if (filled.length > 1) add('filled buttons', `${filled.length}: ${filled.map(name).join(', ')}`)
  for (const el of main.querySelectorAll('a, button')) {
    const [r, g, b, a] = rgba(getComputedStyle(el).backgroundColor)
    if (a === 1 && visible(el) && ((r > 140 && g < 80 && b < 80) || (g > 90 && r < 80 && b < 90))) add('red or green button', name(el))
  }
  const h1 = document.querySelectorAll('h1').length
  if (h1 !== 1) add('number of h1', String(h1))
  if (/\p{Extended_Pictographic}/u.test(document.body.innerText)) add('emoji', document.body.innerText.match(/.{0,20}\p{Extended_Pictographic}.{0,20}/u)![0])
  return [...new Set(found)]
}

test('design sweep', async ({ browser }) => {
  test.setTimeout(560_000)
  const demo = await demoHandoffs(app)
  const patient = (await app.api('doctor1', 'POST', '/patients', { mrn: 'PAGES-1', name: 'Synthetic Patient With A Rather Long Name' })) as { id: string }
  const [nurse2] = app.sql("SELECT id FROM users WHERE email = 'demo.nurse2@example.com'")
  const shift = (await app.api('doctor1', 'POST', '/shift-sessions', { receiver_id: nurse2.id, patient_ids: [patient.id] })) as { id: string }
  await app.api('doctor2', 'POST', `/handoffs/${demo.PENDING_REVIEW.id}/questions`, { text: 'Which arm is the line in?' })
  const id = (key: string) => `/handoffs/${demo[key].id}`
  const pages: [Person, string, string][] = [
    ['doctor2', 'home receiver', '/'], ['doctor1', 'home sender', '/'], ['intern', 'home empty', '/'],
    ['doctor1', 'handoffs', '/handoffs'], ['nurse', 'handoffs empty', '/handoffs'],
    ['doctor2', 'handoff receiver', id('PENDING_REVIEW')], ['doctor1', 'handoff sender', id('PENDING_REVIEW')],
    ['doctor1', 'accepted', id('ACCEPTED')], ['doctor1', 'escalated', id('ESCALATED')], ['doctor2', 'completed', id('COMPLETED')],
    ['admin', 'admin', id('ACCEPTED')], ['doctor1', 'draft', id('DRAFT')], ['doctor1', 'new', '/handoffs/new'],
    ['doctor1', 'patients', '/patients'], ['doctor1', 'tasks', '/tasks'], ['doctor1', 'missed facts', '/missed-facts'],
    ['doctor1', 'settings', '/settings'], ['doctor1', 'more', '/more'], ['doctor1', 'shifts', '/shifts'],
    ['doctor1', 'shift', `/shifts/${shift.id}`], ['doctor1', 'shift new', '/shifts/new'], ['admin', 'wards', '/wards'],
    ['doctor1', 'not found', '/no-such-page'],
  ]
  const seen: Record<string, string[]> = {}
  const look = async (page: Page, title: string) => {
    for (const theme of ['light', 'dark'] as const) {
      await page.evaluate((t) => { localStorage.setItem('look:theme', t); document.documentElement.dataset.theme = t }, theme)
      for (const [width, height] of [[1366, 768], [390, 844]]) {
        await page.setViewportSize({ width, height })
        await page.waitForTimeout(60)
        for (const line of await page.evaluate(measure, width < 600)) {
          ;(seen[line] ??= []).push(`${title}/${theme}/${width}`)
        }
      }
    }
  }
  const people = new Map<Person | null, Page>()
  const as = async (who: Person | null) => {
    if (!people.has(who)) {
      const context = await browser.newContext({ timezoneId: 'Asia/Kolkata' })
      if (who) await app.signIn(context, who)
      people.set(who, await context.newPage())
    }
    return people.get(who)!
  }
  for (const [who, title, path] of pages.toSorted((a, b) => a[0].localeCompare(b[0]))) {
    const page = await as(who)
    await page.goto(app.url + path)
    await settled(page)
    await look(page, title)
  }
  const anybody = await as(null)
  for (const path of ['/login', '/signup']) {
    await anybody.goto(app.url + path)
    await settled(anybody)
    await look(anybody, path)
  }
  const check = (await app.api('doctor2', 'POST', `${id('PENDING_REVIEW')}/checks`, { timezone: 'Asia/Kolkata' })) as { id: string }
  const receiver = await as('doctor2')
  await receiver.goto(`${app.url}/checks/${check.id}`)
  await checkIsOpen(receiver)
  await look(receiver, 'check')
  await receiver.getByRole('button', { name: 'Emergency override' }).click()
  await look(receiver, 'override dialog')
  await receiver.goto(app.url)
  await settled(receiver)
  await look(receiver, 'home during check')
  writeFileSync(`${OUT}/design.json`, JSON.stringify(seen, null, 1))
})
