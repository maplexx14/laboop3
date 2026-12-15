"""Три демонстрационных сценария лабораторной №3."""
from __future__ import annotations

from .attributes import Price, Quantity
from .delivery import DeliveryUnavailableError
from .facade import ShopFacade
from .handlers import (
    CommandChain,
    CommandSyntaxError,
    InvalidCommandArguments,
    UnknownCommandError,
)
from .warehouse import InsufficientStockError


def _run(chain: CommandChain, facade: ShopFacade, line: str) -> None:
    print(f"\n> {line}")
    print(chain.execute(line, facade))


def _last_product(facade: ShopFacade, name: str):
    for warehouse in facade.warehouses.values():
        for product in warehouse:
            if product.name == name:
                return product
    raise AssertionError(f"Товар {name!r} не найден")


def main() -> None:
    facade = ShopFacade.default(lambda event: print(f"DeliveryProxy: {event}"))
    chain = CommandChain()

    print("=" * 72)
    print("Сценарий 1. Товары, цена, остаток, перемещение и просмотр")
    print("=" * 72)
    _run(chain, facade, 'add product smartphone "Учебный телефон" 1000.00 3 200')
    phone = _last_product(facade, "Учебный телефон")
    _run(chain, facade, 'add product tshirt "Учебная футболка" 500.00 2 180')
    shirt = _last_product(facade, "Учебная футболка")
    _run(chain, facade, 'add product laptop "Учебный ноутбук" 2000.00 1 1400')
    laptop = _last_product(facade, "Учебный ноутбук")
    _run(chain, facade, f"price {shirt.product_id} 450.50")
    _run(chain, facade, f"stock {shirt.product_id} 1")
    _run(chain, facade, f"transfer {shirt.product_id} reserve")
    _run(chain, facade, "show products")
    print("\nОшибки отсутствующего ID и неверного ввода не меняют склад:")
    try:
        chain.execute("price missing 100", facade)
    except KeyError as error:
        print(f"Ожидаемая ошибка: {error}")
    try:
        chain.execute("stock " + phone.product_id + " abc", facade)
    except InvalidCommandArguments as error:
        print(f"Ожидаемая ошибка аргументов: {error}")

    print("\n" + "=" * 72)
    print("Сценарий 2. Резерв, оплата, повтор оплаты, отмена и доставка")
    print("=" * 72)
    _run(chain, facade, f'create order "Анна" {phone.product_id}:2 courier')
    anna = facade.manager.all_orders[-1]
    print("Доступно после резерва:", facade.available_quantity(phone.product_id).units)
    try:
        facade.create_order("Борис", ((phone.product_id, Quantity(2)),), "pickup")
    except InsufficientStockError as error:
        print(f"Второй заказ отклонён целиком: {error}")
    assert facade.available_quantity(phone.product_id) == Quantity(1)

    _run(chain, facade, f"pay order {anna.order_id}")
    paid_total = anna.payment.total
    _run(chain, facade, f"pay order {anna.order_id}")
    facade.change_price(phone.product_id, Price(9_999_00))
    assert anna.payment.total == paid_total
    print(f"После изменения каталога оплаченная сумма неизменна: {paid_total}")

    _run(chain, facade, f'create order "Борис" {laptop.product_id}:1 pickup')
    boris = facade.manager.all_orders[-1]
    _run(chain, facade, f"cancel order {boris.order_id}")
    _run(chain, facade, f"cancel order {boris.order_id}")
    assert facade.available_quantity(laptop.product_id) == Quantity(1)
    print("Повторная отмена не вернула доступность второй раз.")

    _run(chain, facade, f"ship order {anna.order_id}")
    _run(chain, facade, f"deliver order {anna.order_id}")
    _run(chain, facade, "show orders")
    _run(chain, facade, "show statistics")

    print("\n" + "=" * 72)
    print("Сценарий 3. Атомарность, недоступная доставка и ошибки цепочки")
    print("=" * 72)
    before_laptop = facade.available_quantity(laptop.product_id)
    try:
        facade.create_order(
            "Вера", ((laptop.product_id, Quantity(1)), (phone.product_id, Quantity(2))),
            "pickup",
        )
    except InsufficientStockError as error:
        print(f"Многопозиционный заказ отклонён: {error}")
    assert facade.available_quantity(laptop.product_id) == before_laptop
    print("Первая позиция не осталась частично зарезервированной.")

    _run(chain, facade, 'add product milk "Учебное молоко" 80.00 1 900')
    milk = _last_product(facade, "Учебное молоко")
    _run(chain, facade,
         f'create order "Олег" {milk.product_id}:1 courier --region "Москва"')
    oleg = facade.manager.all_orders[-1]
    try:
        chain.execute(f"pay order {oleg.order_id}", facade)
    except DeliveryUnavailableError as error:
        print(f"Ожидаемый отказ доставки: {error}")
    assert oleg.status.value == "pending" and oleg.reservation_active
    _run(chain, facade, f"cancel order {oleg.order_id}")

    for bad in ("teleport product", "create order", "pay order missing"):
        try:
            chain.execute(bad, facade)
        except (CommandSyntaxError, KeyError) as error:
            print(f"Ожидаемая ошибка для {bad!r}: {error}")
    _run(chain, facade, "show statistics")
    print("\nВсе сценарии лабораторной №3 завершены.")


if __name__ == "__main__":
    main()
