import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { isAxiosError } from 'axios'
import type { ReactNode } from 'react'

// Instancia única de QueryClient para toda la app. Vive en su propio
// provider (en vez de crearse directo en main.tsx) para poder ajustar acá
// las opciones globales de cache/retry de TanStack Query sin tocar el
// bootstrap de la app.
//
// Reintentos (N° 20): un 4xx (403, 404, 400…) no cambia por reintentar, así
// que se muestra enseguida; antes TanStack reintentaba 3 veces y el error
// tardaba unos 7 s. Un fallo de red o un 5xx se reintenta una sola vez.
function debeReintentar(intentos: number, error: unknown): boolean {
  const estado = isAxiosError(error) ? error.response?.status : undefined
  if (estado !== undefined && estado < 500) return false
  return intentos < 1
}

const queryClient = new QueryClient({
  defaultOptions: { queries: { retry: debeReintentar } },
})

export function QueryProvider({ children }: { children: ReactNode }) {
  return <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
}
