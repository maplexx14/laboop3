"""Демонстрация существенных сценариев лабораторной №2."""
from .attributes import Price, Quantity, Weight
from .delivery import (CourierDelivery, DeliveryProxy, DeliveryUnavailableError,
                       PickupDelivery, PostalDelivery)
from .discounts import Cashback, FreeDelivery, Gift, PercentageDiscount
from .factories import LaptopFactory, SmartphoneFactory
from .manager import OrderManager
from .orders import OrderStatus
from .products import ProductSpec
from .warehouse import Warehouse


def main():
    warehouse = Warehouse(2)
    phone = SmartphoneFactory().create(
        ProductSpec("Pixel 8", Price(4_999_000), Quantity(8), Weight(187)))
    laptop = LaptopFactory().create(
        ProductSpec("ThinkPad E14", Price(7_499_000), Quantity(4), Weight(1_450)))
    warehouse.add(phone)
    warehouse.add(laptop)
    print("Товары из работы №1:")
    for product in warehouse:
        print(f"{product.name}: {product.price}, {product.weight}")

    manager = OrderManager()
    order = manager.create_order("Анна")
    order.add_item(phone, Quantity(1))
    courier = DeliveryProxy(CourierDelivery(), print)
    print("\nТри доставки на допустимой массе:")
    for strategy in (courier, DeliveryProxy(PickupDelivery(), print),
                     DeliveryProxy(PostalDelivery(), print)):
        print(strategy.get_cost(order), strategy.get_estimated_time())
    courier.get_cost(order)
    order.add_item(laptop, Quantity(1))
    courier.get_cost(order)
    order.set_region("Москва")
    try:
        courier.get_cost(order)
    except DeliveryUnavailableError as error:
        print(error)
    order.set_region("Санкт-Петербург")

    print("\nЧетыре акции и повторный пересчёт:")
    order.set_delivery(courier)
    order.apply_discount(PercentageDiscount(10))
    order.apply_discount(Cashback(5))
    order.apply_discount(FreeDelivery())
    order.apply_discount(Gift())
    first = order.calculate()
    assert order.calculate() == first
    assert manager.bonus_balance("Анна") == Price(0)
    print(f"Товары после скидки: {first.goods}; доставка: {first.delivery}")
    print(f"К оплате: {first.total}; cashback: {first.cashback}; подарки: {first.gifts}")

    events = []
    def observer(event):
        events.append(event)
        print(f"Observer: {event.old_status.value} -> {event.new_status.value}")
    order.subscribe(observer)
    order.subscribe(observer)
    order.pay()
    order.pay()
    assert len(events) == 1
    phone.change_price(Price(1))
    assert order.calculate() == first and phone.quantity == Quantity(8)
    print(order)
    print("После оплаты:", manager.statistics, "бонусы:", manager.bonus_balance("Анна"))
    order.unsubscribe(observer)
    order.cancel()
    order.cancel()
    assert len(events) == 1 and manager.statistics.turnover == Price(0)
    print("После отмены и отписки:", manager.statistics)

    print("\nЛимит и его освобождение:")
    drafts = [manager.create_order("Борис") for _ in range(5)]
    try:
        manager.create_order("Борис")
    except ValueError as error:
        print(error)
    drafts[0].cancel()
    manager.create_order("Борис")
    print("После отмены можно создать заказ; активных:", manager.active_count("Борис"))

    print("\nОтказ при превышении массы:")
    heavy = manager.create_order("Вера")
    heavy.add_item(laptop, Quantity(15))
    heavy.set_delivery(courier)
    try:
        heavy.pay()
    except DeliveryUnavailableError as error:
        print(error)
    assert heavy.status == OrderStatus.PENDING and heavy.payment is None

    print("\nПолный жизненный цикл:")
    complete = manager.create_order("Глеб")
    complete.add_item(laptop, Quantity(1))
    complete.set_delivery(PickupDelivery())
    complete.pay()
    complete.set_status(OrderStatus.SHIPPED)
    complete.set_status(OrderStatus.DELIVERED)
    print(complete)
    print("Итоговая статистика:", manager.statistics)
    print("Все демонстрационные проверки пройдены.")


if __name__ == "__main__":
    main()
