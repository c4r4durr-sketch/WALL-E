"""
Casos de uso del catálogo de herramientas (HU6): listar, obtener,
registrar, actualizar y eliminar.

Puros: reciben el repositorio como parámetro (la interfaz de
domain/repositories.py, nunca el ORM) y trabajan con la entidad de
dominio. Acá viven las reglas de negocio del catálogo, no en la vista ni
en el modelo:
  - código y nombre obligatorios (sin espacios sobrantes); el código va
    en mayúsculas, solo letras, números y guiones (apps/comun/reglas.py).
    Al editar, el formato del código solo se revisa si cambia: una
    herramienta cargada antes de esta regla se sigue pudiendo editar;
  - el código de caja es único;
  - una caja trae al menos 1 unidad;
  - los datos de EOQ/ROP son opcionales; si vienen, la demanda anual y
    los costos de pedido y de almacenamiento son mayores que 0, y los
    días de entrega, enteros mayores o iguales a 0; la demanda anual llega
    hasta DEMANDA_ANUAL_MAXIMA y los días de entrega hasta
    TIEMPO_ENTREGA_DIAS_MAXIMO (N° 42: más allá, la base respondía 500);
  - eliminación lógica: solo el Administrador desactiva o reactiva una
    herramienta. La inactiva conserva su historial y sigue en reportes y
    auditoría, pero no se opera con ella. El cambio de estado queda en la
    auditoría (signals, como cualquier UPDATE);
  - eliminar de verdad solo se puede si no tiene movimientos ni
    transferencias (el repositorio lo detecta y lanza
    HerramientaEnUsoError); su historial de costos y su foto se borran con
    ella;
  - HU7: el costo unitario es mayor que cero; solo el Administrador lo
    carga o lo cambia; una vez cargado no se puede quitar, solo
    reemplazar; y cada cambio queda en el historial de costos con fecha y
    usuario. La vista ejecuta alta y edición dentro de una transacción:
    la herramienta y su fila de historial se guardan juntas o ninguna;
  - HU8: el proveedor asignado debe existir y estar activo (una
    herramienta que ya tenía un proveedor luego desactivado lo conserva);
  - foto del producto: JPG, PNG o WebP de hasta 5 MB. Que sea obligatoria
    en el alta lo exige el serializer de alta (las herramientas antiguas
    no tienen foto); en la edición se puede reemplazar, nunca quitar.
"""

from dataclasses import fields, replace
from typing import Any, Optional

from apps.comun.reglas import (
    DEMANDA_ANUAL_MAXIMA,
    TIEMPO_ENTREGA_DIAS_MAXIMO,
    UNIDADES_POR_CAJA_MAXIMA,
    error_codigo,
    error_texto,
    normalizar_codigo,
    normalizar_espacios,
)
from apps.proveedores.domain.repositories import ProveedorRepository
from apps.usuarios.domain.entities import Actor
from apps.usuarios.domain.value_objects import Rol

from ..domain.entities import (
    FORMATOS_DE_IMAGEN,
    TAMANO_MAXIMO_IMAGEN,
    CambioCosto,
    Herramienta,
    ImagenProducto,
)
from ..domain.exceptions import (
    CambioDeCostoNoPermitidoError,
    CambioDeEstadoNoPermitidoError,
    CodigoDuplicadoError,
    DatosHerramientaInvalidosError,
    HerramientaNoEncontradaError,
)
from ..domain.repositories import HerramientaRepository, HistorialCostoRepository

# Campos que el usuario puede cargar/editar (id y fechas los pone el
# sistema; el estado se cambia con cambiar_estado_herramienta).
CAMPOS_EDITABLES = {
    f.name for f in fields(Herramienta)
    if f.name not in {"id", "creado_en", "actualizado_en", "proveedor_nombre", "imagen", "activa"}
}
CAMPOS_POSITIVOS = ["demanda_anual", "costo_pedido", "costo_almacenamiento_unitario"]
NOMBRE_LARGO_MAXIMO = 150
MODELO_LARGO_MAXIMO = 100


