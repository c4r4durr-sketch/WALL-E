"""
Casos de uso de movimientos (HU9): registrar entrada, registrar salida,
registrar ajuste (corrección) y consultar stock por herramienta y sucursal.

Puros: reciben los repositorios como interfaces (movimientos, catálogo y
sucursales) y un Actor con el usuario que opera; no importan Django.

Reglas:
  - la cantidad se registra en UNIDAD o CAJA; si es CAJA se convierte a
    unidades con el unidades_por_caja de la herramienta (reutiliza
    indicadores/domain/formulas.py, no reimplementa la conversión);
  - una SALIDA o un AJUSTE_NEGATIVO nunca deja el stock de la sucursal
    en negativo;
  - los ajustes son solo para Administrador/Supervisor y llevan motivo; el
    Supervisor ajusta solo en su sucursal;
  - el Empleado y el Supervisor solo registran entradas, salidas, ajustes
    e ingresos por lote en su propia sucursal; el Administrador, en
    cualquiera. (Al completar una transferencia el stock se mueve en las
    dos sucursales: ahí la regla es la de transferencias.)
  - no se registran movimientos de una herramienta inactiva (salvo los de
    una transferencia solicitada cuando estaba activa, para poder
    completarla);
  - la sucursal debe existir y estar activa;
  - un ingreso por lote (HU10) registra varias entradas de una sucursal
    juntas: o se guardan todas, o ninguna.
"""

from dataclasses import dataclass
from typing import Optional

from apps.catalogo.domain.repositories import HerramientaRepository
from apps.comun.paginacion import TAMANO_PAGINA, Pagina, normalizar
from apps.comun.reglas import LINEAS_POR_LOTE_MAXIMO, UNIDADES_MAXIMAS_POR_OPERACION
from apps.indicadores.domain.formulas import cajas_a_unidades, unidades_a_cajas
from apps.usuarios.domain.entities import Actor
from apps.usuarios.domain.repositories import SucursalRepository
from apps.usuarios.domain.value_objects import Rol

from ..domain.entities import LineaLote, Movimiento
from ..domain.exceptions import (
    AjusteNoPermitidoError,
    CantidadExcesivaError,
    HerramientaInactivaError,
    HerramientaInexistenteError,
    LoteDemasiadoGrandeError,
    LoteInvalidoError,
    LoteVacioError,
    MotivoObligatorioError,
    StockInsuficienteError,
    SucursalInvalidaError,
    SucursalNoPermitidaError,
)
from ..domain.repositories import MovimientoRepository
from ..domain.stock import resta_stock, stock_desde_totales
from ..domain.value_objects import TipoMovimiento, TipoUnidad


# Tienen sucursal fija: solo operan el stock de la suya.
ROLES_CON_SUCURSAL_FIJA = frozenset({Rol.EMPLEADO, Rol.SUPERVISOR})


def _exigir_su_sucursal(actor: Actor, sucursal_id: int) -> None:
    if Rol(actor.rol) in ROLES_CON_SUCURSAL_FIJA and actor.sucursal_id != sucursal_id:
        raise SucursalNoPermitidaError(sucursal_id)


@dataclass(frozen=True)
class StockEnSucursal:
    herramienta_id: int
    sucursal_id: int
    sucursal_nombre: str
    unidades: int
    cajas_completas: int
    unidades_sueltas: int


def _stock_actual(repo: MovimientoRepository, herramienta_id: int, sucursal_id: int) -> int:
    return stock_desde_totales(repo.unidades_por_tipo(herramienta_id, sucursal_id))


def stock_disponible(repo: MovimientoRepository, herramienta_id: int, sucursal_id: int) -> int:
    """Stock actual en unidades de una herramienta en una sucursal. Público
    para que otros módulos (transferencias) lo consulten sin duplicar el
    cálculo."""
    return _stock_actual(repo, herramienta_id, sucursal_id)


