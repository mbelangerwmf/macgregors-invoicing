import base64
from datetime import date, timedelta
import requests
import streamlit as st
from fpdf import FPDF

# --- BRANDING & BUSINESS DETAILS ---
BUSINESS_NAME_LINE1 = "MACGREGORS PROPERTY"
BUSINESS_NAME_LINE2 = "MAINTENANCE"
BUSINESS_TAGLINE = "YEAR-ROUND PROPERTY CARE  |  KINGSTON & GANANOQUE, ON"
BUSINESS_EMAIL = "macgregorspropertymaintenance@gmail.com"
FOOTER_TEXT = "Thank you for your business!  --  Reliable Service  |  Quality Work  |  All Seasons"

# Built-in fallback from your Client List Google Doc (used when Drive sync isn't connected yet)
FALLBACK_CLIENTS = {
    "New Client (Type Below)": {"name": "", "address": "", "phone": "", "email": "", "rate": None},
    "Ken - 48 Churchill St, Kingston": {
        "name": "Ken", "address": "48 Churchill St, Kingston, ON", "phone": "", "email": "", "rate": None,
    },
    "Ken - 38 Churchill St, Kingston": {
        "name": "Ken", "address": "38 Churchill St, Kingston, ON", "phone": "", "email": "", "rate": None,
    },
    "Ken - Both Properties (38 & 48 Churchill St)": {
        "name": "Ken", "address": "38 & 48 Churchill St, Kingston, ON", "phone": "", "email": "", "rate": None,
    },
    "Carol - 84 McDonald Ave, Kingston": {
        "name": "Carol", "address": "84 McDonald Ave, Kingston, ON", "phone": "", "email": "", "rate": None,
    },
    "Carol - 36 McDonald Ave, Kingston": {
        "name": "Carol", "address": "36 McDonald Ave, Kingston, ON", "phone": "", "email": "", "rate": None,
    },
    "Carol - Both Properties (36 & 84 McDonald Ave)": {
        "name": "Carol", "address": "36 & 84 McDonald Ave, Kingston, ON", "phone": "", "email": "", "rate": None,
    },
    "Nigel - 26 Park St, Kingston": {
        "name": "Nigel", "address": "26 Park St, Kingston, ON", "phone": "", "email": "", "rate": None,
    },
    "Irene - 22 Park St, Kingston": {
        "name": "Irene", "address": "22 Park St, Kingston, ON", "phone": "", "email": "", "rate": None,
    },
    "Anetta - 3640 Woodburn Rd, Kingston (Joyceville)": {
        "name": "Anetta", "address": "3640 Woodburn Rd, Kingston, ON", "phone": "", "email": "", "rate": None,
    },
    "Bambi - 427 Pine St E, Gananoque": {
        "name": "Bambi", "address": "427 Pine St E, Gananoque, ON", "phone": "", "email": "", "rate": None,
    },
    "John - 429 Pine St E, Gananoque": {
        "name": "John", "address": "429 Pine St E, Gananoque, ON", "phone": "", "email": "", "rate": None,
    },
}

# Exact RGB colors matched to your invoice template
DARK_GREEN = (22, 56, 11)       # #16380B
LIME_ACCENT = (130, 201, 30)    # #82C91E
BANNER_BG = (229, 242, 216)     # #E5F2D8
ROW_ALT_BG = (242, 248, 236)    # #F2F8EC
BORDER_GREEN = (197, 217, 178)  # #C5D9B2
RULE_LINE = (163, 177, 194)     # #A3B1C2
DARK_TEXT = (30, 41, 59)        # #1E293B
MUTED_TEXT = (71, 85, 105)      # #475569


def clean_text(text: str) -> str:
    """Normalize mobile smart quotes/dashes to latin-1 safe ASCII."""
    if not text:
        return ""
    replacements = {
        "\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"',
        "\u2013": "-", "\u2014": "-", "\u2022": "|", "\u00a0": " ",
    }
    for k, v in replacements.items():
        text = text.replace(k, v)
    return text.encode("latin-1", "replace").decode("latin-1")


def get_secret(key: str, default: str = "") -> str:
    try:
        return st.secrets.get(key, default)
    except Exception:
        return default


