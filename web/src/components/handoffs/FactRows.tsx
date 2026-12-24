import React, { useEffect, useRef, useState } from 'react'
import type { IncompleteRow } from '../../utils/autosave'
import { doseHint } from '../../utils/dose'
import { newRow, type Column, type Row } from '../../utils/facts'
import { Button } from '../common/Button'
import { Field } from '../common/Field'

interface FactRowsProps {
  /** Names the "Add" button's target for a finding about a missing entry. */
  name: string
  /** Singular, e.g. "Medication": names each row and its buttons. */
  noun: string
  /** The one line shown when there is no entry. */
  empty: string
  columns: Column[]
  rows: Row[]
  incomplete: IncompleteRow[]
  onChange: (rows: Row[]) => void
  /** An entry was left, chosen or removed: what is there now may be saved. */
  onCommit: () => void
}

export const FactRows: React.FC<FactRowsProps> = ({
  name,
  noun,
  empty,
  columns,
  rows,
  incomplete,
  onChange,
  onCommit,
}) => {
  const list = useRef<HTMLDivElement>(null)
  const add = useRef<HTMLDivElement>(null)
  // Where to put focus after a row is added or removed.
  const [focus, setFocus] = useState<{ row: number } | null>(null)

  useEffect(() => {
    if (!focus) return
    const row = list.current?.querySelectorAll('fieldset')[focus.row]
    const target = row
      ? row.querySelector<HTMLElement>('input, select')
      : add.current?.querySelector('button')
    target?.focus()
  }, [focus])

  const set = (key: number, column: string, value: string) =>
    onChange(
      rows.map((r) => (r.key === key ? { key, values: { ...r.values, [column]: value } } : r)),
    )

  return (
    <div className="space-y-3">
      <div ref={list} className="divide-y divide-line">
        {rows.map((row, index) => {
          const half = incomplete.find((i) => i.key === row.key)
          return (
            <fieldset key={row.key} className="min-w-0 py-4 first:pt-0">
              <legend className="float-left mb-3 w-full font-semibold">
                {noun} {index + 1}
              </legend>
              <div className="clear-left grid gap-3 sm:grid-cols-2">
                {columns.map((column) => {
                  const value = row.values[column.name] ?? ''
                  const hint = column.name === 'dose' ? doseHint(value) : null
                  return (
                    <div key={column.name} data-field={`fact-${row.key}-${column.name}`}>
                      <Field
                        label={`${column.label}${column.required ? ' (required)' : ''}`}
                        hint={hint ?? undefined}
                      >
                        {(props) =>
                          column.options ? (
                            <select
                              {...props}
                              className="input-base"
                              value={value}
                              onChange={(e) => {
                                set(row.key, column.name, e.target.value)
                                onCommit()
                              }}
                            >
                              {column.options.map(([option, label]) => (
                                <option key={option} value={option}>
                                  {label}
                                </option>
                              ))}
                            </select>
                          ) : (
                            <input
                              {...props}
                              className="input-base"
                              maxLength={column.max}
                              value={value}
                              onChange={(e) => set(row.key, column.name, e.target.value)}
                              onBlur={onCommit}
                            />
                          )
                        }
                      </Field>
                    </div>
                  )
                })}
              </div>
              <Button
                variant="secondary"
                size="sm"
                className="mt-3"
                onClick={() => {
                  onChange(rows.filter((r) => r.key !== row.key))
                  onCommit()
                  setFocus({ row: index })
                }}
              >
                Remove {noun.toLowerCase()} {index + 1}
              </Button>
              {/* Below the button, so that its appearing does not move what is being clicked. */}
              {half && (
                <p className="mt-2 text-sm font-semibold text-unstable">
                  Not saved until {half.missing.join(' and ')} is filled in.
                  {half.saved &&
                    ' Until then no change to medications, allergies or the contingency plan is saved, so that nothing recorded is lost. Fill it in or remove this entry.'}
                </p>
              )}
            </fieldset>
          )
        })}
      </div>
      <div
        ref={add}
        data-field={`add-${name}`}
        className="flex flex-wrap items-center justify-between gap-3"
      >
        {rows.length === 0 && <p className="text-muted">{empty}</p>}
        <Button
          variant="secondary"
          size="sm"
          onClick={() => {
            onChange([...rows, newRow()])
            setFocus({ row: rows.length })
          }}
        >
          Add {noun.toLowerCase()}
        </Button>
      </div>
    </div>
  )
}
