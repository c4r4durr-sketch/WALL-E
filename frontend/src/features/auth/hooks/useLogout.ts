import { useQueryClient } from '@tanstack/react-query'
import { useNavigate } from 'react-router-dom'
import { getRefreshToken } from '../../../shared/api/tokenStorage'
import { logout } from '../api/authApi'
import { clearSession } from '../session'

// Cerrar sesión (HU2): avisa al backend para que el refresh token quede en
// la lista negra y, sin esperar la respuesta, borra los tokens del
// navegador y vuelve a /login. Si el backend no responde, la sesión local
// se cierra igual (el refresh vence solo al día). También vacía la caché
// de TanStack Query (N° 20): si otra persona entra en la misma pestaña, no
// ve los datos del usuario anterior.
export function useLogout() {
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  return () => {
    const refresh = getRefreshToken()
    if (refresh) logout(refresh).catch(() => undefined)
    clearSession()
    queryClient.clear()
    navigate('/login', { replace: true })
  }
}
