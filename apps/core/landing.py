from django.contrib import messages
from django.db.models import Q
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from .forms import ContatoInteresseForm
from .models import ContatoInteresse, Notificacao, Perfil, Usuario, VisitaLanding


def pagina_inicial(request):
    """Apresentação pública e contador de acessos da Restaura+."""
    if request.user.is_authenticated:
        return redirect("core:inicio")
    VisitaLanding.objects.create()
    return render(request, "publico/landing.html", {
        "total_acessos": VisitaLanding.objects.count(),
        "total_interesses": ContatoInteresse.objects.count(),
        "form_contato": ContatoInteresseForm(),
    })


@require_POST
def enviar_contato(request):
    """Salva o contato e notifica os administradores da plataforma."""
    form = ContatoInteresseForm(request.POST)
    if form.is_valid():
        contato = form.save()
        link_admin = reverse("admin:core_contatointeresse_change", args=[contato.pk])
        administradores = Usuario.objects.filter(is_active=True).filter(
            Q(is_superuser=True) | Q(perfil=Perfil.ADMIN)
        ).distinct()

        Notificacao.objects.bulk_create([
            Notificacao(
                usuario=administrador,
                titulo="Novo contato pela landing page",
                texto=f"{contato.nome} · {contato.get_interesse_display()} · {contato.email}",
                link=link_admin,
            )
            for administrador in administradores
        ])

        messages.success(
            request,
            "Recebemos seu contato! Obrigado pelo interesse. A equipe Restaura+ retornará em breve.",
        )
        return redirect("/#contato")

    messages.error(request, "Não foi possível enviar. Confira os campos destacados e tente novamente.")
    return render(request, "publico/landing.html", {
        "form_contato": form,
        "total_acessos": VisitaLanding.objects.count(),
        "total_interesses": ContatoInteresse.objects.count(),
    }, status=400)
