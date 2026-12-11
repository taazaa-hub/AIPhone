from django.contrib import messages
from django.contrib.auth import login, views as auth_views
from django.contrib.auth.decorators import login_required
from django.db import IntegrityError, transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import translation
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_post_parameters

from .forms import EMAIL_TAKEN, LoginForm, OrderForm, RegisterForm
from .models import Customer, Order, Product


CATALOG_IMAGES = {
    "Samsung Galaxy S23 Ultra": "store/samsung-galaxy-s23-ultra.jpg",
    "Apple iPhone 17 Pro 256GB": "store/iphone-17-pro.webp",
    "Apple iMac 24-inch": "store/imac-24.webp",
    "Lenovo ThinkPad T14 Gen 6": "store/thinkpad-t14-gen-6.webp",
    "Apple iPhone 18 Pro Max 256GB": "store/iphone-18-pro-max.webp",
    "Apple MacBook Pro 14-inch M5 Pro": "store/macbook-pro-14-m5-pro.webp",
    "Apple iPad Pro 11-inch M5": "store/ipad-pro-11-m5.webp",
    "Apple AirPods Pro 3": "store/airpods-pro-3.webp",
}


def home(request):
    products = Product.objects.select_related("category").prefetch_related("colors").order_by("name", "pk")
    for product in products:
        product.catalog_image = CATALOG_IMAGES.get(product.name)
    return render(request, "home.html", {"products": products})


def about(request):
    return render(request, "about.html")


@sensitive_post_parameters("password1", "password2")
@never_cache
def register(request):
    next_url = request.POST.get("next") or request.GET.get("next") or ""
    if not url_has_allowed_host_and_scheme(
        next_url, allowed_hosts={request.get_host()}, require_https=request.is_secure(),
    ):
        next_url = ""
    if request.user.is_authenticated:
        return redirect(next_url or "home")
    # Django's own form messages are shown in Mongolian like the rest of the store.
    with translation.override("mn"):
        form = RegisterForm(request.POST or None)
        if request.method == "POST" and form.is_valid():
            try:
                user = form.save()
            except IntegrityError:
                # The same email was registered a moment ago by another request.
                form.add_error("email", EMAIL_TAKEN)
            else:
                login(request, user)
                return redirect(next_url or "home")
        return render(request, "register.html", {"form": form, "next": next_url})


class LoginView(auth_views.LoginView):
    template_name = "login.html"
    authentication_form = LoginForm
    redirect_authenticated_user = True

    def dispatch(self, request, *args, **kwargs):
        with translation.override("mn"):
            response = super().dispatch(request, *args, **kwargs)
            if hasattr(response, "render"):
                response.render()
            return response


def find_customer(user):
    """The store Customer of a logged-in user: they share the same email."""
    if not user.email:
        return None
    return Customer.objects.filter(email__iexact=user.email).first()


@login_required
def order_create(request, pk):
    product = get_object_or_404(Product.objects.select_related("category"), pk=pk)
    product.catalog_image = CATALOG_IMAGES.get(product.name)
    customer = find_customer(request.user)
    with translation.override("mn"):
        form = OrderForm(
            request.POST or None,
            product=product,
            initial={"phone": customer.phone if customer else ""},
        )
        if request.method == "POST" and form.is_valid():
            if not customer and not request.user.email:
                form.add_error(None, "Захиалга өгөхийн тулд бүртгэлдээ имэйл хаяг нэмнэ үү.")
            else:
                with transaction.atomic():
                    if not customer:
                        # Accounts made in the admin have no Customer until their first order.
                        customer = Customer(
                            first_name=request.user.first_name[:50],
                            last_name=request.user.last_name[:50],
                            email=request.user.email.lower(),
                            phone=form.cleaned_data["phone"],
                        )
                        customer.set_password(None)
                        customer.save()
                    order = form.save(commit=False)
                    order.customer = customer
                    order.product = product
                    color = form.cleaned_data.get("color")
                    order.color = color.name if color else ""
                    order.unit_price = product.current_price
                    order.save()
                messages.success(request, f"Захиалга №{order.pk} амжилттай бүртгэгдлээ.")
                return redirect("orders")
        return render(request, "order_form.html", {"form": form, "product": product})


@login_required
def orders(request):
    customer = find_customer(request.user)
    items = (
        Order.objects.filter(customer=customer).select_related("product").order_by("-order_date", "-pk")
        if customer else Order.objects.none()
    )
    return render(request, "orders.html", {"orders": items})
