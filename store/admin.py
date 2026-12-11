from django import forms
from django.contrib import admin

from .models import Category, Customer, Order, Product, ProductColor


class CustomerAdminForm(forms.ModelForm):
    new_password = forms.CharField(
        label="Password",
        required=False,
        strip=False,
        widget=forms.PasswordInput,
        help_text="Leave blank when editing to keep the current password.",
    )

    class Meta:
        model = Customer
        fields = ("first_name", "last_name", "email", "phone", "new_password")

    def clean_new_password(self):
        password = self.cleaned_data["new_password"]
        if self.instance._state.adding and not password:
            raise forms.ValidationError("Enter a password for the new customer.")
        return password

    def save(self, commit=True):
        password = self.cleaned_data.get("new_password")
        if password:
            self.instance.set_password(password)
        return super().save(commit=commit)


class CustomerAdmin(admin.ModelAdmin):
    form = CustomerAdminForm


admin.site.register(Category)
admin.site.register(Customer, CustomerAdmin)


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = (
        "id", "product", "color", "quantity", "total", "customer", "phone", "address", "status", "order_date",
    )
    list_editable = ("status",)
    list_filter = ("status", "order_date")
    list_select_related = ("product", "customer")
    search_fields = ("customer__email", "phone", "address", "product__name")
    ordering = ("-order_date",)


class ProductColorInline(admin.TabularInline):
    model = ProductColor
    extra = 1


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    inlines = (ProductColorInline,)
