from django import forms
from django.contrib.auth.forms import AuthenticationForm

from .models import Documento, Perfil, Usuario


class FormRestaura(forms.ModelForm):
    """ModelForm com widgets de data nativos e campos de texto compactos."""

    linhas_texto = 3

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for nome, campo in self.fields.items():
            if isinstance(campo, forms.ModelChoiceField) and campo.empty_label is not None:
                campo.empty_label = "Selecione…"
            elif isinstance(campo, forms.ChoiceField) and campo.choices and list(campo.choices)[0][0] in ("", None):
                campo.choices = [("", "Selecione…")] + list(campo.choices)[1:]
            if isinstance(campo, forms.DateTimeField):
                campo.widget = forms.DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M")
            elif isinstance(campo, forms.DateField):
                campo.widget = forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")
            elif isinstance(campo.widget, forms.Textarea):
                campo.widget.attrs.setdefault("rows", self.linhas_texto)
            elif isinstance(campo, forms.DecimalField):
                campo.widget.attrs.setdefault("step", "any")


class LoginForm(AuthenticationForm):
    username = forms.CharField(label="Usuário", widget=forms.TextInput(attrs={"autofocus": True, "autocomplete": "username"}))
    password = forms.CharField(label="Senha", strip=False, widget=forms.PasswordInput(attrs={"autocomplete": "current-password"}))

    error_messages = {
        "invalid_login": "Usuário ou senha incorretos.",
        "inactive": "Esta conta está desativada.",
    }


class DocumentoForm(FormRestaura):
    class Meta:
        model = Documento
        fields = ["titulo", "categoria", "arquivo", "data_documento", "situacao", "confidencial", "descricao"]

    def __init__(self, *args, usuario=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["arquivo"].required = True
        if usuario and not usuario.e_admin:
            self.fields.pop("situacao")


class UsuarioForm(FormRestaura):
    senha = forms.CharField(
        label="Senha", required=False, widget=forms.PasswordInput(render_value=False),
        help_text="Mínimo de 8 caracteres. Em edição, deixe em branco para manter a atual.",
    )

    class Meta:
        model = Usuario
        fields = ["first_name", "last_name", "username", "email", "perfil", "instituicao", "cargo", "telefone", "is_active"]
        labels = {"first_name": "Nome", "last_name": "Sobrenome", "username": "Usuário de acesso", "is_active": "Ativo"}

    def clean(self):
        dados = super().clean()
        if dados.get("perfil") == Perfil.INVESTIDOR and not dados.get("instituicao"):
            self.add_error("instituicao", "Investidores precisam estar ligados a uma instituição.")
        if dados.get("perfil") != Perfil.INVESTIDOR:
            dados["instituicao"] = None
        if not self.instance.pk and not dados.get("senha"):
            self.add_error("senha", "Defina uma senha para o novo usuário.")
        senha = dados.get("senha")
        if senha and len(senha) < 8:
            self.add_error("senha", "A senha precisa ter pelo menos 8 caracteres.")
        return dados

    def save(self, commit=True):
        usuario = super().save(commit=False)
        if self.cleaned_data.get("senha"):
            usuario.set_password(self.cleaned_data["senha"])
        if commit:
            usuario.save()
        return usuario


class ContatoInteresseForm(forms.ModelForm):
    website = forms.CharField(required=False, widget=forms.HiddenInput())

    class Meta:
        from .models import ContatoInteresse
        model = ContatoInteresse
        fields = ["nome", "email", "telefone", "organizacao", "interesse", "mensagem", "website"]
        labels = {
            "nome": "Seu nome",
            "email": "E-mail para retorno",
            "telefone": "Telefone / WhatsApp",
            "organizacao": "Empresa ou organização (opcional)",
            "interesse": "Como você quer participar?",
            "mensagem": "Conte brevemente como podemos conversar",
        }
        widgets = {
            "mensagem": forms.Textarea(attrs={"rows": 4, "placeholder": "Tenho interesse em conhecer o MVP, apoiar um projeto, parceria..."}),
            "nome": forms.TextInput(attrs={"placeholder": "Nome completo"}),
            "email": forms.EmailInput(attrs={"placeholder": "voce@empresa.com.br"}),
            "telefone": forms.TextInput(attrs={"placeholder": "(00) 00000-0000"}),
            "organizacao": forms.TextInput(attrs={"placeholder": "Nome da organização"}),
        }

    def clean_website(self):
        valor = self.cleaned_data.get("website")
        if valor:
            raise forms.ValidationError("Não foi possível validar o envio.")
        return valor
