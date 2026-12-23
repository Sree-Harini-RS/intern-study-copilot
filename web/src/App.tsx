import { NavLink, Route, Routes } from 'react-router-dom'
import Chat from './pages/Chat'
import Traces from './pages/Traces'
import { STUDENTS, useStudent } from './lib/students'

export default function App() {
  const [studentId, setStudentId] = useStudent()
  return (
    <>
      <header className="bar">
        <strong>Study copilot</strong>
        <nav aria-label="Main">
          <NavLink to="/" end>Chat</NavLink>
          <NavLink to="/traces">Traces</NavLink>
        </nav>
        <label>
          Student{' '}
          <select value={studentId} onChange={(e) => setStudentId(e.target.value)}>
            {STUDENTS.map((s) => (
              <option key={s.id} value={s.id}>{s.name}</option>
            ))}
          </select>
        </label>
      </header>
      <main>
        <Routes>
          <Route path="/" element={<Chat key={studentId} studentId={studentId} />} />
          <Route path="/traces" element={<Traces studentId={studentId} />} />
        </Routes>
      </main>
    </>
  )
}
