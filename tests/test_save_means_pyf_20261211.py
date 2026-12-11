"""'save this image on my desktop ...' was exported as a PNG by Mistral (chat 2026-12-10):
"save" means the editable .pyf; only "export" or a picture format means export_figure."""
from pyfigures.assistant import categorized_mcp as C


def test_save_request_carries_the_save_means_pyf_rule():
    rules = C.request_rules('save this image on my desktop with a name such as problematic 90 degree rotation panel d')
    assert 'save_live_figure' in rules and '"save"' in rules


def test_export_request_gets_the_same_rule():
    assert 'export_figure only when the words say export' in C.request_rules('export it as png')


def test_save_tool_description_says_it_is_the_save():
    from pyfigures.assistant import live_mcp
    doc = live_mcp.save_live_figure.__doc__ or ''
    assert doc.startswith('Save the live figure as a .pyf (what "save" means')
