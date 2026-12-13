"""Generates the demo tender and three demo bidders' documents.

Every page carries a 'SAMPLE - FOR DEMONSTRATION ONLY' watermark. All organisations,
people and numbers are fictional."""
from __future__ import annotations

import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.ids import make_gstin  # noqa: E402

OUT = Path(__file__).resolve().parents[1] / "samples"
W, H = A4


def wrap(c, text, x, y, width, font="Helvetica", size=10.5, lead=15):
    from reportlab.lib.utils import simpleSplit
    for para in text.split("\n"):
        for line in simpleSplit(para, font, size, width) or [""]:
            c.setFont(font, size)
            c.drawString(x, y, line)
            y -= lead
    return y


def page(c, title, issuer, body, footer=None):
    c.saveState()
    c.setFillColorRGB(0.86, 0.88, 0.9)
    c.setFont("Helvetica-Bold", 44)
    c.translate(W / 2, H / 2)
    c.rotate(35)
    c.drawCentredString(0, 0, "SAMPLE - FOR DEMONSTRATION ONLY")
    c.restoreState()
    c.setFillColorRGB(0.1, 0.13, 0.23)
    c.setFont("Helvetica-Bold", 11)
    c.drawString(20 * mm, H - 18 * mm, issuer)
    c.setLineWidth(0.6)
    c.line(20 * mm, H - 21 * mm, W - 20 * mm, H - 21 * mm)
    c.setFont("Helvetica-Bold", 15)
    c.drawString(20 * mm, H - 32 * mm, title)
    y = wrap(c, body, 20 * mm, H - 44 * mm, W - 40 * mm)
    c.setFont("Helvetica", 8)
    c.drawString(20 * mm, 12 * mm, footer or "Fictional sample document generated for the BidSure demo. Not a real certificate.")
    return y


def pdf(path, pages, edited_first_line=None):
    """edited_first_line=(label, value): draws the body's first line with the value in a
    different font, the way a number pasted over a scanned certificate looks."""
    c = canvas.Canvas(str(path), pagesize=A4)
    c.setTitle(pages[0][0])
    for i, p in enumerate(pages):
        if edited_first_line and i == 0:
            title, issuer, body = p
            rest = body.split("\n", 1)[1]
            page(c, title, issuer, "\n" + rest)
            c.setFont("Helvetica", 10.5)
            c.drawString(20 * mm, H - 44 * mm, edited_first_line[0])
            c.setFont("Courier-Bold", 10.8)
            c.drawString(20 * mm + c.stringWidth(edited_first_line[0], "Helvetica", 10.5) + 2, H - 44 * mm + 0.8, edited_first_line[1])
            c.setCreator("iLovePDF")
            c.setProducer("iLovePDF")
        else:
            page(c, *p)
        c.showPage()
    c.save()


