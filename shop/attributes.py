from __future__ import annotations

from dataclasses import dataclass


def _validate_nonnegative_int(value: int, name: str):
    if type(value) is not int:
        raise TypeError(f"{name} должно быть целым числом")
    if value < 0:
        raise ValueError(f"{name} должно быть неотрицательным")


@dataclass(frozen=True)
class Price:
    kopecks: int

    def __post_init__(self):
        _validate_nonnegative_int(self.kopecks, "Число копеек")

    def __str__(self) -> str:
        rubles, kopecks = divmod(self.kopecks, 100)
        return f"{rubles},{kopecks:02d} руб."


@dataclass(frozen=True)
class Quantity:
    units: int
    def __post_init__(self):
        _validate_nonnegative_int(self.units, "Количество единиц")

    def with_delta(self, delta: int) -> Quantity:
        if type(delta) is not int:
            raise TypeError("Изменение остатка должно быть целым числом")
        return Quantity(self.units + delta)


@dataclass(frozen=True)
class Weight:
    grams: int

    def __post_init__(self):
        _validate_nonnegative_int(self.grams, "Число граммов")

    def __str__(self) -> str:
        return f"{self.grams} г"