def fetch_drive_data() -> tuple[int, dict]:
    """Fetch next invoice number and live client list from Google Apps Script."""
    url = get_secret("DRIVE_WEBHOOK_URL")
    secret = get_secret("DRIVE_SECRET_KEY")
    if not url or not secret:
        return 242, dict(FALLBACK_CLIENTS)

    try:
        resp = requests.get(url, params={"secret": secret}, timeout=10)
        data = resp.json()
        if data.get("status") == "ok":
            next_inv = int(data.get("nextInvoiceNumber", 242))
            live_clients = data.get("clients")
            if isinstance(live_clients, list) and live_clients:
                client_map = {
                    "New Client (Type Below)": {"name": "", "address": "", "phone": "", "email": "", "rate": None}
                }
                for c in live_clients:
                    label = c.get("label") or f"{c.get('name', '')} - {c.get('address', '')}"
                    client_map[label] = {
                        "name": c.get("name", ""),
                        "address": c.get("address", ""),
                        "phone": c.get("phone", ""),
                        "email": c.get("email", ""),
                        "rate": c.get("rate"),
                    }
                return next_inv, client_map
            return next_inv, dict(FALLBACK_CLIENTS)
    except Exception:
        pass
    return 242, dict(FALLBACK_CLIENTS)


def upload_pdf_to_drive(pdf_bytes: bytes, filename: str) -> dict:
    url = get_secret("DRIVE_WEBHOOK_URL")
    secret = get_secret("DRIVE_SECRET_KEY")
    if not url or not secret:
        return {"status": "skipped", "message": "Drive webhook not configured yet."}

    payload = {
        "secret": secret,
        "filename": filename,
        "pdf_base64": base64.b64encode(pdf_bytes).decode("utf-8"),
    }
    resp = requests.post(url, json=payload, timeout=20)
    resp.raise_for_status()
    return resp.json()


def apply_selected_client():
    """Populate client fields (and rate, if set) when a dropdown client is chosen."""
    chosen = st.session_state.selected_client
    info = st.session_state.clients.get(chosen, {})
    st.session_state.client_name = info.get("name", "")
    st.session_state.client_address = info.get("address", "")
    st.session_state.client_phone = info.get("phone", "")
    st.session_state.client_email = info.get("email", "")
    if info.get("rate") is not None and st.session_state.line_items:
        try:
            rate_val = float(info["rate"])
            st.session_state.line_items[0]["rate"] = rate_val
            st.session_state["rate_0"] = rate_val
        except (ValueError, TypeError):
            pass


def draw_section_banner(pdf: FPDF, title: str, x: float, y: float, w: float):
    h = 7.5
    pdf.set_fill_color(*BANNER_BG)
    pdf.rect(x, y, w, h, style="F")
    pdf.set_fill_color(*LIME_ACCENT)
    pdf.rect(x, y, 2.0, h, style="F")
    pdf.set_xy(x + 4.5, y + 1.2)
    pdf.set_text_color(*DARK_GREEN)
    pdf.set_font("Helvetica", "B", 9.5)
    pdf.cell(w - 6, 5, clean_text(title))


def draw_checkbox(pdf: FPDF, x: float, y: float, label: str, checked: bool = False):
    box = 3.2
    pdf.set_draw_color(*DARK_TEXT)
    pdf.set_line_width(0.3)
    pdf.rect(x, y + 0.6, box, box, style="D")
    if checked:
        pdf.line(x + 0.5, y + 1.1, x + box - 0.5, y + 0.6 + box - 0.5)
        pdf.line(x + box - 0.5, y + 1.1, x + 0.5, y + 0.6 + box - 0.5)
    pdf.set_xy(x + box + 1.5, y)
    pdf.set_font("Helvetica", "B", 8.5)
    pdf.set_text_color(*DARK_TEXT)
    pdf.cell(20, 4.5, label)


