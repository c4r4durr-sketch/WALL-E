import { useMemo } from 'react'
import { useQuery } from '@tanstack/react-query'
import { listarHerramientas } from '../api/catalogoApi'

// Todas las herramientas, activas e inactivas (el catálogo las muestra a
// todas; las inactivas, con su filtro).
export function useHerramientas() {
  return useQuery({ queryKey: ['herramientas'], queryFn: listarHerramientas })
}

// Solo las activas: para elegir con qué operar (movimientos,
// transferencias, indicadores). Misma consulta y misma caché.
export function useHerramientasActivas() {
  return useQuery({
    queryKey: ['herramientas'],
    queryFn: listarHerramientas,
    select: (herramientas) => herramientas.filter((h) => h.activa),
  })
}

// id de herramienta -> si está inactiva, para las pantallas cuyos
// endpoints no traen el estado (antigüedad del stock).
export function useEsInactiva(): (herramientaId: number) => boolean {
  const { data } = useHerramientas()
  return useMemo(() => {
    const inactivas = new Set(data?.filter((h) => !h.activa).map((h) => h.id))
    return (id: number) => inactivas.has(id)
  }, [data])
}
