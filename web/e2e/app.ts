// Starts the real app with demo data on a database of its own, and signs people in.
import { spawn, spawnSync, type ChildProcess } from 'node:child_process'
import { randomBytes } from 'node:crypto'
import { existsSync, mkdtempSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join, resolve } from 'node:path'
import { DatabaseSync } from 'node:sqlite'
import { expect, type BrowserContext, type Page } from '@playwright/test'

// Another checkout can be photographed with the same scripts: APP_DIR=<its folder>.
const ROOT = resolve(process.env.APP_DIR ?? join(import.meta.dirname, '..', '..'))
const PORT = Number(process.env.E2E_PORT ?? 8123)

export type Person = 'admin' | 'doctor1' | 'doctor2' | 'nurse' | 'nurse2' | 'intern'

interface Session {
  token: string
  user: { id: string; email: string }
}

export interface App {
  url: string
  /** Sign this browser context in, as the login page would. */
  signIn: (context: BrowserContext, who: Person) => Promise<Session>
  password: (who: Person) => string
  /** A request to the API as this person. */
  api: (who: Person, method: string, path: string, body?: object) => Promise<unknown>
  /** Read from or write to the database behind the server's back. */
  sql: (query: string, ...values: (string | number)[]) => Record<string, unknown>[]
  /** Run `python <args>` on the same database. Resolves to what it printed. */
  python: (...args: string[]) => string
  stop: () => void
}

function python() {
  const found = [
    process.env.PYTHON,
    join(ROOT, '.venv', 'Scripts', 'python.exe'),
    join(ROOT, '.venv', 'bin', 'python'),
  ].find((path) => path && existsSync(path))
  if (!found) throw new Error('No .venv in the project folder. See "Run it" in the README.')
  return found
}

/** On Windows the server is a child of the .venv launcher: end both. */
function end(child: ChildProcess) {
  if (process.platform === 'win32') spawnSync('taskkill', ['/PID', String(child.pid), '/T', '/F'])
  else child.kill()
}

/** `mode`: what `main.py` is started with. */
export async function startApp(mode = ['--demo']): Promise<App> {
  const folder = mkdtempSync(join(tmpdir(), 'handoff-e2e-'))
  const file = join(folder, 'e2e.db')
  const env = {
    ...process.env,
    DATABASE_URL: `sqlite:///${file.replaceAll('\\', '/')}`,
    SECRET_KEY: randomBytes(32).toString('hex'),
    PYTHONUNBUFFERED: '1',
  }
  const child = spawn(python(), ['main.py', ...mode, '--port', String(PORT)], { cwd: ROOT, env })
  let output = ''
  await new Promise<void>((ready, failed) => {
    const read = (chunk: Buffer) => {
      output += chunk
      if (output.includes('Uvicorn running')) ready()
    }
    child.stdout.on('data', read)
    child.stderr.on('data', read)
    child.on('exit', () => failed(new Error(`The app did not start:\n${output}`)))
  })

  const url = `http://127.0.0.1:${PORT}`
  const passwords = new Map(
    [...output.matchAll(/demo\.(\w+)@example\.com\s+\w+\s+(\S+)/g)].map((m) => [m[1], m[2]]),
  )
  const sessions = new Map<Person, Session>()
  const send = async (method: string, path: string, body?: object, token?: string) => {
    const response = await fetch(`${url}/api${path}`, {
      method,
      headers: {
        'Content-Type': 'application/json',
        ...(token && { Authorization: `Bearer ${token}` }),
      },
      body: body && JSON.stringify(body),
    })
    const answer = await response.json()
    if (!response.ok) throw new Error(`${method} ${path}: ${JSON.stringify(answer)}`)
    return answer
  }
  const password = (who: Person) => passwords.get(who)!
  const session = async (who: Person) => {
    if (!sessions.has(who)) {
      const email = `demo.${who}@example.com`
      const answer = await send('POST', '/auth/login', { email, password: password(who) })
      sessions.set(who, { token: answer.access_token, user: answer.user })
    }
    return sessions.get(who)!
  }

  return {
    url,
    password,
    signIn: async (context, who) => {
      const it = await session(who)
      await context.addInitScript(({ token, user }) => {
        localStorage.setItem('token', token)
        localStorage.setItem('user', JSON.stringify(user))
      }, it)
      return it
    },
    api: async (who, method, path, body) => send(method, path, body, (await session(who)).token),
    sql: (query, ...values) => {
      const db = new DatabaseSync(file)
      try {
        db.exec('PRAGMA busy_timeout = 5000') // the app may be writing
        return db.prepare(query).all(...values) as Record<string, unknown>[]
      } finally {
        db.close()
      }
    },
    python: (...args) => {
      const done = spawnSync(python(), args, { cwd: ROOT, env, encoding: 'utf8' })
      if (done.status !== 0) throw new Error(`python ${args.join(' ')}: ${done.stderr}`)
      return done.stdout
    },
    stop: () => {
      child.removeAllListeners('exit')
      end(child)
      rmSync(folder, { recursive: true, force: true, maxRetries: 10, retryDelay: 200 })
    },
  }
}

export interface DemoHandoff {
  id: string
  status: string
  patient_id: string
  patient_name: string
  diagnosis_summary: string
}

