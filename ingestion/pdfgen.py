"""Generate dummy sample legal PDFs for the LexTrace demo.

Every page is marked "SAMPLE — Dummy Data". No real company or person
names — all parties are fictional ("Sample Alpha Industries" etc.).
Key clauses are deliberately buried mid-document; after building each PDF
the generator scans it with PyMuPDF to record the ACTUAL page of the key
clause in samples/manifest.json, so tests can verify search results.

Usage:
    python pdfgen.py --count 5 --out ../samples     # proof set (1 hero 100+ pgs)
    python pdfgen.py --count 40 --out ../samples    # full demo set (~3000 pgs)
"""
from __future__ import annotations

import argparse
import json
import random
from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer

WORDS_PER_PAGE = 460

FILLER = [
    "The parties acknowledge that this provision has been read, understood and agreed in its entirety, and that no oral representation has been relied upon in entering into this agreement.",
    "For the avoidance of doubt, nothing in this clause shall be construed as limiting any right or remedy available to either party under applicable law or in equity.",
    "Any notice given under this agreement shall be in writing and shall be deemed duly served if delivered by hand, by registered post, or by electronic mail to the address specified in Schedule A.",
    "The parties shall act in good faith and shall take all reasonable steps to give effect to the intentions expressed in this agreement and to perform their respective obligations in a timely manner.",
    "If any provision of this agreement is held to be invalid or unenforceable, the remaining provisions shall continue in full force and effect, and the invalid provision shall be reformed to the minimum extent necessary.",
    "This agreement constitutes the entire understanding between the parties with respect to its subject matter and supersedes all prior discussions, negotiations and agreements, whether written or oral.",
    "No amendment to this agreement shall be effective unless it is made in writing and signed by authorised representatives of both parties.",
    "The parties agree that time shall be of the essence in respect of all obligations expressed to be performed by a particular date under this agreement.",
    "Each party shall bear its own costs and expenses incurred in connection with the negotiation, preparation and execution of this agreement, unless expressly stated otherwise.",
    "The obligations set out in this clause shall survive the expiry or termination of this agreement for a period of twenty-four (24) months.",
    "Where a party is required to obtain consent, such consent shall not be unreasonably withheld or delayed, and any conditions attached to it shall be reasonable in the circumstances.",
    "All amounts payable under this agreement are exclusive of applicable taxes, which shall be paid by the paying party in addition to the amounts stated.",
    "The parties shall maintain accurate records of all transactions, communications and deliverables relating to this agreement for a period of not less than seven (7) years.",
    "In the event of a conflict between the main body of this agreement and any schedule or annexure, the main body shall prevail unless the schedule expressly states otherwise.",
    "Neither party shall assign or transfer any of its rights or obligations under this agreement without the prior written consent of the other party, which consent shall not be unreasonably withheld.",
    "The parties agree to attempt to resolve any dispute arising out of this agreement through good-faith negotiation before commencing any formal proceedings.",
    "All confidential information disclosed under this agreement shall be held in strict confidence and shall not be disclosed to any third party except as permitted by this agreement.",
    "The receiving party shall, upon request, promptly return or destroy all confidential information and all copies thereof, and shall certify such destruction in writing.",
    "Each party represents and warrants that it has full power and authority to enter into this agreement and to perform its obligations hereunder.",
    "The parties acknowledge that damages may not be an adequate remedy for breach of this clause and that injunctive relief may be sought in addition to any other remedy.",
]

