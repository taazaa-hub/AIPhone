from django.conf import settings
from django.contrib.auth.models import User
from django.test import TestCase, override_settings
from django.urls import reverse

from .models import Category, Customer, Order, Product

PASSWORD = "Khavar-2026-salkhi"


def details(**changes):
    return {
        "last_name": "Бат", "first_name": "Номин", "email": "Nomin@Example.com",
        "phone": "99112233", "password1": PASSWORD, "password2": PASSWORD, **changes,
    }


# Plain static files, so the tests do not need collectstatic first.
PLAIN_STATIC = {
    **settings.STORAGES,
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
}


@override_settings(STORAGES=PLAIN_STATIC)
class AccountTests(TestCase):
    def register(self, **changes):
        return self.client.post(reverse("register"), details(**changes))

    def test_register_saves_user_and_customer_and_logs_in(self):
        self.assertRedirects(self.register(), reverse("home"))
        user = User.objects.get()
        customer = Customer.objects.get()
        self.assertEqual((user.username, user.email), ("nomin@example.com",) * 2)
        self.assertEqual((customer.email, customer.phone), ("nomin@example.com", "99112233"))
        self.assertNotIn(PASSWORD, user.password)
        self.assertTrue(user.check_password(PASSWORD))
        self.assertFalse(customer.check_password(PASSWORD))
        self.assertFalse(user.is_staff or user.is_superuser)
        self.assertContains(self.client.get(reverse("home")), "Гарах")

    def test_posted_staff_flags_are_ignored(self):
        self.register(is_staff="on", is_superuser="on")
        user = User.objects.get()
        self.assertFalse(user.is_staff or user.is_superuser)

    def test_duplicate_email_is_rejected_in_any_case(self):
        self.register()
        self.client.logout()
        response = self.register(email="NOMIN@example.com")
        self.assertContains(response, "бүртгэл үүссэн байна")
        self.assertEqual((User.objects.count(), Customer.objects.count()), (1, 1))

    def test_invalid_details_are_rejected(self):
        cases = (
            ({"password2": "different"}, "Нууц үг таарахгүй байна."),
            ({"password1": "aB3$x", "password2": "aB3$x"}, "хэтэрхий богино"),
            ({"password1": "83749261", "password2": "83749261"}, "дан тооноос"),
            ({"phone": "12ab"}, "8 оронтой"),
            ({"email": ""}, "бөглөх шаардлагатай"),
        )
        for changes, message in cases:
            with self.subTest(changes):
                self.assertContains(self.register(**changes), message)
        self.assertEqual((User.objects.count(), Customer.objects.count()), (0, 0))

    def test_login_and_logout(self):
        self.register()
        self.client.post(reverse("logout"))
        self.assertNotIn("_auth_user_id", self.client.session)
        login = reverse("login")
        wrong = self.client.post(login, {"username": "nomin@example.com", "password": "wrong"})
        self.assertContains(wrong, "Имэйл эсвэл нууц үг буруу байна.")
        right = self.client.post(login, {"username": "NOMIN@example.com", "password": PASSWORD})
        self.assertRedirects(right, reverse("home"))

    def test_login_does_not_redirect_to_other_sites(self):
        self.register()
        self.client.post(reverse("logout"))
        response = self.client.post(reverse("login"), {
            "username": "nomin@example.com", "password": PASSWORD, "next": "https://evil.example/",
        })
        self.assertRedirects(response, reverse("home"))


@override_settings(STORAGES=PLAIN_STATIC)
class OrderTests(TestCase):
    def setUp(self):
        self.product = Product.objects.create(
            name="Phone", price=1000, category=Category.objects.create(name="Phones"),
        )
        self.url = reverse("order_create", args=[self.product.pk])
        self.order = {"quantity": 2, "phone": "88112233", "address": "Улаанбаатар, 1-р хороо"}

    def register(self, email="nomin@example.com", **extra):
        return self.client.post(reverse("register"), details(email=email, **extra))

    def test_visitor_registers_and_returns_to_the_product(self):
        self.assertRedirects(self.client.get(self.url), f"{reverse('login')}?next={self.url}")
        self.client.post(self.url, self.order)
        self.assertFalse(Order.objects.exists())
        self.assertRedirects(self.register(next=self.url), self.url)
        self.assertContains(self.client.get(self.url), "1,000 ₮")

    def test_register_does_not_redirect_to_other_sites(self):
        self.assertRedirects(self.register(next="https://evil.example/"), reverse("home"))

    def test_order_is_saved_for_the_logged_in_customer(self):
        self.register()
        response = self.client.post(self.url, {**self.order, "unit_price": 1, "status": "on"}, follow=True)
        order = Order.objects.get()
        self.assertEqual(order.customer.email, "nomin@example.com")
        self.assertEqual((order.product, order.quantity, order.total), (self.product, 2, 2000))
        self.assertFalse(order.status)
        self.assertContains(response, "амжилттай бүртгэгдлээ")

    def test_order_keeps_the_sale_price_it_was_made_with(self):
        Product.objects.update(is_sale=True, sale_price=800)
        self.register()
        self.client.post(self.url, self.order)
        Product.objects.update(is_sale=False, price=5000)
        self.assertEqual(Order.objects.get().total, 1600)

    def test_invalid_orders_are_rejected(self):
        self.register()
        for change in ({"quantity": 0}, {"quantity": 11}, {"phone": "1"}, {"address": " "}):
            with self.subTest(change):
                self.assertEqual(self.client.post(self.url, {**self.order, **change}).status_code, 200)
        self.assertFalse(Order.objects.exists())

    def test_customers_see_only_their_own_orders(self):
        self.register()
        self.client.post(self.url, self.order)
        self.client.post(reverse("logout"))
        self.register(email="other@example.com")
        self.assertNotContains(self.client.get(reverse("orders")), "1-р хороо")

    def test_admin_made_accounts(self):
        boss = User.objects.create_superuser("boss", password=PASSWORD)
        self.client.force_login(boss)
        self.assertContains(self.client.post(self.url, self.order), "имэйл хаяг нэмнэ үү")
        User.objects.update(email="Boss@example.com")
        self.assertRedirects(self.client.post(self.url, self.order), reverse("orders"))
        self.assertEqual(Order.objects.get().customer.email, "boss@example.com")
        self.assertEqual(self.client.get(reverse("admin:store_order_changelist")).status_code, 200)

    def test_color_must_be_one_of_the_products_colors(self):
        self.register()
        red = self.product.colors.create(name="Улаан", code="#aa0000")
        self.product.colors.create(name="Хар", code="#000000")
        other = Product.objects.create(name="Other", price=1, category=self.product.category)
        foreign = other.colors.create(name="Ногоон", code="#00aa00")
        self.assertContains(self.client.post(self.url, self.order), "Өнгөө сонгоно уу.")
        self.client.post(self.url, {**self.order, "color": foreign.pk})
        self.assertFalse(Order.objects.exists())
        response = self.client.post(self.url, {**self.order, "color": red.pk}, follow=True)
        self.assertContains(response, "Өнгө: Улаан")
        red.delete()
        self.assertEqual(Order.objects.get().color, "Улаан")
