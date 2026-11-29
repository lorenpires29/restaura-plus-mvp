"""Guarda o usuário da requisição para que o histórico de alterações saiba quem alterou."""
import threading

_local = threading.local()


def usuario_atual():
    usuario = getattr(_local, "usuario", None)
    if usuario is not None and getattr(usuario, "is_authenticated", False):
        return usuario
    return None


class UsuarioAtualMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        _local.usuario = getattr(request, "user", None)
        try:
            return self.get_response(request)
        finally:
            _local.usuario = None
