from django import forms
from django.contrib.auth import password_validation
from django.contrib.auth.forms import AuthenticationForm
from django.contrib.auth.models import User
from django.core.validators import RegexValidator
from django.db import transaction

from .models import Customer, Order, ProductColor

EMAIL_TAKEN = "Энэ имэйл хаягаар бүртгэл үүссэн байна."
MAX_QUANTITY = 10


def phone_field():
    return forms.CharField(
        label="Утас",
        validators=[RegexValidator(r"^[0-9]{8}$", "Утасны дугаар 8 оронтой тоо байна.")],
        widget=forms.TextInput(attrs={"type": "tel", "autocomplete": "tel", "inputmode": "numeric"}),
    )


class RegisterForm(forms.ModelForm):
    """Creates a login (auth User) and the matching store Customer."""

    phone = phone_field()
    password1 = forms.CharField(
        label="Нууц үг",
        strip=False,
        help_text="8-аас доошгүй тэмдэгт. Зөвхөн тооноос бүрдэж болохгүй.",
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
    )
    password2 = forms.CharField(
        label="Нууц үг давтах",
        strip=False,
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
    )

    class Meta:
        model = Customer
        fields = ("last_name", "first_name", "email", "phone")
        labels = {"last_name": "Овог", "first_name": "Нэр", "email": "Имэйл"}
        error_messages = {"email": {"unique": EMAIL_TAKEN}}
        widgets = {
            "last_name": forms.TextInput(attrs={"autocomplete": "family-name"}),
            "first_name": forms.TextInput(attrs={"autocomplete": "given-name"}),
            "email": forms.EmailInput(attrs={"autocomplete": "email"}),
        }

    def clean_email(self):
        email = self.cleaned_data["email"].lower()
        if (
            User.objects.filter(username__iexact=email).exists()
            or Customer.objects.filter(email__iexact=email).exists()
        ):
            raise forms.ValidationError(EMAIL_TAKEN)
        return email

    def clean(self):
        cleaned = super().clean()
        password = cleaned.get("password1")
        if not password:
            return cleaned
        if "password2" in cleaned and password != cleaned["password2"]:
            self.add_error("password2", "Нууц үг таарахгүй байна.")
        user = User(
            username=cleaned.get("email", ""),
            email=cleaned.get("email", ""),
            first_name=cleaned.get("first_name", ""),
            last_name=cleaned.get("last_name", ""),
        )
        try:
            password_validation.validate_password(password, user)
        except forms.ValidationError as error:
            for item in error.error_list:
                if item.code == "password_too_short":
                    item = "Нууц үг хэтэрхий богино байна. 8-аас доошгүй тэмдэгт оруулна уу."
                self.add_error("password1", item)
        return cleaned

    @transaction.atomic
    def save(self):
        data = self.cleaned_data
        user = User.objects.create_user(
            username=data["email"],
            email=data["email"],
            password=data["password1"],
            first_name=data["first_name"],
            last_name=data["last_name"],
        )
        # The password lives on the User only; the Customer cannot log in with one.
        self.instance.set_password(None)
        super().save()
        return user


class LoginForm(AuthenticationForm):
    """The username of a registered customer is their lowercase email."""

    username = forms.EmailField(
        label="Имэйл",
        widget=forms.EmailInput(attrs={"autocomplete": "email", "autofocus": True}),
    )
    error_messages = {
        "invalid_login": "Имэйл эсвэл нууц үг буруу байна.",
        "inactive": "Энэ бүртгэл идэвхгүй байна.",
    }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["password"].label = "Нууц үг"

    def clean_username(self):
        return self.cleaned_data["username"].lower()


class OrderForm(forms.ModelForm):
    field_order = ("color", "quantity", "phone", "address")

    color = forms.ModelChoiceField(
        label="Өнгө",
        queryset=ProductColor.objects.none(),
        error_messages={"required": "Өнгөө сонгоно уу.", "invalid_choice": "Өнгөө дахин сонгоно уу."},
    )
    quantity = forms.IntegerField(
        label="Тоо ширхэг", min_value=1, max_value=MAX_QUANTITY, initial=1,
    )
    phone = phone_field()
    address = forms.CharField(
        label="Хүргүүлэх хаяг",
        max_length=255,
        widget=forms.Textarea(attrs={"rows": 3, "autocomplete": "street-address"}),
    )

    class Meta:
        model = Order
        fields = ("quantity", "phone", "address")

    def __init__(self, *args, product, **kwargs):
        super().__init__(*args, **kwargs)
        self.colors = list(product.colors.all())
        if self.colors:
            self.fields["color"].queryset = product.colors.all()
            if len(self.colors) == 1:
                self.initial["color"] = self.colors[0].pk
        else:
            del self.fields["color"]
