"""Known AwoX/EGLO products.

Table taken from fsaris/EspHome-AwoX-BLE-mesh-hub.
"""

from __future__ import annotations

from enum import StrEnum
from typing import NamedTuple


class Kind(StrEnum):
    """What a product can do."""

    RGB = "rgb"
    WHITE_TEMP = "white_temp"
    DIM = "dim"
    PLUG = "plug"


class Product(NamedTuple):
    """Description of a product."""

    kind: Kind
    name: str
    model: str
    manufacturer: str


# The newer lamps with Bluetooth and Zigbee advertise 0x20 as high byte and reuse
# numbers of the older products. Types match what the same lamps report over Zigbee.
ZIGBEE_COMBO = 0x20

_COMBO_PRODUCTS: dict[int, Product] = {
    0x96: Product(Kind.RGB, "EGLO RGB+TW", "EGLO-RGB-TW", "EGLO"),
    0x97: Product(Kind.WHITE_TEMP, "EGLO Tunable White", "EGLO-TW", "EGLO"),
    0xB0: Product(Kind.RGB, "EGLO RGB+TW", "EGLO-RGB-TW", "EGLO"),
}

_PRODUCTS: dict[int, Product] = {
    0x13: Product(Kind.RGB, "SmartLIGHT Color Mesh 9", "SMLm_C9", "AwoX"),
    0x14: Product(Kind.WHITE_TEMP, "SmartLIGHT White Mesh 13W", "SMLm_W13", "AwoX"),
    0x15: Product(Kind.RGB, "SmartLIGHT Color Mesh 13W", "SMLm_C13", "AwoX"),
    0x16: Product(Kind.WHITE_TEMP, "SmartLIGHT White Mesh 15W", "SMLm_W15", "AwoX"),
    0x17: Product(Kind.RGB, "SmartLIGHT Color Mesh 15W", "SMLm_C15", "AwoX"),
    0x21: Product(Kind.WHITE_TEMP, "SmartLIGHT White Mesh 9W", "SSMLm_w9", "AwoX"),
    0x22: Product(Kind.RGB, "SmartLIGHT Color Mesh 9W", "SSMLm_c9", "AwoX"),
    0x23: Product(Kind.RGB, "EGLOBulb A60 9W", "ESMLm_c9", "EGLO"),
    0x24: Product(Kind.RGB, "Keria SmartLIGHT Color Mesh 9W", "KSMLm_c9", "KERIA"),
    0x25: Product(Kind.RGB, "EGLOPanel 30X30", "EPanel_300", "EGLO"),
    0x26: Product(Kind.RGB, "EGLOPanel 60X60", "EPanel_600", "EGLO"),
    0x27: Product(Kind.RGB, "EGLO Ceiling DOWNLIGHT", "EMod_Ceil", "EGLO"),
    0x29: Product(Kind.RGB, "EGLOBulb G95 13W", "ESMLm_c13g", "EGLO"),
    0x2A: Product(
        Kind.RGB, "Keria SmartLIGHT Color Mesh 13W Globe", "KSMLm_c13g", "KERIA"
    ),
    0x2B: Product(Kind.RGB, "SmartLIGHT Color Mesh 13W Globe", "SMLm_c13g", "AwoX"),
    0x30: Product(Kind.RGB, "EGLOPanel 30X120", "EPanel_120", "EGLO"),
    0x32: Product(Kind.RGB, "Spot 120", "EGLOSpot 120/w", "EGLO"),
    0x33: Product(Kind.RGB, "Spot 170", "EGLOSpot 170/w", "EGLO"),
    0x34: Product(Kind.RGB, "Spot 225", "EGLOSpot 225/w", "EGLO"),
    0x35: Product(Kind.RGB, "Giron-C 17W", "EGLO 32589", "EGLO"),
    0x36: Product(Kind.RGB, "EGLO Ceiling GIRON 30", "ECeil_g38", "EGLO"),
    0x37: Product(Kind.RGB, "SmartLIGHT Color Mesh 5W GU10", "SMLm_c5_GU10", "AwoX"),
    0x38: Product(Kind.RGB, "SmartLIGHT Color Mesh 5W E14", "SMLm_c5_E14", "AwoX"),
    0x3A: Product(
        Kind.RGB, "Keria SmartLIGHT Color Mesh 5W GU10", "KSMLm_c5_GU10", "KERIA"
    ),
    0x3B: Product(
        Kind.RGB, "Keria SmartLIGHT Color Mesh 5W E14", "KSMLm_c5_E14", "KERIA"
    ),
    0x3C: Product(Kind.RGB, "SmartLIGHT Color Mesh 5W GU10", "ESMLm_c5_GU10", "EGLO"),
    0x3D: Product(Kind.RGB, "SmartLIGHT Color Mesh 5W E14", "ESMLm_c5_E14", "EGLO"),
    0x3F: Product(Kind.RGB, "EGLO Surface round", "EFueva_225r", "EGLO"),
    0x40: Product(Kind.RGB, "EGLO Surface square", "EFueva_225s", "EGLO"),
    0x41: Product(Kind.RGB, "EGLO Surface round", "EFueva_300r", "EGLO"),
    0x42: Product(Kind.RGB, "EGLO Surface square", "EFueva_300s", "EGLO"),
    0x43: Product(Kind.RGB, "SmartLIGHT Color Mesh 9W", "SMLm_c9s", "AwoX"),
    0x44: Product(Kind.RGB, "SmartLIGHT Color Mesh 13W", "SMLm_c13gs", "AwoX"),
    0x45: Product(Kind.RGB, "EGLOBulb A60 9W", "ESMLm_c9s", "EGLO"),
    0x46: Product(Kind.RGB, "EGLOBulb G95 13W", "ESMLm_c13gs", "EGLO"),
    0x47: Product(Kind.RGB, "Keria SmartLIGHT Color Mesh 9W", "KSMLm_c9s", "KERIA"),
    0x48: Product(
        Kind.RGB, "Keria SmartLIGHT Color Mesh 13W Glob", "KSMLm_c13gs", "KERIA"
    ),
    0x49: Product(Kind.DIM, "EGLOBulb A60 Warm", "ESMLm_w9w", "EGLO"),
    0x4A: Product(Kind.DIM, "EGLOBulb A60 Neutral", "ESMLm_w9n", "EGLO"),
    0x4B: Product(Kind.RGB, "EGLO Ceiling", "ECeiling_30", "EGLO"),
    0x4C: Product(Kind.RGB, "EGLO Pendant", "EPendant_30", "EGLO"),
    0x4D: Product(Kind.RGB, "EGLO Pendant", "EPendant_20", "EGLO"),
    0x4E: Product(Kind.RGB, "EGLO Stripled 3m", "EStrip_3m", "EGLO"),
    0x4F: Product(Kind.RGB, "EGLO Stripled 5m", "EStrip_5m", "EGLO"),
    0x50: Product(Kind.DIM, "Outdoor", "EOutdoor_w14w", "EGLO"),
    0x51: Product(Kind.RGB, "EGLOSpot", "ETriSpot_85", "EGLO"),
    0x53: Product(Kind.RGB, "SmartLIGHT Color Mesh 9W", "SMLm_c9i", "AwoX"),
    0x54: Product(Kind.RGB, "EGLOBulb A60 9W", "ESMLm_c9i", "EGLO"),
    0x55: Product(Kind.RGB, "Keria SmartLIGHT Color Mesh 9W", "KSMLm_c9i", "KERIA"),
    0x56: Product(Kind.RGB, "EGLOPanel 62X62", "EPanel_620", "EGLO"),
    0x57: Product(Kind.RGB, "EGLOPanel 45X45", "EPanel_450", "EGLO"),
    0x59: Product(Kind.RGB, "SmartLIGHT Color Mesh 13W Globe", "SMLm_c13gi", "AwoX"),
    0x5A: Product(Kind.RGB, "EGLOBulb G95 13W", "ESMLm_c13gi", "EGLO"),
    0x5B: Product(
        Kind.RGB, "Keria SmartLIGHT Color Mesh 13W Globe", "KSMLm_c13gi", "KERIA"
    ),
    0x5C: Product(Kind.RGB, "SmartLIGHT Color Mesh 9W", "SSMLm_c9i", "AwoX"),
    0x62: Product(Kind.PLUG, "EGLO PLUG", "ESMP-Bm10-FR", "EGLO"),
    0x63: Product(Kind.PLUG, "EGLO PLUG", "ESMP-Bm10-GE", "EGLO"),
    0x64: Product(Kind.WHITE_TEMP, "SmartLIGHT White Mesh 9W", "SMLm_w9", "AwoX"),
    0x65: Product(Kind.WHITE_TEMP, "SmartLIGHT White Mesh 9W", "ESMLm_w9", "EGLO"),
    0x67: Product(Kind.PLUG, "EGLO PLUG PLUS", "SMPWBm10FR", "EGLO"),
    0x68: Product(Kind.PLUG, "EGLO PLUG PLUS", "SMPWBm10GE", "EGLO"),
    0x69: Product(Kind.RGB, "Ceiling GIRON 60", "ECeil_g60", "EGLO"),
    0x6A: Product(Kind.WHITE_TEMP, "SmartLIGHT Bulb A60 Warm", "SMLm_w9w", "AwoX"),
    0x6F: Product(Kind.WHITE_TEMP, "EGLOBulb Filament G80", "ESMLFm-w6-G80", "EGLO"),
    0x71: Product(Kind.WHITE_TEMP, "EGLOBulb Filament ST64", "ESMLFm-w6-ST64", "EGLO"),
    0x75: Product(Kind.WHITE_TEMP, "EGLOBulb Filament G95", "ESMLFm-w6-G95", "EGLO"),
    0x77: Product(Kind.RGB, "EGLO Spot", "ESpot_c5", "EGLO"),
    0x78: Product(Kind.RGB, "EGLO Fraioli", "EFraioli_c17", "EGLO"),
    0x79: Product(Kind.RGB, "EGLO Frattina", "EFrattina_c18", "EGLO"),
    0x7A: Product(Kind.RGB, "EGLO Frattina", "EFrattina_c27", "EGLO"),
    0x7B: Product(Kind.RGB, "EGLOPanel 30 Round", "EPanel_r300", "EGLO"),
    0x7C: Product(Kind.RGB, "EGLOPanel 45 Round", "EPanel_r450", "EGLO"),
    0x7D: Product(Kind.RGB, "EGLOPanel 60 Round", "EPanel_r600", "EGLO"),
    0x7E: Product(Kind.RGB, "EGLOPanel 10X120", "EPanel_120_10", "EGLO"),
    0x80: Product(Kind.WHITE_TEMP, "EPanel white round", "EPanel_w_round", "EGLO"),
    0x81: Product(Kind.WHITE_TEMP, "EPanel white square", "EPanel_w_square", "EGLO"),
    0x82: Product(Kind.WHITE_TEMP, "EPanel white rectangle", "EPanel_w_rect", "EGLO"),
    0x83: Product(Kind.WHITE_TEMP, "ECeiling white round", "ECeiling-w", "EGLO"),
    0x84: Product(Kind.PLUG, "EGLO PLUG PLUS", "SMPWBm10FRa", "EGLO"),
    0x85: Product(Kind.PLUG, "EGLO PLUG PLUS", "SMPWBm10GEa", "EGLO"),
    0x87: Product(Kind.WHITE_TEMP, "EGLO Tunable White", "EDoubleWhite", "EGLO"),
    0x88: Product(Kind.RGB, "EGLO Ceiling GIRON 80", "ECeil_g80", "EGLO"),
    0x89: Product(Kind.WHITE_TEMP, "Outdoor Marchesa-C", "EMarchesa_C", "EGLO"),
    0x8A: Product(Kind.WHITE_TEMP, "Outdoor Francari-C", "EFrancari_C", "EGLO"),
    0x8B: Product(Kind.PLUG, "EGLO PLUG", "ESMP-Bm10-AUS", "EGLO"),
    0x8C: Product(Kind.PLUG, "EGLO PLUG", "ESMP-Bm10-UK", "EGLO"),
    0x8D: Product(Kind.PLUG, "EGLO PLUG", "ESMP-Bm10-CH", "EGLO"),
    0x8F: Product(Kind.PLUG, "EGLO PLUG PLUS", "SMPWBm10UK", "EGLO"),
    0x90: Product(Kind.PLUG, "EGLO PLUG PLUS", "SMPWBm10CH", "EGLO"),
    0x92: Product(Kind.RGB, "EPanel square", "EPanel_36W_square", "EGLO"),
    0x94: Product(Kind.DIM, "EGLOBulb Filament ST64", "ESMLFm-w6w-ST64", "EGLO"),
    0x95: Product(Kind.DIM, "EGLOBulb Filament G95", "ESMLFm-w6w-G95", "EGLO"),
    0x96: Product(Kind.RGB, "EGLO RGB+TW", "EGLO-RGB-TW", "EGLO"),
    0x97: Product(Kind.PLUG, "EGLO PLUG PLUS", "SMPWBm10AUS", "EGLO"),
    0x99: Product(Kind.RGB, "EGLO RGB+TW", "EGLO-RGB-TW", "EGLO"),
    0x9A: Product(Kind.WHITE_TEMP, "EGLO Tunable White", "JBT_Gen_CCT_1", "EGLO"),
    0x9B: Product(Kind.DIM, "EGLO Tunable White", "JBT_Gen_Dim_1", "EGLO"),
    0x9C: Product(Kind.PLUG, "EGLO PLUG PLUS", "SMPWBm10FRb", "EGLO"),
    0x9D: Product(Kind.PLUG, "EGLO PLUG PLUS", "SMPWBm10GEb", "EGLO"),
    0x9E: Product(Kind.PLUG, "EGLO PLUG PLUS", "SMPWBm10AUSb", "EGLO"),
    0x9F: Product(Kind.PLUG, "EGLO PLUG PLUS", "SMPWBm10UKb", "EGLO"),
    0xA0: Product(Kind.PLUG, "EGLO PLUG PLUS", "SMPWBm10CHb", "EGLO"),
    0xA1: Product(Kind.RGB, "EGLOLed Relax", "ELedRelax", "EGLO"),
    0xA2: Product(Kind.RGB, "EGLOLed Stripe", "ELedStripe", "EGLO"),
    0xA3: Product(Kind.RGB, "EGLOLed Plus", "ELedPlus", "EGLO"),
    0xA4: Product(Kind.WHITE_TEMP, "EGLOLed Plus TW", "ELedPlus-TW", "EGLO"),
    0xA5: Product(Kind.DIM, "EGLOLed Plus Dimmable", "ELedPlus-Dimm", "EGLO"),
    0xA6: Product(Kind.WHITE_TEMP, "EGLOBulb", "ESMLFm-w6-TW", "EGLO"),
    0xA7: Product(Kind.DIM, "EGLOBulb", "ESMLFm-w6-Dimm", "EGLO"),
    0xA8: Product(Kind.RGB, "ECeiling square", "ECeiling-24W-square", "EGLO"),
    0xA9: Product(Kind.RGB, "EGLO RGB+TW", "EGLO-RGB-TW-IPSU", "EGLO"),
    0xAA: Product(Kind.WHITE_TEMP, "EGLO Tunable White", "EGLO-TW-IPSU", "EGLO"),
    0xAC: Product(Kind.RGB, "EGLO frameless", "EPanel-Frameless", "EGLO"),
    0xAD: Product(Kind.WHITE_TEMP, "EGLO Tunable White", "EDoubleWhite-ipsu", "EGLO"),
}


def get_product(code: int) -> Product:
    """Return the product of a 16 bit code, unknown ones are treated as RGB lamps."""
    product = None
    if code >> 8 == ZIGBEE_COMBO:
        product = _COMBO_PRODUCTS.get(code & 0xFF)
    return (
        product
        or _PRODUCTS.get(code & 0xFF)
        or Product(Kind.RGB, "AwoX Mesh", f"0x{code:04X}", "AwoX")
    )
