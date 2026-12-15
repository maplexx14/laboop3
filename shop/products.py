from __future__ import annotations

from abc import ABC, abstractmethod
from copy import deepcopy
from dataclasses import dataclass
from enum import Enum
from uuid import uuid4

from .attributes import Price, Quantity, Weight


_IDS_PER_PREFIX = 16**4
_used_suffixes: dict[str, set[int]] = {}


def _new_product_id(prefix: str) -> str:
    suffix = int(uuid4().hex[:4], 16)
    used = _used_suffixes.setdefault(prefix, set())
    if len(used) == _IDS_PER_PREFIX:
        raise RuntimeError(f"Закончились ID с префиксом {prefix}")
    while suffix in used:
        suffix = (suffix + 1) % _IDS_PER_PREFIX
    used.add(suffix)
    return f"{prefix}{suffix:04x}"


class Category(Enum):
    ELECTRONICS = "Электроника"
    CLOTHING = "Одежда"
    FOOD = "Продукты"


@dataclass(frozen=True)
class ProductSpec:
    name: str
    price: Price
    quantity: Quantity
    weight: Weight

    def __post_init__(self) -> None:
        if not isinstance(self.name, str):
            raise TypeError("Название товара должно быть строкой")
        if not self.name.strip():
            raise ValueError("У товара должно быть название")
        if not isinstance(self.price, Price):
            raise TypeError("Цена должна быть объектом Price")
        if not isinstance(self.quantity, Quantity):
            raise TypeError("Остаток должен быть объектом Quantity")
        if not isinstance(self.weight, Weight):
            raise TypeError("Масса должна быть объектом Weight")


class Product(ABC):
    def __init__(self, spec: ProductSpec) -> None:
        if not isinstance(spec, ProductSpec):
            raise TypeError("Нужен ProductSpec")

        self._name = spec.name
        self._price = spec.price
        self._quantity = spec.quantity
        self._weight = spec.weight
        prefix = self.category.name[0]
        self._product_id = _new_product_id(prefix)

    @property
    def product_id(self) -> str:
        return self._product_id

    @property
    def name(self) -> str:
        return self._name

    @property
    def price(self) -> Price:
        return self._price

    @property
    def quantity(self) -> Quantity:
        return self._quantity

    @property
    def weight(self) -> Weight:
        return self._weight

    @property
    @abstractmethod
    def category(self) -> Category:
        ...

    @property
    @abstractmethod
    def kind(self) -> str:
        ...

    def change_price(self, price: Price) -> None:
        if not isinstance(price, Price):
            raise TypeError("Цена должна быть объектом Price")
        self._price = price

    def adjust_quantity(self, delta: int) -> None:
        self._quantity = self._quantity.with_delta(delta)

    def clone(self) -> Product:
        return deepcopy(self)


class Electronics(Product):
    @property
    def category(self) -> Category:
        return Category.ELECTRONICS


class Clothing(Product):
    @property
    def category(self) -> Category:
        return Category.CLOTHING


class Food(Product):
    @property
    def category(self) -> Category:
        return Category.FOOD


class Smartphone(Electronics):
    @property
    def kind(self) -> str:
        return "Смартфон"


class Laptop(Electronics):
    @property
    def kind(self) -> str:
        return "Ноутбук"


class TShirt(Clothing):
    @property
    def kind(self) -> str:
        return "Футболка"


class Jacket(Clothing):
    @property
    def kind(self) -> str:
        return "Куртка"


class Milk(Food):
    @property
    def kind(self) -> str:
        return "Молоко"


class Bread(Food):
    @property
    def kind(self) -> str:
        return "Хлеб"
