"""What a hardware component's own name says (ADR-201): "SFHCS_M6x1.0x16_A2-70_SS" is the number, "Hex-Drive Flat Head
Screw, M6x1.0x16" what it is and "A2-70 SS" its material. Such a name is always type, size, material. Only words that are
in the name are used: a name that does not start with a type code below gives nothing, and no maker's number is ever read
from one. Type names are SR Fastener's (McMaster-Carr's). Plain Python.
"""
import re

from sheet2d.meshparts import NOT_HARDWARE_RE

TYPES = {
    'SHCS': 'Socket Head Screw', 'SSH': 'Socket Head Screw', 'SFHCS': 'Hex-Drive Flat Head Screw',
    'FHCS': 'Hex-Drive Flat Head Screw', 'SFH': 'Hex-Drive Flat Head Screw', 'BHCS': 'Button Head Hex-Drive Screw',
    'SBH': 'Button Head Hex-Drive Screw', 'SLH': 'Low-Profile Socket Head Screw', 'HHB': 'Hex Head Bolt',
    'NHX': 'Hex Nut', 'NTH': 'Thin-Profile Hex Nut', 'NNL': 'Nylon-Insert Locknut', 'NTN': 'Thin-Profile Nylon-Insert Locknut',
    'NHR': 'Regular Hex Nut', 'NFL': 'Flange Nut', 'WSL': 'Split Lock Washer', 'WGP': 'General Purpose Washer',
    'WOV': 'Oversized Washer', 'ORING': 'O-Ring', 'HCLAMP': 'Hose Clamp',
}
CODE = re.compile(r'^(%s)[ _-]+(?=\S)' % '|'.join(sorted(TYPES, key=len, reverse=True)), re.I)
# The first word of the material: a stainless or strength grade, a plain metal, a finish or a rubber.
MATERIAL = re.compile(r'^(?:A[1-5](?:-\d{2,3})?|\d{2}-8|(?:303|304|316|410|416)L?(?:SS)?|SS(?:-BO)?|(?:8|10|12)\.\d|CL\d+(?:\.\d)?|'
                      r'GR\.?\d|ALLOY.*|STEEL|STAINLESS|STL|ZN|ZINC|BRASS|NYLON|TITANIUM|'
                      r'(?:FKM|NBR|HNBR|EPDM|FFKM|PTFE|VMQ|VITON|BUNA|SILICONE)-?[NM]?\d*)$', re.I)

# The numbers SR Fastener writes (SRFastener/fastener_core.part_number), by shape, as handbuilt-cad's DRAWING-RULES 104 checks
# them: SSH-M3-0.5 x 12 ZN, NHX-M5-0.8 18-8 SS, WGP-M5 x 10 18-8 SS, FHS-M5-12 (PEM).
_FINISH = r'(?:18-8 SS(?:-BO)?|ALLOY-BO|STL|ZN|GR8|CL10\.9|CL10)'
_THREAD = r'(?:M\d+(?:\.\d+)?-\d+(?:\.\d+)?|\d+(?:/\d+)?-\d+)'
_NUM = r'\d+(?:\.\d+)?'
SMART = re.compile(r'^(?:[A-Z]{3}-%s(?: x %s)? %s|[A-Z]{3}-(?:M%s|\d+(?:/\d+)?) x %s %s|'
                   r'(?:S|SS|CLS|CLSS|FH|FHS|FH4|SO|SOS|BSO|BSOS|AS|LAS)-[0-9A-Z.]+-[0-9A-Z.]+)$'
                   % (_THREAD, _NUM, _FINISH, _NUM, _NUM, _FINISH))
FASTENER = re.compile(r'\b(?:screws?|bolts?|nuts?|washers?|locknuts?)\b', re.I)


def typed_fastener(number, desc, maker_number):
    """True for a screw, nut or washer whose number SR Fastener did not write and that names no maker's number."""
    kind = (desc or '').split(',')[0]
    return bool(FASTENER.search(kind)) and not NOT_HARDWARE_RE.search(re.sub('[_-]', ' ', kind)) and not (maker_number or '').strip() and not SMART.match((number or '').strip())


def other_finish(number, desc, maker_number):
    """The finish code of an SR Fastener screw, nut or washer that is not stainless, else ''. Stainless is the default for every
    fastener (handbuilt-cad DRAWING-RULES 104, Daniel 2026-12-23). A maker's part and a PEM part keep their own."""
    number = (number or '').strip()
    finish = re.search(' (%s)$' % _FINISH, number)
    if not finish or not SMART.match(number) or not FASTENER.search((desc or '').split(',')[0]) or (maker_number or '').strip():
        return ''
    return '' if finish.group(1).startswith('18-8 SS') else finish.group(1)


def read_name(name):
    """{'number', 'desc', 'mat'} from a hardware name, or None when it does not start with a type code."""
    number = re.sub(r'\s*\(\d+\)$', '', (name or '').strip())       # Fusion's own " (1)" on a second one of the name
    number = re.sub(r'\s*\[[^\[\]]*\]$', '', number)       # where it goes ("[desk]") is not part of the number (ADR-292)
    code = CODE.match(number)
    if not code:
        return None
    words = [w for w in re.split(r'[_\s,]+', number[code.end():]) if w]
    at = next((i for i, w in enumerate(words) if MATERIAL.match(w)), len(words))
    return {'number': number, 'desc': ', '.join([TYPES[code.group(1).upper()]] + ([' '.join(words[:at])] if at else [])),
            'mat': ' '.join(_spaced(w) for w in words[at:])}


def _spaced(word):
    """FKM75 -> FKM 75, 304SS -> 304 SS, Parker-V1263-75 -> Parker V1263-75."""
    word = re.sub(r'^([A-Z]{3,4})(?=\d+$)|^(\d{3}L?)(?=SS$)', lambda m: m.group(0) + ' ', word)
    return re.sub(r'^([A-Z][a-z]{2,})-', r'\1 ', word)
