import { httpClient } from '../../../shared/api/httpClient'

// DTOs mínimos del endpoint de login (SimpleJWT: POST /api/token/).
// Se amplían cuando el backend agregue claims de rol/sucursal al token.
export interface LoginCredentials {
  username: string
  password: string
}

export interface TokenPair {
  access: string
  refresh: string
}

export async function login(credentials: LoginCredentials): Promise<TokenPair> {
  const { data } = await httpClient.post<TokenPair>('/token/', credentials)
  return data
}

// Cierra la sesión en el servidor: el refresh token queda en la lista negra
// y ya no sirve para renovar el acceso (POST /api/token/logout/).
export async function logout(refresh: string): Promise<void> {
  await httpClient.post('/token/logout/', { refresh })
}