def _validar(herramienta: Herramienta, anterior: Optional[Herramienta] = None) -> Herramienta:
    """Normaliza textos y verifica las reglas que no dependen de otras
    herramientas. Devuelve la herramienta normalizada. `anterior`: la
    herramienta antes de editarla (None en el alta)."""
    herramienta = replace(
        herramienta,
        codigo=normalizar_codigo(herramienta.codigo),
        nombre=normalizar_espacios(herramienta.nombre),
        modelo=normalizar_espacios(herramienta.modelo),
    )
    errores: dict[str, str] = {}
    codigo_cambia = anterior is None or normalizar_codigo(anterior.codigo) != herramienta.codigo
    if not codigo_cambia:
        # Se reenvió el mismo código: se conserva tal como estaba guardado.
        herramienta = replace(herramienta, codigo=anterior.codigo)
    mensaje = error_codigo(herramienta.codigo) if codigo_cambia else None
    if mensaje:
        errores["codigo"] = mensaje
    mensaje = error_texto(herramienta.nombre, "El nombre", obligatorio=True, maximo=NOMBRE_LARGO_MAXIMO)
    if mensaje:
        errores["nombre"] = mensaje
    mensaje = error_texto(herramienta.modelo, "El modelo", obligatorio=False, maximo=MODELO_LARGO_MAXIMO)
    if mensaje:
        errores["modelo"] = mensaje
    if herramienta.unidades_por_caja < 1:
        errores["unidades_por_caja"] = "Una caja debe traer al menos 1 unidad."
    elif herramienta.unidades_por_caja > UNIDADES_POR_CAJA_MAXIMA:
        errores["unidades_por_caja"] = f"Una caja puede traer como máximo {UNIDADES_POR_CAJA_MAXIMA} unidades."
    for campo in CAMPOS_POSITIVOS:
        valor = getattr(herramienta, campo)
        if valor is not None and valor <= 0:
            errores[campo] = "Debe ser mayor que 0."
    if herramienta.demanda_anual is not None and herramienta.demanda_anual > DEMANDA_ANUAL_MAXIMA:
        errores["demanda_anual"] = f"La demanda anual puede ser como máximo {DEMANDA_ANUAL_MAXIMA:,} unidades.".replace(",", ".")
    if herramienta.tiempo_entrega_dias is not None and herramienta.tiempo_entrega_dias < 0:
        errores["tiempo_entrega_dias"] = "No puede ser negativo."
    elif herramienta.tiempo_entrega_dias is not None and herramienta.tiempo_entrega_dias > TIEMPO_ENTREGA_DIAS_MAXIMO:
        errores["tiempo_entrega_dias"] = f"El tiempo de entrega puede ser como máximo {TIEMPO_ENTREGA_DIAS_MAXIMO} días."
    if herramienta.costo_unitario is not None and herramienta.costo_unitario <= 0:
        errores["costo_unitario"] = "El costo unitario debe ser mayor que cero."
    if errores:
        raise DatosHerramientaInvalidosError(errores)
    return herramienta


def _verificar_cambio_de_costo(actor: Actor, anterior: Optional[Herramienta], nueva: Herramienta) -> bool:
    """Devuelve True si el costo unitario cambia (y el actor puede
    cambiarlo); lanza un error si el cambio no está permitido."""
    costo_anterior = anterior.costo_unitario if anterior else None
    if nueva.costo_unitario == costo_anterior:
        return False
    if costo_anterior is not None and nueva.costo_unitario is None:
        raise DatosHerramientaInvalidosError(
            {"costo_unitario": "El costo unitario no se puede quitar; ingresa el valor nuevo."}
        )
    if Rol(actor.rol) != Rol.ADMINISTRADOR:
        raise CambioDeCostoNoPermitidoError()
    return True


def _verificar_proveedor(
    proveedores: ProveedorRepository, anterior: Optional[Herramienta], nueva: Herramienta
) -> None:
    if nueva.proveedor_id is None or (anterior and anterior.proveedor_id == nueva.proveedor_id):
        return
    proveedor = proveedores.obtener_por_id(nueva.proveedor_id)
    if proveedor is None or not proveedor.activo:
        raise DatosHerramientaInvalidosError({"proveedor": "El proveedor no existe o está inactivo."})


def _validar_imagen(imagen: Optional[ImagenProducto]) -> None:
    if imagen is None:
        return
    if imagen.formato not in FORMATOS_DE_IMAGEN:
        aceptados = ", ".join(FORMATOS_DE_IMAGEN.values())
        raise DatosHerramientaInvalidosError({"imagen": f"La foto debe ser {aceptados}."})
    # El tamaño se revisa con el archivo ya recibido entero: cortar la
    # subida antes le toca al servidor web del despliegue (nginx:
    # client_max_body_size). Ver «Despliegue» en el README (N° 35).
    if imagen.tamano_bytes > TAMANO_MAXIMO_IMAGEN:
        maximo_mb = TAMANO_MAXIMO_IMAGEN // (1024 * 1024)
        raise DatosHerramientaInvalidosError({"imagen": f"La foto no puede pesar más de {maximo_mb} MB."})


