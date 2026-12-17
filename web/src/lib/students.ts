import { useState } from 'react'

export const STUDENTS = [
  { id: 's1', name: 'Asha' },
  { id: 's2', name: 'Ben' },
]

const KEY = 'copilot.student'

// The chosen student, kept in localStorage so both pages agree.
export function useStudent(): [string, (id: string) => void] {
  const [id, setId] = useState(() => {
    const saved = localStorage.getItem(KEY)
    return STUDENTS.some((s) => s.id === saved) ? (saved as string) : STUDENTS[0].id
  })
  return [
    id,
    (next) => {
      localStorage.setItem(KEY, next)
      setId(next)
    },
  ]
}
