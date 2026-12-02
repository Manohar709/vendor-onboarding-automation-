"""Synthetic 'existing vendors' — the internal vendor master used for duplicate detection.

Fictional companies; identifiers are format-valid but synthetic.
"""
from app.demo.scenarios import gstin


def _v(code, name, state, pan, acct, ifsc, city, onboarded):
    return {"vendor_code": code, "legal_name": name, "gstin": gstin(state, pan), "pan": pan,
            "bank_account": acct, "bank_ifsc": ifsc, "city": city, "status": "ACTIVE", "onboarded_on": onboarded}


SEED_VENDORS = [
    _v("V-1001", "Cobalt Cloud Services Private Limited", "29", "AABCC1204F", "50200010040311", "DEMO0004401", "Bengaluru", "2023-04-11"),
    _v("V-1002", "Greenline Logistics Private Limited", "27", "AACCG3381L", "091220004418", "KDBX0000912", "Pune", "2023-06-02"),
    _v("V-1003", "Indus Packaging Private Limited", "24", "AADCI7740R", "047730001266", "KDBX0000477", "Ahmedabad", "2023-09-19"),
    _v("V-1004", "Monsoon Catering Services Private Limited", "33", "AAECM2219B", "50200022500913", "DEMO0002250", "Chennai", "2024-01-08"),
    _v("V-1005", "Redwood Security Solutions Private Limited", "07", "AAFCR5530N", "50200018300129", "DEMO0001830", "New Delhi", "2024-03-27"),
    _v("V-1006", "Tidewater Engineering Private Limited", "36", "AAGCT8812K", "50200036001174", "DEMO0003600", "Hyderabad", "2024-07-15"),
    # Its bank account is reused by the 'shared-bank-account' demo scenario:
    _v("V-1007", "Vantage Print Solutions Private Limited", "07", "AAHCV4407E", "50200018300457", "DEMO0001830", "New Delhi", "2024-11-02"),
    _v("V-1008", "Ember Office Furniture Private Limited", "29", "AAJCE6625G", "50200044170882", "DEMO0004417", "Bengaluru", "2025-02-20"),
    _v("V-1009", "Lumen Facility Management Private Limited", "27", "AAKCL9034P", "091220006620", "KDBX0000912", "Mumbai", "2025-05-30"),
    _v("V-1010", "Quarry Stone Interiors Private Limited", "33", "AALCQ1150S", "50200022501740", "DEMO0002250", "Chennai", "2025-08-14"),
]
