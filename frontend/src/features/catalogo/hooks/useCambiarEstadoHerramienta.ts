import { useMutation, useQueryClient } from '@tanstack/react-query'
import { cambiarEstadoHerramienta } from '../api/catalogoApi'

export function useCambiarEstadoHerramienta() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: cambiarEstadoHerramienta,
    // Una herramienta inactiva sale del panel, la reposición y los
    // productos para pedir: se refrescan también.
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['herramientas'] })
      void queryClient.invalidateQueries({ queryKey: ['panel'] })
      void queryClient.invalidateQueries({ queryKey: ['indicadores'] })
    },
  })
}
