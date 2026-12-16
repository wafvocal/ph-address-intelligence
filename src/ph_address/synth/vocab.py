"""Fictional vocabulary. Nothing here is a real customer, business or person.

Street and building names are generic Filipino street-naming themes (trees, flowers, virtues,
national heroes) that repeat across thousands of real towns, so they identify no place.
"""

from __future__ import annotations

TREES_FLOWERS = [
    "NARRA",
    "MOLAVE",
    "ACACIA",
    "MAHOGANY",
    "KAMAGONG",
    "YAKAL",
    "DAO",
    "SAMPAGUITA",
    "ILANG-ILANG",
    "ROSAL",
    "GUMAMELA",
    "CAMIA",
    "DAMA DE NOCHE",
    "WALING-WALING",
    "ORCHID",
    "BOUGAINVILLEA",
    "MANGGA",
    "SANTOL",
    "CHICO",
    "KASOY",
]
HEROES = [
    "MABINI",
    "RIZAL",
    "BONIFACIO",
    "LUNA",
    "AGUINALDO",
    "BURGOS",
    "DEL PILAR",
    "JACINTO",
    "SILANG",
    "MAGSAYSAY",
    "QUEZON",
    "OSMENA",
    "ROXAS",
    "LAUREL",
    "TANDANG SORA",
    "LAPU-LAPU",
]
VIRTUES = [
    "HAPPINESS",
    "LIBERTY",
    "UNITY",
    "VICTORY",
    "PROGRESS",
    "HARMONY",
    "PEACE",
    "FAITH",
    "HOPE",
    "CHARITY",
    "EVERGREEN",
    "SUNRISE",
    "GOLDEN",
    "EMERALD",
    "PEARL",
    "DIAMOND",
]
STREET_NAMES = TREES_FLOWERS + HEROES + VIRTUES

# (as written variants, canonical type)
STREET_TYPES = [
    (["ST.", "ST", "STREET"], "Street"),
    (["AVE.", "AVE", "AVENUE"], "Avenue"),
    (["RD.", "RD", "ROAD"], "Road"),
    (["DRIVE", "DR."], "Drive"),
    (["EXT.", "EXTENSION"], "Extension"),
    (["HIGHWAY", "HWY.", "HI-WAY"], "Highway"),
]
BUILDING_TYPES = [
    (["BLDG.", "BLDG", "BUILDING"], "Building"),
    (["TOWER", "TWR."], "Tower"),
    (["PLAZA"], "Plaza"),
    (["CONDOMINIUM", "CONDO"], "Condominium"),
    (["ARCADE"], "Arcade"),
    (["CENTER", "CTR."], "Center"),
]
SUBDIVISION_TYPES = [
    (["SUBD.", "SUBDIVISION", "SUBD"], "Subdivision"),
    (["VILLAGE", "VILL."], "Village"),
    (["HOMES"], "Homes"),
    (["HEIGHTS", "HTS."], "Heights"),
    (["ESTATE"], "Estate"),
]
ESTABLISHMENT_TYPES = ["STORE", "HARDWARE", "TRADING", "ENTERPRISES", "BAKERY", "PHARMACY"]
ESTABLISHMENT_NAMES = ["JJC", "RBM", "TRIPLE A", "LUCKY", "NEW ERA", "GOLDEN STAR", "SAN ROQUE"]

UNIT_FORMS = ["UNIT {n}", "UNIT #{n}", "#{n}", "RM {n}", "U-{n}", "STALL {n}", "DOOR {n}"]
FLOOR_FORMS = ["{n}/F", "{n}F", "{o} FLOOR", "{o} FLR.", "LEVEL {n}", "G/F", "GROUND FLOOR"]
BLOCK_LOT_FORMS = [
    "BLK {b} LOT {lot}",
    "B{b} L{lot}",
    "BLK. {b} LT. {lot}",
    "BLOCK {b} LOT {lot}",
    "B-{b} L-{lot}",
]
PHASE_FORMS = ["PHASE {n}", "PH-{n}", "PH {n}"]
PUROK_FORMS = ["PUROK {n}", "PRK {n}", "PRK-{n}", "PUROK-{n}", "ZONE {n}"]
SITIO_FORMS = ["SITIO {name}", "SITIO {name}"]
LANDMARKS = [
    "NEAR BRGY HALL",
    "BESIDE PUBLIC MARKET",
    "IN FRONT OF ELEMENTARY SCHOOL",
    "NEAR CHAPEL",
    "BEHIND MUNICIPAL HALL",
    "ACROSS BASKETBALL COURT",
    "LANDMARK: WATER TANK",
]
BARANGAY_LABELS = ["BRGY.", "BRGY", "BGY.", "BARANGAY", "BRGY"]
NCR_FORMS = ["METRO MANILA", "METRO MANILA", "NCR", "M.M."]
COUNTRY_FORMS = ["PHILIPPINES", "PHILIPPINES", "PHILS.", "PH"]
NULL_FILLERS = ["N/A", "NA", "-", "NONE", ".", ""]
# short forms everyone reads as one city, by PSGC name
TOWN_SHORT_FORMS = {
    "Quezon City": ["QC", "Q.C."],
    "City of General Santos": ["GENSAN", "GEN. SANTOS"],
    "City of Cagayan De Oro": ["CDO"],
    "City of San Jose Del Monte": ["SJDM"],
}
# how a previous address gets left in the same cell; the label tells the reader it's old
OLD_ADDRESS_FORMS = ["(OLD ADDRESS: {a})", "/ PREV: {a}", "FORMERLY {a}", "(OLD: {a})"]
# whole entries that say nothing about the place
PLACEHOLDERS = [
    "N/A",
    "NONE",
    "-",
    ".",
    "TBA",
    "TO FOLLOW",
    "SAME AS ABOVE",
    "SAME AS BILLING ADDRESS",
    "NO ADDRESS",
]
# labels a form template puts before each part
FORM_LABELS = {
    "barangay": ["BRGY:", "BARANGAY:"],
    "town": ["CITY/MUN:", "MUNICIPALITY:", "CITY:"],
    "province": ["PROVINCE:", "PROV:"],
    "zip": ["ZIP:", "ZIP CODE:"],
}
FEASIBILITY_NOTES = ["RECOMMENDED FOR SURVEY", "FOR SITE SURVEY", "SERVICEABLE - CHECK PLAN"]
CONTACT_NAMES = ["JUAN DELA CRUZ", "MARIA CLARA", "PEDRO PENDUKO", "ANA REYES"]

ROMAN = {"I": 1, "II": 2, "III": 3, "IV": 4, "V": 5, "VI": 6, "VII": 7, "VIII": 8, "IX": 9}
ORDINALS = {1: "1ST", 2: "2ND", 3: "3RD"}
