"""
eGrocery SOAP Server
Uses only Python stdlib: http.server + xml.etree.ElementTree
Exposes 3 operations: AddToCart, GetCart, RemoveFromCart

Run: python3 soap_server.py
WSDL: http://localhost:8080/soap?wsdl
"""

from http.server import HTTPServer, BaseHTTPRequestHandler
import xml.etree.ElementTree as ET
from urllib.parse import urlparse, parse_qs
import json
import re

# ─────────────────────────────────────────────
# In-memory cart store  { session_id: { product_id: {...} } }
# ─────────────────────────────────────────────
CART_STORE = {}

NS = {
    "soap": "http://schemas.xmlsoap.org/soap/envelope/",
    "tns":  "http://egrocery.com/cart",
    "xsd":  "http://www.w3.org/2001/XMLSchema",
}

# ─────────────────────────────────────────────
# WSDL
# ─────────────────────────────────────────────
WSDL = """<?xml version="1.0" encoding="UTF-8"?>
<definitions name="GroceryCartService"
  targetNamespace="http://egrocery.com/cart"
  xmlns="http://schemas.xmlsoap.org/wsdl/"
  xmlns:soap="http://schemas.xmlsoap.org/wsdl/soap/"
  xmlns:tns="http://egrocery.com/cart"
  xmlns:xsd="http://www.w3.org/2001/XMLSchema">

  <types>
    <xsd:schema targetNamespace="http://egrocery.com/cart">

      <xsd:element name="AddToCartRequest">
        <xsd:complexType><xsd:sequence>
          <xsd:element name="sessionId"   type="xsd:string"/>
          <xsd:element name="productId"   type="xsd:string"/>
          <xsd:element name="productName" type="xsd:string"/>
          <xsd:element name="price"       type="xsd:decimal"/>
          <xsd:element name="quantity"    type="xsd:integer"/>
        </xsd:sequence></xsd:complexType>
      </xsd:element>

      <xsd:element name="AddToCartResponse">
        <xsd:complexType><xsd:sequence>
          <xsd:element name="success"   type="xsd:boolean"/>
          <xsd:element name="message"   type="xsd:string"/>
          <xsd:element name="cartTotal" type="xsd:integer"/>
        </xsd:sequence></xsd:complexType>
      </xsd:element>

      <xsd:element name="GetCartRequest">
        <xsd:complexType><xsd:sequence>
          <xsd:element name="sessionId" type="xsd:string"/>
        </xsd:sequence></xsd:complexType>
      </xsd:element>

      <xsd:element name="GetCartResponse">
        <xsd:complexType><xsd:sequence>
          <xsd:element name="items"      type="xsd:string"/>
          <xsd:element name="totalItems" type="xsd:integer"/>
          <xsd:element name="totalPrice" type="xsd:decimal"/>
        </xsd:sequence></xsd:complexType>
      </xsd:element>

      <xsd:element name="RemoveFromCartRequest">
        <xsd:complexType><xsd:sequence>
          <xsd:element name="sessionId" type="xsd:string"/>
          <xsd:element name="productId" type="xsd:string"/>
        </xsd:sequence></xsd:complexType>
      </xsd:element>

      <xsd:element name="RemoveFromCartResponse">
        <xsd:complexType><xsd:sequence>
          <xsd:element name="success"   type="xsd:boolean"/>
          <xsd:element name="message"   type="xsd:string"/>
          <xsd:element name="cartTotal" type="xsd:integer"/>
        </xsd:sequence></xsd:complexType>
      </xsd:element>

    </xsd:schema>
  </types>

  <message name="AddToCartIn">  <part name="parameters" element="tns:AddToCartRequest"/>  </message>
  <message name="AddToCartOut"> <part name="parameters" element="tns:AddToCartResponse"/> </message>
  <message name="GetCartIn">    <part name="parameters" element="tns:GetCartRequest"/>    </message>
  <message name="GetCartOut">   <part name="parameters" element="tns:GetCartResponse"/>   </message>
  <message name="RemoveIn">     <part name="parameters" element="tns:RemoveFromCartRequest"/>  </message>
  <message name="RemoveOut">    <part name="parameters" element="tns:RemoveFromCartResponse"/> </message>

  <portType name="GroceryCartPortType">
    <operation name="AddToCart">
      <input  message="tns:AddToCartIn"/>
      <output message="tns:AddToCartOut"/>
    </operation>
    <operation name="GetCart">
      <input  message="tns:GetCartIn"/>
      <output message="tns:GetCartOut"/>
    </operation>
    <operation name="RemoveFromCart">
      <input  message="tns:RemoveIn"/>
      <output message="tns:RemoveOut"/>
    </operation>
  </portType>

  <binding name="GroceryCartBinding" type="tns:GroceryCartPortType">
    <soap:binding style="document" transport="http://schemas.xmlsoap.org/soap/http"/>
    <operation name="AddToCart">
      <soap:operation soapAction="http://egrocery.com/cart/AddToCart"/>
      <input><soap:body use="literal"/></input>
      <output><soap:body use="literal"/></output>
    </operation>
    <operation name="GetCart">
      <soap:operation soapAction="http://egrocery.com/cart/GetCart"/>
      <input><soap:body use="literal"/></input>
      <output><soap:body use="literal"/></output>
    </operation>
    <operation name="RemoveFromCart">
      <soap:operation soapAction="http://egrocery.com/cart/RemoveFromCart"/>
      <input><soap:body use="literal"/></input>
      <output><soap:body use="literal"/></output>
    </operation>
  </binding>

  <service name="GroceryCartService">
    <port name="GroceryCartPort" binding="tns:GroceryCartBinding">
      <soap:address location="http://localhost:8080/soap"/>
    </port>
  </service>

</definitions>"""