# clause title -> core sentences (the searchable substance of each clause)
CLAUSES = {
    "Employment": [
        ("Employment Terms", "The Employee shall be employed as a Senior Analyst with effect from the commencement date, reporting to the Head of Operations. The Employee shall devote the whole of their working time to the duties of the role."),
        ("Compensation and Benefits", "The Employee shall receive an annual salary payable in monthly instalments, together with such benefits as are set out in the Employee Handbook. Salary reviews shall take place annually at the sole discretion of the Employer."),
        ("Termination", "Either party may terminate this employment by giving ninety (90) days written notice. The Employer may terminate this employment with immediate effect if the Employee commits gross misconduct, wilful neglect of duty, or a serious breach of this agreement."),
        ("Confidentiality", "The Employee shall not, during or after employment, disclose any confidential information of the Employer to any person, except as required by law or in the proper course of duties."),
        ("Non-Compete", "For a period of twelve (12) months after termination, the Employee shall not engage in any business that directly competes with the Employer within the territory specified in Schedule B."),
        ("Intellectual Property", "All intellectual property created by the Employee in the course of employment shall vest in the Employer, and the Employee shall execute all documents necessary to give effect to this assignment."),
        ("Working Hours and Leave", "The Employee shall work forty (40) hours per week and shall be entitled to twenty-four (24) days of paid annual leave in each calendar year, in addition to public holidays."),
        ("Governing Law", "This agreement shall be governed by and construed in accordance with the laws of India, and the courts of New Delhi shall have exclusive jurisdiction."),
    ],
    "NDA": [
        ("Definitions", "Confidential Information means all information disclosed by the Disclosing Party, whether orally, in writing or in any other form, that is marked confidential or that reasonably ought to be treated as confidential."),
        ("Confidentiality Obligations", "The Receiving Party shall keep all Confidential Information strictly confidential and shall not disclose it to any person except its employees and advisers who need to know it for the Permitted Purpose."),
        ("Term and Survival", "The obligations of confidentiality shall survive for a period of five (5) years from the date of disclosure of the relevant Confidential Information."),
        ("Exclusions", "Confidential Information shall not include information that is or becomes public through no breach of this agreement, or that the Receiving Party can show was already in its possession."),
        ("Return of Information", "Upon written request, the Receiving Party shall return or destroy all Confidential Information and certify such destruction in writing within fourteen (14) days."),
        ("No Licence", "Nothing in this agreement grants any licence or right in any intellectual property of the Disclosing Party, except the limited right to use Confidential Information for the Permitted Purpose."),
        ("Remedies", "The parties acknowledge that a breach of this agreement may cause irreparable harm for which monetary damages would be inadequate, and that injunctive relief may be sought."),
        ("Governing Law", "This agreement shall be governed by the laws of India and the courts of Mumbai shall have exclusive jurisdiction."),
    ],
    "Lease": [
        ("Premises and Term", "The Lessor hereby leases the premises described in Schedule A to the Lessee for a term of five (5) years commencing on the commencement date, subject to the terms of this Lease."),
        ("Rent and Payment", "The Lessee shall pay monthly rent in advance on the first day of each month. Rent shall be subject to an annual escalation of five percent (5%) on each anniversary of the commencement date."),
        ("Termination", "KEYCLAUSE"),  # replaced per-document with the buried clause
        ("Maintenance and Repairs", "The Lessee shall keep the premises in good repair and condition, and shall promptly notify the Lessor of any defect or damage requiring repair by the Lessor."),
        ("Use of Premises", "The premises shall be used solely for commercial office purposes and for no other purpose without the prior written consent of the Lessor."),
        ("Security Deposit", "The Lessee shall pay a security deposit equal to six (6) months rent, which shall be refunded within thirty (30) days of the expiry of the Lease, subject to deductions for damage or arrears."),
        ("Assignment and Subletting", "The Lessee shall not assign this Lease or sublet the premises, in whole or in part, without the prior written consent of the Lessor."),
        ("Governing Law", "This Lease shall be governed by the laws of India and the courts of Bengaluru shall have exclusive jurisdiction."),
    ],
    "Vendor": [
        ("Scope of Services", "The Vendor shall provide the services described in Schedule A in accordance with the service levels set out in Schedule B, and in a professional and workmanlike manner."),
        ("Payment Terms", "The Client shall pay the fees set out in Schedule C within thirty (30) days of receipt of a valid invoice. Late payment shall bear interest at one percent (1%) per month."),
        ("Service Levels", "The Vendor shall meet the service levels specified in Schedule B. Failure to meet a service level for two consecutive months shall entitle the Client to service credits as set out in that schedule."),
        ("Termination", "Either party may terminate this agreement by giving sixty (60) days written notice. The Client may terminate immediately if the Vendor fails to remedy a material breach within thirty (30) days of notice."),
        ("Indemnification", "The Vendor shall indemnify the Client against any loss arising from the Vendor's negligence, wilful misconduct, or breach of this agreement, up to the total fees paid in the preceding twelve (12) months."),
        ("Limitation of Liability", "Neither party shall be liable for any indirect or consequential loss, and the total aggregate liability of either party shall not exceed the fees paid under this agreement in the preceding twelve (12) months."),
        ("Force Majeure", "Neither party shall be liable for failure to perform its obligations where such failure is caused by an event beyond its reasonable control, including natural disaster, war, epidemic or government action."),
        ("Governing Law", "This agreement shall be governed by the laws of India and the courts of Chennai shall have exclusive jurisdiction."),
    ],
    "Service": [
        ("Scope of Work", "The Service Provider shall perform the work described in the Statement of Work in accordance with the milestones and acceptance criteria set out therein."),
        ("Fees and Invoicing", "Fees shall be invoiced monthly in arrears. The Client shall pay each undisputed invoice within forty-five (45) days of receipt."),
        ("Acceptance", "Deliverables shall be deemed accepted if the Client does not notify the Service Provider of any material defect within fourteen (14) days of delivery."),
        ("Termination", "Either party may terminate a Statement of Work by giving thirty (30) days written notice. Termination shall not affect accrued rights or obligations."),
        ("Intellectual Property", "All intellectual property in deliverables created specifically for the Client shall vest in the Client upon full payment of the applicable fees."),
        ("Confidentiality", "Each party shall keep confidential all information disclosed by the other party in connection with this agreement, for a period of three (3) years after disclosure."),
        ("Warranties", "The Service Provider warrants that the services shall be performed with reasonable skill and care, and that deliverables shall conform in all material respects to the agreed specification."),
        ("Renewal", "This agreement shall renew automatically for successive periods of twelve (12) months unless either party gives at least sixty (60) days notice of non-renewal before the end of the then-current term."),
        ("Governing Law", "This agreement shall be governed by the laws of India and the courts of Hyderabad shall have exclusive jurisdiction."),
    ],
    "IP": [
        ("Assignment of Rights", "The Assignor hereby assigns to the Assignee all right, title and interest in the intellectual property described in Schedule A, throughout the world, for the full term of such rights."),
        ("Consideration", "In consideration of the assignment, the Assignee shall pay the consideration set out in Schedule B, payable in the instalments and on the dates specified therein."),
        ("Warranties", "The Assignor warrants that it is the sole owner of the intellectual property, that it has the right to assign it, and that the intellectual property does not infringe any third-party rights."),
        ("Moral Rights", "To the extent permitted by law, the Assignor waives all moral rights in the intellectual property assigned under this agreement."),
        ("Further Assurance", "The Assignor shall execute all documents and do all acts reasonably required to perfect the assignment and to record the Assignee as owner."),
        ("Confidentiality", "The terms of this agreement, including the consideration, shall be kept confidential by both parties, except as required by law or for the purpose of recording the assignment."),
        ("Governing Law", "This agreement shall be governed by the laws of India and the courts of New Delhi shall have exclusive jurisdiction."),
    ],
    "Procurement": [
        ("Goods and Delivery", "The Supplier shall deliver the goods described in the purchase order to the delivery address on the delivery date, in the quantities and to the specification stated in the order."),
        ("Price and Payment", "The price of the goods shall be as stated in the purchase order. Payment shall be made within sixty (60) days of delivery and receipt of a valid invoice."),
        ("Inspection and Rejection", "The Buyer may inspect the goods within ten (10) business days of delivery and may reject any goods that do not conform to the specification, whereupon the Supplier shall replace or refund them."),
        ("Termination", "The Buyer may cancel a purchase order by giving fourteen (14) days written notice, and shall pay for goods already delivered and for work in progress that cannot reasonably be cancelled."),
        ("Warranty", "The Supplier warrants that the goods shall be of satisfactory quality, fit for their intended purpose, and free from defects in materials and workmanship for twelve (12) months from delivery."),
        ("Force Majeure", "Neither party shall be liable for delay in delivery caused by circumstances beyond its reasonable control, provided it notifies the other party promptly and uses reasonable efforts to mitigate."),
        ("Governing Law", "This agreement shall be governed by the laws of India and the courts of Pune shall have exclusive jurisdiction."),
    ],
}

