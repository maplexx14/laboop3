import unittest

from shop.attributes import Price, Quantity, Weight
from shop.delivery import Delivery, DeliveryUnavailableError
from shop.facade import ShopFacade
from shop.handlers import CommandChain, InvalidCommandArguments, UnknownCommandError
from shop.manager import OrderManager
from shop.mediator import ShopMediator
from shop.orders import OrderStatus
from shop.warehouse import (
    ActiveReservationError,
    InsufficientStockError,
    Warehouse,
)


class ToggleDelivery(Delivery):
    def __init__(self):
        self.allowed = True

    def is_available(self, order):
        return self.allowed

    def get_cost(self, order):
        if not self.allowed:
            raise DeliveryUnavailableError("тестовая доставка недоступна")
        return Price(0)

    def get_estimated_time(self):
        return "тест"

    def cache_key(self, order):
        return (type(self), self.allowed, order.total_weight, order.region)


class Lab3Tests(unittest.TestCase):
    def setUp(self):
        self.facade = ShopFacade.default()
        self.chain = CommandChain()
        self.phone = self.facade.add_product(
            "smartphone", "Телефон", Price(1_000_00), Quantity(3), Weight(200)
        )
        self.laptop = self.facade.add_product(
            "laptop", "Ноутбук", Price(2_000_00), Quantity(1), Weight(1_400)
        )

    def test_chain_distinguishes_unknown_and_invalid_arguments(self):
        with self.assertRaises(UnknownCommandError):
            self.chain.execute("teleport product", self.facade)
        with self.assertRaises(InvalidCommandArguments):
            self.chain.execute(f"stock {self.phone.product_id} abc", self.facade)
        with self.assertRaises(InvalidCommandArguments):
            self.chain.execute("create order", self.facade)
        with self.assertRaises(InvalidCommandArguments):
            self.chain.execute("show unknown", self.facade)
        with self.assertRaises(InvalidCommandArguments):
            self.chain.execute("", self.facade)

    def test_warehouse_creation_unblocks_product_creation(self):
        empty_facade = ShopFacade(ShopMediator({}, OrderManager(), {}, {}))
        self.assertEqual(empty_facade.format_products(), "Складов пока нет.")
        product = empty_facade.add_product(
            "laptop", "Первый", Price(100_00), Quantity(1), Weight(1_000)
        )
        self.assertIsNotNone(
            empty_facade.warehouses["main"].find(product.product_id)
        )

        result = self.chain.execute("add warehouse north 5", self.facade)
        self.assertIn("north", result)
        self.assertEqual(self.facade.warehouses["north"].capacity, 5)
        self.chain.execute(
            'add product tshirt "Северная" 500 2 180 north', self.facade
        )
        self.assertEqual(len(self.facade.warehouses["north"]), 1)
        with self.assertRaises(ValueError):
            self.facade.add_warehouse("north")

    def test_commands_manage_products_and_respect_active_reservation(self):
        self.chain.execute(f"price {self.phone.product_id} 1100.50", self.facade)
        self.assertEqual(self.facade.warehouses["main"].find(
            self.phone.product_id).price, Price(110_050))
        self.chain.execute(f"stock {self.phone.product_id} -1", self.facade)
        self.chain.execute(f"transfer {self.phone.product_id} reserve", self.facade)
        self.assertIsNotNone(self.facade.warehouses["reserve"].find(self.phone.product_id))
        self.chain.execute(f"transfer {self.phone.product_id} main", self.facade)

        order = self.facade.create_order(
            "Клиент", ((self.phone.product_id, Quantity(2)),), "pickup"
        )
        with self.assertRaises(ActiveReservationError):
            self.facade.transfer_product(self.phone.product_id, "reserve")
        with self.assertRaises(ActiveReservationError):
            self.facade.remove_product(self.phone.product_id)
        with self.assertRaises(ActiveReservationError):
            self.facade.adjust_quantity(self.phone.product_id, -2)

        self.facade.cancel_order(order.order_id)
        self.facade.adjust_quantity(self.phone.product_id, -2)
        self.facade.transfer_product(self.phone.product_id, "reserve")
        removed = self.facade.remove_product(self.phone.product_id)
        self.assertEqual(removed.product_id, self.phone.product_id)

    def test_create_order_is_atomic_and_payment_is_idempotent(self):
        before_orders = len(self.facade.manager.all_orders)
        with self.assertRaises(InsufficientStockError):
            self.facade.create_order(
                "Атомарный",
                ((self.laptop.product_id, Quantity(1)),
                 (self.phone.product_id, Quantity(4))),
                "pickup",
            )
        self.assertEqual(len(self.facade.manager.all_orders), before_orders)
        self.assertEqual(self.facade.available_quantity(self.laptop.product_id), Quantity(1))

        order = self.facade.create_order(
            "Анна", ((self.phone.product_id, Quantity(2)),), "pickup"
        )
        with self.assertRaises(InsufficientStockError):
            self.facade.create_order(
                "Другой", ((self.phone.product_id, Quantity(2)),), "pickup"
            )
        self.assertEqual(self.facade.available_quantity(self.phone.product_id), Quantity(1))

        self.facade.pay_order(order.order_id)
        paid = order.payment.total
        self.facade.pay_order(order.order_id)
        self.facade.change_price(self.phone.product_id, Price(1))
        self.assertEqual(order.payment.total, paid)
        stats = self.facade.manager.statistics
        self.assertEqual(stats.turnover, paid)
        self.assertEqual(stats.gross, paid)

    def test_paid_cancel_releases_once_and_updates_statistics(self):
        order = self.facade.create_order(
            "Борис", ((self.phone.product_id, Quantity(1)),), "pickup"
        )
        self.facade.pay_order(order.order_id)
        paid = order.payment.total
        self.facade.cancel_order(order.order_id)
        self.facade.cancel_order(order.order_id)
        self.assertEqual(order.status, OrderStatus.CANCELLED)
        self.assertEqual(self.facade.available_quantity(self.phone.product_id), Quantity(3))
        stats = self.facade.manager.statistics
        self.assertEqual(stats.refunds, paid)
        self.assertEqual(stats.turnover, Price(0))

    def test_shipment_checks_delivery_and_commits_reservation_once(self):
        delivery = ToggleDelivery()
        mediator = ShopMediator(
            {"main": Warehouse(5)}, OrderManager(), {"toggle": delivery}, {}
        )
        facade = ShopFacade(mediator)
        product = facade.add_product(
            "laptop", "Складской", Price(100_00), Quantity(3), Weight(1_000)
        )
        order = facade.create_order(
            "Отправка", ((product.product_id, Quantity(2)),), "toggle"
        )
        facade.pay_order(order.order_id)
        delivery.allowed = False
        before = (facade.available_quantity(product.product_id),
                  facade.warehouses["main"].find(product.product_id).quantity)
        with self.assertRaises(DeliveryUnavailableError):
            facade.ship_order(order.order_id)
        self.assertEqual(order.status, OrderStatus.PAID)
        self.assertTrue(order.reservation_active)
        self.assertEqual((facade.available_quantity(product.product_id),
                          facade.warehouses["main"].find(product.product_id).quantity), before)

        delivery.allowed = True
        facade.ship_order(order.order_id)
        stored = facade.warehouses["main"].find(product.product_id)
        self.assertEqual(order.status, OrderStatus.SHIPPED)
        self.assertFalse(order.reservation_active)
        self.assertEqual(stored.quantity, Quantity(1))
        self.assertEqual(facade.available_quantity(product.product_id), Quantity(1))
        facade.ship_order(order.order_id)
        self.assertEqual(stored.quantity, Quantity(1))
        facade.deliver_order(order.order_id)
        self.assertEqual(order.status, OrderStatus.DELIVERED)

    def test_unavailable_delivery_does_not_change_order(self):
        order = self.facade.create_order(
            "Москва", ((self.phone.product_id, Quantity(1)),),
            "courier", region="Москва",
        )
        with self.assertRaises(DeliveryUnavailableError):
            self.facade.pay_order(order.order_id)
        self.assertEqual(order.status, OrderStatus.PENDING)
        self.assertIsNone(order.payment)
        self.assertTrue(order.reservation_active)
        self.facade.cancel_order(order.order_id)
        self.assertEqual(self.facade.available_quantity(self.phone.product_id), Quantity(3))

    def test_promotions_and_delivery_proxy_remain_in_scenario(self):
        order = self.facade.create_order(
            "Акции", ((self.phone.product_id, Quantity(1)),), "courier",
            discounts=("sale10", "cashback5", "free_delivery", "gift"),
        )
        result = order.calculate()
        self.assertEqual(result.total, Price(900_00))
        self.assertEqual(result.cashback, Price(45_00))
        self.assertEqual(len(result.gifts), 1)
        self.assertTrue(self.facade.mediator.delivery_events)
        self.facade.pay_order(order.order_id)
        self.assertEqual(self.facade.manager.bonus_balance("Акции"), Price(45_00))
        self.facade.pay_order(order.order_id)
        self.assertEqual(self.facade.manager.bonus_balance("Акции"), Price(45_00))


if __name__ == "__main__":
    unittest.main()
