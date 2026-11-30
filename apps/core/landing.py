from django.shortcuts import redirect, render


def pagina_inicial(request):
    """Apresentação pública da Restaura+; mantém o painel protegido por login."""
    if request.user.is_authenticated:
        return redirect("core:inicio")
    return render(request, "publico/landing.html")
