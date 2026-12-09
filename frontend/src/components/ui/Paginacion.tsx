import { ChevronLeft, ChevronRight } from 'lucide-react'
import { Button } from './Button'
import { cx } from './cx'

// "Página 2 de 5 · 230 registros" con Anterior/Siguiente. No se muestra si
// todo entra en una página.
interface Props {
  pagina: { pagina: number; paginas: number; total: number }
  onIr: (pagina: number) => void
  cargando?: boolean
  singular?: string
  plural?: string
  siempre?: boolean
  className?: string
}

export function Paginacion({ pagina, onIr, cargando = false, singular = 'registro', plural = 'registros', siempre = false, className }: Props) {
  if (pagina.total === 0 || (!siempre && pagina.paginas <= 1)) return null
  return (
    <div className={cx('flex items-center justify-between text-[13px] font-medium text-muted', className)}>
      <span className="tabular-nums">
        Página {pagina.pagina} de {pagina.paginas} · {pagina.total.toLocaleString('es')} {pagina.total === 1 ? singular : plural}
      </span>
      <div className="flex gap-2">
        <Button tamano="sm" icono={<ChevronLeft size={16} aria-hidden />} disabled={pagina.pagina <= 1 || cargando} onClick={() => onIr(pagina.pagina - 1)}>
          Anterior
        </Button>
        <Button tamano="sm" disabled={pagina.pagina >= pagina.paginas || cargando} onClick={() => onIr(pagina.pagina + 1)}>
          Siguiente
          <ChevronRight size={16} aria-hidden />
        </Button>
      </div>
    </div>
  )
}
