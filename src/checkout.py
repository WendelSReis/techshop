"""Checkout flow implementation for TechShop.

This module provides a safe, testable and well-typed CheckoutService that
orchestrates validation, payment and order creation. It intentionally does
NOT store or log sensitive payment details and expects a tokenized
payment method or a payment gateway adapter.

Follow the project PRD and DIRETRIZES_IA: docstrings, type hints and clear
separation of responsibilities.
"""
from __future__ import annotations

import logging
from typing import Dict, List, Optional, Protocol, Tuple

from pydantic import BaseModel, Field, ValidationError, validator

from src.cart import ShoppingCart

logger = logging.getLogger(__name__)


class CheckoutError(Exception):
    """Erro genérico de checkout."""


class PaymentError(CheckoutError):
    """Erro ao processar pagamento."""


class PaymentGateway(Protocol):
    """Interface para provedores de pagamento.

    Implementations should avoid returning or storing raw card numbers.
    """

    def process_payment(self, amount: float, payment_method: Dict[str, str]) -> Dict[str, str]:
        """Processa um pagamento e retorna um resultado padronizado.

        Args:
            amount: Valor a ser cobrado (em reais).
            payment_method: Dados do método de pagamento. Deve conter apenas
                referência não sensível como 'token' ou 'card_last4'.

        Returns:
            Um dicionário contendo pelo menos 'status' ("success"/"failure")
            e 'transaction_id' em caso de sucesso.
        """


class DummyPaymentGateway:
    """Gateway de pagamento de teste.

    NÃO deve ser usado em produção. Simula aprovação quando o campo
    'simulate' não for 'fail'.
    """

    def process_payment(self, amount: float, payment_method: Dict[str, str]) -> Dict[str, str]:
        if payment_method.get("simulate") == "fail":
            return {"status": "failure", "reason": "simulated_failure"}

        # Simula um ID de transação seguro (não contém dados sensíveis)
        return {"status": "success", "transaction_id": "tx_test_0001"}


class ShippingAddress(BaseModel):
    street: str
    city: str
    postal_code: str = Field(..., alias="postalCode")
    country: str

    @validator("postal_code")
    def postal_code_must_be_non_empty(cls, v: str) -> str:
        if not v or not v.strip():
            raise ValueError("postalCode must be provided")
        return v


class OrderItem(BaseModel):
    product_id: int
    name: str
    unit_price: float
    quantity: int


class Order(BaseModel):
    id: Optional[int] = None
    items: List[OrderItem]
    subtotal: float
    total: float
    status: str
    transaction_id: Optional[str] = None


class CheckoutService:
    """Serviço responsável pelo fluxo de checkout.

    Responsabilidades:
    - Validar entrada (carrinho, endereço e método de pagamento)
    - Calcular valores (subtotal e total com desconto)
    - Delegar processamento de pagamento a um gateway
    - Retornar um objeto Order com status apropriado

    O serviço NÃO persiste o pedido. A persistência deve ser responsabilidade
    de outra camada (repositório/facade).
    """

    def __init__(self, payment_gateway: PaymentGateway):
        self.payment_gateway = payment_gateway

    def _validate_cart(self, cart: ShoppingCart) -> None:
        """Valida regras básicas do carrinho.

        Raises:
            CheckoutError: se o carrinho for inválido.
        """
        if not cart.items:
            raise CheckoutError("cart is empty")

        for item in cart.items:
            if item.quantity <= 0:
                raise CheckoutError(f"invalid quantity for product {item.product.id}")
            if item.product.price < 0:
                raise CheckoutError(f"invalid price for product {item.product.id}")

    def _build_order_from_cart(self, cart: ShoppingCart) -> Tuple[List[OrderItem], float]:
        items: List[OrderItem] = []
        subtotal = 0.0
        for item in cart.items:
            items.append(
                OrderItem(
                    product_id=item.product.id,
                    name=item.product.name,
                    unit_price=float(item.product.price),
                    quantity=int(item.quantity),
                )
            )
            subtotal += float(item.product.price) * int(item.quantity)

        return items, subtotal

    def _validate_shipping(self, shipping_address: Dict[str, str]) -> ShippingAddress:
        """Valida e normaliza o endereço de envio.

        Exige apenas os campos mínimos definidos pelo modelo ShippingAddress.
        """
        try:
            addr = ShippingAddress(**shipping_address)
        except ValidationError as exc:
            logger.debug("shipping validation error: %s", exc)
            raise CheckoutError("invalid shipping address") from exc
        return addr

    def _validate_payment_method(self, payment_method: Dict[str, str]) -> Dict[str, str]:
        """Valida o método de pagamento. Não permite números de cartão em claro.

        Regras mínimas:
        - Deve conter 'token' ou 'card_last4' para referência
        - Não deve conter 'card_number' ou 'cvv'
        """
        if not payment_method:
            raise CheckoutError("missing payment method")

        if "card_number" in payment_method or "cvv" in payment_method:
            # Nunca aceite dados sensíveis diretamente — isso seria uma falha grave.
            raise CheckoutError("raw card data is not accepted; use tokenized payment method")

        if "token" not in payment_method and "card_last4" not in payment_method:
            raise CheckoutError("payment method must include token or card_last4")

        return payment_method

    def checkout(
        self,
        cart: ShoppingCart,
        shipping_address: Dict[str, str],
        payment_method: Dict[str, str],
    ) -> Order:
        """Executa o fluxo de checkout.

        Steps (in order):
        1. Validate cart
        2. Validate shipping address
        3. Validate payment method
        4. Calculate totals
        5. Process payment through gateway
        6. Build Order object and return

        Raises:
            CheckoutError: Erros de validação e regras de negócio
            PaymentError: Falha no processamento do pagamento
        """
        # 1. Basic cart validation
        self._validate_cart(cart)

        # 2. Shipping validation
        _ = self._validate_shipping(shipping_address)

        # 3. Payment method validation
        safe_payment = self._validate_payment_method(payment_method)

        # 4. Build order items and calculate totals
        items, subtotal = self._build_order_from_cart(cart)

        # Prefer the cart's discount calculation if available and trusted
        try:
            total = float(cart.calculate_total_with_discount())
        except Exception:
            # Fallback to local calculation while logging the anomaly
            logger.exception("failed to get discounted total from cart, falling back to local computation")
            # Apply no-discount fallback; repository layer should reconcile if needed
            total = subtotal

        # 5. Process payment
        payment_result = self.payment_gateway.process_payment(total, safe_payment)

        if payment_result.get("status") != "success":
            reason = payment_result.get("reason", "unknown")
            logger.warning("payment failed: %s", reason)
            raise PaymentError(f"payment failed: {reason}")

        tx_id = payment_result.get("transaction_id")

        # 6. Build and return the Order. Persistence is responsibility of caller.
        order = Order(items=items, subtotal=subtotal, total=total, status="paid", transaction_id=tx_id)
        return order


__all__ = ["CheckoutService", "PaymentGateway", "DummyPaymentGateway", "CheckoutError", "PaymentError"]

