"""Взаимозаменяемые доставки и Proxy с кешем и журналом."""
from abc import ABC, abstractmethod
from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol

from .attributes import Price, Weight


class DeliveryOrder(Protocol):
    @property
    def order_id(self) -> str: ...
    @property
    def region(self) -> str: ...
    @property
    def total_weight(self) -> Weight: ...


class DeliveryUnavailableError(ValueError):
    """Способ доставки недоступен для массы или региона."""


class Delivery(ABC):
    @abstractmethod
    def get_cost(self, order: DeliveryOrder) -> Price: ...

    @abstractmethod
    def is_available(self, order: DeliveryOrder) -> bool: ...

    @abstractmethod
    def get_estimated_time(self) -> str: ...

    @abstractmethod
    def cache_key(self, order: DeliveryOrder) -> tuple:
        """Все входы, влияющие на тариф и его версию."""


@dataclass(frozen=True)
class FixedDelivery(Delivery):
    name: str
    cost: Price
    estimated_time: str
    max_grams: int | None
    regions: frozenset[str]
    tariff_version: int = 1

    def is_available(self, order: DeliveryOrder) -> bool:
        return order.region in self.regions and (
            self.max_grams is None or order.total_weight.grams <= self.max_grams)

    def get_cost(self, order: DeliveryOrder) -> Price:
        if not self.is_available(order):
            raise DeliveryUnavailableError(f"{self.name}: недоступная масса или регион")
        return self.cost

    def get_estimated_time(self) -> str:
        return self.estimated_time

    def cache_key(self, order: DeliveryOrder) -> tuple:
        return (type(self), self.name, self.cost, self.max_grams, self.regions,
                self.tariff_version, order.total_weight.grams, order.region)


class CourierDelivery(FixedDelivery):
    def __init__(self):
        super().__init__("Курьер", Price(50_000), "1–2 дня", 20_000,
                         frozenset({"Санкт-Петербург"}))


class PickupDelivery(FixedDelivery):
    def __init__(self):
        super().__init__("Самовывоз", Price(0), "1–3 дня", None,
                         frozenset({"Санкт-Петербург"}))


class PostalDelivery(FixedDelivery):
    def __init__(self):
        super().__init__("Почта", Price(20_000), "5–10 дней", 10_000,
                         frozenset({"Санкт-Петербург", "Москва"}))


@dataclass(frozen=True)
class DeliveryEvent:
    order_id: str
    outcome: str
    key: tuple

    def __str__(self):
        return f"Доставка {self.order_id}: {self.outcome}"


class DeliveryProxy(Delivery):
    def __init__(self, delivery: Delivery, sink: Callable[[DeliveryEvent], None] | None = None):
        if not isinstance(delivery, Delivery):
            raise TypeError("Нужна стратегия Delivery")
        self._delivery = delivery
        self._cache: dict[tuple, Price] = {}
        self._events: list[DeliveryEvent] = []
        self._sink = sink

    @property
    def events(self) -> tuple[DeliveryEvent, ...]:
        return tuple(self._events)

    def _record(self, order: DeliveryOrder, outcome: str, key: tuple):
        event = DeliveryEvent(order.order_id, outcome, key)
        self._events.append(event)
        if self._sink is not None:
            self._sink(event)

    def is_available(self, order: DeliveryOrder) -> bool:
        return self._delivery.is_available(order)

    def get_estimated_time(self) -> str:
        return self._delivery.get_estimated_time()

    def cache_key(self, order: DeliveryOrder) -> tuple:
        return self._delivery.cache_key(order)

    def get_cost(self, order: DeliveryOrder) -> Price:
        key = self.cache_key(order)
        if not self.is_available(order):
            self._record(order, "refusal", key)
            raise DeliveryUnavailableError("Доставка недоступна: масса или регион")
        if key in self._cache:
            self._record(order, "cache hit", key)
            return self._cache[key]
        try:
            cost = self._delivery.get_cost(order)
        except DeliveryUnavailableError:
            self._record(order, "refusal", key)
            raise
        self._cache[key] = cost
        self._record(order, "calculation", key)
        return cost
