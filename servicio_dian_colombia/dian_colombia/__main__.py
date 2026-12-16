"""CLI del servicio independiente DIAN Colombia: py -m dian_colombia."""

from __future__ import annotations

import argparse
import os
import sys
from collections.abc import Sequence

from dian_colombia.configuracion import ConfiguracionServicioDian
from dian_colombia.servidor import crear_servidor_dian
from dian_colombia.telemetria import configurar_logging, obtener_logger

LOG = obtener_logger(__name__)


def main(argv: Sequence[str] | None = None) -> int:
    """Inicia el servidor HTTP REST del servicio independiente DIAN Colombia.

    Args:
        argv: Lista opcional de argumentos CLI; si es None lee ``sys.argv``.

    Returns:
        Codigo de salida del proceso (0 si finaliza limpiamente).
    """
    opciones_defecto = ConfiguracionServicioDian().obtener_opciones_servidor()
    configurar_logging(nivel=opciones_defecto.log_level, formato=opciones_defecto.log_format)

    parser = argparse.ArgumentParser(
        description="Servicio independiente de Facturacion Electronica DIAN Colombia",
    )
    parser.add_argument(
        "--host",
        default=opciones_defecto.api_host,
        help="Interfaz de escucha (por defecto 127.0.0.1)",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=opciones_defecto.api_puerto,
        help="Puerto TCP local (por defecto 8787)",
    )
    parser.add_argument(
        "--datos",
        default=opciones_defecto.carpeta_datos,
        help="Carpeta autonoma para SQLite, XML y configuracion DIAN",
    )
    argumentos = parser.parse_args(list(argv) if argv is not None else None)

    servidor = crear_servidor_dian(
        carpeta_datos=argumentos.datos,
        host=argumentos.host,
        puerto=argumentos.port,
    )
    host_real, puerto_real = servidor.server_address[:2]
    LOG.info(
        "servicio_dian_iniciado",
        url=f"http://{host_real!s}:{puerto_real}",
        carpeta_datos=os.path.abspath(argumentos.datos),
        openapi=f"http://{host_real!s}:{puerto_real}/openapi.json",
    )
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        LOG.info("servicio_dian_detenido")
    finally:
        servidor.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
