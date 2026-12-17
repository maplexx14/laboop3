"""Chain of Responsibility для разбора пользовательского ввода."""
from __future__ import annotations

import shlex
from abc import ABC, abstractmethod
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from .attributes import Price, Quantity, Weight
from .commands import (
    AdjustQuantityCommand,
    AddProductCommand,
    AddWarehouseCommand,
    CancelOrderCommand,
    ChangePriceCommand,
    Command,
    CreateOrderCommand,
    DeliverOrderCommand,
    HelpCommand,
    PayOrderCommand,
    RemoveProductCommand,
    ShipOrderCommand,
    ShowOrdersCommand,
    ShowProductsCommand,
    ShowSettingsCommand,
    ShowStatisticsCommand,
    TransferProductCommand,
)
from .facade import ShopFacade


class CommandSyntaxError(ValueError):
    """Базовая ошибка разбора ввода."""


class UnknownCommandError(CommandSyntaxError):
    """Первое слово не принадлежит ни одной группе команд."""


class InvalidCommandArguments(CommandSyntaxError):
    """Команда известна, но её аргументы некорректны."""


DELIVERY_KEYS = frozenset({"courier", "pickup", "postal"})
DISCOUNT_KEYS = frozenset({"sale10", "cashback5", "free_delivery", "gift"})


