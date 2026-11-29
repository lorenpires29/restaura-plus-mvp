"""Controle de acesso por perfil.

Toda consulta das views passa por estas funções, que recortam os dados conforme
o perfil. O recorte é feito no servidor: o que o usuário não pode ver não chega
ao template.
"""
from functools import wraps

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import PermissionDenied
from django.db.models import Q

from .models import Perfil


# ---------------------------------------------------------------------------
# Decorador e mixin de perfil
# ---------------------------------------------------------------------------

def perfil_requerido(*perfis):
    """Restringe a view aos perfis informados (administrador sempre passa)."""

    def decorador(view):
        @wraps(view)
        def interna(request, *args, **kwargs):
            usuario = request.user
            if not usuario.is_authenticated:
                from django.contrib.auth.views import redirect_to_login

                return redirect_to_login(request.get_full_path())
            if usuario.e_admin or usuario.perfil in perfis:
                return view(request, *args, **kwargs)
            raise PermissionDenied("Seu perfil não tem acesso a esta área.")

        return interna

    return decorador


class PerfilMixin(LoginRequiredMixin):
    perfis_permitidos = ()  # vazio = qualquer usuário autenticado

    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return self.handle_no_permission()
        if self.perfis_permitidos and not (request.user.e_admin or request.user.perfil in self.perfis_permitidos):
            raise PermissionDenied("Seu perfil não tem acesso a esta área.")
        return super().dispatch(request, *args, **kwargs)


# ---------------------------------------------------------------------------
# Recortes de dados
# ---------------------------------------------------------------------------

def propriedades_visiveis(usuario):
    from apps.propriedades.models import Propriedade

    qs = Propriedade.objects.select_related("agricultor", "agricultor__usuario")
    if usuario.e_admin:
        return qs
    if usuario.e_agricultor:
        return qs.filter(agricultor__usuario=usuario)
    if usuario.e_tecnico:
        return qs.filter(tecnicos=usuario).distinct()
    if usuario.e_investidor:
        return qs.filter(
            Q(projetos__publicado=True) | Q(projetos__aportes__instituicao=usuario.instituicao_id)
        ).distinct()
    return qs.none()


def projetos_visiveis(usuario):
    from apps.financiamento.models import ProjetoRestauracao

    qs = ProjetoRestauracao.objects.all()
    if usuario.e_admin:
        return qs
    if usuario.e_agricultor:
        return qs.filter(propriedades__agricultor__usuario=usuario).distinct()
    if usuario.e_tecnico:
        return qs.filter(propriedades__tecnicos=usuario).distinct()
    if usuario.e_investidor:
        return qs.filter(Q(publicado=True) | Q(aportes__instituicao=usuario.instituicao_id)).distinct()
    return qs.none()


def aportes_visiveis(usuario):
    from apps.financiamento.models import Aporte

    qs = Aporte.objects.select_related("instituicao", "projeto", "propriedade")
    if usuario.e_admin:
        return qs
    if usuario.e_investidor:
        return qs.filter(instituicao=usuario.instituicao_id)
    if usuario.e_agricultor:
        return qs.filter(projeto__propriedades__agricultor__usuario=usuario).distinct()
    if usuario.e_tecnico:
        return qs.filter(projeto__propriedades__tecnicos=usuario).distinct()
    return qs.none()


def projetos_carbono_visiveis(usuario):
    from apps.mercado.models import ProjetoCarbono

    qs = ProjetoCarbono.objects.select_related("padrao", "metodologia")
    if usuario.e_admin:
        return qs
    if usuario.e_agricultor:
        return qs.filter(propriedades__agricultor__usuario=usuario).distinct()
    if usuario.e_tecnico:
        return qs.filter(propriedades__tecnicos=usuario).distinct()
    if usuario.e_investidor:
        return qs.filter(
            Q(projeto_restauracao__publicado=True) | Q(projeto_restauracao__aportes__instituicao=usuario.instituicao_id)
        ).distinct()
    return qs.none()


def documentos_visiveis(usuario, qs):
    """Documentos confidenciais (fundiários, contratos, dados pessoais) só para quem é parte."""
    if usuario.e_admin:
        return qs
    if usuario.e_investidor:
        return qs.filter(confidencial=False)
    return qs


# ---------------------------------------------------------------------------
# Regras pontuais
# ---------------------------------------------------------------------------

def pode_ver_dados_pessoais(usuario, agricultor):
    """CPF/CNPJ, contato e endereço: administrador ou o próprio agricultor."""
    if usuario.e_admin:
        return True
    return usuario.e_agricultor and agricultor.usuario_id == usuario.pk


def pode_editar_propriedade(usuario, propriedade):
    if usuario.e_admin:
        return True
    if usuario.e_agricultor:
        return propriedade.agricultor.usuario_id == usuario.pk
    if usuario.e_tecnico:
        return propriedade.tecnicos.filter(pk=usuario.pk).exists()
    return False


def pode_registrar_campo(usuario, propriedade):
    """Plantios, atividades, fotos: agricultor dono, técnico atribuído ou admin."""
    return pode_editar_propriedade(usuario, propriedade)


def pode_registrar_tecnico(usuario, propriedade):
    """Vistorias, inventários, ocorrências, diagnóstico: técnico atribuído ou admin."""
    if usuario.e_admin:
        return True
    return usuario.e_tecnico and propriedade.tecnicos.filter(pk=usuario.pk).exists()


def exigir(condicao, mensagem="Você não tem permissão para esta ação."):
    if not condicao:
        raise PermissionDenied(mensagem)


def obter_ou_negar(qs, **filtros):
    """Busca o objeto dentro do recorte permitido; fora dele responde 404 (não revela existência)."""
    from django.shortcuts import get_object_or_404

    return get_object_or_404(qs, **filtros)


def avisar_sem_permissao(request):
    messages.error(request, "Você não tem permissão para esta ação.")


__all__ = [
    "Perfil",
    "perfil_requerido",
    "PerfilMixin",
    "propriedades_visiveis",
    "projetos_visiveis",
    "aportes_visiveis",
    "projetos_carbono_visiveis",
    "documentos_visiveis",
    "pode_ver_dados_pessoais",
    "pode_editar_propriedade",
    "pode_registrar_campo",
    "pode_registrar_tecnico",
    "exigir",
    "obter_ou_negar",
]