# Buried key clauses — one per document, placed ~75% through the text.
KEY_CLAUSES = {
    "Lease": ("Termination", "The Lessor may terminate this Lease with immediate effect if the rent remains unpaid for forty-five (45) consecutive days, or if the Lessee breaches any material term of this Lease and fails to remedy such breach within thirty (30) days of written notice. Upon such termination, the Lessee shall vacate the premises within fifteen (15) days and shall remain liable for all rent accrued up to the date of vacation."),
    "Employment": ("Termination", "The Employer may terminate this employment with immediate effect, without notice or payment in lieu of notice, if the Employee is found to have disclosed confidential information to a competitor, committed fraud, or been convicted of a criminal offence involving dishonesty. In all other cases of termination by the Employer, the Employee shall be entitled to the notice period specified in Clause 3."),
    "NDA": ("Term and Survival", "Notwithstanding any other provision, the obligations of confidentiality in respect of trade secrets disclosed under this agreement shall survive indefinitely, and shall not expire with the five (5) year period that applies to other Confidential Information."),
    "Vendor": ("Indemnification", "The Vendor shall indemnify and hold harmless the Client, its officers and employees, against all claims, losses and costs arising from any data breach caused by the Vendor's failure to maintain the security standards set out in Schedule D, up to three times the total fees paid in the preceding twelve (12) months."),
    "Service": ("Renewal", "If neither party gives notice of non-renewal, this agreement shall renew automatically for a further period of twelve (12) months on the same terms, except that the fees shall increase by seven percent (7%) on each renewal date."),
    "IP": ("Assignment of Rights", "The assignment under this agreement includes all future intellectual property created by the Assignor in the course of the collaboration described in Schedule C, whether or not such property is in existence at the date of this agreement."),
    "Procurement": ("Inspection and Rejection", "Goods that fail inspection on two consecutive deliveries shall entitle the Buyer to terminate the entire supply arrangement with immediate effect and to recover the cost of sourcing replacement goods from an alternative supplier."),
}

