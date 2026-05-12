"""Testes unitários para ``ShoppingCart``."""

import pytest

from src.cart import ShoppingCart
from src.models import Product


@pytest.fixture
def sample_product() -> Product:
    """Produto simples para cenários de carrinho com um item."""
    return Product(id=1, name="Mouse", price=100.0)


@pytest.fixture
def another_product() -> Product:
    """Segundo produto para cenários com múltiplos itens."""
    return Product(id=2, name="Teclado", price=250.0)


class TestShoppingCartHappyPaths:
    """Caminhos felizes: operações bem-sucedidas esperadas."""

    def test_add_item_inserts_new_line(self, sample_product: Product) -> None:
        """Novo produto aparece no carrinho com a quantidade informada."""
        # Arrange
        cart = ShoppingCart()

        # Act
        cart.add_item(sample_product, quantity=2)

        # Assert
        assert len(cart.items) == 1
        assert cart.items[0].product.id == sample_product.id
        assert cart.items[0].quantity == 2

    def test_add_item_same_product_merges_quantity(self, sample_product: Product) -> None:
        """Produto repetido soma quantidade em uma única linha."""
        # Arrange
        cart = ShoppingCart()
        cart.add_item(sample_product, quantity=1)

        # Act
        cart.add_item(sample_product, quantity=3)

        # Assert
        assert len(cart.items) == 1
        assert cart.items[0].quantity == 4

    def test_remove_item_drops_matching_product(self, sample_product: Product) -> None:
        """Remoção por ID elimina a linha correspondente."""
        # Arrange
        cart = ShoppingCart()
        cart.add_item(sample_product, quantity=1)

        # Act
        cart.remove_item(product_id=sample_product.id)

        # Assert
        assert cart.items == []

    def test_calculate_total_sums_price_times_quantity(
        self, sample_product: Product, another_product: Product
    ) -> None:
        """Total reflete preço vezes quantidade de todas as linhas."""
        # Arrange
        cart = ShoppingCart()
        cart.add_item(sample_product, quantity=2)
        cart.add_item(another_product, quantity=1)

        # Act
        total = cart.calculate_total()

        # Assert
        assert total == pytest.approx(450.0)

    def test_calculate_total_with_discount_below_threshold_no_discount(
        self, sample_product: Product
    ) -> None:
        """Subtotal até o limiar de R$ 500 não recebe desconto."""
        # Arrange
        cart = ShoppingCart()
        cart.add_item(sample_product, quantity=4)

        # Act
        discounted = cart.calculate_total_with_discount()

        # Assert
        assert discounted == pytest.approx(400.0)

    def test_calculate_total_with_discount_above_500_gets_ten_percent(
        self, sample_product: Product
    ) -> None:
        """Subtotal acima de R$ 500 recebe 10% de desconto."""
        # Arrange
        cart = ShoppingCart()
        cart.add_item(sample_product, quantity=6)

        # Act
        discounted = cart.calculate_total_with_discount()

        # Assert
        assert discounted == pytest.approx(600.0 * 0.90)

    def test_calculate_total_with_discount_above_1000_gets_twenty_percent(
        self, sample_product: Product
    ) -> None:
        """Subtotal acima de R$ 1000 recebe 20% de desconto."""
        # Arrange
        cart = ShoppingCart()
        cart.add_item(sample_product, quantity=11)

        # Act
        discounted = cart.calculate_total_with_discount()

        # Assert
        assert discounted == pytest.approx(1100.0 * 0.80)


class TestShoppingCartEdgeCases:
    """Casos de borda e limites dos limiares de desconto."""

    def test_empty_cart_total_is_zero(self) -> None:
        """Carrinho sem itens tem total zero."""
        # Arrange
        cart = ShoppingCart()

        # Act
        total = cart.calculate_total()

        # Assert
        assert total == pytest.approx(0.0)

    def test_empty_cart_discounted_total_is_zero(self) -> None:
        """Carrinho vazio mantém total com desconto em zero."""
        # Arrange
        cart = ShoppingCart()

        # Act
        discounted = cart.calculate_total_with_discount()

        # Assert
        assert discounted == pytest.approx(0.0)

    def test_total_exactly_at_500_no_ten_percent_discount(self) -> None:
        """Subtotal exatamente R$ 500 não aplica 10% (comparação estrita > 500)."""
        # Arrange
        cart = ShoppingCart()
        product = Product(id=10, name="Bundle", price=500.0)
        cart.add_item(product, quantity=1)

        # Act
        discounted = cart.calculate_total_with_discount()

        # Assert
        assert discounted == pytest.approx(500.0)

    def test_total_exactly_at_1000_gets_ten_percent_not_twenty(self) -> None:
        """Subtotal exatamente R$ 1000 recebe 10%, não 20% (limiar > 1000)."""
        # Arrange
        cart = ShoppingCart()
        product = Product(id=11, name="Kit", price=1000.0)
        cart.add_item(product, quantity=1)

        # Act
        discounted = cart.calculate_total_with_discount()

        # Assert
        assert discounted == pytest.approx(1000.0 * 0.90)

    def test_remove_item_unknown_id_leaves_cart_unchanged(self, sample_product: Product) -> None:
        """Remover ID inexistente não altera itens presentes."""
        # Arrange
        cart = ShoppingCart()
        cart.add_item(sample_product, quantity=1)

        # Act
        cart.remove_item(product_id=999)

        # Assert
        assert len(cart.items) == 1
        assert cart.items[0].product.id == sample_product.id
