import React, { Fragment } from 'react'
import { BrowserRouter as Router, Routes, Route, Navigate, useParams } from 'react-router-dom'
import { AuthProvider } from './context/AuthContext'
import { ToastProvider } from './context/ToastContext'
import { ToastContainer } from './components/common/Toast'
import { useAuth } from './hooks/useAuth'
import { useToast } from './hooks/useToast'

import { LoginPage } from './pages/LoginPage'
import { SignupPage } from './pages/SignupPage'
import { CheckPage } from './pages/CheckPage'
import { HomePage } from './pages/HomePage'
import { PatientsPage } from './pages/PatientsPage'
import { HandoffsPage } from './pages/HandoffsPage'
import { HandoffDetailPage } from './pages/HandoffDetailPage'
import { HandoffEditorPage } from './pages/HandoffEditorPage'
import { MissedFactsPage } from './pages/MissedFactsPage'
import { MyTasksPage } from './pages/MyTasksPage'
import { MorePage } from './pages/MorePage'
import { NewShiftPage } from './pages/NewShiftPage'
import { NotFoundPage } from './pages/NotFoundPage'
import { ShiftPage } from './pages/ShiftPage'
import { ShiftsPage } from './pages/ShiftsPage'
import { WardsPage } from './pages/WardsPage'
import { SettingsPage } from './pages/SettingsPage'

const ProtectedRoute: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const { user } = useAuth()
  // Keyed by user: nothing loaded or typed by one user survives into another's.
  return user ? <Fragment key={user.id}>{children}</Fragment> : <Navigate to="/login" replace />
}

/** A draft is written on the handoff's own page; old addresses still lead there. */
const EditRedirect: React.FC = () => <Navigate to={`/handoffs/${useParams().id}`} replace />

/** Pages for a signed-in user. */
const PAGES: Record<string, React.FC> = {
  '/': HomePage,
  '/handoffs': HandoffsPage,
  '/handoffs/new': HandoffEditorPage,
  '/handoffs/:id': HandoffDetailPage,
  '/handoffs/:id/edit': EditRedirect,
  '/checks/:id': CheckPage,
  '/shifts': ShiftsPage,
  '/shifts/new': NewShiftPage,
  '/shifts/:id': ShiftPage,
  '/wards': WardsPage,
  '/patients': PatientsPage,
  '/tasks': MyTasksPage,
  '/missed-facts': MissedFactsPage,
  '/settings': SettingsPage,
  '/more': MorePage,
}

const AppContent: React.FC = () => {
  const { toasts, removeToast } = useToast()

  return (
    <>
      <Routes>
        <Route path="/login" element={<LoginPage />} />
        <Route path="/signup" element={<SignupPage />} />

        {Object.entries(PAGES).map(([path, Page]) => (
          <Route
            key={path}
            path={path}
            element={
              <ProtectedRoute>
                <Page />
              </ProtectedRoute>
            }
          />
        ))}

        <Route path="*" element={<NotFoundPage />} />
      </Routes>

      <ToastContainer toasts={toasts} removeToast={removeToast} />
    </>
  )
}

export const App: React.FC = () => {
  return (
    <Router>
      <AuthProvider>
        <ToastProvider>
          <AppContent />
        </ToastProvider>
      </AuthProvider>
    </Router>
  )
}