def _registrar_cambio_de_costo(
    historial: HistorialCostoRepository, actor: Actor, anterior: Optional[Herramienta], guardada: Herramienta
) -> None:
    historial.registrar(CambioCosto(
        id=None,
        herramienta_id=guardada.id,
        costo_anterior=anterior.costo_unitario if anterior else None,
        costo_nuevo=guardada.costo_unitario,
        usuario_id=actor.usuario_id,
    ))


def _verificar_codigo_unico(repo: HerramientaRepository, herramienta: Herramienta) -> None:
    existente = repo.obtener_por_codigo(herramienta.codigo)
    if existente is not None and existente.id != herramienta.id:
        raise CodigoDuplicadoError(herramienta.codigo)


def listar_herramientas(repo: HerramientaRepository, solo_activas: bool = False) -> list[Herramienta]:
    return repo.listar(solo_activas=solo_activas)


def obtener_herramienta(repo: HerramientaRepository, herramienta_id: int) -> Herramienta:
    herramienta = repo.obtener_por_id(herramienta_id)
    if herramienta is None:
        raise HerramientaNoEncontradaError(herramienta_id)
    return herramienta


def registrar_herramienta(
    repo: HerramientaRepository,
    datos: dict[str, Any],
    *,
    actor: Actor,
    historial: HistorialCostoRepository,
    proveedores: ProveedorRepository,
    imagen: Optional[ImagenProducto] = None,
) -> Herramienta:
    nueva = Herramienta(
        id=None,
        **{campo: valor for campo, valor in datos.items() if campo in CAMPOS_EDITABLES},
    )
    nueva = _validar(nueva)
    _validar_imagen(imagen)
    _verificar_codigo_unico(repo, nueva)
    _verificar_proveedor(proveedores, None, nueva)
    cambia_costo = _verificar_cambio_de_costo(actor, None, nueva)
    guardada = repo.guardar(nueva, imagen)
    if cambia_costo:
        _registrar_cambio_de_costo(historial, actor, None, guardada)
    return guardada


def actualizar_herramienta(
    repo: HerramientaRepository,
    herramienta_id: int,
    cambios: dict[str, Any],
    *,
    actor: Actor,
    historial: HistorialCostoRepository,
    proveedores: ProveedorRepository,
    imagen: Optional[ImagenProducto] = None,
) -> Herramienta:
    """Aplica solo los campos recibidos (sirve para PUT y PATCH) y valida
    el estado final de la herramienta, no solo lo que cambió. Con
    `imagen`, además reemplaza la foto."""
    actual = obtener_herramienta(repo, herramienta_id)
    actualizada = replace(
        actual, **{campo: valor for campo, valor in cambios.items() if campo in CAMPOS_EDITABLES}
    )
    actualizada = _validar(actualizada, anterior=actual)
    _validar_imagen(imagen)
    _verificar_codigo_unico(repo, actualizada)
    _verificar_proveedor(proveedores, actual, actualizada)
    cambia_costo = _verificar_cambio_de_costo(actor, actual, actualizada)
    guardada = repo.guardar(actualizada, imagen)
    if cambia_costo:
        _registrar_cambio_de_costo(historial, actor, actual, guardada)
    return guardada


def herramientas_sin_foto(repo: HerramientaRepository) -> list[Herramienta]:
    """Las herramientas cargadas antes de que la foto fuera obligatoria."""
    return [h for h in repo.listar() if not h.imagen]


def asignar_foto(repo: HerramientaRepository, herramienta_id: int, imagen: ImagenProducto) -> Herramienta:
    """Solo la foto, sin tocar los demás datos (comando cargar_fotos_demo)."""
    herramienta = obtener_herramienta(repo, herramienta_id)
    _validar_imagen(imagen)
    return repo.guardar(herramienta, imagen)


def historial_de_costos(
    repo: HerramientaRepository, historial: HistorialCostoRepository, herramienta_id: int
) -> list[CambioCosto]:
    obtener_herramienta(repo, herramienta_id)
    return historial.listar_por_herramienta(herramienta_id)


def cambiar_estado_herramienta(
    repo: HerramientaRepository, herramienta_id: int, activa: bool, *, actor: Actor
) -> Herramienta:
    """Desactiva (activa=False) o reactiva una herramienta. Solo el
    Administrador. Si ya estaba en ese estado no cambia nada."""
    if Rol(actor.rol) != Rol.ADMINISTRADOR:
        raise CambioDeEstadoNoPermitidoError()
    herramienta = obtener_herramienta(repo, herramienta_id)
    if herramienta.activa == activa:
        return herramienta
    return repo.guardar(replace(herramienta, activa=activa))


def eliminar_herramienta(repo: HerramientaRepository, herramienta_id: int) -> None:
    obtener_herramienta(repo, herramienta_id)
    repo.eliminar(herramienta_id)
