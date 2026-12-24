"""CSV cells that open the same in every spreadsheet program (ADR-293). SR BOM keeps its own copy (SRBom/bom_core.py),
since each add-in folder stays self-contained; a test holds the two equal."""
TEXT_LIMIT = 255        # Excel takes no longer quoted text; a longer cell is never read as a number or a date


def as_text(value):
    """A CSV cell that Google Sheets, LibreOffice and Excel all show as typed: ="0402" (ADR-293). Every column but ITEM
    and QTY is written this way, whatever it holds (Daniel 2026-12-24: format them all the same). Without it they turn
    the part number 0402 into 402 and 12E5 into 1200000. A blank cell stays blank."""
    text = str(value if value is not None else '')
    if not text or len(text) > TEXT_LIMIT:
        return text
    return '="%s"' % text.replace('"', '""')