# ─────────────────────────────────────────────
# XML helpers
# ─────────────────────────────────────────────

def get_text(element, tag):
    """Find first matching tag (strips namespace) and return its text."""
    # Try with tns namespace first, then no namespace
    for ns in ["{http://egrocery.com/cart}", ""]:
        node = element.find(".//" + ns + tag)
        if node is not None and node.text:
            return node.text.strip()
    return None


def soap_envelope(body_xml: str) -> str:
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<soap:Envelope xmlns:soap="http://schemas.xmlsoap.org/soap/envelope/" '
        '               xmlns:tns="http://egrocery.com/cart">'
        "<soap:Body>" + body_xml + "</soap:Body>"
        "</soap:Envelope>"
    )


def soap_fault(code: str, message: str) -> str:
    return soap_envelope(
        f"<soap:Fault>"
        f"  <faultcode>{code}</faultcode>"
        f"  <faultstring>{message}</faultstring>"
        f"</soap:Fault>"
    )

# ─────────────────────────────────────────────
# Service operations
# ─────────────────────────────────────────────

def add_to_cart(root) -> str:
    session_id   = get_text(root, "sessionId")
    product_id   = get_text(root, "productId")
    product_name = get_text(root, "productName")
    price_str    = get_text(root, "price")
    qty_str      = get_text(root, "quantity")

    if not all([session_id, product_id, product_name, price_str, qty_str]):
        return soap_fault("soap:Client", "Missing required fields")

    price    = float(price_str)
    quantity = int(qty_str)

    if session_id not in CART_STORE:
        CART_STORE[session_id] = {}

    if product_id in CART_STORE[session_id]:
        CART_STORE[session_id][product_id]["quantity"] += quantity
    else:
        CART_STORE[session_id][product_id] = {
            "productId":   product_id,
            "productName": product_name,
            "price":       price,
            "quantity":    quantity,
        }

    cart_total = sum(i["quantity"] for i in CART_STORE[session_id].values())

    return soap_envelope(
        f"<tns:AddToCartResponse>"
        f"  <tns:success>true</tns:success>"
        f"  <tns:message>{product_name} added to cart successfully</tns:message>"
        f"  <tns:cartTotal>{cart_total}</tns:cartTotal>"
        f"</tns:AddToCartResponse>"
    )


def get_cart(root) -> str:
    session_id = get_text(root, "sessionId")
    if not session_id:
        return soap_fault("soap:Client", "Missing sessionId")

    items = list(CART_STORE.get(session_id, {}).values())
    total_items = sum(i["quantity"] for i in items)
    total_price = sum(i["price"] * i["quantity"] for i in items)

    items_xml = "".join(
        f"<item>"
        f"<productId>{i['productId']}</productId>"
        f"<productName>{i['productName']}</productName>"
        f"<price>{i['price']}</price>"
        f"<quantity>{i['quantity']}</quantity>"
        f"<subtotal>{i['price'] * i['quantity']:.2f}</subtotal>"
        f"</item>"
        for i in items
    )

    return soap_envelope(
        f"<tns:GetCartResponse>"
        f"  <tns:items><![CDATA[<cart>{items_xml}</cart>]]></tns:items>"
        f"  <tns:totalItems>{total_items}</tns:totalItems>"
        f"  <tns:totalPrice>{total_price:.2f}</tns:totalPrice>"
        f"</tns:GetCartResponse>"
    )


