import React from 'react'
import { Link } from 'react-router-dom'
import { SignupForm } from '../components/auth/SignupForm'
import { PageHeading } from '../components/common/PageHeading'
import { PublicPage } from '../components/common/PublicPage'

export const SignupPage: React.FC = () => (
  <PublicPage title="Create an account">
    <PageHeading className="mb-4 text-2xl">Create an account</PageHeading>
    <SignupForm />
    <p className="mt-4">
      Already have an account?{' '}
      <Link to="/login" className="link inline-flex min-h-11 items-center">
        Log in
      </Link>
    </p>
  </PublicPage>
)
