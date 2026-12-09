from django.db import transaction
from drf_spectacular.utils import extend_schema
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.catalogo.infrastructure.repositories import HerramientaRepositoryDjango
from apps.usuarios.domain.entities import Actor
from apps.usuarios.infrastructure.repositories import SucursalRepositoryDjango

from ...domain.exceptions import (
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
from ...domain.entities import LineaLote
from ...domain.value_objects import TipoMovimiento
from ...infrastructure.repositories import MovimientoRepositoryDjango
from ...use_cases import registrar_movimiento as casos
from .serializers import (
    FiltroMovimientosSerializer,
    FiltroStockSerializer,
    MovimientoSerializer,
    PaginaMovimientosSerializer,
    RegistrarAjusteSerializer,
    RegistrarLoteSerializer,
    RegistrarMovimientoSerializer,
    StockEnSucursalSerializer,
    mensaje_cantidad_excesiva,
)


class MovimientoViewSet(viewsets.ViewSet):
    """
    Movimientos de inventario (HU9): registrar entradas/salidas, historial y
    stock. La vista no tiene lógica de negocio: valida la forma del request,
    invoca el use_case y traduce las excepciones de dominio a HTTP.

    Permisos: todo usuario autenticado (incluido el Empleado, es su trabajo
    diario en el mostrador) consulta y registra entradas/salidas; los
    ajustes (POST ajustes/) solo Administrador/Supervisor. NO hay editar ni borrar
    para nadie (PUT/PATCH/DELETE -> 405): un movimiento es un registro
    auditable; un error se corrige con un movimiento nuevo.
    """

    permission_classes = [IsAuthenticated]
    serializer_class = MovimientoSerializer  # para Swagger (drf-spectacular)
    lookup_value_regex = r"\d+"

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.movimientos = MovimientoRepositoryDjango()
        self.herramientas = HerramientaRepositoryDjango()
        self.sucursales = SucursalRepositoryDjango()

    @extend_schema(parameters=[FiltroMovimientosSerializer], responses=PaginaMovimientosSerializer)
    def list(self, request):
        """Historial, del más reciente al más antiguo, paginado
        ({total, pagina, paginas, tamano, resultados}). Filtros opcionales:
        ?herramienta=<id>&sucursal=<id>&pagina=<n>&tamano=<hasta 100>."""
        filtro = FiltroMovimientosSerializer(data=request.query_params)
        filtro.is_valid(raise_exception=True)
        try:
            movimientos = casos.historial(
                self.movimientos,
                self._actor(request),
                herramienta_id=filtro.validated_data.get("herramienta"),
                sucursal_id=filtro.validated_data.get("sucursal"),
                pagina=filtro.validated_data["pagina"],
                tamano=filtro.validated_data["tamano"],
            )
        except SucursalNoPermitidaError:
            raise PermissionDenied("Solo puedes ver los movimientos de tu sucursal.")
        return Response(PaginaMovimientosSerializer(movimientos).data)

    def retrieve(self, request, pk=None):
        movimiento = self.movimientos.obtener_por_id(int(pk))
        # Un movimiento de otra sucursal, para el Empleado, es como si no existiera.
        if movimiento is None or not casos.puede_ver(self._actor(request), movimiento):
            raise NotFound("No existe ese movimiento.")
        return Response(MovimientoSerializer(movimiento).data)

    @staticmethod
    def _actor(request) -> Actor:
        usuario = request.user
        return Actor(usuario_id=usuario.id, rol=usuario.rol, sucursal_id=usuario.sucursal_id)

    def _registrar(self, registrar, operacion: str, *args):
        """Corre un use_case de registro dentro de una transacción y traduce
        sus errores de negocio a HTTP. `operacion` ("la salida", "el
        ajuste") solo personaliza el mensaje de stock insuficiente."""
        try:
            # atomic: el bloqueo de stock (salidas y ajustes negativos) dura
            # hasta que el movimiento queda guardado
            # (ver MovimientoRepository.bloquear_stock).
            with transaction.atomic():
                movimiento = registrar(self.movimientos, self.herramientas, self.sucursales, *args)
        except HerramientaInexistenteError:
            raise ValidationError({"herramienta": ["No existe esa herramienta."]})
        except HerramientaInactivaError:
            raise ValidationError({"herramienta": ["La herramienta está inactiva: no se registran movimientos con ella."]})
        except SucursalInvalidaError:
            raise ValidationError({"sucursal": ["La sucursal no existe o está inactiva."]})
        except SucursalNoPermitidaError:
            raise PermissionDenied("Solo puedes registrar movimientos en tu sucursal.")
        except AjusteNoPermitidoError:
            raise PermissionDenied("Solo un Administrador o Supervisor puede registrar ajustes de stock.")
        except MotivoObligatorioError:
            raise ValidationError({"motivo": ["Indica el motivo del ajuste."]})
        except CantidadExcesivaError as error:
            raise ValidationError({"cantidad": [mensaje_cantidad_excesiva(error.maximo)]})
        except StockInsuficienteError as error:
            raise ValidationError({
                "cantidad": [
                    f"Stock insuficiente: hay {error.disponible} unidades disponibles en esta "
                    f"sucursal y {operacion} pide {error.solicitado}."
                ]
            })
        return Response(MovimientoSerializer(movimiento).data, status=status.HTTP_201_CREATED)

    @extend_schema(request=RegistrarMovimientoSerializer, responses={201: MovimientoSerializer})
    def create(self, request):
        entrada = RegistrarMovimientoSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        datos = entrada.validated_data
        es_salida = datos["tipo_movimiento"] == TipoMovimiento.SALIDA.value
        return self._registrar(
            casos.registrar_salida if es_salida else casos.registrar_entrada,
            "la salida",
            self._actor(request), datos["herramienta"], datos["sucursal"],
            datos["tipo_unidad"], datos["cantidad"],
        )

    @extend_schema(request=RegistrarAjusteSerializer, responses={201: MovimientoSerializer})
    @action(detail=False, methods=["post"])
    def ajustes(self, request):
        """POST /api/movimientos/ajustes/ — corrección de stock con motivo
        obligatorio. Solo Administrador/Supervisor (Empleado -> 403)."""
        entrada = RegistrarAjusteSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        datos = entrada.validated_data
        return self._registrar(
            casos.registrar_ajuste,
            "el ajuste",
            self._actor(request), datos["herramienta"], datos["sucursal"],
            datos["sentido"] == "POSITIVO", datos["tipo_unidad"], datos["cantidad"], datos["motivo"],
        )

    @extend_schema(request=RegistrarLoteSerializer, responses={201: MovimientoSerializer(many=True)})
    @action(detail=False, methods=["post"])
    def lote(self, request):
        """POST /api/movimientos/lote/ — ingreso de mercadería por lote
        (HU10): varias entradas de una sucursal en UNA transacción. Si una
        línea tiene error, no se guarda ninguna y el error vuelve en su
        posición de `lineas`. Mismos permisos que una entrada."""
        entrada = RegistrarLoteSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        datos = entrada.validated_data
        lineas = [
            LineaLote(herramienta_id=l["herramienta"], tipo_unidad=l["tipo_unidad"], cantidad=l["cantidad"])
            for l in datos["lineas"]
        ]
        try:
            with transaction.atomic():
                registrados = casos.registrar_lote_de_entradas(
                    self.movimientos, self.herramientas, self.sucursales, self._actor(request),
                    datos["sucursal"], lineas, datos["referencia"],
                )
        except LoteInvalidoError as error:
            raise ValidationError({"lineas": [{campo: [m] for campo, m in e.items()} for e in error.errores]})
        except LoteVacioError:
            raise ValidationError({"lineas": ["Agrega al menos una línea."]})
        except LoteDemasiadoGrandeError as error:
            raise ValidationError({"lineas": [f"Un lote puede tener como máximo {error.maximo} líneas."]})
        except SucursalInvalidaError:
            raise ValidationError({"sucursal": ["La sucursal no existe o está inactiva."]})
        except SucursalNoPermitidaError:
            raise PermissionDenied("Solo puedes registrar movimientos en tu sucursal.")
        except (HerramientaInexistenteError, CantidadExcesivaError):
            # Ya revisado línea por línea; solo pasaría si el catálogo cambió
            # entre la revisión y el registro.
            raise ValidationError({"lineas": ["El catálogo cambió mientras se registraba. Revisa y vuelve a intentar."]})
        return Response(MovimientoSerializer(registrados, many=True).data, status=status.HTTP_201_CREATED)

    @extend_schema(parameters=[FiltroStockSerializer], responses=StockEnSucursalSerializer(many=True))
    @action(detail=False, methods=["get"])
    def stock(self, request):
        """GET /api/movimientos/stock/?herramienta=<id>[&sucursal=<id>]
        Stock en unidades (y en cajas completas + sueltas) por sucursal."""
        filtro = FiltroStockSerializer(data=request.query_params)
        filtro.is_valid(raise_exception=True)
        try:
            stock = casos.consultar_stock(
                self.movimientos, self.herramientas, self.sucursales,
                herramienta_id=filtro.validated_data["herramienta"],
                sucursal_id=filtro.validated_data.get("sucursal"),
            )
        except HerramientaInexistenteError:
            raise NotFound("No existe esa herramienta.")
        except SucursalInvalidaError:
            raise NotFound("No existe esa sucursal.")
        return Response(StockEnSucursalSerializer(stock, many=True).data)