def remove_from_cart(root) -> str:
    session_id = get_text(root, "sessionId")
    product_id = get_text(root, "productId")

    if not session_id or not product_id:
        return soap_fault("soap:Client", "Missing sessionId or productId")

    removed_name = None
    if session_id in CART_STORE and product_id in CART_STORE[session_id]:
        removed_name = CART_STORE[session_id][product_id]["productName"]
        del CART_STORE[session_id][product_id]

    cart_total = sum(i["quantity"] for i in CART_STORE.get(session_id, {}).values())
    msg = f"{removed_name} removed from cart" if removed_name else "Item not found in cart"

    return soap_envelope(
        f"<tns:RemoveFromCartResponse>"
        f"  <tns:success>{'true' if removed_name else 'false'}</tns:success>"
        f"  <tns:message>{msg}</tns:message>"
        f"  <tns:cartTotal>{cart_total}</tns:cartTotal>"
        f"</tns:RemoveFromCartResponse>"
    )

# ─────────────────────────────────────────────
# HTTP request handler
# ─────────────────────────────────────────────

class SOAPHandler(BaseHTTPRequestHandler):

    def log_message(self, fmt, *args):
        print(f"[{self.address_string()}] {fmt % args}")

    def _send_cors(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "POST, GET, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, SOAPAction")

    def do_OPTIONS(self):
        self.send_response(204)
        self._send_cors()
        self.end_headers()

    def do_GET(self):
        parsed = urlparse(self.path)
        qs     = parse_qs(parsed.query)

        if "wsdl" in qs or "wsdl" in self.path.lower():
            self.send_response(200)
            self.send_header("Content-Type", "text/xml; charset=utf-8")
            self._send_cors()
            self.end_headers()
            self.wfile.write(WSDL.encode("utf-8"))
        else:
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self._send_cors()
            self.end_headers()
            self.wfile.write(b"<h2>eGrocery SOAP Service</h2>"
                             b"<p>WSDL: <a href='/soap?wsdl'>/soap?wsdl</a></p>"
                             b"<p>POST SOAP envelopes to <code>/soap</code></p>")

    def do_POST(self):
        parsed = urlparse(self.path)
        if parsed.path != "/soap":
            self.send_response(404)
            self.end_headers()
            return

        content_length = int(self.headers.get("Content-Length", 0))
        raw_body       = self.rfile.read(content_length).decode("utf-8")
        soap_action    = self.headers.get("SOAPAction", "").strip('"')

        print(f"\n{'='*60}")
        print(f"SOAPAction : {soap_action}")
        print(f"Request XML:\n{raw_body}")

        # Parse XML
        try:
            root = ET.fromstring(raw_body)
        except ET.ParseError as e:
            response = soap_fault("soap:Client", f"Malformed XML: {e}")
            self._write_response(response)
            return

        # Route by SOAPAction or body element
        if "AddToCart" in soap_action:
            response = add_to_cart(root)
        elif "GetCart" in soap_action:
            response = get_cart(root)
        elif "RemoveFromCart" in soap_action:
            response = remove_from_cart(root)
        else:
            # Fallback: detect by body element name
            body_el = root.find("{http://schemas.xmlsoap.org/soap/envelope/}Body")
            if body_el is not None:
                first = list(body_el)
                if first:
                    tag = first[0].tag.split("}")[-1]  # strip namespace
                    if tag == "AddToCartRequest":
                        response = add_to_cart(root)
                    elif tag == "GetCartRequest":
                        response = get_cart(root)
                    elif tag == "RemoveFromCartRequest":
                        response = remove_from_cart(root)
                    else:
                        response = soap_fault("soap:Server", f"Unknown operation: {tag}")
                else:
                    response = soap_fault("soap:Client", "Empty SOAP Body")
            else:
                response = soap_fault("soap:Client", "No SOAP Body found")

        print(f"Response XML:\n{response}")
        print('='*60)
        self._write_response(response)

    def _write_response(self, xml_str: str):
        encoded = xml_str.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/xml; charset=utf-8")
        self.send_header("Content-Length", str(len(encoded)))
        self._send_cors()
        self.end_headers()
        self.wfile.write(encoded)


# ─────────────────────────────────────────────
# Entry point
# ─────────────────────────────────────────────

if __name__ == "__main__":
    PORT = 8080
    server = HTTPServer(("0.0.0.0", PORT), SOAPHandler)
    print(f"""
╔══════════════════════════════════════════════╗
║       eGrocery SOAP Server  (Python)         ║
╠══════════════════════════════════════════════╣
║  Endpoint : http://localhost:{PORT}/soap       ║
║  WSDL     : http://localhost:{PORT}/soap?wsdl  ║
╠══════════════════════════════════════════════╣
║  Operations:                                 ║
║    • AddToCart                               ║
║    • GetCart                                 ║
║    • RemoveFromCart                          ║
╚══════════════════════════════════════════════╝
    """)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nServer stopped.")
