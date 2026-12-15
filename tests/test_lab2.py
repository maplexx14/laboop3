import unittest
from dataclasses import FrozenInstanceError

from shop.attributes import Price, Quantity, Weight
from shop.delivery import (CourierDelivery, DeliveryProxy, DeliveryUnavailableError,
                           PickupDelivery, PostalDelivery)
from shop.discounts import Cashback, FreeDelivery, Gift, PercentageDiscount
from shop.factories import LaptopFactory, SmartphoneFactory
from shop.manager import OrderManager
from shop.orders import OrderStatus
from shop.products import ProductSpec
from shop.warehouse import DuplicateProductError, Warehouse


class ShopTests(unittest.TestCase):
    def setUp(self):
        self.manager = OrderManager()
        self.product = SmartphoneFactory().create(
            ProductSpec("Телефон", Price(10_005), Quantity(10), Weight(1_000)))
        self.order = self.manager.create_order("Клиент")
        self.order.add_item(self.product, Quantity(1))
        self.order.set_delivery(CourierDelivery())

    def test_delivery_boundaries_and_regions(self):
        for strategy, cost in ((CourierDelivery(), 50_000), (PickupDelivery(), 0),
                               (PostalDelivery(), 20_000)):
            self.assertTrue(strategy.is_available(self.order))
            self.assertEqual(strategy.get_cost(self.order), Price(cost))
            self.assertTrue(strategy.get_estimated_time())
        self.order.add_item(self.product, Quantity(9))
        self.assertTrue(PostalDelivery().is_available(self.order))
        self.order.add_item(self.product, Quantity(1))
        self.assertFalse(PostalDelivery().is_available(self.order))
        self.order.add_item(self.product, Quantity(9))
        self.assertTrue(CourierDelivery().is_available(self.order))
        self.order.add_item(self.product, Quantity(1))
        self.assertFalse(CourierDelivery().is_available(self.order))
        self.assertTrue(PickupDelivery().is_available(self.order))
        self.order.set_region("Неизвестный регион")
        for strategy in (CourierDelivery(), PickupDelivery(), PostalDelivery()):
            self.assertFalse(strategy.is_available(self.order))
            with self.assertRaises(DeliveryUnavailableError):
                strategy.get_cost(self.order)

    def test_proxy_cache_and_refusal_has_no_side_effects(self):
        class CountingCourier(CourierDelivery):
            calls = 0
            allowed = True
            def get_cost(self, order):
                self.calls += 1
                return super().get_cost(order)
            def is_available(self, order):
                return self.allowed and super().is_available(order)
        strategy = CountingCourier()
        received = []
        proxy = DeliveryProxy(strategy, received.append)
        proxy.get_cost(self.order)
        proxy.get_cost(self.order)
        self.assertEqual(strategy.calls, 1)
        strategy.allowed = False
        with self.assertRaises(DeliveryUnavailableError):
            proxy.get_cost(self.order)  # проверка доступности даже при наличии кеша
        self.assertEqual(strategy.calls, 1)
        strategy.allowed = True
        self.order.add_item(self.product, Quantity(1))
        proxy.get_cost(self.order)
        self.assertEqual(strategy.calls, 2)
        self.order.set_region("Москва")
        self.order.set_delivery(proxy)
        before = (self.order.lines, self.order.status, self.product.quantity)
        with self.assertRaises(DeliveryUnavailableError):
            self.order.pay()
        self.assertEqual((self.order.lines, self.order.status, self.product.quantity), before)
        self.assertIsNone(self.order.payment)
        self.assertEqual([e.outcome for e in received],
                         ["calculation", "cache hit", "refusal", "calculation", "refusal"])
        self.assertEqual(proxy.events, tuple(received))

    def test_each_promotion_and_combination(self):
        self.order.apply_discount(PercentageDiscount())
        self.assertEqual(self.order.calculate().goods, Price(9_004))
        self.assertEqual(self.order.calculate().delivery, Price(50_000))
        self.order.apply_discount(Cashback())
        result = self.order.calculate()
        self.assertEqual(result.cashback, Price(450))
        self.assertEqual(result.total, Price(59_004))
        self.order.apply_discount(FreeDelivery())
        self.assertEqual(self.order.calculate().total, Price(9_004))
        self.order.apply_discount(Gift())
        self.order.apply_discount(Gift())
        result = self.order.calculate()
        self.assertEqual(len(result.gifts), 1)
        for _ in range(3):
            self.assertEqual(self.order.calculate(), result)
        self.assertEqual(self.manager.bonus_balance("Клиент"), Price(0))
        self.order.pay()
        self.order.pay()
        self.assertEqual(self.manager.bonus_balance("Клиент"), Price(450))
        self.assertEqual(self.manager.statistics.turnover, result.total)
        self.order.cancel()
        self.order.cancel()
        self.assertEqual(self.manager.bonus_balance("Клиент"), Price(0))
        self.assertEqual(self.manager.statistics.turnover, Price(0))
        self.assertEqual(self.manager.statistics.refunds, result.total)

    def test_cache_region_and_tariff_inputs(self):
        from dataclasses import replace
        postal = PostalDelivery()
        proxy = DeliveryProxy(postal)
        proxy.get_cost(self.order)
        self.order.set_region("Москва")
        proxy.get_cost(self.order)
        proxy.get_cost(self.order)
        self.assertEqual([e.outcome for e in proxy.events],
                         ["calculation", "calculation", "cache hit"])
        # Новый тариф имеет иной ключ даже при прежней массе и регионе.
        from shop.delivery import FixedDelivery
        tariff = FixedDelivery(postal.name, postal.cost, postal.estimated_time,
                               postal.max_grams, postal.regions, postal.tariff_version)
        self.assertNotEqual(tariff.cache_key(self.order),
                            replace(tariff, tariff_version=2).cache_key(self.order))
        self.assertNotEqual(tariff.cache_key(self.order),
                            replace(tariff, cost=Price(30_000)).cache_key(self.order))

    def test_cashback_after_price_discounts_and_rounding(self):
        self.order.apply_discount(Cashback())
        self.order.apply_discount(PercentageDiscount(10))
        self.order.apply_discount(PercentageDiscount(20))
        result = self.order.calculate()
        self.assertEqual(result.goods, Price(7_203))
        self.assertEqual(result.cashback, Price(360))

    def test_observer_unsubscribe_and_lifecycle(self):
        events = []
        callback = events.append
        self.order.subscribe(callback)
        self.order.subscribe(callback)
        self.order.set_status(OrderStatus.PENDING)
        with self.assertRaises(ValueError):
            self.order.set_status(OrderStatus.SHIPPED)
        self.assertEqual(events, [])
        self.order.pay()
        self.order.pay()
        self.assertEqual(len(events), 1)
        event = events[0]
        self.assertEqual((event.order_id, event.old_status, event.new_status),
                         (self.order.order_id, OrderStatus.PENDING, OrderStatus.PAID))
        self.order.unsubscribe(callback)
        self.order.set_status(OrderStatus.SHIPPED)
        with self.assertRaises(ValueError): self.order.cancel()
        self.order.set_status(OrderStatus.DELIVERED)
        self.assertEqual(len(events), 1)
        self.assertEqual(self.manager.active_count("Клиент"), 0)
        self.assertGreater(self.manager.statistics.turnover.kopecks, 0)

    def test_limit_and_statistics(self):
        drafts = [self.manager.create_order("Клиент") for _ in range(4)]
        with self.assertRaises(ValueError): self.manager.create_order("Клиент")
        drafts[0].cancel()
        self.manager.create_order("Клиент")
        self.assertEqual(self.manager.active_count("Клиент"), 5)
        self.assertEqual(self.manager.statistics.turnover, Price(0))
        self.manager.create_order("Другой")
        self.assertEqual(self.manager.statistics.unique_clients, 2)
        self.assertIs(self.manager.find(self.order.order_id), self.order)
        self.assertIsNone(self.manager.find("missing"))

    def test_snapshots_safe_view_and_pending_only(self):
        before = self.order.calculate()
        self.product.change_price(Price(1))
        self.product.adjust_quantity(-10)
        self.assertEqual(self.order.calculate(), before)
        self.assertEqual(self.order.lines[0].quantity, Quantity(1))
        with self.assertRaises(FrozenInstanceError):
            self.order.lines[0].quantity = Quantity(5)
        self.order.pay()
        for mutation in (lambda: self.order.add_item(self.product, Quantity(1)),
                         lambda: self.order.remove_item(0),
                         lambda: self.order.apply_discount(FreeDelivery()),
                         lambda: self.order.set_delivery(PickupDelivery()),
                         lambda: self.order.set_region("Москва")):
            with self.assertRaises(ValueError): mutation()
        self.assertEqual(self.order.calculate(), before)

    def test_validation_and_removal(self):
        for client in ("", "  "):
            with self.assertRaises(ValueError): self.manager.create_order(client)
        with self.assertRaises(TypeError): self.manager.create_order(123)
        with self.assertRaises(ValueError): self.order.add_item(self.product, Quantity(0))
        with self.assertRaises(TypeError): self.order.add_item(self.product, 1)
        with self.assertRaises(ValueError): PercentageDiscount(101)
        with self.assertRaises(TypeError): Cashback(True)
        with self.assertRaises(ValueError): Gift("")
        self.order.remove_item(0)
        self.assertEqual(self.order.total_weight, Weight(0))
        with self.assertRaises(ValueError): self.order.pay()
        self.assertIsNone(self.order.payment)

    def test_lab1_compatibility(self):
        laptop = LaptopFactory().create(
            ProductSpec("Ноутбук", Price(50_000), Quantity(3), Weight(1_450)))
        self.assertEqual(laptop.category, self.product.category)
        self.assertNotEqual(laptop.weight, self.product.weight)
        warehouse = Warehouse(2)
        warehouse.add(self.product)
        warehouse.add(laptop)
        with self.assertRaises(DuplicateProductError): warehouse.add(self.product)
        clone = warehouse.clone()
        copied = clone.find(self.product.product_id)
        copied.adjust_quantity(-1)
        self.assertEqual(warehouse.find(self.product.product_id).quantity, Quantity(10))
        self.assertEqual(copied.product_id, self.product.product_id)
        self.assertEqual([p.product_id for p in warehouse],
                         [p.product_id for p in warehouse])


if __name__ == "__main__":
    unittest.main()
