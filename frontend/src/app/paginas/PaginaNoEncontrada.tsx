import { Link, useLocation } from 'react-router-dom'
import { Compass, LayoutDashboard } from 'lucide-react'
import { Card, EmptyState, PageHeader, clasesBoton } from '../../components/ui'

// 404: cualquier ruta que no existe, dentro del marco con la barra lateral
// (las rutas sin sesión ya las manda ProtectedRoute al login).
export function PaginaNoEncontrada() {
  const { pathname } = useLocation()
  return (
    <>
      <PageHeader migas={['Error 404']} titulo="Página no encontrada" />
      <Card sinPadding>
        <EmptyState
          icono={Compass}
          titulo="Esta página no existe"
          ayuda={
            <>
              No hay ninguna pantalla en <span className="font-mono text-ink">{pathname}</span>. Revisa la
              dirección o usa el menú de la izquierda.
            </>
          }
          accion={
            <Link to="/" className={clasesBoton({ variante: 'primary' })}>
              <LayoutDashboard size={16} aria-hidden />
              Volver al Panel
            </Link>
          }
        />
      </Card>
    </>
  )
}