def build_invoice_pdf(
    invoice_num: str,
    inv_date: date,
    due_date: date,
    service_dates: str,
    client_name: str,
    client_address: str,
    client_phone: str,
    client_email: str,
    items: list[dict],
    payment_method: str,
    notes: str,
) -> bytes:
    pdf = FPDF(orientation="P", unit="mm", format="Letter")
    pdf.set_auto_page_break(auto=False)
    pdf.add_page()

    margin_x = 12.0
    content_w = 191.9

    # --- TOP HEADER BANNER ---
    header_y = 10.0
    header_h = 28.0
    pdf.set_fill_color(*DARK_GREEN)
    pdf.rect(margin_x, header_y, content_w, header_h, style="F")
    pdf.set_fill_color(*LIME_ACCENT)
    pdf.rect(margin_x, header_y, 2.2, header_h, style="F")
    pdf.rect(margin_x, header_y + header_h, content_w, 1.0, style="F")

    pdf.set_text_color(255, 255, 255)
    pdf.set_font("Helvetica", "B", 15)
    pdf.set_xy(margin_x + 6, header_y + 4.0)
    pdf.cell(115, 6.5, BUSINESS_NAME_LINE1, new_x="LMARGIN", new_y="NEXT")
    pdf.set_x(margin_x + 6)
    pdf.cell(115, 6.5, BUSINESS_NAME_LINE2, new_x="LMARGIN", new_y="NEXT")

    pdf.set_xy(margin_x + 6, header_y + 19.0)
    pdf.set_font("Helvetica", "B", 7.5)
    pdf.set_text_color(220, 235, 210)
    pdf.cell(115, 5, BUSINESS_TAGLINE)

    pdf.set_xy(margin_x + 120, header_y + 11.0)
    pdf.set_font("Helvetica", "B", 16)
    pdf.set_text_color(*LIME_ACCENT)
    pdf.cell(content_w - 125, 7, "INVOICE", align="R")

    pdf.set_xy(margin_x + 110, header_y + 19.0)
    pdf.set_font("Helvetica", "", 8.5)
    pdf.set_text_color(255, 255, 255)
    pdf.cell(content_w - 115, 5, BUSINESS_EMAIL, align="R")

    # --- SECTION 1: CLIENT & INVOICE INFORMATION ---
    y = header_y + header_h + 2.0
    draw_section_banner(pdf, "1. CLIENT & INVOICE INFORMATION", margin_x, y, content_w)
    y += 10.5

    left_fields = [
        ("Client Name:", client_name),
        ("Property Address:", client_address.replace("\n", ", ")),
        ("Phone:", client_phone),
        ("Email:", client_email),
    ]
    right_fields = [
        ("Invoice #:", str(invoice_num)),
        ("Invoice Date:", inv_date.strftime("%b %d, %Y")),
        ("Payment Due:", due_date.strftime("%b %d, %Y")),
        ("Service Date(s):", service_dates),
    ]

    row_step = 7.2
    pdf.set_draw_color(*RULE_LINE)
    pdf.set_line_width(0.25)

    for idx in range(4):
        row_y = y + idx * row_step

        l_label, l_val = left_fields[idx]
        pdf.set_xy(margin_x + 1, row_y)
        pdf.set_font("Helvetica", "B", 8.5)
        pdf.set_text_color(*DARK_TEXT)
        pdf.cell(31, 5, l_label)

        pdf.set_xy(margin_x + 33, row_y)
        pdf.set_font("Helvetica", "", 8.5)
        pdf.cell(62, 5, clean_text(l_val)[:44])
        if idx < 3:
            pdf.line(margin_x + 33, row_y + 5.2, margin_x + 95, row_y + 5.2)

        r_label, r_val = right_fields[idx]
        rx = margin_x + 104
        pdf.set_xy(rx, row_y)
        pdf.set_font("Helvetica", "B", 8.5)
        pdf.cell(28, 5, r_label)

        pdf.set_xy(rx + 29, row_y)
        pdf.set_font("Helvetica", "", 8.5)
        pdf.cell(58, 5, clean_text(r_val)[:36])
        if idx < 3:
            pdf.line(rx + 29, row_y + 5.2, margin_x + content_w, row_y + 5.2)

    # --- SECTION 2: SERVICES & MATERIALS ---
    y += 4 * row_step + 3.0
    draw_section_banner(pdf, "2. SERVICES & MATERIALS", margin_x, y, content_w)
    y += 9.5

    col_w = [27.0, 88.9, 22.0, 27.0, 27.0]
    headers = ["Date", "Service / Material Description", "Qty", "Rate", "Amount"]
    aligns = ["L", "L", "R", "R", "R"]

    pdf.set_xy(margin_x, y)
    pdf.set_fill_color(*DARK_GREEN)
    pdf.set_text_color(255, 255, 255)
    pdf.set_font("Helvetica", "B", 8.5)
    for w, h, a in zip(col_w, headers, aligns):
        pdf.cell(w, 8.0, f" {h} ", border=0, align=a, fill=True)
    y += 8.0

    display_rows = list(items)
    while len(display_rows) < 8:
        display_rows.append(None)

    subtotal = 0.0
    pdf.set_draw_color(*BORDER_GREEN)
    pdf.set_line_width(0.25)
    pdf.set_font("Helvetica", "", 8.5)
    pdf.set_text_color(*DARK_TEXT)

    for idx, item in enumerate(display_rows):
        pdf.set_xy(margin_x, y)
        fill = idx % 2 == 1
        pdf.set_fill_color(*ROW_ALT_BG)

        if item is not None:
            qty = float(item["qty"])
            rate = float(item["rate"])
            amt = qty * rate
            subtotal += amt
            d_str = clean_text(item.get("date", ""))
            desc = clean_text(item["service"])[:55]
            q_str = f"{qty:g}"
            r_str = f"${rate:,.2f}"
            a_str = f"${amt:,.2f}"
        else:
            d_str = desc = q_str = r_str = a_str = ""

        row_h = 8.2
        pdf.cell(col_w[0], row_h, f" {d_str}", border=1, align="L", fill=fill)
        pdf.cell(col_w[1], row_h, f" {desc}", border=1, align="L", fill=fill)
        pdf.cell(col_w[2], row_h, f"{q_str} ", border=1, align="R", fill=fill)
        pdf.cell(col_w[3], row_h, f"{r_str} ", border=1, align="R", fill=fill)
        pdf.cell(col_w[4], row_h, f"{a_str} ", border=1, align="R", fill=fill)
        y += row_h

    # --- SUBTOTAL / TAX / TOTAL DUE ---
    y += 2.5
    sum_x = margin_x + col_w[0] + col_w[1] - 7.0
    lbl_w = 43.0
    val_w = 40.0

    pdf.set_xy(sum_x, y)
    pdf.set_fill_color(*ROW_ALT_BG)
    pdf.set_text_color(*DARK_TEXT)
    pdf.set_font("Helvetica", "B", 8.5)
    pdf.cell(lbl_w, 7.5, "  Subtotal", border=1, align="L", fill=True)
    pdf.set_font("Helvetica", "", 8.5)
    pdf.cell(val_w, 7.5, f"$ {subtotal:,.2f} ", border=1, align="R", fill=False)
    y += 7.5

    pdf.set_xy(sum_x, y)
    pdf.set_font("Helvetica", "B", 8.5)
    pdf.cell(lbl_w, 7.5, "  Tax / HST", border=1, align="L", fill=True)
    pdf.set_font("Helvetica", "", 8.5)
    pdf.cell(val_w, 7.5, "$ 0.00 ", border=1, align="R", fill=False)
    y += 7.5

    pdf.set_xy(sum_x, y)
    pdf.set_fill_color(*DARK_GREEN)
    pdf.set_text_color(255, 255, 255)
    pdf.set_font("Helvetica", "B", 9.5)
    pdf.cell(lbl_w, 8.5, "  Total Due", border=0, align="L", fill=True)
    pdf.cell(val_w, 8.5, f"$ {subtotal:,.2f} ", border=0, align="R", fill=True)
    y += 11.5

    # --- SECTION 3: PAYMENT DETAILS & NOTES ---
    draw_section_banner(pdf, "3. PAYMENT DETAILS & NOTES", margin_x, y, content_w)
    y += 9.5

    box_h = 15.0
    pdf.set_fill_color(*ROW_ALT_BG)
    pdf.rect(margin_x, y, content_w, box_h, style="F")
    pdf.set_fill_color(*LIME_ACCENT)
    pdf.rect(margin_x, y, 2.0, box_h, style="F")

    pdf.set_xy(margin_x + 4.5, y + 2.2)
    pdf.set_text_color(*DARK_TEXT)
    pdf.set_font("Helvetica", "B", 8.5)
    pdf.cell(32, 4.5, "Payment Method:")

    draw_checkbox(pdf, margin_x + 38, y + 2.2, "Cash", checked=(payment_method == "Cash"))
    draw_checkbox(pdf, margin_x + 58, y + 2.2, "E-Transfer", checked=(payment_method == "E-Transfer"))
    draw_checkbox(pdf, margin_x + 86, y + 2.2, "Cheque", checked=(payment_method == "Cheque"))

    pdf.set_xy(margin_x + 4.5, y + 8.5)
    pdf.set_font("Helvetica", "B", 8.5)
    pdf.cell(31, 4.5, "E-Transfer Email:")
    pdf.set_font("Helvetica", "", 8.5)
    pdf.cell(100, 4.5, BUSINESS_EMAIL)

    y += box_h + 4.5

    pdf.set_xy(margin_x, y)
    pdf.set_text_color(*DARK_GREEN)
    pdf.set_font("Helvetica", "B", 8.5)
    pdf.cell(content_w, 5, "Notes / Additional Details:")
    y += 6.5

    pdf.set_text_color(*DARK_TEXT)
    pdf.set_font("Helvetica", "", 8.5)
    if notes.strip():
        pdf.set_xy(margin_x, y)
        pdf.multi_cell(content_w, 7.0, clean_text(notes))

    pdf.set_draw_color(*RULE_LINE)
    pdf.set_line_width(0.25)
    for line_idx in range(3):
        ly = y + (line_idx + 1) * 7.0
        pdf.line(margin_x, ly, margin_x + content_w, ly)

    # --- FOOTER ---
    footer_y = 263.0
    pdf.set_draw_color(*RULE_LINE)
    pdf.line(margin_x, footer_y, margin_x + content_w, footer_y)
    pdf.set_xy(margin_x, footer_y + 2.0)
    pdf.set_font("Helvetica", "B", 8)
    pdf.set_text_color(*MUTED_TEXT)
    pdf.cell(150, 5, FOOTER_TEXT, align="L")
    pdf.set_font("Helvetica", "", 8)
    pdf.cell(content_w - 150, 5, "Page 1 of 1", align="R")

    return bytes(pdf.output())