# ------------------------------------------------------------------ tender
TENDER = [
    ("Notice Inviting Tender (NIT)", "BIDAR URBAN SERVICES BOARD (SAMPLE) - Electrical Division",
     """Tender No.: BUSB/ELEC/2026-27/014
Name of Work: Supply, installation, testing and commissioning of 5,000 energy-efficient LED street lights with smart controllers in Bidar city, including 5 years of comprehensive maintenance.
Estimated cost of the work: Rs. 2,40,00,000 (Rupees Two Crore Forty Lakh only)
Earnest Money Deposit (EMD): Rs. 4,80,000 (Rupees Four Lakh Eighty Thousand only)
Bid due date and time: 20-12-2026, 15:00 hrs
Technical bid opening: 21-12-2026, 11:00 hrs
Bid validity: 120 days from the bid due date
Mode of submission: online, with all documents uploaded as PDF.

The Board invites bids from eligible bidders who satisfy every condition in Section 2 (Eligibility Criteria). Bids that do not meet any mandatory condition shall be rejected at the technical evaluation stage. Bidders are advised to read the full document before submitting."""),
    ("Section 2 - Eligibility Criteria (mandatory)", "BIDAR URBAN SERVICES BOARD (SAMPLE) - Tender BUSB/ELEC/2026-27/014",
     """2.1 Registration: The bidder shall be registered under the Goods and Services Tax Act and shall submit a copy of the GST registration certificate showing a valid GSTIN.

2.2 PAN: The bidder shall possess a Permanent Account Number (PAN) issued by the Income Tax Department and shall submit a copy.

2.3 Financial capacity: The average annual turnover of the bidder during the last three financial years (2023-24, 2024-25 and 2025-26) shall be not less than Rs. 1.50 crore. A certificate from a Chartered Accountant with UDIN shall be submitted.

2.4 Experience: The bidder shall have successfully completed at least one similar work (supply and installation of LED street lighting) of value not less than Rs. 96,00,000 (40% of the estimated cost) during the last five years ending on the bid due date. Copies of the work order and completion certificate shall be submitted.

2.5 Quality: The bidder shall hold a valid ISO 9001:2015 certificate. The certificate must be valid on the bid due date.

2.6 OEM authorisation: If the bidder is not the manufacturer of the LED luminaires, an authorisation letter from the Original Equipment Manufacturer (OEM) specific to this tender shall be submitted."""),
    ("Section 2 - Eligibility Criteria (continued)", "BIDAR URBAN SERVICES BOARD (SAMPLE) - Tender BUSB/ELEC/2026-27/014",
     """2.7 Earnest Money Deposit: EMD of Rs. 4,80,000 shall be submitted through online payment or a bank guarantee valid for 165 days. Micro and Small Enterprises (MSEs) holding a valid Udyam Registration Certificate are exempted from payment of EMD and shall submit the Udyam certificate instead.

2.8 Declaration: The bidder shall submit a self-declaration on letterhead that it has not been blacklisted or debarred by any Central or State Government department or PSU.

2.9 Local content: The bidder shall submit a self-certification that the items offered meet the minimum local content of 50% (Class-I local supplier) under the Public Procurement (Preference to Make in India) Order.

2.10 All documents shall be in the name of the bidding entity. The name, PAN and GSTIN shall be the same across all documents. Any mismatch may lead to rejection.

Section 3 - Evaluation
3.1 Technical bids shall be evaluated for compliance with Section 2 on a pass/fail basis. Financial bids of only technically qualified bidders shall be opened.
3.2 The Board may seek clarification on documents already submitted. No new document that changes the substance of the bid shall be accepted after the bid due date.
3.3 If the same person, partner or contact details appear in more than one bid, all such bids may be examined for collusion."""),
]

# ------------------------------------------------------------------ bidders
BIDDERS = {
    "sunrise": dict(
        name="Sunrise Electricals Private Limited", short="Sunrise Electricals", pan="AAKCS4821M", state="29",
        addr="Plot 14, KIADB Industrial Area, Kalaburagi, Karnataka - 585105", phone="+91 94480 21734", email="tenders@sunrise-elec.example",
        udyam="UDYAM-KR-04-0031872", turnover=(1.62, 1.88, 2.10), work=("LED street lighting, Vijayapura City Corporation (sample)", 11240000, "15-03-2025"),
        iso=("QMS/26/4471", "12-08-2027"), oem=True, emd="udyam", local=62, blacklist=True, gst_name=None, gst_tamper=False),
    "deccan": dict(
        name="Deccan Lighting Solutions", short="Deccan Lighting", pan="AAJFD7310K", state="36",
        addr="3-5-120, Kachiguda, Hyderabad, Telangana - 500027", phone="+91 98490 55210", email="bids@deccanlighting.example",
        udyam=None, turnover=(1.10, 1.25, 1.31), work=("Street light retrofit, Nizamabad Municipal Corporation (sample)", 10500000, "02-11-2024"),
        iso=("IQC/22/0918", "31-10-2026"), oem=True, emd="bg", local=55, blacklist=True, gst_name=None, gst_tamper=False),
    "brightway": dict(
        name="Brightway Infra Projects LLP", short="Brightway Infra", pan="AARFB2290Q", state="29",
        addr="Near Gandhi Gunj, Bidar, Karnataka - 585401", phone="+91 98490 55210", email="brightway.bidar@example.com",
        udyam=None, turnover=(1.71, 1.66, 1.94), work=("LED lights for market area, Humnabad (sample)", 7800000, "20-01-2025"),
        iso=("QMS/25/7765", "05-03-2028"), oem=False, emd="online", local=51, blacklist=True, gst_name="Bright Way Infra Projects", gst_tamper=True),
}


