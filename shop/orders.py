"""Заказ, снимки строк и Observer статусов."""
from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum
from uuid import uuid4

from .attributes import Price, Quantity, Weight
from .delivery import Delivery
from .discounts import Calculation, Cashback, DiscountStrategy
from .products import Product


class OrderStatus(str, Enum):
    PENDING = "pending"
    PAID = "paid"
    SHIPPED = "shipped"
    DELIVERED = "delivered"
    CANCELLED = "cancelled"


@dataclass(frozen=True)
class OrderLine:
    product_id: str
    name: str
    quantity: Quantity
    unit_price: Price
    unit_weight: Weight

    @property
    def total_price(self) -> Price:
        return Price(self.unit_price.kopecks * self.quantity.units)

    @property
    def total_weight(self) -> Weight:
        return Weight(self.unit_weight.grams * self.quantity.units)


@dataclass(frozen=True)
class OrderEvent:
    order_id: str
    client_id: str
    old_status: OrderStatus
    new_status: OrderStatus
    payment: Calculation | None


Observer = Callable[[OrderEvent], None]


def nonempty_text(value: str, name: str) -> str:
    if not isinstance(value, str):
        raise TypeError(f"{name} должен быть строкой")
    if not value.strip():
        raise ValueError(f"{name} не может быть пустым")
    return value.strip()


class Order:
    def __init__(self, client_id: str, region: str):
        self._client_id = nonempty_text(client_id, "Клиент")
        self._region = nonempty_text(region, "Регион")
        self._order_id = uuid4().hex
        self._status = OrderStatus.PENDING
        self._lines: list[OrderLine] = []
        self._discounts: list[DiscountStrategy] = []
        self._delivery: Delivery | None = None
        self._payment: Calculation | None = None
        self._reservation_active = False
        self._observers: list[Observer] = []
        self._observer_errors: list[Exception] = []

    @property
    def order_id(self) -> str: return self._order_id
    @property
    def client_id(self) -> str: return self._client_id
    @property
    def region(self) -> str: return self._region
    @property
    def status(self) -> OrderStatus: return self._status
    @property
    def lines(self) -> tuple[OrderLine, ...]: return tuple(self._lines)
    @property
    def payment(self) -> Calculation | None: return self._payment
    @property
    def delivery(self) -> Delivery | None: return self._delivery
    @property
    def reservation_active(self) -> bool: return self._reservation_active
    @property
    def observer_errors(self) -> tuple[Exception, ...]: return tuple(self._observer_errors)
    @property
    def total_weight(self) -> Weight:
        return Weight(sum(line.total_weight.grams for line in self._lines))

    def _require_pending(self):
        if self.status != OrderStatus.PENDING:
            raise ValueError("Изменять можно только неоплаченный заказ")

    def add_item(self, product: Product, quantity: Quantity) -> None:
        self._require_pending()
        if not isinstance(product, Product) or not isinstance(quantity, Quantity):
            raise TypeError("Нужны Product и Quantity")
        if quantity.units == 0:
            raise ValueError("В строке нужно положительное количество")
        self._lines.append(OrderLine(product.product_id, product.name, quantity,
                                     product.price, product.weight))

    def remove_item(self, index: int) -> None:
        self._require_pending()
        if type(index) is not int:
            raise TypeError("Индекс должен быть целым")
        if not 0 <= index < len(self._lines):
            raise IndexError("Нет такой строки")
        del self._lines[index]

    def apply_discount(self, discount: DiscountStrategy) -> None:
        self._require_pending()
        if not isinstance(discount, DiscountStrategy):
            raise TypeError("Нужна стратегия акции")
        if discount not in self._discounts:
            self._discounts.append(discount)

    def set_delivery(self, delivery: Delivery) -> None:
        self._require_pending()
        if not isinstance(delivery, Delivery):
            raise TypeError("Нужна стратегия доставки")
        self._delivery = delivery

    def mark_reserved(self) -> None:
        if self.status != OrderStatus.PENDING:
            raise ValueError("Резервировать можно только неоплаченный заказ")
        if self._reservation_active:
            raise ValueError("Резерв заказа уже активен")
        self._reservation_active = True

    def close_reservation(self) -> bool:
        """Снимает признак резерва. Повторный вызов ничего не меняет."""
        if not self._reservation_active:
            return False
        self._reservation_active = False
        return True

    def set_region(self, region: str) -> None:
        self._require_pending()
        self._region = nonempty_text(region, "Регион")

    def calculate(self) -> Calculation:
        if self._payment is not None:
            return self._payment
        if self._delivery is None:
            raise ValueError("Выберите доставку")
        calculation = Calculation(Price(sum(line.total_price.kopecks for line in self._lines)),
                                  self._delivery.get_cost(self))
        # Ценовые акции идут в порядке добавления; cashback всегда после них.
        ordered = [d for d in self._discounts if not isinstance(d, Cashback)]
        ordered += [d for d in self._discounts if isinstance(d, Cashback)]
        for discount in ordered:
            calculation = discount.apply(calculation)
        return calculation

    def subscribe(self, observer: Observer) -> None:
        if not callable(observer):
            raise TypeError("Подписчик должен быть вызываемым")
        if observer not in self._observers:
            self._observers.append(observer)

    def unsubscribe(self, observer: Observer) -> None:
        if observer in self._observers:
            self._observers.remove(observer)

    def set_status(self, status: OrderStatus) -> None:
        if not isinstance(status, OrderStatus):
            raise TypeError("Нужен OrderStatus")
        if status == self.status:
            return
        transitions = {
            OrderStatus.PENDING: {OrderStatus.PAID, OrderStatus.CANCELLED},
            OrderStatus.PAID: {OrderStatus.SHIPPED, OrderStatus.CANCELLED},
            OrderStatus.SHIPPED: {OrderStatus.DELIVERED},
            OrderStatus.DELIVERED: set(), OrderStatus.CANCELLED: set(),
        }
        if status not in transitions[self.status]:
            raise ValueError(f"Недопустимый переход {self.status.value} → {status.value}")
        if status == OrderStatus.PAID:
            if not self._lines:
                raise ValueError("Нельзя оплатить пустой заказ")
            self._payment = self.calculate()
        old_status = self._status
        self._status = status
        event = OrderEvent(self.order_id, self.client_id, old_status, status, self.payment)
        for observer in tuple(self._observers):
            try:
                observer(event)
            except Exception as error:
                # Ошибка внешнего подписчика не прерывает остальные уведомления.
                self._observer_errors.append(error)

    def pay(self) -> None: self.set_status(OrderStatus.PAID)
    def cancel(self) -> None: self.set_status(OrderStatus.CANCELLED)

    def __str__(self) -> str:
        total = f", оплачено {self.payment.total}" if self.payment else ""
        return (f"Заказ {self.order_id}, клиент {self.client_id}: {self.status.value}, "
                f"строк {len(self.lines)}, масса {self.total_weight}{total}")