def parse_price(text: str) -> Price:
    try:
        value = Decimal(text.replace(",", "."))
    except InvalidOperation as error:
        raise InvalidCommandArguments(f"Некорректная цена: {text!r}") from error
    if not value.is_finite() or value < 0:
        raise InvalidCommandArguments(f"Цена должна быть неотрицательным числом: {text!r}")
    try:
        kopecks = (value * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    except InvalidOperation as error:
        raise InvalidCommandArguments(f"Слишком большая цена: {text!r}") from error
    return Price(int(kopecks))


def parse_int(text: str, name: str) -> int:
    try:
        return int(text)
    except ValueError as error:
        raise InvalidCommandArguments(f"{name} должно быть целым числом: {text!r}") from error


def parse_positive_int(text: str, name: str) -> int:
    value = parse_int(text, name)
    if value <= 0:
        raise InvalidCommandArguments(f"{name} должно быть положительным")
    return value


def parse_nonnegative_int(text: str, name: str) -> int:
    value = parse_int(text, name)
    if value < 0:
        raise InvalidCommandArguments(f"{name} должно быть неотрицательным")
    return value


class InputHandler(ABC):
    def __init__(self, next_handler: InputHandler | None = None):
        self._next = next_handler

    def set_next(self, next_handler: InputHandler) -> InputHandler:
        if not isinstance(next_handler, InputHandler):
            raise TypeError("Следующий обработчик должен быть InputHandler")
        self._next = next_handler
        return next_handler

    def handle(self, words: list[str], facade: ShopFacade) -> Command | None:
        if self._owns(words):
            return self._parse(words, facade)
        if self._next is not None:
            return self._next.handle(words, facade)
        return None

    @abstractmethod
    def _owns(self, words: list[str]) -> bool:
        ...

    @abstractmethod
    def _parse(self, words: list[str], facade: ShopFacade) -> Command:
        ...


class ProductInputHandler(InputHandler):
    _COMMANDS = frozenset({"add", "price", "stock", "transfer", "remove"})

    def _owns(self, words: list[str]) -> bool:
        return bool(words) and words[0] in self._COMMANDS

    def _parse(self, words: list[str], facade: ShopFacade) -> Command:
        command = words[0]
        if command == "add":
            if len(words) >= 2 and words[1] == "warehouse":
                if len(words) not in (3, 4):
                    raise InvalidCommandArguments(
                        "Формат: add warehouse <имя> [вместимость]"
                    )
                capacity = (
                    parse_nonnegative_int(words[3], "Вместимость")
                    if len(words) == 4 else 20
                )
                return AddWarehouseCommand(facade, words[2], capacity)
            if len(words) not in (7, 8) or words[1] != "product":
                raise InvalidCommandArguments(
                    "Формат: add warehouse <имя> [вместимость] или "
                    "add product <вид> \"<название>\" <цена_руб> <количество> <масса_г> [склад]"
                )
            warehouse = words[7] if len(words) == 8 else "main"
            return AddProductCommand(
                facade, words[2], words[3], parse_price(words[4]),
                Quantity(parse_nonnegative_int(words[5], "Количество")),
                Weight(parse_nonnegative_int(words[6], "Масса")), warehouse,
            )
        if command == "price":
            if len(words) != 3:
                raise InvalidCommandArguments("Формат: price <productId> <цена_руб>")
            return ChangePriceCommand(facade, words[1], parse_price(words[2]))
        if command == "stock":
            if len(words) != 3:
                raise InvalidCommandArguments("Формат: stock <productId> <целая_дельта>")
            return AdjustQuantityCommand(
                facade, words[1], parse_int(words[2], "Изменение остатка")
            )
        if command == "transfer":
            if len(words) != 3:
                raise InvalidCommandArguments("Формат: transfer <productId> <main|reserve>")
            return TransferProductCommand(facade, words[1], words[2])
        if len(words) != 3 or words[1] != "product":
            raise InvalidCommandArguments("Формат: remove product <productId>")
        return RemoveProductCommand(facade, words[2])


class OrderInputHandler(InputHandler):
    _COMMANDS = frozenset({"create", "pay", "cancel", "ship", "deliver"})

    def _owns(self, words: list[str]) -> bool:
        return bool(words) and words[0] in self._COMMANDS

    def _parse(self, words: list[str], facade: ShopFacade) -> Command:
        command = words[0]
        if command == "create":
            return self._parse_create(words, facade)
        if len(words) != 3 or words[1] != "order":
            raise InvalidCommandArguments(f"Формат: {command} order <orderId>")
        classes = {
            "pay": PayOrderCommand,
            "cancel": CancelOrderCommand,
            "ship": ShipOrderCommand,
            "deliver": DeliverOrderCommand,
        }
        return classes[command](facade, words[2])

    def _parse_create(self, words: list[str], facade: ShopFacade) -> Command:
        if len(words) < 3 or words[1] != "order":
            raise InvalidCommandArguments(
                "Формат: create order \"<клиент>\" <id>:<кол-во> ... <courier|pickup|postal>"
            )
        region = "Санкт-Петербург"
        discount_keys: list[str] = []
        positional: list[str] = []
        index = 2
        while index < len(words):
            token = words[index]
            if token == "--region":
                if index + 1 >= len(words):
                    raise InvalidCommandArguments("После --region нужен регион")
                region = words[index + 1]
                index += 2
            elif token.startswith("--region="):
                region = token.split("=", 1)[1]
                index += 1
            elif token == "--discount":
                if index + 1 >= len(words):
                    raise InvalidCommandArguments("После --discount нужен ключ акции")
                discount_keys.append(words[index + 1])
                index += 2
            elif token.startswith("--discount="):
                discount_keys.append(token.split("=", 1)[1])
                index += 1
            else:
                positional.append(token)
                index += 1

        if len(positional) < 3:
            raise InvalidCommandArguments(
                "Нужны клиент, хотя бы одна строка заказа и способ доставки"
            )
        client = positional[0]
        if not client.strip():
            raise InvalidCommandArguments("Клиент не может быть пустым")
        if not region.strip():
            raise InvalidCommandArguments("Регион не может быть пустым")
        delivery_name = positional[-1].lower()
        if delivery_name not in DELIVERY_KEYS:
            raise InvalidCommandArguments(
                f"Неизвестная доставка {delivery_name!r}; ожидается courier, pickup или postal"
            )
        for key in discount_keys:
            if key not in DISCOUNT_KEYS:
                raise InvalidCommandArguments(
                    f"Неизвестная акция {key!r}: допустимы {', '.join(sorted(DISCOUNT_KEYS))}"
                )

        items: list[tuple[str, Quantity]] = []
        for text in positional[1:-1]:
            if text.count(":") != 1:
                raise InvalidCommandArguments(f"Строка заказа должна быть id:кол-во: {text!r}")
            product_id, quantity_text = text.split(":", 1)
            if not product_id:
                raise InvalidCommandArguments("В строке заказа пустой ID товара")
            items.append((product_id, Quantity(parse_positive_int(quantity_text, "Количество"))))
        return CreateOrderCommand(
            facade, client, tuple(items), delivery_name, region, tuple(discount_keys)
        )


class InfoInputHandler(InputHandler):
    _COMMANDS = frozenset({"show", "help"})

    def _owns(self, words: list[str]) -> bool:
        return bool(words) and words[0] in self._COMMANDS

    def _parse(self, words: list[str], facade: ShopFacade) -> Command:
        if words[0] == "help":
            if len(words) != 1:
                raise InvalidCommandArguments("help не принимает аргументов")
            return HelpCommand(facade)
        if len(words) != 2:
            raise InvalidCommandArguments("Формат: show products|orders|statistics|settings")
        commands = {
            "products": ShowProductsCommand,
            "orders": ShowOrdersCommand,
            "statistics": ShowStatisticsCommand,
            "stats": ShowStatisticsCommand,
            "settings": ShowSettingsCommand,
        }
        command_class = commands.get(words[1])
        if command_class is None:
            raise InvalidCommandArguments(f"Неизвестный раздел показа: {words[1]!r}")
        return command_class(facade)


class CommandChain:
    def __init__(self):
        product = ProductInputHandler()
        order = product.set_next(OrderInputHandler())
        order.set_next(InfoInputHandler())
        self._head = product

    def parse_with_facade(self, raw: str, facade: ShopFacade) -> Command:
        try:
            words = shlex.split(raw)
        except ValueError as error:
            raise InvalidCommandArguments(f"Не удалось разобрать ввод: {error}") from error
        if not words:
            raise InvalidCommandArguments("Пустая команда")
        command = self._head.handle(words, facade)
        if command is None:
            raise UnknownCommandError(f"Неизвестная команда: {words[0]!r}")
        return command

    def execute(self, raw: str, facade: ShopFacade) -> str:
        return facade.execute(self.parse_with_facade(raw, facade))
