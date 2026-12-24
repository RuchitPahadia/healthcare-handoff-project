import { useNavigate } from 'react-router-dom'
import { pendingWork } from '../utils/pending'
import { useAuth } from './useAuth'

export function useLogout() {
  const { logout } = useAuth()
  const navigate = useNavigate()
  return async () => {
    await pendingWork()
    logout()
    navigate('/login')
  }
}