def bidder_docs(key, b):
    d = OUT / "bidders" / key
    d.mkdir(parents=True, exist_ok=True)
    gstin = make_gstin(b["state"], b["pan"])
    if b["gst_tamper"]:  # GSTIN whose embedded PAN differs from the PAN card, with a broken check digit
        gstin = b["state"] + "AARFB2209Q" + "1Z" + ("X" if gstin[-1] != "X" else "Y")
    hdr = f"{b['name'].upper()}"
    pdf(d / "01_GST_registration.pdf", [("GST Registration Details", "GOODS AND SERVICES TAX - REGISTRATION DETAILS (SAMPLE)",
        f"""GSTIN: {gstin}
Legal name of business: {b['gst_name'] or b['name']}
Trade name: {b['short']}
Constitution of business: {'Private Limited Company' if 'Limited' in b['name'] else 'Partnership / LLP'}
Address of principal place of business: {b['addr']}
Date of liability: 01-07-2017
Type of registration: Regular
Status: Active
Date of issue of certificate: 14-07-2017""")], edited_first_line=("GSTIN: ", gstin) if b["gst_tamper"] else None)
    pdf(d / "02_PAN_details.pdf", [("Permanent Account Number - Details", "INCOME TAX - PAN DETAILS (SAMPLE)",
        f"""Permanent Account Number (PAN): {b['pan']}
Name: {b['name']}
Date of incorporation / formation: 12-04-2011
Status: Active""")])
    if b["udyam"]:
        pdf(d / "03_Udyam_registration.pdf", [("Udyam Registration Certificate", "MINISTRY OF MSME - UDYAM REGISTRATION (SAMPLE)",
            f"""Udyam Registration Number: {b['udyam']}
Name of enterprise: {b['name']}
Type of enterprise: Small (as per latest classification)
Major activity: Manufacturing
Official address: {b['addr']}
Date of registration: 18-09-2020""")])
    t = b["turnover"]
    ca = f"""TO WHOMSOEVER IT MAY CONCERN

This is to certify that the annual turnover of {b['name']}, PAN {b['pan']}, as per the audited financial statements, is as under:

Financial Year 2023-24: Rs. {t[0]:.2f} crore
Financial Year 2024-25: Rs. {t[1]:.2f} crore
Financial Year 2025-26: Rs. {t[2]:.2f} crore

Average annual turnover of the last three financial years: Rs. {sum(t) / 3:.2f} crore

For R. K. Rao & Associates (sample), Chartered Accountants, FRN 012345S
CA R. K. Rao, Partner, M. No. 223344
UDIN: 26223344BKAXYZ{key[:2].upper()}91
Place: Bidar    Date: 02-12-2026"""
    if key == "sunrise":  # a scanned image, to show that OCR reads photos and scans
        scan(d / "04_CA_turnover_certificate.png", "CERTIFICATE OF TURNOVER (SAMPLE)", ca)
    else:
        pdf(d / "04_CA_turnover_certificate.pdf", [("Certificate of Turnover", "R. K. RAO & ASSOCIATES (SAMPLE) - CHARTERED ACCOUNTANTS", ca)])
    w = b["work"]
    pdf(d / "05_Work_order_and_completion.pdf", [
        ("Work Order", f"{w[0].split(',')[1].strip().upper()} - WORK ORDER",
         f"""Work order issued to: {b['name']}
Name of work: {w[0]}
Value of work order: Rs. {w[1]:,}
Date of work order: 10-06-2024"""),
        ("Completion Certificate", f"{w[0].split(',')[1].strip().upper()} - COMPLETION CERTIFICATE",
         f"""Certified that {b['name']} has satisfactorily completed the work "{w[0]}".
Value of work executed: Rs. {w[1]:,}
Date of completion: {w[2]}
Performance: Satisfactory""")])
    pdf(d / "06_ISO_9001_certificate.pdf", [("ISO 9001:2015 Certificate", "QUALITY CERTIFICATION BODY (SAMPLE)",
        f"""This is to certify that the Quality Management System of
{b['name']}
{b['addr']}
has been assessed and found to conform to ISO 9001:2015.
Certificate No.: {b['iso'][0]}
Scope: Manufacture, supply and installation of lighting systems
Valid until: {b['iso'][1]}""")])
    if b["oem"]:
        pdf(d / "07_OEM_authorisation.pdf", [("Manufacturer's Authorisation Form", "LUMINA LED INDIA PVT LTD (SAMPLE OEM)",
            f"""To: The Executive Engineer, Bidar Urban Services Board
Ref: Tender No. BUSB/ELEC/2026-27/014
We, Lumina LED India Pvt Ltd, manufacturers of LED street light luminaires, authorise {b['name']} to submit a bid and to supply and install our LED luminaires against the above tender. We extend our full warranty for the goods offered.
Authorised signatory, Lumina LED India Pvt Ltd""")])
    if b["emd"] == "bg":
        pdf(d / "08_EMD_bank_guarantee.pdf", [("Bank Guarantee for Earnest Money Deposit", "STATE BANK (SAMPLE) - BANK GUARANTEE",
            f"""Bank Guarantee No.: BG/2026/88213
In favour of: Bidar Urban Services Board
On behalf of: {b['name']}
Tender No.: BUSB/ELEC/2026-27/014
Amount: Rs. 4,80,000
Valid until: 05-06-2027""")])
    elif b["emd"] == "online":
        pdf(d / "08_EMD_payment_receipt.pdf", [("EMD Payment Receipt", "ONLINE PAYMENT RECEIPT (SAMPLE)",
            f"""Paid by: {b['name']}
Purpose: EMD for Tender No. BUSB/ELEC/2026-27/014
Amount: Rs. 4,80,000
Transaction reference (UTR): SBIN226334719821
Date: 01-12-2026""")])
    pdf(d / "09_Declaration_not_blacklisted.pdf", [("Self-Declaration", hdr,
        f"""Ref: Tender No. BUSB/ELEC/2026-27/014
We hereby declare that {b['name']} has not been blacklisted or debarred by any Central or State Government department, PSU or local body as on the date of submission of this bid.
Authorised signatory, {b['name']}
Phone: {b['phone']}   E-mail: {b['email']}""")])
    pdf(d / "10_Local_content_certificate.pdf", [("Self-Certification of Local Content", hdr,
        f"""Ref: Tender No. BUSB/ELEC/2026-27/014
We certify that the items offered against this tender have local content of {b['local']}% and that we qualify as a Class-I local supplier under the Public Procurement (Preference to Make in India) Order.
Authorised signatory, {b['name']}
Phone: {b['phone']}   E-mail: {b['email']}""")])


