from abc import ABC, abstractmethod

from .products import Bread, Jacket, Laptop, Milk, Product, ProductSpec, Smartphone, TShirt


class ProductFactory(ABC):
    @abstractmethod
    def create(self, spec: ProductSpec) -> Product:
        ...


class SmartphoneFactory(ProductFactory):
    def create(self, spec: ProductSpec) -> Product:
        return Smartphone(spec)


class LaptopFactory(ProductFactory):
    def create(self, spec: ProductSpec) -> Product:
        return Laptop(spec)


class TShirtFactory(ProductFactory):
    def create(self, spec: ProductSpec) -> Product:
        return TShirt(spec)


class JacketFactory(ProductFactory):
    def create(self, spec: ProductSpec) -> Product:
        return Jacket(spec)


class MilkFactory(ProductFactory):
    def create(self, spec: ProductSpec) -> Product:
        return Milk(spec)


class BreadFactory(ProductFactory):
    def create(self, spec: ProductSpec) -> Product:
        return Bread(spec)