def _registrar(
    tipo: TipoMovimiento,
    movimientos: MovimientoRepository,
    herramientas: HerramientaRepository,
    sucursales: SucursalRepository,
    actor: Actor,
    herramienta_id: int,
    sucursal_id: int,
    tipo_unidad: TipoUnidad,
    cantidad: int,
    motivo: str = "",
    unidades_fijas: Optional[int] = None,
    es_transferencia: bool = False,
    exigir_activa: bool = True,
) -> Movimiento:
    """unidades_fijas: equivalente en unidades ya calculado antes (ej. al
    solicitar una transferencia); si viene, no se recalcula con el tamaño
    de caja actual de la herramienta. es_transferencia: los permisos de
    sucursal ya los revisó el caso de uso de transferencias.
    exigir_activa=False solo para completar una transferencia ya
    solicitada."""
    if cantidad < 1:
        raise ValueError("La cantidad debe ser al menos 1.")

    herramienta = herramientas.obtener_por_id(herramienta_id)
    if herramienta is None:
        raise HerramientaInexistenteError(herramienta_id)
    if exigir_activa and not herramienta.activa:
        raise HerramientaInactivaError(herramienta_id)

    sucursal = sucursales.obtener_por_id(sucursal_id)
    if sucursal is None or not sucursal.activa:
        raise SucursalInvalidaError(sucursal_id)

    if not es_transferencia:
        _exigir_su_sucursal(actor, sucursal_id)

    tipo_unidad = TipoUnidad(tipo_unidad)
    if unidades_fijas is not None:
        unidades = unidades_fijas
    elif tipo_unidad == TipoUnidad.CAJA:
        unidades = cajas_a_unidades(cantidad, herramienta.unidades_por_caja)
    else:
        unidades = cantidad
    if unidades > UNIDADES_MAXIMAS_POR_OPERACION:
        raise CantidadExcesivaError(UNIDADES_MAXIMAS_POR_OPERACION)

    if resta_stock(tipo):
        # Salidas y ajustes negativos pasan por el MISMO bloqueo: se toma
        # ANTES de leer el stock, así si otra operación que resta stock de
        # esta herramienta está en curso, esta espera a que termine y ve el
        # stock ya descontado.
        movimientos.bloquear_stock(herramienta_id)
        disponible = _stock_actual(movimientos, herramienta_id, sucursal_id)
        if unidades > disponible:
            raise StockInsuficienteError(disponible=disponible, solicitado=unidades)

    return movimientos.guardar(
        Movimiento(
            id=None,
            herramienta_id=herramienta_id,
            sucursal_id=sucursal_id,
            tipo_movimiento=tipo,
            tipo_unidad=tipo_unidad,
            cantidad=cantidad,
            cantidad_unidades=unidades,
            usuario_id=actor.usuario_id,
            motivo=motivo,
        )
    )


def registrar_entrada(movimientos, herramientas, sucursales, actor, herramienta_id, sucursal_id, tipo_unidad, cantidad):
    return _registrar(TipoMovimiento.ENTRADA, movimientos, herramientas, sucursales,
                      actor, herramienta_id, sucursal_id, tipo_unidad, cantidad)


def registrar_salida(movimientos, herramientas, sucursales, actor, herramienta_id, sucursal_id, tipo_unidad, cantidad):
    return _registrar(TipoMovimiento.SALIDA, movimientos, herramientas, sucursales,
                      actor, herramienta_id, sucursal_id, tipo_unidad, cantidad)


def registrar_movimientos_de_transferencia(
    movimientos: MovimientoRepository,
    herramientas: HerramientaRepository,
    sucursales: SucursalRepository,
    actor: Actor,
    herramienta_id: int,
    sucursal_origen_id: int,
    sucursal_destino_id: int,
    tipo_unidad: TipoUnidad,
    cantidad: int,
    cantidad_unidades: int,
    referencia: str,
) -> tuple[Movimiento, Movimiento]:
    """Mueve stock entre sucursales (HU12): una TRANSFERENCIA_SALIDA en
    origen (misma validación de stock y mismo bloqueo que una salida) y una
    TRANSFERENCIA_ENTRADA en destino. Quien llama debe envolverlo en UNA
    transacción: o se registran los dos, o ninguno. Funciona aunque la
    herramienta se haya desactivado después de solicitar la transferencia
    (una solicitud nueva ya la rechaza solicitar_transferencia)."""
    salida = _registrar(TipoMovimiento.TRANSFERENCIA_SALIDA, movimientos, herramientas, sucursales,
                        actor, herramienta_id, sucursal_origen_id, tipo_unidad, cantidad,
                        referencia, unidades_fijas=cantidad_unidades, es_transferencia=True,
                        exigir_activa=False)
    entrada = _registrar(TipoMovimiento.TRANSFERENCIA_ENTRADA, movimientos, herramientas, sucursales,
                         actor, herramienta_id, sucursal_destino_id, tipo_unidad, cantidad,
                         referencia, unidades_fijas=cantidad_unidades, es_transferencia=True,
                        exigir_activa=False)
    return salida, entrada