def scan(path, title, text):
    """Renders a document as a slightly rotated, noisy 'scanned' image."""
    im = Image.new("RGB", (1240, 1754), (246, 244, 238))
    dr = ImageDraw.Draw(im)
    try:
        f = ImageFont.truetype("DejaVuSans.ttf", 26)
        fb = ImageFont.truetype("DejaVuSans-Bold.ttf", 34)
        fw = ImageFont.truetype("DejaVuSans-Bold.ttf", 60)
    except OSError:
        f = fb = fw = ImageFont.load_default()
    wm = Image.new("RGBA", im.size, (0, 0, 0, 0))
    ImageDraw.Draw(wm).text((120, 820), "SAMPLE - FOR DEMONSTRATION ONLY", font=fw, fill=(200, 205, 212, 120))
    im.paste(wm.rotate(35, center=(620, 877)), (0, 0), wm.rotate(35, center=(620, 877)))
    dr.text((100, 110), "R. K. RAO & ASSOCIATES (SAMPLE) - CHARTERED ACCOUNTANTS", font=f, fill=(30, 35, 60))
    dr.text((100, 170), title, font=fb, fill=(20, 25, 50))
    y = 250
    import textwrap
    for para in text.split("\n"):
        for line in textwrap.wrap(para, 70) or [""]:
            dr.text((100, y), line, font=f, fill=(25, 28, 40))
            y += 38
    im = im.rotate(0.8, fillcolor=(235, 233, 226), expand=False).filter(ImageFilter.GaussianBlur(0.6))
    im.save(path)


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    pdf(OUT / "tender_BUSB_ELEC_2026-27_014.pdf", TENDER)
    for k, b in BIDDERS.items():
        bidder_docs(k, b)
    print("samples written to", OUT)
