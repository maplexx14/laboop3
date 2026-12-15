"""Strategy: акции преобразуют неизменяемый расчёт без начислений."""
from abc import ABC, abstractmethod
from dataclasses import dataclass, replace
from decimal import Decimal, ROUND_HALF_UP

from .attributes import Price


@dataclass(frozen=True)
class Calculation:
    goods: Price
    delivery: Price
    cashback: Price = Price(0)
    gifts: tuple[str, ...] = ()

    @property
    def total(self) -> Price:
        return Price(self.goods.kopecks + self.delivery.kopecks)


def percentage(price: Price, percent: int) -> Price:
    return Price(int((Decimal(price.kopecks) * percent / 100).quantize(
        Decimal("1"), rounding=ROUND_HALF_UP)))


class DiscountStrategy(ABC):
    @abstractmethod
    def apply(self, calculation: Calculation) -> Calculation:
        ...


@dataclass(frozen=True)
class PercentageDiscount(DiscountStrategy):
    percent: int = 10

    def __post_init__(self):
        if type(self.percent) is not int:
            raise TypeError("Процент должен быть целым")
        if not 0 <= self.percent <= 100:
            raise ValueError("Процент должен быть от 0 до 100")

    def apply(self, calculation: Calculation) -> Calculation:
        reduction = percentage(calculation.goods, self.percent)
        return replace(calculation, goods=Price(calculation.goods.kopecks - reduction.kopecks))


@dataclass(frozen=True)
class Cashback(PercentageDiscount):
    percent: int = 5

    def apply(self, calculation: Calculation) -> Calculation:
        bonus = percentage(calculation.goods, self.percent)
        return replace(calculation, cashback=Price(calculation.cashback.kopecks + bonus.kopecks))


@dataclass(frozen=True)
class FreeDelivery(DiscountStrategy):
    def apply(self, calculation: Calculation) -> Calculation:
        return replace(calculation, delivery=Price(0))


@dataclass(frozen=True)
class Gift(DiscountStrategy):
    name: str = "Подарочная открытка"

    def __post_init__(self):
        if not isinstance(self.name, str):
            raise TypeError("Название подарка должно быть строкой")
        if not self.name.strip():
            raise ValueError("Название подарка не может быть пустым")

    def apply(self, calculation: Calculation) -> Calculation:
        gifts = tuple(dict.fromkeys((*calculation.gifts, self.name)))
        return replace(calculation, gifts=gifts)