# --- STREAMLIT MOBILE UI ---
st.set_page_config(page_title="MacGregors Invoice Maker", page_icon="🌿", layout="centered")

app_pin = get_secret("APP_PIN")
if app_pin:
    if "authenticated" not in st.session_state:
        st.session_state.authenticated = False
    if not st.session_state.authenticated:
        st.title("🌿 MacGregors Invoicing")
        pin_input = st.text_input("Enter PIN", type="password")
        if st.button("Unlock", use_container_width=True):
            if pin_input == app_pin:
                st.session_state.authenticated = True
                st.rerun()
            else:
                st.error("Incorrect PIN")
        st.stop()

st.markdown(
    "<h2 style='color:#16380B; margin-bottom:0;'>🌿 MacGregors Invoice Maker</h2>"
    "<p style='color:#2D6A4F; margin-top:0;'>Create a PDF invoice and sync directly to Google Drive</p>",
    unsafe_allow_html=True,
)

# Initialize session state
if "clients" not in st.session_state or "next_inv" not in st.session_state:
    next_inv, clients = fetch_drive_data()
    st.session_state.next_inv = next_inv
    st.session_state.clients = clients

for field in ("client_name", "client_address", "client_phone", "client_email"):
    if field not in st.session_state:
        st.session_state[field] = ""

