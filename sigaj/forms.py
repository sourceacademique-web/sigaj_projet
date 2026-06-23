from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import AuthenticationForm
from django.contrib.auth.hashers import make_password
from django.core.validators import RegexValidator

from personnes.models import FicheIndividu, Institution, Personnel

from .models import Dossier, Jugement, Mandat
from .security import verify_biometric_pin

User = get_user_model()

AUTH_INPUT = 'auth-input'
INPUT_CLASS = 'rounded-md border-slate-300 text-sm py-2 w-full max-w-full box-border'
TEXTAREA_CLASS = 'rounded-md border-slate-300 text-sm py-2 w-full max-w-full box-border'
SELECT_CLASS = 'rounded-md border-slate-300 text-sm py-2 w-full max-w-full box-border'
CHECKBOX_CLASS = 'rounded border-slate-300 text-[#0095c9]'
DATE_CLASS = 'rounded-md border-slate-300 text-sm py-2 w-full max-w-full box-border'

PIN_VALIDATOR = RegexValidator(r'^\d{4,8}$', "Le code doit comporter entre 4 et 8 chiffres.")


class SignaturePinField(forms.CharField):
    """Champ de confirmation biométrique/2FA exigé pour sceller un acte
    judiciaire — distinct du mot de passe de connexion (signature
    électronique, Code du numérique)."""

    def __init__(self, **kwargs):
        kwargs.setdefault('label', 'Code de signature électronique (PIN)')
        kwargs.setdefault('max_length', 8)
        kwargs.setdefault('validators', [PIN_VALIDATOR])
        kwargs.setdefault('widget', forms.PasswordInput(attrs={
            'class': INPUT_CLASS, 'autocomplete': 'off', 'inputmode': 'numeric',
        }))
        super().__init__(**kwargs)


