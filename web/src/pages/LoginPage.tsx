import React from 'react'
import { Link } from 'react-router-dom'
import { DemoSignIn } from '../components/auth/DemoSignIn'
import { LoginForm } from '../components/auth/LoginForm'
import { PageHeading } from '../components/common/PageHeading'
import { PublicPage } from '../components/common/PublicPage'

export const LoginPage: React.FC = () => (
  <PublicPage title="Log in">
    <PageHeading className="mb-4 text-2xl">Log in</PageHeading>
    <LoginForm />
    <p className="mt-4">
      Don't have an account?{' '}
      <Link to="/signup" className="link inline-flex min-h-11 items-center">
        Create an account
      </Link>
    </p>
    <DemoSignIn />
  </PublicPage>
)