def registrar_lote_de_entradas(
    movimientos: MovimientoRepository,
    herramientas: HerramientaRepository,
    sucursales: SucursalRepository,
    actor: Actor,
    sucursal_id: int,
    lineas: list[LineaLote],
    referencia: str = "",
) -> list[Movimiento]:
    """Ingreso de mercadería por lote (HU10): varias entradas en una misma
    sucursal, por ejemplo todo lo que llegó en un pedido del proveedor.

    Primero se revisan TODAS las líneas y se devuelven todos los errores
    juntos, cada uno en su línea (LoteInvalidoError). Si no hay errores, se
    registra cada línea como una entrada normal (mismas reglas que
    registrar_entrada). Quien llama debe envolverlo en UNA transacción: o se
    guardan todas las entradas, o ninguna."""
    if not lineas:
        raise LoteVacioError()
    if len(lineas) > LINEAS_POR_LOTE_MAXIMO:
        raise LoteDemasiadoGrandeError(LINEAS_POR_LOTE_MAXIMO)

    # Lo que vale para todo el lote se revisa una vez, antes que las líneas.
    sucursal = sucursales.obtener_por_id(sucursal_id)
    if sucursal is None or not sucursal.activa:
        raise SucursalInvalidaError(sucursal_id)
    _exigir_su_sucursal(actor, sucursal_id)

    errores: list[dict[str, str]] = []
    primera_fila: dict[int, int] = {}
    for i, linea in enumerate(lineas):
        error: dict[str, str] = {}
        herramienta = herramientas.obtener_por_id(linea.herramienta_id)
        if herramienta is None:
            error["herramienta"] = "No existe esa herramienta."
        elif not herramienta.activa:
            error["herramienta"] = "Esta herramienta está inactiva: no se le registran movimientos."
        elif linea.herramienta_id in primera_fila:
            # Repetida: seguro es un error de tipeo; que la sume quien carga.
            error["herramienta"] = (
                f"Esta herramienta ya está en la fila {primera_fila[linea.herramienta_id] + 1}: "
                "suma las cantidades en una sola fila."
            )
        else:
            primera_fila[linea.herramienta_id] = i
            if linea.cantidad < 1:
                error["cantidad"] = "La cantidad debe ser al menos 1."
            else:
                unidades = (
                    cajas_a_unidades(linea.cantidad, herramienta.unidades_por_caja)
                    if TipoUnidad(linea.tipo_unidad) == TipoUnidad.CAJA
                    else linea.cantidad
                )
                if unidades > UNIDADES_MAXIMAS_POR_OPERACION:
                    error["cantidad"] = (
                        f"Es demasiado: una línea puede ingresar como máximo "
                        f"{UNIDADES_MAXIMAS_POR_OPERACION:,} unidades.".replace(",", ".")
                    )
        errores.append(error)
    if any(errores):
        raise LoteInvalidoError(errores)

    referencia = (referencia or "").strip()
    motivo = f"Ingreso por lote: {referencia}" if referencia else "Ingreso por lote"
    return [
        _registrar(TipoMovimiento.ENTRADA, movimientos, herramientas, sucursales, actor,
                   linea.herramienta_id, sucursal_id, linea.tipo_unidad, linea.cantidad, motivo)
        for linea in lineas
    ]


ROLES_QUE_AJUSTAN = frozenset({Rol.ADMINISTRADOR, Rol.SUPERVISOR})


