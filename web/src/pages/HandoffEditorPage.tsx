import React from 'react'
import { Link, Navigate, useNavigate, useParams } from 'react-router-dom'
import { Layout } from '../components/common/Layout'
import { PageHeading } from '../components/common/PageHeading'
import { HandoffEditor } from '../components/handoffs/HandoffEditor'
import { useAuth } from '../hooks/useAuth'
import { useToast } from '../hooks/useToast'
import { canCreateRecords } from '../utils/permissions'

export const HandoffEditorPage: React.FC = () => {
  const { id } = useParams<{ id: string }>()
  const navigate = useNavigate()
  const { addToast } = useToast()
  const { user } = useAuth()

  // A draft is edited on the handoff's own page.
  if (id) return <Navigate to={`/handoffs/${id}`} replace />

  const saved = (handoffId: string) => {
    addToast('Draft created', 'success')
    navigate(`/handoffs/${handoffId}`, { replace: true })
  }

  return (
    <Layout title="New handoff" back={{ to: '/handoffs', label: 'Handoffs' }}>
      <div className="space-y-5">
        <PageHeading>New handoff</PageHeading>
        {/* Reached by address: the server refuses other roles, so do not offer the form. */}
        {canCreateRecords(user!) ? (
          <HandoffEditor onSaved={saved} onCancel={() => navigate('/handoffs')} />
        ) : (
          <p>
            A nurse or intern needs a ward to start a handoff. An admin can add you to one.{' '}
            <Link to="/handoffs" className="link">
              Back to handoffs
            </Link>
          </p>
        )}
      </div>
    </Layout>
  )
}
