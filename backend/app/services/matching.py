import re
from dataclasses import dataclass
from enum import Enum
from typing import Optional


LEGAL_SUFFIXES = {
    "llc", "fz", "fz-llc", "fzllc", "fze", "fzc", "ltd", "limited", "inc",
    "incorporated", "corp", "corporation", "co", "company", "plc", "gmbh",
    "pvt", "private", "llp",
}


def normalize_company_name(name: str) -> str:
    """Normalize company name for deterministic matching (strip punctuation & legal suffixes)."""
    cleaned = re.sub(r"[^a-z0-9\s]", " ", name.lower()).strip()
    tokens = [t for t in cleaned.split() if t not in LEGAL_SUFFIXES]
    return " ".join(tokens)


@dataclass(frozen=True)
class CrmCompany:
    name: str
    email: Optional[str] = None
    domain: Optional[str] = None
    tax_number: Optional[str] = None


@dataclass(frozen=True)
class ZohoCustomerCandidate:
    contact_id: str
    contact_name: str
    email: Optional[str] = None
    website: Optional[str] = None
    tax_number: Optional[str] = None


class MatchStatus(str, Enum):
    MATCHED = "MATCHED"
    CREATE_NEW = "CREATE_NEW"
    AMBIGUOUS = "AMBIGUOUS"


@dataclass(frozen=True)
class CustomerMatchResult:
    status: MatchStatus
    matched_customer: Optional[ZohoCustomerCandidate] = None
    candidates: tuple[ZohoCustomerCandidate, ...] = ()
    reason: str = ""


def match_customer(
    crm_company: CrmCompany,
    zoho_customers: list[ZohoCustomerCandidate],
) -> CustomerMatchResult:
    """
    Match a CRM company to Zoho Books customers without ever guessing on ambiguity.

    Priority:
      1. Exact tax_number (TRN) match
      2. Exact email match
      3. Normalized company name match
      4. Partial containment check -> AMBIGUOUS for human decision
    """
    if crm_company.tax_number:
        trn = crm_company.tax_number.strip().lower()
        trn_matches = [
            c for c in zoho_customers
            if c.tax_number and c.tax_number.strip().lower() == trn
        ]
        if len(trn_matches) == 1:
            return CustomerMatchResult(MatchStatus.MATCHED, trn_matches[0], (trn_matches[0],), "Exact tax number match")
        if len(trn_matches) > 1:
            return CustomerMatchResult(MatchStatus.AMBIGUOUS, None, tuple(trn_matches), "Multiple Zoho customers share this tax number")

    if crm_company.email:
        email = crm_company.email.strip().lower()
        email_matches = [
            c for c in zoho_customers
            if c.email and c.email.strip().lower() == email
        ]
        if len(email_matches) == 1:
            return CustomerMatchResult(MatchStatus.MATCHED, email_matches[0], (email_matches[0],), "Exact email match")
        if len(email_matches) > 1:
            return CustomerMatchResult(MatchStatus.AMBIGUOUS, None, tuple(email_matches), "Multiple Zoho customers share this email")

    norm_target = normalize_company_name(crm_company.name)
    name_matches = [
        c for c in zoho_customers
        if normalize_company_name(c.contact_name) == norm_target and norm_target != ""
    ]
    if len(name_matches) == 1:
        return CustomerMatchResult(MatchStatus.MATCHED, name_matches[0], (name_matches[0],), "Normalized company name match")
    if len(name_matches) > 1:
        return CustomerMatchResult(MatchStatus.AMBIGUOUS, None, tuple(name_matches), "Multiple Zoho customers match normalized company name")

    if norm_target:
        partial_matches = [
            c for c in zoho_customers
            if (
                norm_target in normalize_company_name(c.contact_name)
                or normalize_company_name(c.contact_name) in norm_target
            )
            and normalize_company_name(c.contact_name) != ""
        ]
        if partial_matches:
            return CustomerMatchResult(
                MatchStatus.AMBIGUOUS,
                None,
                tuple(partial_matches),
                "Potential partial name match found; human confirmation required",
            )

    return CustomerMatchResult(MatchStatus.CREATE_NEW, None, (), "No matching customer found")


@dataclass(frozen=True)
class CrmLineItem:
    product_id: str
    sku: Optional[str]
    name: str
    quantity: int
    unit_price: str


@dataclass(frozen=True)
class ZohoItem:
    item_id: str
    sku: Optional[str]
    name: str


@dataclass(frozen=True)
class ItemMappingResult:
    mapped: dict[str, ZohoItem]
    unmapped: list[CrmLineItem]
    ambiguous: list[tuple[CrmLineItem, list[ZohoItem]]]


def map_deal_items(
    crm_items: list[CrmLineItem],
    zoho_items: list[ZohoItem],
    explicit_mappings: Optional[dict[str, str]] = None,
) -> ItemMappingResult:
    """
    Strictly map CRM line items to Zoho Books items. Never guess.
    Priority:
      1. Explicit mapping table (crm_product_id -> zoho_item_id)
      2. Exact SKU match (case-insensitive)
      3. Exact item name match (case-insensitive, only if unique)
    """
    explicit = explicit_mappings or {}
    zoho_by_id = {z.item_id: z for z in zoho_items}

    mapped: dict[str, ZohoItem] = {}
    unmapped: list[CrmLineItem] = []
    ambiguous: list[tuple[CrmLineItem, list[ZohoItem]]] = []

    for item in crm_items:
        if item.product_id in explicit and explicit[item.product_id] in zoho_by_id:
            mapped[item.product_id] = zoho_by_id[explicit[item.product_id]]
            continue

        if item.sku:
            sku_norm = item.sku.strip().lower()
            sku_hits = [z for z in zoho_items if z.sku and z.sku.strip().lower() == sku_norm]
            if len(sku_hits) == 1:
                mapped[item.product_id] = sku_hits[0]
                continue
            if len(sku_hits) > 1:
                ambiguous.append((item, sku_hits))
                continue

        name_norm = item.name.strip().lower()
        name_hits = [z for z in zoho_items if z.name.strip().lower() == name_norm]
        if len(name_hits) == 1:
            mapped[item.product_id] = name_hits[0]
            continue
        if len(name_hits) > 1:
            ambiguous.append((item, name_hits))
            continue

        unmapped.append(item)

    return ItemMappingResult(mapped=mapped, unmapped=unmapped, ambiguous=ambiguous)