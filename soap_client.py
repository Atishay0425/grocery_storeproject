"""
eGrocery SOAP Client (Python + xml.etree.ElementTree)
Tests all 3 operations against the running SOAP server.

Run AFTER starting soap_server.py:
    python3 soap_client.py
"""

import urllib.request
import urllib.error
import xml.etree.ElementTree as ET

ENDPOINT = "http://localhost:8080/soap"
SESSION  = "session-demo-001"


# ─────────────────────────────────────────────
# Low-level SOAP call
# ─────────────────────────────────────────────

def soap_call(action: str, body_xml: str) -> ET.Element:
    """Send a SOAP request and return the parsed response root element."""
    envelope = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<soap:Envelope '
        '  xmlns:soap="http://schemas.xmlsoap.org/soap/envelope/" '
        '  xmlns:tns="http://egrocery.com/cart">'
        '<soap:Body>' + body_xml + '</soap:Body>'
        '</soap:Envelope>'
    )

    req = urllib.request.Request(
        ENDPOINT,
        data=envelope.encode("utf-8"),
        headers={
            "Content-Type": "text/xml; charset=utf-8",
            "SOAPAction":   f'"http://egrocery.com/cart/{action}"',
        },
        method="POST",
    )

    print(f"\n{'─'*56}")
    print(f"[REQUEST]  SOAPAction: {action}")
    print(envelope)

    with urllib.request.urlopen(req) as resp:
        raw = resp.read().decode("utf-8")
    print(f"[RESPONSE]\n{raw}")

    return ET.fromstring(raw)


def get_text(root: ET.Element, tag: str) -> str:
    """Extract text from first matching element (any namespace)."""
    for ns in ["{http://egrocery.com/cart}", ""]:
        node = root.find(".//" + ns + tag)
        if node is not None and node.text:
            return node.text.strip()
    return ""


# ─────────────────────────────────────────────
# High-level client methods
# ─────────────────────────────────────────────

def add_to_cart(product_id: str, product_name: str, price: float, quantity: int):
    body = (
        f"<tns:AddToCartRequest>"
        f"  <tns:sessionId>{SESSION}</tns:sessionId>"
        f"  <tns:productId>{product_id}</tns:productId>"
        f"  <tns:productName>{product_name}</tns:productName>"
        f"  <tns:price>{price}</tns:price>"
        f"  <tns:quantity>{quantity}</tns:quantity>"
        f"</tns:AddToCartRequest>"
    )
    root = soap_call("AddToCart", body)
    return {
        "success":   get_text(root, "success"),
        "message":   get_text(root, "message"),
        "cartTotal": get_text(root, "cartTotal"),
    }


def get_cart():
    body = (
        f"<tns:GetCartRequest>"
        f"  <tns:sessionId>{SESSION}</tns:sessionId>"
        f"</tns:GetCartRequest>"
    )
    root = soap_call("GetCart", body)
    return {
        "items":      get_text(root, "items"),
        "totalItems": get_text(root, "totalItems"),
        "totalPrice": get_text(root, "totalPrice"),
    }


def remove_from_cart(product_id: str):
    body = (
        f"<tns:RemoveFromCartRequest>"
        f"  <tns:sessionId>{SESSION}</tns:sessionId>"
        f"  <tns:productId>{product_id}</tns:productId>"
        f"</tns:RemoveFromCartRequest>"
    )
    root = soap_call("RemoveFromCart", body)
    return {
        "success":   get_text(root, "success"),
        "message":   get_text(root, "message"),
        "cartTotal": get_text(root, "cartTotal"),
    }


# ─────────────────────────────────────────────
# Demo run
# ─────────────────────────────────────────────

if __name__ == "__main__":
    print("=" * 56)
    print("  eGrocery SOAP Client Demo")
    print("=" * 56)

    # 1. Add products
    r1 = add_to_cart("prod-001", "Apple", 200.0, 1)
    print(f"\n✅ AddToCart → {r1['message']}  (cart total: {r1['cartTotal']} items)")

    r2 = add_to_cart("prod-002", "Chilli", 50.0, 2)
    print(f"✅ AddToCart → {r2['message']}  (cart total: {r2['cartTotal']} items)")

    r3 = add_to_cart("prod-003", "Rice", 500.0, 1)
    print(f"✅ AddToCart → {r3['message']}  (cart total: {r3['cartTotal']} items)")

    # 2. View cart
    cart = get_cart()
    print(f"\n🛒 GetCart → {cart['totalItems']} items | ₹{cart['totalPrice']} total")

    # 3. Remove one item
    r4 = remove_from_cart("prod-002")
    print(f"\n🗑  RemoveFromCart → {r4['message']}  (cart total: {r4['cartTotal']} items)")

    # 4. View cart again
    cart2 = get_cart()
    print(f"\n🛒 GetCart (after remove) → {cart2['totalItems']} items | ₹{cart2['totalPrice']} total")

    print("\n" + "=" * 56)
    print("  All SOAP operations completed successfully!")
    print("=" * 56)
