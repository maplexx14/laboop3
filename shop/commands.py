"""Command: пользовательские действия как объекты с параметрами."""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import TYPE_CHECKING

from .attributes import Price, Quantity, Weight

if TYPE_CHECKING:
    from .facade import ShopFacade


class Command(ABC):
    @abstractmethod
    def execute(self) -> str:
        """Выполняет действие через прикладной вход и возвращает текст результата."""


@dataclass(frozen=True)
class AddWarehouseCommand(Command):
    facade: ShopFacade
    name: str
    capacity: int = 20

    def execute(self) -> str:
        warehouse = self.facade.add_warehouse(self.name, self.capacity)
        return f"Добавлен склад {self.name} (вместимость {warehouse.capacity})."


@dataclass(frozen=True)
class AddProductCommand(Command):
    facade: ShopFacade
    kind: str
    name: str
    price: Price
    quantity: Quantity
    weight: Weight
    warehouse_name: str = "main"

    def execute(self) -> str:
        product = self.facade.add_product(
            self.kind, self.name, self.price, self.quantity, self.weight,
            warehouse_name=self.warehouse_name,
        )
        return (f"Добавлен товар {product.product_id}: {product.name}, "
                f"{product.price}, {product.quantity.units} шт.")


@dataclass(frozen=True)
class ChangePriceCommand(Command):
    facade: ShopFacade
    product_id: str
    price: Price

    def execute(self) -> str:
        self.facade.change_price(self.product_id, self.price)
        return f"Цена товара {self.product_id} изменена на {self.price}"


@dataclass(frozen=True)
class AdjustQuantityCommand(Command):
    facade: ShopFacade
    product_id: str
    delta: int

    def execute(self) -> str:
        product = self.facade.adjust_quantity(self.product_id, self.delta)
        return (f"Остаток {product.product_id} изменён: {product.quantity.units} шт., "
                f"доступно {self.facade.available_quantity(self.product_id).units} шт.")


@dataclass(frozen=True)
class TransferProductCommand(Command):
    facade: ShopFacade
    product_id: str
    destination: str

    def execute(self) -> str:
        self.facade.transfer_product(self.product_id, self.destination)
        return f"Товар {self.product_id} перенесён на склад {self.destination}."


@dataclass(frozen=True)
class RemoveProductCommand(Command):
    facade: ShopFacade
    product_id: str

    def execute(self) -> str:
        product = self.facade.remove_product(self.product_id)
        return f"Удалён товар {product.product_id}: {product.name}."


@dataclass(frozen=True)
class CreateOrderCommand(Command):
    facade: ShopFacade
    client_id: str
    items: tuple[tuple[str, Quantity], ...]
    delivery_name: str
    region: str = "Санкт-Петербург"
    discounts: tuple[str, ...] = ()

    def execute(self) -> str:
        order = self.facade.create_order(
            self.client_id, self.items, self.delivery_name,
            region=self.region, discounts=self.discounts,
        )
        return self.facade.format_order(order)


@dataclass(frozen=True)
class PayOrderCommand(Command):
    facade: ShopFacade
    order_id: str

    def execute(self) -> str:
        order = self.facade.pay_order(self.order_id)
        return f"Заказ {order.order_id} оплачен. {self.facade.format_order(order)}"


@dataclass(frozen=True)
class CancelOrderCommand(Command):
    facade: ShopFacade
    order_id: str

    def execute(self) -> str:
        order = self.facade.cancel_order(self.order_id)
        return f"Заказ {order.order_id} отменён; резерв освобождён однократно."


@dataclass(frozen=True)
class ShipOrderCommand(Command):
    facade: ShopFacade
    order_id: str

    def execute(self) -> str:
        order = self.facade.ship_order(self.order_id)
        return f"Заказ {order.order_id} отправлен."


@dataclass(frozen=True)
class DeliverOrderCommand(Command):
    facade: ShopFacade
    order_id: str

    def execute(self) -> str:
        order = self.facade.deliver_order(self.order_id)
        return f"Заказ {order.order_id} доставлен."


@dataclass(frozen=True)
class ShowProductsCommand(Command):
    facade: ShopFacade

    def execute(self) -> str:
        return self.facade.format_products()


@dataclass(frozen=True)
class ShowOrdersCommand(Command):
    facade: ShopFacade

    def execute(self) -> str:
        return self.facade.format_orders()


@dataclass(frozen=True)
class ShowStatisticsCommand(Command):
    facade: ShopFacade

    def execute(self) -> str:
        return self.facade.format_statistics()


@dataclass(frozen=True)
class ShowSettingsCommand(Command):
    facade: ShopFacade

    def execute(self) -> str:
        return self.facade.format_settings()


@dataclass(frozen=True)
class HelpCommand(Command):
    facade: ShopFacade

    def execute(self) -> str:
        return self.facade.help_text
