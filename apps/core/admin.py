from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import Documento, HistoricoAlteracao, Notificacao, Usuario, VisitaLanding


@admin.register(Usuario)
class UsuarioAdmin(UserAdmin):
    list_display = ["username", "first_name", "last_name", "perfil", "instituicao", "is_active"]
    list_filter = ["perfil", "is_active"]
    fieldsets = UserAdmin.fieldsets + (("Plataforma", {"fields": ("perfil", "instituicao", "cargo", "telefone")}),)


@admin.register(Documento)
class DocumentoAdmin(admin.ModelAdmin):
    list_display = ["titulo", "categoria", "situacao", "confidencial", "demonstrativo", "criado_em"]
    list_filter = ["categoria", "situacao", "confidencial", "demonstrativo"]
    search_fields = ["titulo"]


@admin.register(HistoricoAlteracao)
class HistoricoAdmin(admin.ModelAdmin):
    list_display = ["data", "usuario", "acao", "modelo", "objeto_repr"]
    list_filter = ["acao", "modelo"]
    readonly_fields = [f.name for f in HistoricoAlteracao._meta.fields]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False


admin.site.register(Notificacao)



@admin.register(VisitaLanding)
class VisitaLandingAdmin(admin.ModelAdmin):
    list_display = ["criada_em"]
    readonly_fields = ["criada_em"]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
