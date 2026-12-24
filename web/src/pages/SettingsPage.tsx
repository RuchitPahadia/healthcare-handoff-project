import React, { useState } from 'react'
import { Layout } from '../components/common/Layout'
import { PageHeading } from '../components/common/PageHeading'
import { getSetting, SETTINGS, setSetting, type SettingName } from '../utils/settings'

const Choice: React.FC<{ name: SettingName }> = ({ name }) => {
  const [value, setValue] = useState(() => getSetting(name))
  const { label, options } = SETTINGS[name]

  return (
    <fieldset>
      <legend className="mb-2 text-lg font-semibold">{label}</legend>
      <div className="flex flex-wrap gap-2">
        {Object.entries(options).map(([option, text]) => (
          <label
            key={option}
            className="inline-flex min-h-11 cursor-pointer items-center gap-2 rounded-control border border-control px-4 py-2 has-checked:border-accent has-checked:ring-1 has-checked:ring-accent"
          >
            <input
              type="radio"
              name={name}
              className="size-4 accent-accent"
              checked={value === option}
              onChange={() => {
                setSetting(name, option)
                setValue(option)
              }}
            />
            {text}
          </label>
        ))}
      </div>
    </fieldset>
  )
}

export const SettingsPage: React.FC = () => (
  <Layout title="Settings">
    <PageHeading>Settings</PageHeading>
    <p className="mt-1 text-muted">Kept in this browser only, for everyone who uses it.</p>
    <div className="panel mt-6 max-w-3xl space-y-6">
      {(Object.keys(SETTINGS) as SettingName[]).map((name) => (
        <Choice key={name} name={name} />
      ))}
    </div>
    <p className="mt-4 text-sm text-muted">
      Compact rows apply on wide screens only. Press ? on any page for the keyboard shortcuts.
    </p>
  </Layout>
)
