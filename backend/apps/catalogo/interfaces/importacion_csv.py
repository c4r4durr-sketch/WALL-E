"""
Alta de herramientas desde un CSV (comando importar_herramientas).

Es una interfaz más del caso de uso registrar_herramienta, igual que la
API: acá solo se lee el archivo, se convierten los textos a números y se
busca la foto. Las reglas (formato del código, código único, caja ≥ 1,
costos > 0, proveedor activo, historial de costos) las aplica el caso de
uso, así que una fila del CSV pasa exactamente por las mismas validaciones
que el formulario.

Todo o nada: se revisan todas las filas y, si alguna tiene error, no se
guarda ninguna y se informan todos los errores con su número de fila (el
mismo que muestra Excel: la cabecera es la fila 1).

Formato del archivo (ver docs/plantilla_herramientas.csv):
  - separador ";" (el de Excel en español) o ","; se detecta solo;
  - UTF-8 (con o sin BOM) o la codificación de Excel en Windows (cp1252);
  - decimales con coma o con punto ("85,50" o "85.50");
  - columnas obligatorias: codigo y nombre. Opcionales: modelo,
    unidades_por_caja (1 si se deja vacía), costo_unitario, demanda_anual,
    costo_pedido, costo_almacenamiento_unitario, tiempo_entrega_dias y
    proveedor (el nombre de un proveedor activo).
"""

import csv
import io
import unicodedata
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Optional

from django.core.files.base import ContentFile
from PIL import Image, UnidentifiedImageError

from ..domain.entities import ImagenProducto

COLUMNAS_OBLIGATORIAS = ("codigo", "nombre")
COLUMNAS_ENTERAS = ("unidades_por_caja", "demanda_anual", "tiempo_entrega_dias")
COLUMNAS_DECIMALES = ("costo_unitario", "costo_pedido", "costo_almacenamiento_unitario")
COLUMNAS = COLUMNAS_OBLIGATORIAS + ("modelo",) + COLUMNAS_ENTERAS + COLUMNAS_DECIMALES + ("proveedor",)
EXTENSIONES_DE_IMAGEN = (".jpg", ".jpeg", ".png", ".webp")
FILAS_MAXIMAS = 1000


@dataclass
class FilaLeida:
    numero: int  # como en Excel: la cabecera es la 1
    datos: dict[str, Any]
    proveedor: str = ""
    imagen: Optional[ImagenProducto] = None


@dataclass
class Lectura:
    filas: list[FilaLeida] = field(default_factory=list)
    errores: list[tuple[int, str]] = field(default_factory=list)  # (fila, motivo)


class ArchivoInvalido(Exception):
    pass


