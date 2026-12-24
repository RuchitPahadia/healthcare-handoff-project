// How the app looks on this computer. The only things besides the session that are
// kept in the browser: never anything of a handoff.

export const SETTINGS = {
  theme: { label: 'Theme', options: { system: 'Same as this computer', light: 'Light', dark: 'Dark' } },
  text: { label: 'Text size', options: { normal: 'Normal', large: 'Large' } },
  rows: { label: 'Rows in lists', options: { comfortable: 'Comfortable', compact: 'Compact' } },
} as const

export type SettingName = keyof typeof SETTINGS

const KEY = 'look:'

/** The stored choice, or the first option. */
export function getSetting(name: SettingName): string {
  const options = Object.keys(SETTINGS[name].options)
  const stored = localStorage.getItem(KEY + name)
  return stored && options.includes(stored) ? stored : options[0]
}

export function setSetting(name: SettingName, value: string) {
  localStorage.setItem(KEY + name, value)
  applySettings()
}

/** Put the choices on <html>, where globals.css reads them. */
export function applySettings() {
  for (const name of Object.keys(SETTINGS) as SettingName[]) {
    document.documentElement.dataset[name] = getSetting(name)
  }
}
