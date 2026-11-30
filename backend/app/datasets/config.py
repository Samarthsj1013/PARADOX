from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class GenerationConfig:
    orders: int = 500
    customers: int = 200
    products: int = 50
    start: date = date(2023, 1, 1)
    end: date = date(2025, 1, 1)
    seed: int = 20261127
    baseline_stock: int = 12

    def __post_init__(self):
        if not (1 <= self.orders <= 100_000 and 1 <= self.customers <= 20_000):
            raise ValueError("order or customer count outside supported bounds")
        if not (2 <= self.products <= 1_000):
            raise ValueError("product count outside supported bounds")
        if not (30 <= (self.end - self.start).days <= 731):
            raise ValueError("date range must be between 30 and 731 days")
        if not 0 <= self.seed < 2**63:
            raise ValueError("invalid seed")
        if not 1 <= self.baseline_stock <= 30000:
            raise ValueError("baseline stock outside supported bounds")


PROFILES = {
    "test": GenerationConfig(),
    "demo": GenerationConfig(orders=10_000, customers=3_000, products=300),
    "full": GenerationConfig(orders=100_000, customers=20_000, products=1_000, baseline_stock=100),
}