def _sin_tildes(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", texto) if unicodedata.category(c) != "Mn")


def _nombre_columna(titulo: str) -> str:
    """'Código ' -> 'codigo'; 'Unidades por caja' -> 'unidades_por_caja'."""
    return "_".join(_sin_tildes(titulo or "").strip().lower().split())


def _decodificar(contenido: bytes) -> str:
    for codificacion in ("utf-8-sig", "cp1252"):
        try:
            return contenido.decode(codificacion)
        except UnicodeDecodeError:
            continue
    raise ArchivoInvalido("No se pudo leer el archivo: guárdalo como CSV UTF-8.")


def _entero(texto: str) -> int:
    limpio = texto.replace(" ", "")
    if not limpio.isdigit():
        raise ValueError("debe ser un número entero, sin decimales")
    return int(limpio)


def _decimal(texto: str) -> Decimal:
    limpio = texto.replace(" ", "")
    if "," in limpio and "." in limpio:
        # El último separador es el decimal: "1.234,50" o "1,234.50".
        if limpio.rfind(",") > limpio.rfind("."):
            limpio = limpio.replace(".", "").replace(",", ".")
        else:
            limpio = limpio.replace(",", "")
    else:
        limpio = limpio.replace(",", ".")
    try:
        valor = Decimal(limpio)
    except InvalidOperation:
        raise ValueError("debe ser un número (por ejemplo 85,50)")
    if not valor.is_finite():
        raise ValueError("debe ser un número (por ejemplo 85,50)")
    if valor != valor.quantize(Decimal("0.01")):
        raise ValueError("admite hasta 2 decimales")
    return valor


def buscar_imagen(carpeta: Path, codigo: str) -> Optional[Path]:
    """La foto se llama como el código de fábrica: MAR-16.jpg, mar-16.png…"""
    buscado = codigo.strip().upper()
    for archivo in sorted(carpeta.iterdir()):
        if archivo.is_file() and archivo.suffix.lower() in EXTENSIONES_DE_IMAGEN and archivo.stem.upper() == buscado:
            return archivo
    return None


def _leer_imagen(archivo: Path) -> ImagenProducto:
    contenido = archivo.read_bytes()
    try:
        with Image.open(io.BytesIO(contenido)) as imagen:
            formato = imagen.format
            imagen.verify()
    except (UnidentifiedImageError, OSError):
        raise ValueError(f"la foto {archivo.name} no es una imagen válida")
    # Las reglas de formato y tamaño las revisa el caso de uso.
    return ImagenProducto(nombre=archivo.name, formato=formato or "", tamano_bytes=len(contenido),
                          contenido=ContentFile(contenido, name=archivo.name))


def leer_csv(contenido: bytes, carpeta_imagenes: Optional[Path] = None) -> Lectura:
    """Lee y convierte todas las filas. Junta los errores de formato (no
    las reglas de negocio, que revisa el caso de uso al registrar)."""
    texto = _decodificar(contenido)
    primera = texto.splitlines()[0] if texto.strip() else ""
    if not primera:
        raise ArchivoInvalido("El archivo está vacío.")
    separador = max((";", ",", "\t"), key=primera.count)
    lector = csv.reader(io.StringIO(texto, newline=""), delimiter=separador)
    cabecera = [_nombre_columna(c) for c in next(lector)]

    desconocidas = [c for c in cabecera if c and c not in COLUMNAS]
    faltan = [c for c in COLUMNAS_OBLIGATORIAS if c not in cabecera]
    repetidas = sorted({c for c in cabecera if c and cabecera.count(c) > 1})
    problemas = []
    if faltan:
        problemas.append(f"faltan las columnas {', '.join(faltan)}")
    if desconocidas:
        problemas.append(f"columnas desconocidas: {', '.join(desconocidas)} (válidas: {', '.join(COLUMNAS)})")
    if repetidas:
        problemas.append(f"columnas repetidas: {', '.join(repetidas)}")
    if problemas:
        raise ArchivoInvalido("La cabecera (fila 1) no es válida: " + "; ".join(problemas) + ".")

    lectura = Lectura()
    codigos: dict[str, int] = {}
    for numero, valores in enumerate(lector, start=2):
        if not any(v.strip() for v in valores):
            continue  # fila vacía (Excel suele dejar algunas al final)
        if len(lectura.filas) + len(lectura.errores) >= FILAS_MAXIMAS:
            raise ArchivoInvalido(f"El archivo tiene más de {FILAS_MAXIMAS} filas: divídelo en partes.")
        if len(valores) > len(cabecera) and any(v.strip() for v in valores[len(cabecera):]):
            lectura.errores.append((numero, "tiene más valores que columnas la cabecera (revisa el separador)"))
            continue
        crudos = {c: (valores[i].strip() if i < len(valores) else "") for i, c in enumerate(cabecera) if c}
        datos: dict[str, Any] = {"codigo": crudos.get("codigo", ""), "nombre": crudos.get("nombre", ""),
                                 "modelo": crudos.get("modelo", "")}
        errores = []
        for columna in COLUMNAS_ENTERAS + COLUMNAS_DECIMALES:
            valor = crudos.get(columna, "")
            if not valor:
                continue
            try:
                datos[columna] = _entero(valor) if columna in COLUMNAS_ENTERAS else _decimal(valor)
            except ValueError as error:
                errores.append(f"{columna} «{valor}» {error}")
        datos.setdefault("unidades_por_caja", 1)

        codigo = datos["codigo"].upper()
        if codigo and codigo in codigos:
            errores.append(f"el código {codigo} ya está en la fila {codigos[codigo]}")
        elif codigo:
            codigos[codigo] = numero

        fila = FilaLeida(numero=numero, datos=datos, proveedor=crudos.get("proveedor", ""))
        if carpeta_imagenes is not None and codigo:
            archivo = buscar_imagen(carpeta_imagenes, codigo)
            if archivo is None:
                errores.append(f"no hay foto {codigo}.jpg (ni .jpeg, .png o .webp) en {carpeta_imagenes}")
            else:
                try:
                    fila.imagen = _leer_imagen(archivo)
                except ValueError as error:
                    errores.append(str(error))
        if errores:
            lectura.errores.extend((numero, e) for e in errores)
        else:
            lectura.filas.append(fila)
    if not lectura.filas and not lectura.errores:
        raise ArchivoInvalido("El archivo no tiene filas de datos debajo de la cabecera.")
    return lectura
