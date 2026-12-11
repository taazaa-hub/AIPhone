from django.contrib.auth.hashers import check_password, make_password
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator, RegexValidator
from django.db import models
from django.utils import timezone


class Category(models.Model):
    name = models.CharField(max_length=50)

    class Meta:
        verbose_name_plural = "categories"

    def __str__(self):
        return self.name


class Customer(models.Model):
    first_name = models.CharField(max_length=50)
    last_name = models.CharField(max_length=50)
    email = models.EmailField(unique=True, max_length=100)
    phone = models.CharField(max_length=8)
    password = models.CharField(max_length=128)

    def set_password(self, raw_password):
        self.password = make_password(raw_password)

    def check_password(self, raw_password):
        return check_password(raw_password, self.password)

    def __str__(self):
        return f"{self.first_name} {self.last_name}"


class Product(models.Model):
    name = models.CharField(max_length=100)
    price = models.DecimalField(max_digits=10, decimal_places=2, default=0.00)
    category = models.ForeignKey(Category, on_delete=models.CASCADE, default=1)
    description = models.TextField(blank=True, max_length=500, default="", null=True)
    image = models.ImageField(upload_to="uploads/product/", blank=True, null=True)
    is_sale = models.BooleanField(default=False)
    sale_price = models.DecimalField(
        max_digits=10, decimal_places=2, blank=True, null=True,
        validators=[MinValueValidator(0)],
    )

    def clean(self):
        super().clean()
        if self.is_sale and self.sale_price is None:
            raise ValidationError({"sale_price": "Хямдарсан үнийг оруулна уу."})
        if (
            self.is_sale and self.price is not None and self.sale_price is not None
            and self.sale_price >= self.price
        ):
            raise ValidationError({"sale_price": "Хямдарсан үнэ үндсэн үнээс бага байна."})

    @property
    def on_sale(self):
        return self.is_sale and self.sale_price is not None

    @property
    def current_price(self):
        return self.sale_price if self.on_sale else self.price

    def __str__(self):
        return self.name


class ProductColor(models.Model):
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="colors")
    name = models.CharField(max_length=40)
    code = models.CharField(
        max_length=7, default="#000000", help_text="Өнгөний код, жишээ нь #1f1f21",
        validators=[RegexValidator(r"^#[0-9a-fA-F]{6}$", "#1f1f21 хэлбэрээр оруулна уу.")],
    )

    class Meta:
        ordering = ("pk",)
        constraints = [
            models.UniqueConstraint(fields=("product", "name"), name="unique_product_color"),
        ]

    def __str__(self):
        return self.name


class Order(models.Model):
    customer = models.ForeignKey(Customer, on_delete=models.CASCADE)
    product = models.ForeignKey(Product, on_delete=models.CASCADE)
    quantity = models.PositiveIntegerField(
        default=1,
        validators=[MinValueValidator(1)],
    )
    # The colour's name when it was ordered; empty if the product has no colours.
    color = models.CharField(max_length=40, default="", db_default="", blank=True)
    # Price of one item when it was ordered, so later price changes do not alter old orders.
    unit_price = models.DecimalField(max_digits=10, decimal_places=2, blank=True, null=True)
    order_date = models.DateTimeField(default=timezone.now)
    address = models.CharField(max_length=255, default="", blank=True)
    phone = models.CharField(max_length=8, default="", blank=True)
    status = models.BooleanField(default=False)

    @property
    def total(self):
        return None if self.unit_price is None else self.unit_price * self.quantity

    def __str__(self):
        return f"{self.product} - {self.quantity}"