if "line_items" not in st.session_state:
    st.session_state.line_items = [
        {"date": date.today().strftime("%b %d, %Y"), "service": "Lawn Mowing & Trimming", "qty": 1.0, "rate": 60.0}
    ]

# --- 1. Invoice & Client Info ---
st.subheader("1. Client & Invoice Information")
col1, col2 = st.columns(2)
with col1:
    invoice_num = st.text_input("Invoice #", value=str(st.session_state.next_inv))
    inv_date = st.date_input("Invoice Date", value=date.today())
with col2:
    terms = st.selectbox("Payment Due", ["Due on Receipt", "Net 15", "Net 30"])
    service_dates = st.text_input("Service Date(s)", value=date.today().strftime("%b %d, %Y"))

days_map = {"Due on Receipt": 0, "Net 15": 15, "Net 30": 30}
due_date = inv_date + timedelta(days=days_map[terms])

c_sel, c_ref = st.columns([3.4, 1])
with c_sel:
    st.selectbox(
        "Select Saved Client",
        options=list(st.session_state.clients.keys()),
        key="selected_client",
        on_change=apply_selected_client,
    )
with c_ref:
    st.markdown("<br>", unsafe_allow_html=True)
    if st.button("🔄 Sync", help="Reload clients from Google Doc", use_container_width=True):
        next_inv, clients = fetch_drive_data()
        st.session_state.next_inv = next_inv
        st.session_state.clients = clients
        st.rerun()

client_name = st.text_input("Client Name *", key="client_name", placeholder="e.g., Jane Doe")
client_address = st.text_input("Property Address", key="client_address", placeholder="123 Main St, Kingston, ON")
c_ph, c_em = st.columns(2)
with c_ph:
    client_phone = st.text_input("Phone", key="client_phone", placeholder="(613) 555-0199")