def registrar_ajuste(
    movimientos: MovimientoRepository,
    herramientas: HerramientaRepository,
    sucursales: SucursalRepository,
    actor: Actor,
    herramienta_id: int,
    sucursal_id: int,
    positivo: bool,
    tipo_unidad: TipoUnidad,
    cantidad: int,
    motivo: str,
) -> Movimiento:
    """Corrección de stock (los movimientos no se editan: un error se
    arregla con un ajuste nuevo). Solo Administrador/Supervisor, motivo
    obligatorio, y un ajuste negativo tampoco deja el stock en negativo
    (usa el mismo bloqueo y validación que una salida)."""
    if Rol(actor.rol) not in ROLES_QUE_AJUSTAN:
        raise AjusteNoPermitidoError()
    # Corregir el stock de otra sucursal le toca a su Supervisor o al
    # Administrador (igual que las promociones y el cierre diario).
    _exigir_su_sucursal(actor, sucursal_id)
    motivo = (motivo or "").strip()
    if not motivo:
        raise MotivoObligatorioError()
    tipo = TipoMovimiento.AJUSTE_POSITIVO if positivo else TipoMovimiento.AJUSTE_NEGATIVO
    return _registrar(tipo, movimientos, herramientas, sucursales, actor,
                      herramienta_id, sucursal_id, tipo_unidad, cantidad, motivo)


def consultar_stock(
    movimientos: MovimientoRepository,
    herramientas: HerramientaRepository,
    sucursales: SucursalRepository,
    herramienta_id: int,
    sucursal_id: Optional[int] = None,
) -> list[StockEnSucursal]:
    """Stock de una herramienta en una sucursal, o en todas las sucursales
    activas si no se indica ninguna (HU11: ver el stock en ambas)."""
    herramienta = herramientas.obtener_por_id(herramienta_id)
    if herramienta is None:
        raise HerramientaInexistenteError(herramienta_id)

    if sucursal_id is not None:
        sucursal = sucursales.obtener_por_id(sucursal_id)
        if sucursal is None:
            raise SucursalInvalidaError(sucursal_id)
        objetivo = [sucursal]
    else:
        objetivo = [s for s in sucursales.listar() if s.activa]

    resultado = []
    for sucursal in objetivo:
        unidades = _stock_actual(movimientos, herramienta_id, sucursal.id)
        cajas, sueltas = unidades_a_cajas(unidades, herramienta.unidades_por_caja)
        resultado.append(
            StockEnSucursal(
                herramienta_id=herramienta_id,
                sucursal_id=sucursal.id,
                sucursal_nombre=sucursal.nombre,
                unidades=unidades,
                cajas_completas=cajas,
                unidades_sueltas=sueltas,
            )
        )
    return resultado


def historial(
    movimientos: MovimientoRepository,
    actor: Actor,
    herramienta_id: Optional[int] = None,
    sucursal_id: Optional[int] = None,
    pagina: int = 1,
    tamano: int = TAMANO_PAGINA,
) -> Pagina[Movimiento]:
    """Una página del historial (N° 19: antes venía entero y crecía sin
    límite), del más reciente al más antiguo. El Empleado solo ve los movimientos de su sucursal: sin filtro se le
    aplica el de su sucursal, y pedir otra es SucursalNoPermitidaError.
    Administrador y Supervisor ven todas (el Supervisor consulta el stock y
    el historial de las dos para decidir transferencias)."""
    if Rol(actor.rol) == Rol.EMPLEADO:
        if sucursal_id is not None and sucursal_id != actor.sucursal_id:
            raise SucursalNoPermitidaError(sucursal_id)
        sucursal_id = actor.sucursal_id
    pagina, tamano, desde = normalizar(pagina, tamano)
    return Pagina(
        total=movimientos.contar(herramienta_id=herramienta_id, sucursal_id=sucursal_id),
        pagina=pagina,
        tamano=tamano,
        resultados=tuple(movimientos.listar(
            herramienta_id=herramienta_id, sucursal_id=sucursal_id, desde=desde, limite=tamano
        )),
    )


def puede_ver(actor: Actor, movimiento: Movimiento) -> bool:
    return Rol(actor.rol) != Rol.EMPLEADO or movimiento.sucursal_id == actor.sucursal_id
