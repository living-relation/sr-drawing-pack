"""Part names: which components are hardware (drawn as their outline only, ADR-074 rules) and the component name
of a Fusion occurrence path.

The Fusion mesh reader that also lived here was deleted when the SR Drawing button moved to exact lines from the
STEP (ADR-072: one path per result). The module keeps its name so the add-in's imports stay the same.

Pure Python. No Fusion import.
"""
import re

# Hardware draws as its outline only (vieweng.xq.name_is_fastener). Matched on the
# component name: SR Fastener style codes (SBH-, NHX-, WSL-, PEM SO-/FHS- ...),
# words like screw, nut, washer, standoff, and ISO/DIN screw standards.
# Connector screw plugs and terminals are not hardware.
HARDWARE_RE = re.compile(
    r'(^|[\s,(])(SBH|SHCS|SFHCS|SCH|BHCS|FHCS|FHS|SO|SOS|BSO|TBSO|CSOS|NHX|NTN|NHR|NLN|NYL|WSL|WFL|WSP|PEM)[-_\s]'
    r'|\b(screws?|bolts?|nuts?|washers?|standoffs?|spacers?|rivets?|dowels?|heat[- ]?set|threaded insert)\b'
    r'|\b(ISO|DIN)\s?\d{3,5}\b|^M\d+(\.\d+)?\s*[xX]\s*\d+'
    r'|\u87ba|\u5185\u516d\u89d2|\u5782\u7247|\u76f2\u5b54',
    re.IGNORECASE)
NOT_HARDWARE_RE = re.compile(r'\b(plug|terminal|connector|conn|header|socket,|receptacle|recepticle)\b', re.IGNORECASE)


def is_hardware(name):
    """True for fasteners and similar hardware by component name. `_` counts as a space ("Power_Nut_Keps_M5")."""
    name = (name or '').replace('_', ' ')
    return bool(HARDWARE_RE.search(name)) and not NOT_HARDWARE_RE.search(name)


def component_name(occ_path):
    """'Assy:1+Screw M3:4' -> 'Screw M3'."""
    last = (occ_path or '').split('+')[-1]
    return last.rsplit(':', 1)[0] if ':' in last else last
