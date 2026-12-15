"""Менеджер подписывается на заказы и ведёт платёжный журнал."""
from dataclasses import dataclass

from .attributes import Price
from .orders import Order, OrderEvent, OrderStatus, nonempty_text


@dataclass(frozen=True)
class Statistics:
    unique_clients: int
    active_orders: int
    gross: Price
    refunds: Price
    turnover: Price


class OrderManager:
    def __init__(self, max_active_per_client: int = 5):
        if type(max_active_per_client) is not int:
            raise TypeError("Лимит должен быть целым")
        if max_active_per_client <= 0:
            raise ValueError("Лимит должен быть положительным")
        self._limit = max_active_per_client
        self._orders: dict[str, Order] = {}
        self._payments: dict[str, tuple[str, int, int]] = {}
        self._refunds: set[str] = set()

    def active_count(self, client_id: str) -> int:
        return sum(o.client_id == client_id and o.status not in
                   (OrderStatus.CANCELLED, OrderStatus.DELIVERED) for o in self._orders.values())

    def create_order(self, client_id: str, region: str = "Санкт-Петербург") -> Order:
        order = self.create_draft(client_id, region)
        self.register(order)
        return order

    def create_draft(self, client_id: str, region: str = "Санкт-Петербург") -> Order:
        """Создаёт заказ без регистрации, чтобы операция могла пройти атомарно."""
        client_id = nonempty_text(client_id, "Клиент")
        region = nonempty_text(region, "Регион")
        if self.active_count(client_id) >= self._limit:
            raise ValueError(f"Лимит активных заказов клиента: {self._limit}")
        order = Order(client_id, region)
        order.subscribe(self._on_change)
        return order

    def register(self, order: Order) -> None:
        if not isinstance(order, Order):
            raise TypeError("Нужен объект Order")
        if order.order_id in self._orders:
            raise ValueError("Заказ уже зарегистрирован")
        if self.active_count(order.client_id) >= self._limit:
            raise ValueError(f"Лимит активных заказов клиента: {self._limit}")
        self._orders[order.order_id] = order

    def find(self, order_id: str) -> Order | None:
        return self._orders.get(order_id)

    @property
    def all_orders(self) -> tuple[Order, ...]:
        return tuple(self._orders.values())

    @property
    def max_active_per_client(self) -> int:
        return self._limit

    def _on_change(self, event: OrderEvent) -> None:
        if event.new_status == OrderStatus.PAID and event.payment is not None:
            self._payments.setdefault(event.order_id, (event.client_id,
                event.payment.total.kopecks, event.payment.cashback.kopecks))
        if event.new_status == OrderStatus.CANCELLED and event.order_id in self._payments:
            self._refunds.add(event.order_id)

    def bonus_balance(self, client_id: str) -> Price:
        return Price(sum(bonus for key, (client, _, bonus) in self._payments.items()
                         if client == client_id and key not in self._refunds))

    @property
    def statistics(self) -> Statistics:
        gross = sum(amount for _, amount, _ in self._payments.values())
        refunds = sum(self._payments[key][1] for key in self._refunds)
        return Statistics(len({o.client_id for o in self._orders.values()}),
                          sum(self.active_count(client) for client in
                              {o.client_id for o in self._orders.values()}),
                          Price(gross), Price(refunds), Price(gross - refunds))
