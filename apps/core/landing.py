from django.contrib import messages
from django.db.models import Q
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.views.decorators.http import require_GET, require_POST

from .forms import ContatoInteresseForm
from .models import AcessoDemonstrativo, ContatoInteresse, Notificacao, Perfil, Usuario


def pagina_inicial(request):
    """Apresentação pública e contador de logins da conta demo do agricultor."""
    if request.user.is_authenticated:
        return redirect("core:inicio")
    return render(request, "publico/landing.html", {
        "total_acessos": AcessoDemonstrativo.objects.count(),
        "total_interesses": ContatoInteresse.objects.count(),
        "form_contato": ContatoInteresseForm(),
    })


@require_GET
def metricas_publicas(request):
    """Entrega o total atualizado de logins demonstrativos do agricultor."""
    response = JsonResponse({"total_acessos": AcessoDemonstrativo.objects.count()})
    response["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    return response


@require_POST
def enviar_contato(request):
    """Salva o contato e avisa administradores dentro da própria plataforma."""
    form = ContatoInteresseForm(request.POST)
    if form.is_valid():
        contato = form.save()
        administradores = Usuario.objects.filter(is_active=True).filter(
            Q(is_superuser=True) | Q(perfil=Perfil.ADMIN)
        ).distinct()
        Notificacao.objects.bulk_create([
            Notificacao(
                usuario=administrador,
                titulo="Novo contato pela landing page",
                texto=f"{contato.nome} · {contato.get_interesse_display()} · {contato.email}",
                link="/gestao/contatos/",
            )
            for administrador in administradores
        ])
        messages.success(request, "Recebemos seu contato! Nossa equipe retornará em breve.")
        return redirect("/#contato")
    messages.error(request, "Não foi possível enviar. Confira os campos e tente novamente.")
    return render(request, "publico/landing.html", {
        "form_contato": form,
        "total_acessos": AcessoDemonstrativo.objects.count(),
        "total_interesses": ContatoInteresse.objects.count(),
    }, status=400)
