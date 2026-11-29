"""Registro de histórico das alterações importantes e envio de notificações."""
from django.db.models.signals import post_delete, post_save

from .middleware import usuario_atual
from .models import HistoricoAlteracao, Notificacao, Perfil, Usuario


def registrar(obj, acao, detalhes="", usuario=None):
    HistoricoAlteracao.objects.create(
        usuario=usuario or usuario_atual(),
        acao=acao,
        modelo=obj._meta.verbose_name,
        objeto_id=str(obj.pk),
        objeto_repr=str(obj)[:200],
        detalhes=detalhes,
    )


def notificar(usuarios, titulo, texto="", link=""):
    vistos = set()
    for usuario in usuarios:
        if usuario is None or usuario.pk in vistos:
            continue
        vistos.add(usuario.pk)
        Notificacao.objects.create(usuario=usuario, titulo=titulo[:160], texto=texto[:300], link=link)


def administradores():
    return Usuario.objects.filter(perfil=Perfil.ADMIN, is_active=True)


def _ao_salvar(sender, instance, created, raw=False, **kwargs):
    if raw:
        return
    if created:
        if getattr(instance, "criado_por_id", "ausente") is None:
            usuario = usuario_atual()
            if usuario:
                type(instance).objects.filter(pk=instance.pk).update(criado_por=usuario)
        registrar(instance, HistoricoAlteracao.Acao.CRIACAO)
    else:
        registrar(instance, HistoricoAlteracao.Acao.ALTERACAO)


def _ao_excluir(sender, instance, **kwargs):
    registrar(instance, HistoricoAlteracao.Acao.EXCLUSAO)


def rastrear(*modelos):
    """Liga o histórico automático para os modelos informados."""
    for modelo in modelos:
        post_save.connect(_ao_salvar, sender=modelo, dispatch_uid=f"hist-save-{modelo._meta.label}")
        post_delete.connect(_ao_excluir, sender=modelo, dispatch_uid=f"hist-del-{modelo._meta.label}")