/** The demo handoffs by status: the demo data has one of each. */
export async function demoHandoffs(app: App): Promise<Record<string, DemoHandoff>> {
  const { items } = (await app.api('admin', 'GET', '/handoffs?limit=100')) as {
    items: DemoHandoff[]
  }
  return Object.fromEntries(items.map((h) => [h.status, h]))
}

/** A question as the database has it, with what is right. */
export interface Stored {
  prompt: string
  type: 'CHOICE' | 'NAME' | 'DOSE' | 'TIME' | 'PERSON'
  options: { id: string; text: string }[]
  /** The right answer in the words of the handoff page; every one that counts. */
  right: string[]
  /** The body that answers it rightly. */
  body: Record<string, string>
}

/** Questions of checks, read behind the server's back. */
export function storedQuestions(app: App, where: string, ...values: string[]): Stored[] {
  const rows = app.sql(
    `SELECT q.prompt, q.options, q.correct_option_id AS id, q.answer_type AS type, q.expected,
     c.timezone FROM receiver_check_questions q JOIN receiver_checks c ON c.id = q.check_id
     WHERE ${where}`,
    ...values,
  )
  return rows.map((row) => {
    const type = row.type as Stored['type']
    const options = JSON.parse(row.options as string) as Stored['options']
    const common = { prompt: row.prompt as string, type, options }
    if (type === 'CHOICE') {
      const { id, text } = options.find((o) => o.id === row.id)!
      return { ...common, right: [text], body: { option_id: id } }
    }
    const expected = JSON.parse(row.expected as string) as {
      accepted: { text: string }[]
      due: string | null
      person_id: string | null
    }
    const right = expected.accepted.map((a) => a.text)
    return { ...common, right, body: typedBody(type, right[0], expected, row.timezone as string) }
  })
}

function typedBody(
  type: Stored['type'],
  text: string,
  expected: { due: string | null; person_id: string | null },
  timeZone: string,
): Record<string, string> {
  if (type === 'NAME') return { text }
  if (type === 'PERSON') return { user_id: expected.person_id! }
  if (type === 'DOSE') {
    const [, amount, unit] = /^([\d.,]+)\s*(\S+)$/.exec(text)!
    return { amount, unit }
  }
  // Stored in UTC, entered on the clock of the check. Swedish writes "2026-12-25 14:05".
  const local = new Date(`${expected.due}Z`).toLocaleString('sv-SE', {
    timeZone,
    dateStyle: 'short',
    timeStyle: 'short',
  })
  return { local_time: local.replace(' ', 'T') }
}

/** Close every open check. While one is open, the other handoffs of the patient are locked. */
export const closeChecks = (app: App) =>
  app.sql("UPDATE receiver_checks SET status = 'VOID' WHERE status = 'OPEN'")

/** The question on screen. */
export function openQuestion(app: App, prompt: string): Stored {
  const where = "c.status = 'OPEN' AND q.prompt = ? AND q.answered_at IS NULL"
  return storedQuestions(app, where, prompt)[0]
}

/** The question of the check page. */
export const question = (page: Page) => page.locator('main h2, h2').first()

/** Wait for a check to open on the page. */
export const checkIsOpen = (page: Page) =>
  expect(page.getByRole('button', { name: 'Submit answer' })).toBeVisible()

/** Enter this body in the field that is on screen, and send it. */
export async function enter(page: Page, body: Record<string, string>) {
  if (body.text) {
    // The field has the focus already.
    await page.keyboard.type(body.text)
    await page.keyboard.press('Enter')
    return
  }
  if (body.amount) {
    await page.keyboard.type(body.amount)
    await page.getByRole('radio', { name: body.unit, exact: true }).check()
  }
  if (body.local_time) await page.getByLabel('Date and time').fill(body.local_time)
  if (body.user_id) await page.getByLabel('Person', { exact: true }).selectOption(body.user_id)
  await page.getByRole('button', { name: 'Submit answer' }).click()
}

/** Answer the question on screen. Resolves to it. */
export async function answer(app: App, page: Page, right: boolean): Promise<Stored> {
  const asked = openQuestion(app, await question(page).innerText())
  if (asked.type === 'CHOICE') {
    // With the keyboard alone.
    const place = asked.options.findIndex((o) => (o.id === asked.body.option_id) === right)
    await page.keyboard.press(String(place + 1))
    await page.keyboard.press('Enter')
  } else if (right) {
    await enter(page, asked.body)
  } else {
    await page.getByRole('button', { name: 'I am not sure' }).click()
  }
  return asked
}

/** Answer every question of the check on screen rightly, until it says it is passed. */
export async function passCheck(app: App, page: Page) {
  await expect(page.getByRole('heading', { name: 'Receiver check' })).toBeVisible()
  for (let asked = 0; asked < 6; asked++) {
    if (await page.getByText('Check passed').isVisible()) return
    const { prompt } = await answer(app, page, true)
    await expect(question(page)).not.toHaveText(prompt)
  }
  await expect(page.getByText('Check passed')).toBeVisible()
}

/** The page has settled: what it loads is there. */
export const settled = async (page: Page) => {
  await page.waitForLoadState('networkidle')
  await page.evaluate(() => document.fonts.ready)
}
