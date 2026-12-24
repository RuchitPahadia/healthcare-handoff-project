import type { Patient } from '../types'

/** Patients whose name or MRN contains the text, in the order given. */
export function matchPatients(patients: Patient[], query: string): Patient[] {
  const text = query.trim().toLowerCase()
  if (!text) return patients
  return patients.filter(
    (p) => p.name.toLowerCase().includes(text) || p.mrn.toLowerCase().includes(text),
  )
}
