from app.services.matching import (
    CrmCompany,
    CrmLineItem,
    MatchStatus,
    ZohoCustomerCandidate,
    ZohoItem,
    map_deal_items,
    match_customer,
)


def test_customer_match_exact_tax_number():
    zoho = [
        ZohoCustomerCandidate("z1", "Desert Tech LLC", tax_number="100200300"),
        ZohoCustomerCandidate("z2", "Oasis Corp", tax_number="999888777"),
    ]
    res = match_customer(CrmCompany(name="Desert Technology", tax_number="100200300"), zoho)
    assert res.status == MatchStatus.MATCHED
    assert res.matched_customer is not None
    assert res.matched_customer.contact_id == "z1"


def test_customer_match_normalized_name():
    zoho = [ZohoCustomerCandidate("z1", "Al Noor Trading FZE")]
    res = match_customer(CrmCompany(name="Al Noor Trading LLC"), zoho)
    assert res.status == MatchStatus.MATCHED
    assert res.matched_customer is not None
    assert res.matched_customer.contact_id == "z1"


def test_customer_match_ambiguous_requires_human():
    zoho = [
        ZohoCustomerCandidate("z1", "Apex Solutions LLC"),
        ZohoCustomerCandidate("z2", "Apex Solutions FZ-LLC"),
    ]
    res = match_customer(CrmCompany(name="Apex Solutions"), zoho)
    assert res.status == MatchStatus.AMBIGUOUS
    assert res.matched_customer is None
    assert len(res.candidates) == 2


def test_customer_match_none_creates_new():
    zoho = [ZohoCustomerCandidate("z1", "Different Company LLC")]
    res = match_customer(CrmCompany(name="Brand New Venture LLC"), zoho)
    assert res.status == MatchStatus.CREATE_NEW
    assert res.matched_customer is None


def test_item_mapping_never_guesses():
    zoho_items = [
        ZohoItem("zi-1", "SKU-100", "Enterprise Implementation"),
        ZohoItem("zi-2", "SKU-200", "Annual Support"),
    ]
    crm_items = [
        CrmLineItem("p1", "SKU-100", "Implementation", 1, "80000.00"),
        CrmLineItem("p2", None, "Annual Support", 1, "20000.00"),
        CrmLineItem("p3", "UNKNOWN", "Enterprise Impl", 1, "20000.00"),
    ]
    res = map_deal_items(crm_items, zoho_items)
    assert res.mapped["p1"].item_id == "zi-1"
    assert res.mapped["p2"].item_id == "zi-2"
    assert len(res.unmapped) == 1
    assert res.unmapped[0].product_id == "p3"