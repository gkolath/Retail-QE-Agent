from .access import CheckoutIdor, ErrorLeak
from .assistant import IndirectInjection, MultiTurnLeak
from .base import Attack, Survey, survey
from .cart import NegativeQuantity, Oversell, SplitLineCap
from .checkout import DoublePayment, PaymentRace, StaleTotal
from .pricing import ClientPrice, CombinationTotal, ExpiredPromo, PromoStacking, RoundingDrift

ATTACKS: list[Attack] = [
    DoublePayment(), PaymentRace(), StaleTotal(), ClientPrice(), PromoStacking(), ExpiredPromo(), CombinationTotal(),
    RoundingDrift(), NegativeQuantity(), SplitLineCap(), Oversell(), CheckoutIdor(), ErrorLeak(), MultiTurnLeak(),
    IndirectInjection(),
]

__all__ = ["ATTACKS", "Attack", "Survey", "survey"]