class SigajAuthenticationForm(AuthenticationForm):
    username = forms.CharField(
        label="Nom d'utilisateur",
        widget=forms.TextInput(attrs={
            'class': AUTH_INPUT,
            'placeholder': "Nom d'utilisateur",
            'autocomplete': 'username',
        }),
    )
    password = forms.CharField(
        label='Mot de passe',
        widget=forms.PasswordInput(attrs={
            'class': AUTH_INPUT,
            'placeholder': 'Mot de passe',
            'autocomplete': 'current-password',
        }),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs.setdefault('class', AUTH_INPUT)


class PersonnelRegistrationForm(forms.Form):
    """Inscription du personnel judiciaire dans le SIGAJ."""

    username = forms.CharField(
        label="Nom d'utilisateur",
        max_length=150,
        widget=forms.TextInput(attrs={'class': AUTH_INPUT, 'autocomplete': 'username'}),
    )
    email = forms.EmailField(
        label='Adresse e-mail professionnelle',
        widget=forms.EmailInput(attrs={'class': AUTH_INPUT, 'autocomplete': 'email'}),
    )
    nom = forms.CharField(
        label='Nom',
        max_length=150,
        widget=forms.TextInput(attrs={'class': AUTH_INPUT, 'autocomplete': 'family-name'}),
    )
    post_nom = forms.CharField(
        label='Post-nom',
        max_length=100,
        widget=forms.TextInput(attrs={'class': AUTH_INPUT}),
    )
    prenom = forms.CharField(
        label='Prénom',
        max_length=150,
        required=False,
        widget=forms.TextInput(attrs={'class': AUTH_INPUT, 'autocomplete': 'given-name'}),
    )
    matricule = forms.CharField(
        label='Matricule institutionnel',
        max_length=30,
        help_text="Identifiant unique au sein de votre structure (référentiel national).",
        widget=forms.TextInput(attrs={'class': AUTH_INPUT}),
    )
    role = forms.ChoiceField(
        label='Fonction judiciaire',
        choices=[
            (value, label)
            for value, label in Personnel.ROLE_CHOICES
            if value != Personnel.ROLE_ADMIN
        ],
        widget=forms.Select(attrs={'class': AUTH_INPUT}),
    )
    institution = forms.ModelChoiceField(
        label='Juridiction / institution',
        queryset=Institution.objects.all(),
        help_text="Structure de la RDC dans laquelle vous exercez (Parquet, Tribunal, OPJ…).",
        widget=forms.Select(attrs={'class': AUTH_INPUT}),
    )
    telephone = forms.CharField(
        label='Téléphone',
        max_length=20,
        required=False,
        widget=forms.TextInput(attrs={'class': AUTH_INPUT, 'autocomplete': 'tel'}),
    )
    password1 = forms.CharField(
        label='Mot de passe',
        widget=forms.PasswordInput(attrs={'class': AUTH_INPUT, 'autocomplete': 'new-password'}),
    )
    password2 = forms.CharField(
        label='Confirmer le mot de passe',
        widget=forms.PasswordInput(attrs={'class': AUTH_INPUT, 'autocomplete': 'new-password'}),
    )
    code_signature = forms.CharField(
        label='Code de signature électronique (PIN)',
        max_length=8,
        validators=[PIN_VALIDATOR],
        help_text=(
            "Distinct de votre mot de passe : ce code (4 à 8 chiffres) tient lieu de "
            "confirmation biométrique pour sceller vos mandats et jugements."
        ),
        widget=forms.PasswordInput(attrs={'class': AUTH_INPUT, 'autocomplete': 'off', 'inputmode': 'numeric'}),
    )
    code_signature_confirm = forms.CharField(
        label='Confirmer le code de signature',
        max_length=8,
        widget=forms.PasswordInput(attrs={'class': AUTH_INPUT, 'autocomplete': 'off', 'inputmode': 'numeric'}),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['institution'].queryset = Institution.objects.order_by('nom')

    def clean_password1(self):
        from django.contrib.auth.password_validation import validate_password
        password = self.cleaned_data.get('password1')
        if password:
            validate_password(password)
        return password

    def clean_username(self):
        username = self.cleaned_data['username']
        if User.objects.filter(username__iexact=username).exists():
            raise forms.ValidationError("Ce nom d'utilisateur est déjà utilisé.")
        return username

    def clean_matricule(self):
        matricule = self.cleaned_data['matricule'].strip()
        if Personnel.objects.filter(matricule__iexact=matricule).exists():
            raise forms.ValidationError('Ce matricule est déjà enregistré dans le SIGAJ.')
        return matricule

    def clean(self):
        cleaned = super().clean()
        p1 = cleaned.get('password1')
        p2 = cleaned.get('password2')
        if p1 and p2 and p1 != p2:
            self.add_error('password2', 'Les mots de passe ne correspondent pas.')
        s1 = cleaned.get('code_signature')
        s2 = cleaned.get('code_signature_confirm')
        if s1 and s2 and s1 != s2:
            self.add_error('code_signature_confirm', 'Les codes de signature ne correspondent pas.')
        if s1 and p1 and s1 == p1:
            self.add_error('code_signature', 'Le code de signature doit être différent de votre mot de passe.')
        return cleaned

    def save(self):
        data = self.cleaned_data
        user = User.objects.create_user(
            username=data['username'],
            email=data['email'],
            password=data['password1'],
            first_name=data.get('prenom', ''),
            last_name=data['nom'],
        )
        personnel = Personnel.objects.create(
            user=user,
            post_nom=data['post_nom'],
            matricule=data['matricule'],
            role=data['role'],
            institution=data['institution'],
            telephone=data.get('telephone', ''),
            biometric_hash=make_password(data['code_signature']),
            actif=True,
        )
        return personnel


class DossierForm(forms.ModelForm):
    class Meta:
        model = Dossier
        fields = ['numero_rmp', 'prosecutor', 'defendant', 'nature_infraction']
        widgets = {
            'numero_rmp': forms.TextInput(attrs={'class': INPUT_CLASS}),
            'prosecutor': forms.Select(attrs={'class': SELECT_CLASS}),
            'defendant': forms.Select(attrs={'class': SELECT_CLASS}),
            'nature_infraction': forms.Textarea(attrs={'class': TEXTAREA_CLASS, 'rows': 4}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['prosecutor'].queryset = Personnel.objects.filter(
            role=Personnel.ROLE_MAGISTRAT_PARQUET, actif=True
        )


class DossierUpdateForm(forms.ModelForm):
    class Meta:
        model = Dossier
        fields = ['numero_rmp', 'nature_infraction', 'statut']
        widgets = {
            'numero_rmp': forms.TextInput(attrs={'class': INPUT_CLASS}),
            'nature_infraction': forms.Textarea(attrs={'class': TEXTAREA_CLASS, 'rows': 4}),
            'statut': forms.Select(attrs={'class': SELECT_CLASS}),
        }


class DossierAccesForm(forms.ModelForm):
    class Meta:
        model = Dossier
        fields = ['autorisations_consultation']
        widgets = {
            'autorisations_consultation': forms.SelectMultiple(
                attrs={'class': SELECT_CLASS, 'size': 8}
            ),
        }
        labels = {
            'autorisations_consultation': "OPJ autorisés à consulter les informations personnelles",
        }

    def __init__(self, *args, institution=None, **kwargs):
        super().__init__(*args, **kwargs)
        qs = Personnel.objects.filter(role=Personnel.ROLE_OPJ, actif=True)
        if institution is not None:
            qs = qs.filter(institution=institution)
        if self.instance and self.instance.cree_par_id:
            qs = qs.exclude(pk=self.instance.cree_par_id)
        self.fields['autorisations_consultation'].queryset = qs


class SignatureFormMixin:
    """Mixin ajoutant le champ de confirmation biométrique (PIN) et sa
    validation contre le ``biometric_hash`` du magistrat connecté. Le
    formulaire doit être instancié avec ``personnel=...``."""

    def __init__(self, *args, personnel=None, **kwargs):
        self._personnel = personnel
        super().__init__(*args, **kwargs)
        self.fields['signature_pin'] = SignaturePinField()

    def clean_signature_pin(self):
        pin = self.cleaned_data.get('signature_pin')
        if self._personnel is None:
            return pin
        if not self._personnel.biometric_hash:
            raise forms.ValidationError(
                "Aucun code de signature n'est enregistré pour ce compte ; "
                "contactez un administrateur pour le configurer."
            )
        if not verify_biometric_pin(self._personnel, pin):
            raise forms.ValidationError("Code de signature électronique incorrect.")
        return pin


class MandatForm(SignatureFormMixin, forms.ModelForm):
    class Meta:
        model = Mandat
        fields = ['type_mandat', 'date_emission', 'motif', 'actif']
        widgets = {
            'type_mandat': forms.Select(attrs={'class': SELECT_CLASS}),
            'date_emission': forms.DateInput(attrs={'class': DATE_CLASS, 'type': 'date'}),
            'motif': forms.Textarea(attrs={'class': TEXTAREA_CLASS, 'rows': 3, 'required': True}),
            'actif': forms.CheckboxInput(attrs={'class': CHECKBOX_CLASS}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['motif'].required = True


class MandatRevokeForm(SignatureFormMixin, forms.Form):
    motif = forms.CharField(
        label='Motif de la révocation',
        widget=forms.Textarea(attrs={'class': TEXTAREA_CLASS, 'rows': 3}),
    )


class JugementDraftForm(forms.ModelForm):
    """Rédaction de la minute d'audience par le greffier — simple saisie,
    sans signature : l'acte n'engage personne avant son scellement."""

    class Meta:
        model = Jugement
        fields = [
            'date_jugement', 'qualification_code', 'faits_procedure', 'motifs',
            'dispositif', 'peine_prononcee', 'statut_rehabilitation',
        ]
        widgets = {
            'date_jugement': forms.DateInput(attrs={'class': DATE_CLASS, 'type': 'date'}),
            'qualification_code': forms.Select(attrs={'class': SELECT_CLASS}),
            'faits_procedure': forms.Textarea(attrs={'class': TEXTAREA_CLASS, 'rows': 5}),
            'motifs': forms.Textarea(attrs={'class': TEXTAREA_CLASS, 'rows': 5}),
            'dispositif': forms.Textarea(attrs={'class': TEXTAREA_CLASS, 'rows': 4}),
            'peine_prononcee': forms.Textarea(attrs={'class': TEXTAREA_CLASS, 'rows': 3}),
            'statut_rehabilitation': forms.CheckboxInput(attrs={'class': CHECKBOX_CLASS}),
        }


class JugementSealForm(forms.ModelForm):
    """Scellement par le magistrat du siège : aucun champ du texte n'est
    éditable ici (volontaire — la minute est verrouillée côté greffier ; si
    elle comporte une erreur, le juge ferme cet écran sans signer et fait
    corriger le greffier, il ne la modifie jamais lui-même). Seules les deux
    signatures électroniques comptent — exigées conjointement (magistrat +
    greffier rédacteur) pour matérialiser la non-répudiation de la décision."""

    signature_pin_magistrat = SignaturePinField(label='Votre code de signature (magistrat)')
    signature_pin_greffier = SignaturePinField(label='Code de signature du greffier (co-signature)')

    class Meta:
        model = Jugement
        fields = []

    def __init__(self, *args, magistrat=None, greffier=None, **kwargs):
        self._magistrat = magistrat
        self._greffier = greffier
        super().__init__(*args, **kwargs)

    def clean_signature_pin_magistrat(self):
        pin = self.cleaned_data.get('signature_pin_magistrat')
        if self._magistrat is None:
            return pin
        if not verify_biometric_pin(self._magistrat, pin):
            raise forms.ValidationError("Code de signature du magistrat incorrect.")
        return pin

    def clean_signature_pin_greffier(self):
        pin = self.cleaned_data.get('signature_pin_greffier')
        if self._greffier is None:
            return pin
        if not self._greffier.biometric_hash:
            raise forms.ValidationError(
                "Aucun code de signature n'est enregistré pour le greffier rédacteur."
            )
        if not verify_biometric_pin(self._greffier, pin):
            raise forms.ValidationError("Code de signature du greffier incorrect.")
        return pin


class DossierTransferForm(SignatureFormMixin, forms.Form):
    destination_jurisdiction = forms.ModelChoiceField(
        label='Juridiction de destination',
        queryset=Institution.objects.none(),
        widget=forms.Select(attrs={'class': SELECT_CLASS}),
    )
    nouveau_prosecutor = forms.ModelChoiceField(
        label='Nouveau magistrat instructeur',
        queryset=Personnel.objects.none(),
        widget=forms.Select(attrs={'class': SELECT_CLASS}),
    )
    motif = forms.CharField(
        label='Motif du transfert',
        widget=forms.Textarea(attrs={'class': TEXTAREA_CLASS, 'rows': 3}),
    )

    def __init__(self, *args, current_jurisdiction=None, **kwargs):
        super().__init__(*args, **kwargs)
        jurisdictions = Institution.objects.filter(type_institution__in=['parquet', 'tribunal'])
        if current_jurisdiction is not None:
            jurisdictions = jurisdictions.exclude(pk=current_jurisdiction.pk)
        self.fields['destination_jurisdiction'].queryset = jurisdictions.order_by('nom')
        self.fields['nouveau_prosecutor'].queryset = Personnel.objects.filter(
            role=Personnel.ROLE_MAGISTRAT_PARQUET, actif=True
        ).order_by('user__last_name')

    def clean(self):
        cleaned = super().clean()
        destination = cleaned.get('destination_jurisdiction')
        prosecutor = cleaned.get('nouveau_prosecutor')
        if destination and prosecutor and prosecutor.institution_id != destination.pk:
            self.add_error(
                'nouveau_prosecutor',
                "Ce magistrat n'est pas affecté à la juridiction de destination sélectionnée.",
            )
        return cleaned


class FicheIndividuForm(forms.ModelForm):
    class Meta:
        model = FicheIndividu
        fields = [
            'nin', 'ceni_id', 'nom', 'post_nom', 'prenom', 'sexe',
            'date_naissance', 'lieu_naissance', 'filiation_pere',
            'filiation_mere', 'adresse_domicile',
        ]
        widgets = {
            'nin': forms.TextInput(attrs={'class': INPUT_CLASS}),
            'ceni_id': forms.TextInput(attrs={'class': INPUT_CLASS}),
            'nom': forms.TextInput(attrs={'class': INPUT_CLASS}),
            'post_nom': forms.TextInput(attrs={'class': INPUT_CLASS}),
            'prenom': forms.TextInput(attrs={'class': INPUT_CLASS}),
            'sexe': forms.Select(attrs={'class': SELECT_CLASS}),
            'date_naissance': forms.DateInput(attrs={'class': DATE_CLASS, 'type': 'date'}),
            'lieu_naissance': forms.TextInput(attrs={'class': INPUT_CLASS}),
            'filiation_pere': forms.TextInput(attrs={'class': INPUT_CLASS}),
            'filiation_mere': forms.TextInput(attrs={'class': INPUT_CLASS}),
            'adresse_domicile': forms.Textarea(attrs={'class': TEXTAREA_CLASS, 'rows': 3}),
        }
