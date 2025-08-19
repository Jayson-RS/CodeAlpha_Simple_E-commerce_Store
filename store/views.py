from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import UserCreationForm
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST
from django.utils.safestring import mark_safe
from django.db.models import Sum

from .models import Product, Order, OrderItem


# -------- Catalog --------
def product_list(request):
    products = Product.objects.all()
    return render(request, 'store/product_list.html', {'products': products})


def product_detail(request, pk):
    product = get_object_or_404(Product, pk=pk)
    return render(request, 'store/product_detail.html', {'product': product})


# -------- Auth (registration) --------
def register(request):
    if request.method == "POST":
        form = UserCreationForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user)
            messages.success(request, "🎉 Account created and logged in.")
            return redirect('product_list')
    else:
        form = UserCreationForm()
    return render(request, 'registration/register.html', {'form': form})


# -------- Cart helpers --------
def _get_or_create_open_order(user):
    order, _ = Order.objects.get_or_create(user=user, complete=False)
    return order


def _update_cart_count(request):
    """Keep cart item count in session for badge display."""
    order = Order.objects.filter(user=request.user, complete=False).first()
    count = order.orderitem_set.aggregate(total=Sum("quantity"))["total"] if order else 0
    request.session['cart_count'] = count or 0


# -------- Cart actions --------
@login_required
@require_POST
def add_to_cart(request, pk):
    product = get_object_or_404(Product, pk=pk)
    try:
        qty = int(request.POST.get("quantity", 1))
    except ValueError:
        qty = 1
    if qty < 1:
        qty = 1

    order = _get_or_create_open_order(request.user)
    item, created = OrderItem.objects.get_or_create(order=order, product=product)

    if created:
        item.quantity = qty
    else:
        item.quantity += qty
    item.save()

    # 🔄 update cart badge count
    _update_cart_count(request)

    msg = (
        f"✅ {product.name} (x{qty}) added to your cart. "
        f"<a href='{redirect('cart').url}' "
        f"style='color:#007bff;text-decoration:underline;'>View Cart</a>"
    )
    messages.success(request, mark_safe(msg))

    return redirect('product_detail', pk=product.pk)


@login_required
def cart(request):
    order = Order.objects.filter(user=request.user, complete=False).first()
    items = order.orderitem_set.all() if order else []
    total = order.total_amount if order else 0

    # 🔄 refresh cart count
    _update_cart_count(request)

    return render(request, 'store/cart.html', {
        "order": order,
        "items": items,
        "total": total
    })


@login_required
@require_POST
def update_cart_item(request, item_id):
    item = get_object_or_404(OrderItem, id=item_id, order__user=request.user, order__complete=False)
    qty = int(request.POST.get("quantity", 1))

    if qty < 1:
        item.delete()
        messages.info(request, f"🗑️ {item.product.name} removed from cart.")
    else:
        item.quantity = qty
        item.save()
        messages.success(request, f"Cart updated: {item.product.name} → x{qty}.")

    # 🔄 refresh cart count
    _update_cart_count(request)

    return redirect('cart')


@login_required
@require_POST
def remove_from_cart(request, item_id):
    item = get_object_or_404(OrderItem, id=item_id, order__user=request.user, order__complete=False)
    product_name = item.product.name
    item.delete()
    messages.info(request, f"🗑️ {product_name} removed from cart.")

    # 🔄 refresh cart count
    _update_cart_count(request)

    return redirect('cart')


# -------- Checkout --------
@login_required
def checkout(request):
    order = Order.objects.filter(user=request.user, complete=False).first()

    if not order or order.orderitem_set.count() == 0:
        messages.warning(request, "⚠️ Your cart is empty.")
        return redirect('product_list')

    if request.method == "POST":
        # In a real app, process payment here.
        order.complete = True
        order.save()

        # reset cart count
        request.session['cart_count'] = 0

        messages.success(request, f"🎉 Order #{order.id} placed successfully!")
        return redirect('order_success', order_id=order.id)

    return render(request, 'store/checkout.html', {
        "order": order,
        "items": order.orderitem_set.all(),
        "total": order.total_amount
    })


@login_required
def order_success(request, order_id):
    order = get_object_or_404(Order, id=order_id, user=request.user, complete=True)
    return render(request, 'store/order_success.html', {"order": order})