with c_em:
    client_email = st.text_input("Email", key="client_email", placeholder="client@example.com")

# --- 2. Services & Materials ---
st.subheader("2. Services & Materials")
for i, item in enumerate(st.session_state.line_items):
    with st.container(border=True):
        c_d, c_s = st.columns([1, 2.2])
        with c_d:
            item["date"] = st.text_input("Date", value=item.get("date", ""), key=f"dt_{i}")
        with c_s:
            item["service"] = st.text_input(
                f"Service / Material #{i + 1}", value=item["service"], key=f"svc_{i}",
                placeholder="e.g., Lawn Mowing, Edging, Leaf Cleanup"
            )
        c1, c2, c3 = st.columns([1, 1.3, 0.7])
        with c1:
            item["qty"] = st.number_input("Qty", min_value=0.25, step=0.5, value=float(item["qty"]), key=f"qty_{i}")
        with c2:
            item["rate"] = st.number_input("Rate ($)", min_value=0.0, step=5.0, value=float(item["rate"]), key=f"rate_{i}")
        with c3:
            st.markdown("<br>", unsafe_allow_html=True)
            if len(st.session_state.line_items) > 1 and st.button("🗑️", key=f"del_{i}"):
                st.session_state.line_items.pop(i)
                st.rerun()

if st.button("➕ Add Another Service", use_container_width=True):
    st.session_state.line_items.append(
        {"date": date.today().strftime("%b %d, %Y"), "service": "", "qty": 1.0, "rate": 0.0}
    )
    st.rerun()

total = sum(float(x["qty"]) * float(x["rate"]) for x in st.session_state.line_items)
st.markdown(
    f"<div style='background:#E5F2D8; padding:12px 16px; border-left:5px solid #82C91E; "
    f"border-radius:4px; font-size:1.2rem; color:#16380B;'><strong>Total Due (No HST): ${total:,.2f}</strong></div>",
    unsafe_allow_html=True,
)

# --- 3. Payment Details & Notes ---
st.subheader("3. Payment Details & Notes")
payment_method = st.radio(
    "Payment Method (leave 'Unpaid' to keep boxes blank)",
    ["Unpaid / Leave Blank", "Cash", "E-Transfer", "Cheque"],
    horizontal=True,
)
notes = st.text_area("Notes / Additional Details", value="", height=70)

st.divider()

# --- Generate & Upload ---
if st.button("📄 Generate PDF & Save to Drive", type="primary", use_container_width=True):
    valid_items = [x for x in st.session_state.line_items if x["service"].strip()]
    if not invoice_num.strip() or not client_name.strip() or not valid_items:
        st.error("Please fill in Invoice #, Client Name, and at least one Service.")
    else:
        filename = f"{invoice_num.strip()}.pdf"
        pdf_bytes = build_invoice_pdf(
            invoice_num=invoice_num.strip(),
            inv_date=inv_date,
            due_date=due_date,
            service_dates=service_dates.strip(),
            client_name=client_name.strip(),
            client_address=client_address.strip(),
            client_phone=client_phone.strip(),
            client_email=client_email.strip(),
            items=valid_items,
            payment_method=payment_method,
            notes=notes.strip(),
        )
        st.session_state.last_pdf = pdf_bytes
        st.session_state.last_filename = filename

        with st.spinner("Saving to Google Drive..."):
            try:
                result = upload_pdf_to_drive(pdf_bytes, filename)
                if result.get("status") == "ok":
                    st.success(f"Saved **{result['fileName']}** to Google Drive!")
                    if result.get("url"):
                        st.markdown(f"[Open in Google Drive]({result['url']})")
                    if invoice_num.strip().isdigit():
                        st.session_state.next_inv = int(invoice_num.strip()) + 1
                elif result.get("status") == "skipped":
                    st.info("PDF generated (Google Drive sync not connected yet).")
                else:
                    st.warning(f"Drive returned: {result.get('message', 'Unknown error')}")
            except Exception as e:
                st.error(f"PDF generated, but Drive upload failed: {e}")

if "last_pdf" in st.session_state:
    st.download_button(
        label=f"⬇️ Download {st.session_state.last_filename} to Phone",
        data=st.session_state.last_pdf,
        file_name=st.session_state.last_filename,
        mime="application/pdf",
        use_container_width=True,
    )