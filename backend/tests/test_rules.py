from app.rules import validators as v
from app.rules.normalize import compare_addresses, compare_names


def make_gstin(state: str, pan: str, entity: str = "1") -> str:
    base = f"{state}{pan}{entity}Z"
    return base + v.gstin_checksum_char(base)


def test_gstin_checksum_roundtrip():
    g = make_gstin("29", "AAZCN4821K")
    assert v.validate_gstin(g)[0]
    # change one character -> checksum must fail
    bad = g[:5] + ("9" if g[5] != "9" else "8") + g[6:]
    ok, msg = v.validate_gstin(bad)
    assert not ok


def test_gstin_rejects_unknown_state_and_bad_length():
    assert not v.validate_gstin("99AAZCN4821K1Z5")[0]
    assert not v.validate_gstin("29AAZCN4821K1Z")[0]
    assert "missing" in v.validate_gstin("")[1]


def test_pan_requires_company_type():
    assert v.validate_pan("AAZCN4821K")[0]
    ok, msg = v.validate_pan("AAZPN4821K")  # P = individual
    assert not ok and "company" in msg


def test_ifsc_cin_account_pin():
    assert v.validate_ifsc("MRDN0004417")[0]
    assert not v.validate_ifsc("MRDN1004417")[0]
    assert v.validate_cin("U72900KA2019PTC123456")[0]
    assert not v.validate_cin("U72900KA2019PT123456")[0]
    assert v.validate_account_number("0000 4417 2093 51")[0]
    assert not v.validate_account_number("12345")[0]
    assert v.validate_pin("560034")[0] and not v.validate_pin("060034")[0]


def test_phone_and_email():
    assert v.validate_phone("+91 98450 12345")[0]
    assert v.validate_phone("080-41234567")[0]
    assert not v.validate_phone("12345")[0]
    assert v.validate_email("ap@northwind.example")[0]
    assert not v.validate_email("ap@northwind")[0]


def test_masking():
    assert v.mask_field("account_number", "000044172093") == "••••••••2093"
    assert v.mask_field("gstin", "29AAZCN4821K1Z5").startswith("29") and v.mask_field("gstin", "29AAZCN4821K1Z5").endswith("K1Z5")
    assert v.mask_field("legal_name", "Acme") == "Acme"


def test_name_matching_normalises_suffixes():
    r = compare_names("Northwind Analytics Private Limited", "NORTHWIND ANALYTICS PVT. LTD.")
    assert r.verdict == "MATCH"
    r = compare_names("M/s Northwind Analytics Pvt Ltd", "Northwind Analytics")
    assert r.verdict == "MATCH" and r.score < 1


def test_name_matching_is_conservative():
    assert compare_names("Northwind Analytics Pvt Ltd", "Northwnd Analytics Pvt Ltd").verdict == "SIMILAR"
    assert compare_names("Northwind Analytics Pvt Ltd", "Northwind Analytics LLP").verdict == "SIMILAR"
    r = compare_names("Saffron Freight Solutions Private Limited", "Harbourline Traders")
    assert r.verdict == "DIFFERENT"
    assert compare_names("", "x").verdict == "MISSING"


def test_address_matching():
    a = "No. 14, 2nd Floor, Lakeview Road, Koramangala, Bengaluru, Karnataka 560034"
    b = "14 2nd Flr Lakeview Rd Koramangala Bengaluru Karnataka - 560034"
    assert compare_addresses(a, b).verdict == "MATCH"
    assert compare_addresses(a, a.replace("560034", "560001")).verdict == "DIFFERENT"
