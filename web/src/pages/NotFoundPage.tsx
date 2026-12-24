import React from 'react'
import { Link } from 'react-router-dom'
import { PageHeading } from '../components/common/PageHeading'
import { PublicPage } from '../components/common/PublicPage'
import { buttonClass } from '../utils/ui'

export const NotFoundPage: React.FC = () => (
  <PublicPage title="Page not found">
    <PageHeading className="mb-2 text-2xl">Page not found</PageHeading>
    <p className="mb-4">There is nothing at this address.</p>
    <Link to="/" className={buttonClass()}>
      Go to Home
    </Link>
  </PublicPage>
)