DOC_TYPES = list(CLAUSES.keys())
PARTIES = [("Sample Alpha Industries", "Sample Beta Enterprises"),
           ("Sample Northwind Traders", "Sample Southfield Labs"),
           ("Sample Meridian Group", "Sample Harborview Ltd"),
           ("Sample Crestwood Partners", "Sample Lakeshore Corp")]


def _para(text: str, style) -> Paragraph:
    return Paragraph(text.replace("&", "&amp;"), style)


def build_pdf(path: Path, title: str, doc_type: str, target_pages: int, rng: random.Random) -> dict:
    party_a, party_b = rng.choice(PARTIES)
    clauses = list(CLAUSES[doc_type])
    key_title, key_text = KEY_CLAUSES[doc_type]
    # Move the key clause to ~75% through the document so it is buried
    # mid-document, and use its real text (never the placeholder).
    clauses = [(t, key_text if t == key_title else c) for t, c in clauses
               if t != key_title]
    key_index = int(len(clauses) * 0.75)
    clauses.insert(key_index, (key_title, key_text))

    styles = {
        "title": ParagraphStyle("title", fontSize=20, leading=26, spaceAfter=12, fontName="Helvetica-Bold"),
        "h": ParagraphStyle("h", fontSize=13, leading=17, spaceBefore=14, spaceAfter=6, fontName="Helvetica-Bold"),
        "body": ParagraphStyle("body", fontSize=11, leading=15, spaceAfter=6, fontName="Helvetica"),
        "small": ParagraphStyle("small", fontSize=9, leading=12, fontName="Helvetica"),
    }

    def header_footer(canvas, doc):
        canvas.saveState()
        canvas.setFont("Helvetica-Bold", 8)
        canvas.drawString(20 * mm, 282 * mm, "SAMPLE — Dummy Data  |  LexTrace")
        canvas.setFont("Helvetica", 8)
        canvas.drawRightString(190 * mm, 282 * mm, doc_type)
        canvas.drawCentredString(105 * mm, 12 * mm, f"Page {doc.page}")
        canvas.restoreState()

    doc = SimpleDocTemplate(str(path), pagesize=A4,
                            leftMargin=20 * mm, rightMargin=20 * mm,
                            topMargin=22 * mm, bottomMargin=18 * mm,
                            title=title, author="LexTrace (sample data)")
    story = []
    story.append(_para(title, styles["title"]))
    story.append(_para("SAMPLE — Dummy Data. This is a fictitious agreement generated "
                       "for demonstration purposes only. It is not a real contract and "
                       "creates no legal rights or obligations.", styles["small"]))
    story.append(Spacer(1, 6 * mm))
    story.append(_para(f"This agreement is entered into between {party_a} (\"Party A\") "
                       f"and {party_b} (\"Party B\"), each a fictitious entity created "
                       f"for demonstration purposes.", styles["body"]))
    story.append(_para("WHEREAS Party A and Party B wish to record the terms on which "
                       "they will work together, IT IS AGREED as follows.", styles["body"]))

    # Distribute target words across clauses; key clause sits ~75% through.
    total_words = target_pages * WORDS_PER_PAGE
    per_clause = total_words // max(1, len(clauses))

    for idx, (ctitle, core) in enumerate(clauses):
        story.append(_para(f"CLAUSE {idx + 1} — {ctitle}", styles["h"]))
        story.append(_para(core, styles["body"]))
        # Filler to reach the clause's word budget.
        words_so_far = len(core.split())
        while words_so_far < per_clause:
            f = rng.choice(FILLER)
            story.append(_para(f, styles["body"]))
            words_so_far += len(f.split())

    doc.build(story, onFirstPage=header_footer, onLaterPages=header_footer)

    # Ground truth: find the actual page of the key clause text.
    import fitz
    key_page = None
    needle = " ".join(key_text.split()[:8])
    with fitz.open(path) as pdf:
        pages = len(pdf)
        for pno, page in enumerate(pdf, start=1):
            if needle in page.get_text():
                key_page = pno
                break
    return {"title": title, "doc_type": doc_type, "pages": pages,
            "key_clause": key_title, "key_phrase": needle, "key_page": key_page,
            "file": path.name}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--count", type=int, default=5)
    ap.add_argument("--out", type=Path, default=Path("samples"))
    ap.add_argument("--seed", type=int, default=20261211)
    args = ap.parse_args()
    rng = random.Random(args.seed)
    out: Path = args.out
    out.mkdir(parents=True, exist_ok=True)
    manifest = []
    for i in range(args.count):
        doc_type = DOC_TYPES[i % len(DOC_TYPES)]
        hero = (i % 10 == 0)  # every 10th doc is a hero
        if args.count <= 5:
            target = 110 if i == 0 else rng.choice([55, 60, 65])
        else:
            target = rng.randint(150, 200) if hero else rng.randint(50, 80)
        code = f"{doc_type[:3].upper()}-2026-{i + 1:03d}"
        title = f"{doc_type} Agreement — {code}"
        fname = f"{code.lower()}-{doc_type.lower()}.pdf"
        info = build_pdf(out / fname, title, doc_type, target, rng)
        manifest.append(info)
        print(f"{fname}: {info['pages']} pages, key clause '{info['key_clause']}' on p.{info['key_page']}")
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2))
    total = sum(m["pages"] for m in manifest)
    print(f"Done: {len(manifest)} PDFs, {total} pages total -> {out}")


if __name__ == "__main__":
    main()
