from django.contrib import messages
from django.db.models import Count
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from .forms import ContatoInteresseForm
from .models import ContatoInteresse, VisitaLanding


def pagina_inicial(request):
    """Apresentação pública e contador de acessos da Restaura+."""
    if request.user.is_authenticated:
        return redirect("core:inicio")
    VisitaLanding.objects.create()
    total_acessos = VisitaLanding.objects.count()
    contatos = ContatoInteresse.objects.count()
    return render(request, "publico/landing.html", {
        "total_acessos": total_acessos,
        "total_interesses": contatos,
        "form_contato": ContatoInteresseForm(),
    })


@require_POST
def enviar_contato(request):
    """Recebe manifestações públicas de interesse no MVP."""
    form = ContatoInteresseForm(request.POST)
    if form.is_valid():
        form.save()
        messages.success(request, "Obrigado pelo interesse! Sua mensagem foi recebida pela equipe Restaura+.")
        return redirect("/#contato")
    messages.error(request, "Não foi possível enviar. Confira os campos e tente novamente.")
    return render(request, "publico/landing.html", {
        "form_contato": form,
        "total_acessos": VisitaLanding.objects.count(),
        "total_interesses": ContatoInteresse.objects.count(),
    }, status=400)
