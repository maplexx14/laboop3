from __future__ import annotations

from collections.abc import Iterator

from .attributes import Price, Quantity
from .products import Product


class WarehouseFullError(ValueError):
    """Достигнут лимит товарных позиций."""


class DuplicateProductError(ValueError):
    """ID товара уже занят на складе."""


class InsufficientStockError(ValueError):
    """Недостаточно доступного количества для операции."""


class ActiveReservationError(ValueError):
    """Позиция участвует в активном заказе и не может быть удалена или перенесена."""


class Warehouse:
    def __init__(self, capacity: int):
        if type(capacity) is not int:
            raise TypeError("Лимит должен быть целым числом")
        if capacity < 0:
            raise ValueError("Лимит должен быть неотрицательным")
        self._capacity = capacity
        self._products: dict[str, Product] = {}
        self._reserved: dict[str, int] = {}

    @property
    def capacity(self) -> int:
        return self._capacity

    def __len__(self) -> int:
        return len(self._products)

    def __iter__(self) -> Iterator[Product]:
        return iter(self._products.values())

    def add(self, product: Product):
        if not isinstance(product, Product):
            raise TypeError("На склад можно добавить только товар")
        product_id = product.product_id
        self._check_add(product_id)
        self._products[product_id] = product.clone()
        self._reserved[product_id] = 0

    def find(self, product_id: str) -> Product | None:
        return self._products.get(product_id)

    def remove(self, product_id: str) -> Product:
        self._require_product(product_id)
        self._require_free(product_id, "удалить")
        self._reserved.pop(product_id, None)
        return self._products.pop(product_id)

    def clone(self) -> Warehouse:
        new_warehouse = Warehouse(self.capacity)
        for product in self:
            new_warehouse.add(product)
            new_warehouse._reserved[product.product_id] = self._reserved.get(
                product.product_id, 0
            )
        return new_warehouse

    def transfer_product(self, product_id: str, destination: Warehouse):
        if not isinstance(destination, Warehouse):
            raise TypeError("Склад назначения должен быть объектом Warehouse")

        self._require_product(product_id)
        self._require_free(product_id, "перенести")
        product = self._products[product_id]
        destination._check_add(product_id)
        destination._products[product_id] = product
        destination._reserved[product_id] = 0
        self._reserved.pop(product_id, None)
        del self._products[product_id]

    def available_quantity(self, product_id: str) -> Quantity:
        product = self._require_product(product_id)
        return Quantity(product.quantity.units - self._reserved.get(product_id, 0))

    def reserved_quantity(self, product_id: str) -> Quantity:
        self._require_product(product_id)
        return Quantity(self._reserved.get(product_id, 0))

    def reserve(self, product_id: str, quantity: Quantity):
        if not isinstance(quantity, Quantity):
            raise TypeError("Резервировать нужно Quantity")
        if quantity.units <= 0:
            raise ValueError("Резерв должен быть положительным")
        available = self.available_quantity(product_id)
        if quantity.units > available.units:
            raise InsufficientStockError(
                f"Товара {product_id} доступно {available.units}, "
                f"а требуется {quantity.units}"
            )
        self._reserved[product_id] = self._reserved.get(product_id, 0) + quantity.units

    def release(self, product_id: str, quantity: Quantity):
        if not isinstance(quantity, Quantity):
            raise TypeError("Освобождать нужно Quantity")
        if quantity.units <= 0:
            raise ValueError("Освобождаемый резерв должен быть положительным")
        reserved = self._reserved.get(product_id, 0)
        if quantity.units > reserved:
            raise ValueError(
                f"Нельзя освободить {quantity.units} шт. товара {product_id}: "
                f"зарезервировано {reserved}"
            )
        self._reserved[product_id] = reserved - quantity.units

    def commit_reservation(self, product_id: str, quantity: Quantity):
        """Списывает физический остаток и снимает ровно тот же резерв."""
        product = self._require_product(product_id)
        if not isinstance(quantity, Quantity):
            raise TypeError("Списывать нужно Quantity")
        reserved = self._reserved.get(product_id, 0)
        if quantity.units <= 0 or quantity.units > reserved:
            raise ValueError(
                f"Нельзя списать {quantity.units} шт. товара {product_id}: "
                f"зарезервировано {reserved}"
            )
        if product.quantity.units < quantity.units:
            raise InsufficientStockError(
                f"Физического остатка товара {product_id} недостаточно для списания"
            )
        product.adjust_quantity(-quantity.units)
        self._reserved[product_id] = reserved - quantity.units

    def change_price(self, product_id: str, price: Price):
        product = self._require_product(product_id)
        if not isinstance(price, Price):
            raise TypeError("Цена должна быть объектом Price")
        product.change_price(price)

    def adjust_quantity(self, product_id: str, delta: int):
        product = self._require_product(product_id)
        if type(delta) is not int:
            raise TypeError("Изменение остатка должно быть целым числом")
        new_quantity = product.quantity.units + delta
        reserved = self._reserved.get(product_id, 0)
        if new_quantity < 0:
            raise ValueError("Остаток не может быть отрицательным")
        if new_quantity < reserved:
            raise ActiveReservationError(
                f"Нельзя уменьшить остаток {product_id} до {new_quantity}: "
                f"зарезервировано {reserved}"
            )
        product.adjust_quantity(delta)

    def _require_product(self, product_id: str) -> Product:
        product = self._products.get(product_id)
        if product is None:
            raise KeyError(f"Товар с ID {product_id!r} не найден")
        return product

    def _require_free(self, product_id: str, action: str):
        reserved = self._reserved.get(product_id, 0)
        if reserved:
            raise ActiveReservationError(
                f"Нельзя {action} товар {product_id}: активно зарезервировано {reserved} шт."
            )

    def _check_add(self, product_id: str):
        if product_id in self._products:
            raise DuplicateProductError(f"Товар с ID {product_id!r} уже есть на складе")
        if len(self) >= self._capacity:
            raise WarehouseFullError(f"Склад заполнен (лимит {self._capacity})")
