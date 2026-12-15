from .attributes import Price, Quantity, Weight
from .factories import (
    BreadFactory,
    JacketFactory,
    LaptopFactory,
    MilkFactory,
    SmartphoneFactory,
    TShirtFactory,
)
from .products import Product, ProductSpec
from .warehouse import DuplicateProductError, Warehouse, WarehouseFullError


def _fill_warehouse(warehouse: Warehouse) -> dict[str, str]:
    catalog = [
        (SmartphoneFactory(), "Pixel 8", 4_999_000, 8, 187),
        (LaptopFactory(), "ThinkPad E14", 7_499_000, 4, 1_450),
        (TShirtFactory(), "Basic", 129_000, 12, 180),
        (JacketFactory(), "City", 579_000, 0, 850),
        (MilkFactory(), "Молоко 2,5%", 8_990, 20, 930),
        (BreadFactory(), "Ржаной", 5_490, 15, 400),
    ]
    product_ids = {}
    print("\nкопирование при добавлении")
    for factory, name, kopecks, units, grams in catalog:
        spec = ProductSpec(name, Price(kopecks), Quantity(units), Weight(grams))
        product = factory.create(spec)
        warehouse.add(product)
        stored = warehouse.find(product.product_id)
        assert stored is not None and stored is not product
        product_ids[name] = product.product_id
    return product_ids


def _check_errors(warehouse: Warehouse, phone: Product) -> None:
    before = list(warehouse)
    extra = BreadFactory().create(
        ProductSpec("Пшеничный", Price(5_990), Quantity(10), Weight(400)))
    for item, error_type in ((phone, DuplicateProductError),(extra, WarehouseFullError),):
        print("\nдубликат" if error_type is DuplicateProductError else "\nпереполнение")
        try:
            warehouse.add(item)
        except error_type as error:
            print(error)
        else:
            raise AssertionError(f"Ожидалась ошибка {error_type.__name__}")
    assert list(warehouse) == before

    old_price = phone.price
    old_quantity = phone.quantity
    print("\nотрицательные значения")
    for constructor in (Price, Quantity, Weight, Warehouse):
        try:
            constructor(-1)
        except ValueError as error:
            print(error)
        else:
            raise AssertionError(f"{constructor.__name__} принял отрицательное значение")

    print("\nсписание сверх остатка")
    try:
        phone.adjust_quantity(-old_quantity.units - 1)
    except ValueError:
        print(f"Не хватает товара {phone.product_id} для списания")
    else:
        raise AssertionError("Остаток стал отрицательным")
    assert phone.price == old_price and phone.quantity == old_quantity


def main():
    print("пустой склад")
    warehouse = Warehouse(6)
    assert list(warehouse) == []
    print("Склад пока пуст\n")

    product_ids = _fill_warehouse(warehouse)
    print(f"На складе {len(warehouse)} из {warehouse.capacity} позиций\n")
    for product in warehouse:
        print(f"{product.product_id} {product.name} ({product.category.value}, {product.kind})" f" — {product.price}, {product.quantity.units} шт., {product.weight}")

    print("\nнезависимые обходы")
    first = iter(warehouse)
    second = iter(warehouse)
    first_ids = [next(first).product_id, next(first).product_id]
    second_ids = [next(second).product_id, next(second).product_id]
    assert first_ids == second_ids
    print(f"Оба обхода начинаются с позиций {first_ids[0]} и {first_ids[1]}")

    print("\nпоиск товара")
    phone_id = product_ids["Pixel 8"]
    phone = warehouse.find(phone_id)
    assert phone is not None
    print(f"По ID {phone.product_id} нашли {phone.name}")
    _check_errors(warehouse, phone)

    print("\nобщая ссылка")
    alias = warehouse
    same_phone = alias.find(phone_id)
    assert same_phone is not None and same_phone is phone
    same_phone.adjust_quantity(1)
    assert phone.quantity.units == 9
    print(f"\nЧерез вторую ссылку увеличили остаток {phone.name} до {phone.quantity.units} шт.")

    print("\nкопия склада")
    old_price = phone.price
    warehouse_copy = warehouse.clone()
    phone_copy = warehouse_copy.find(phone_id)
    assert phone_copy is not None and phone_copy is not phone
    phone_copy.change_price(Price(5_199_000))
    phone_copy.adjust_quantity(-2)
    assert phone_copy.price.kopecks == 5_199_000 and phone_copy.quantity.units == 7
    assert phone.price == old_price and phone.quantity.units == 9
    print(f"{phone.name} на исходном складе — {phone.price}, {phone.quantity.units} шт.")
    print(f"{phone_copy.name} в копии — {phone_copy.price}, {phone_copy.quantity.units} шт.")

    print("\nперенос товара")
    small_warehouse = Warehouse(1)
    shirt_id = product_ids["Basic"]
    shirt = warehouse.find(shirt_id)
    assert shirt is not None
    warehouse.transfer_product(shirt_id, small_warehouse)
    assert warehouse.find(shirt_id) is None
    assert small_warehouse.find(shirt_id) is shirt
    print(f"\nПеренесли {shirt.name} ({shirt_id}) на второй склад")

    print("\nперенос в полный склад")
    before = list(warehouse)
    try:
        warehouse.transfer_product(phone_id, small_warehouse)
    except WarehouseFullError as error:
        print(f"{phone.name} остался на первом складе. {error}")
    else:
        raise AssertionError("Перенос в заполненный склад прошёл")
    assert list(warehouse) == before and list(small_warehouse) == [shirt]

    print("\nудаление товара")
    bread_id = product_ids["Ржаной"]
    removed = warehouse.remove(bread_id)
    assert removed.product_id == bread_id and warehouse.find(bread_id) is None
    print(f"Удалили {removed.name} ({removed.product_id})")
    print("\nповторное удаление")
    before = list(warehouse)
    try:
        warehouse.remove(bread_id)
    except KeyError:
        print(f"При повторном удалении товар {bread_id} не найден")
    else:
        raise AssertionError("Склад допустил повторное удаление")
    assert list(warehouse) == before


if __name__ == "__main__":
    main()
