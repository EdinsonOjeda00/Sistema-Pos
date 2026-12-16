"""Excepciones propias del complemento de Facturacion Electronica DIAN Colombia."""

from __future__ import annotations


class ErrorDian(Exception):
    """Base de errores normativos y operativos del servicio DIAN.

    Attributes:
        mensaje: Descripcion principal del error para el usuario o API.
        detalle: Informacion tecnica complementaria opcional.
    """

    def __init__(self, mensaje: str, detalle: str = "") -> None:
        """Inicializa la excepcion con mensaje y detalle opcional.

        Args:
            mensaje: Descripcion principal del error.
            detalle: Detalle tecnico o contexto adicional.
        """
        super().__init__(mensaje)
        self.mensaje = mensaje
        self.detalle = detalle

    def texto(self) -> str:
        """Devuelve el mensaje combinado con el detalle si existe.

        Returns:
            Texto formateado del error.
        """
        if not self.detalle:
            return self.mensaje
        return f"{self.mensaje}\n{self.detalle}"


class ErrorValidacionDian(ErrorDian):
    """Dato tributario ausente, mal formado o contrario al Anexo Tecnico DIAN."""


class ErrorEstadoDian(ErrorDian):
    """Transicion de estado o modalidad no permitida por reglas legales."""


class ErrorDuplicadoDian(ErrorDian):
    """Intento de emitir un documento o consecutivo tributario duplicado."""


class ErrorNoEncontradoDian(ErrorDian):
    """Registro o documento electronico inexistente."""
