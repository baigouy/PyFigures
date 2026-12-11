"""MCP stdio adapter for the isolated, explicitly launched GUI session."""
import json
import os
import sys
import uuid
from typing import Literal
import urllib.request
from pathlib import Path
from mcp.server.fastmcp import FastMCP, Image

from pyfigures.assistant import descriptor_path, runtime_dir
mcp = FastMCP('PyFigures live', instructions='This controls PyFigures scientific figures, not Figma. All original PyFigures tools are exposed by name. Figure tools default their pyf_path to "live", meaning the open GUI document including unsaved work. Omit pyf_path when working on that document; explicit paths use native file behavior. Other tools retain original file/service semantics. Figure-document edits update the canvas with GUI undo; sidecars remain in the session workspace and exports write to specified paths. Prototype tools also support explicit session/revision checks. Inspect when needed to identify panels. No automatic save of the live source figure.')


class LiveBridgeError(ValueError):
    def __init__(self, code, message):
        self.code = code
        super().__init__(f'[{code}] {message}')


def _folder_seen(folder):
    """What this process sees of the runtime folder: a client that runs MCP
    servers in a sandbox sees an empty or different folder."""
    try:
        names = sorted(os.listdir(folder))
    except OSError as exc:
        return f'This process cannot list {folder}: {type(exc).__name__}.'
    return f'This process (pid {os.getpid()}) sees in that folder: {", ".join(names[:12]) or "nothing"}.'


def request(operation, session_id=None, expected_revision=None, arguments=None, request_id=None):
    import urllib.error
    descriptor = descriptor_path()
    try:
        connection = json.loads(descriptor.read_text(encoding='utf-8'))
    except (OSError, ValueError) as exc:
        # the path tried and why: an MCP client that starts this server with
        # another environment (another PYFIGURES_LIVE_RUNTIME or user folder)
        # looks in the wrong place, and only the path shows it
        raise LiveBridgeError('GUI_OFFLINE', 'The PyFigures window is closed or not sharing its figure. Ask the user to open PyFigures and share it (Tools > MCP server… > Share this window\'s figure), then inspect the new session; do not build or edit .pyf files instead unless the user asks for a file. No edit was submitted; do not repeat delete/add loops. '
                              f'(Looked for {descriptor}: {type(exc).__name__}: {exc}. {_folder_seen(descriptor.parent)})') from exc
    payload = dict(operation=operation, session_id=session_id, expected_revision=expected_revision,
                   arguments=arguments or {}, request_id=request_id or str(uuid.uuid4()),
                   # the chat panel's own server runs with the sidecar's vision setting; any
                   # other client (Hermes, Claude Desktop...) is an outside app
                   origin='chat' if os.environ.get('QTPY_AI_SIDECAR_VISION') is not None else 'external')
    req = urllib.request.Request(connection['url'], data=json.dumps(payload).encode(),
                                 headers={'Authorization': 'Bearer ' + connection['token'], 'Content-Type': 'application/json'})
    try:
        with urllib.request.urlopen(req, timeout=310 if operation == 'original_tool' else 25) as response:
            result = json.load(response)
    except urllib.error.HTTPError as exc:
        raise LiveBridgeError('CONNECTION_REJECTED', 'The live connection changed. Reinspect the live figure before editing.') from exc
    except urllib.error.URLError as exc:
        if isinstance(exc.reason, (TimeoutError,)):
            raise LiveBridgeError('OUTCOME_UNCERTAIN', 'The edit may still be running. Inspect the figure before resubmitting a mutation.') from exc
        raise LiveBridgeError('GUI_OFFLINE', 'PyFigures is not responding. Reopen its window. Do not keep retrying destructive operations.') from exc
    except TimeoutError as exc:
        raise LiveBridgeError('OUTCOME_UNCERTAIN', 'The operation may still be running. Inspect before repeating an edit.') from exc
    if 'error' in result:
        raise LiveBridgeError(result.get('error_code', 'TOOL_FAILED'), result['error'])
    return result['result']


def call_live(operation, arguments=None):
    """Retry only explicit pre-mutation state rejections, never uncertain edits."""
    for attempt in range(2):
        state = request('inspect')
        try:
            return request(operation, state['session_id'], state['revision'], arguments)
        except LiveBridgeError as exc:
            if attempt or exc.code not in ('REVISION_CONFLICT', 'SESSION_CHANGED'):
                raise


@mcp.tool()
def inspect_live_figure() -> dict:
    """Read the open PyFigures document, including unsaved labels, image counts, and row_spacing_px (gap between top-level rows)."""
    return request('inspect')


@mcp.tool()
def edit_live_label(session_id: str, expected_revision: int, text: str, request_id: str,
                    object_id: str = '', x: float = 20, y: float = 20) -> dict:
    """Edit an existing top-level label by object_id, or add one if empty. One normal undo step; no disk save. Use a fresh request_id per logical edit."""
    return request('set_label' if object_id else 'add_label', session_id, expected_revision,
                   dict(object_id=object_id, text=text, x=x, y=y), request_id)


@mcp.tool()
def live_history(session_id: str, expected_revision: int, action: str, request_id: str) -> dict:
    """Use normal GUI undo or redo. action must be undo or redo."""
    if action not in ('undo', 'redo'):
        raise ValueError('action must be undo or redo')
    return request(action, session_id, expected_revision, request_id=request_id)


@mcp.tool()
def preview_live_figure(session_id: str, expected_revision: int) -> Image:
    """Capture the visible canvas at its current zoom."""
    result = request('preview', session_id, expected_revision)
    return Image(path=result['path'])


@mcp.tool()
def arrange_live_images(session_id: str, expected_revision: int, request_id: str,
                        columns: int = 4, row_width_px: int = 0, spacing_px: int = 3,
                        row_counts: list[int] | None = None, group_path: list[int] | None = None) -> dict:
    """THE LAYOUT FIX for images stacked one below the other, untidy, or of different sizes: call it directly. The images of a row get one shared height and every row spans the figure width, so their sizes even out; there is no separate "same size" tool. Unless the user asks for more, at most 5 images per row (a longer row is hard to read).
    Regroup ALL image panels into horizontal rows, in current reading order (letters keep their order): columns images per row (final row may be shorter), OR row_counts = images in each row for uneven rows, e.g. [3, 2, 2, 2] for 9 images in 4 rows (must add up to the image count). Preserve panel annotations/crops/insets; replace previous group structure. Standalone labels follow rows; nested text rows are rejected. group_path=[i]: only that block (e.g. a time-series montage: "from f on, at most 3 per row"), the rest untouched. Uses existing PyFigures XML/layout tools on a temporary snapshot. One undo step; no save. row_width_px=0 keeps GUI width; taller than one printed page, the figure is then narrowed to fit (page_fit in the result says so; View → Fit new layouts to the page)."""
    return request('arrange_rows', session_id, expected_revision,
                   dict(columns=columns, row_width_px=row_width_px, spacing_px=spacing_px,
                        row_counts=row_counts, group_path=group_path), request_id)


@mcp.tool()
def live_pyfigures_tool_catalogue() -> dict:
    """Catalogue of ALL original PyFigures tools, with original arguments, live target parameter, and batch_supported flag. All are directly callable by their own names. The legacy batch adapter accepts only batch_supported tools."""
    from .existing_tools import catalogue
    return catalogue()


@mcp.tool()
def run_live_pyfigures_tools(session_id: str, expected_revision: int, request_id: str,
                             calls: list[dict], read_only: bool = False) -> dict:
    """Run supported existing PyFigures commands against the OPEN figure's temporary snapshot. Get names/arguments from live_pyfigures_tool_catalogue. calls=[{tool: name, arguments: {...}}]. Reads include describe_figure/list_images/get_annotations/get_figure_properties. set_spacing changes spacing inside a group, along its orientation; set_figure_properties(default_spacing=...) changes spacing BETWEEN top-level rows. Edits commit as ONE undoable transaction only if all calls succeed; no original disk save. Group paths refer to current snapshot and change as calls execute."""
    return request('existing_read' if read_only else 'existing_batch', session_id,
                   expected_revision, dict(calls=calls), request_id)


@mcp.tool()
def set_panel_letter_position(placement: str = 'top left') -> dict:
    """Move the existing automatic PANEL LETTERS (A, B, C...) to a corner of every image. Updates the figure's global lettering position so GUI auto-lettering preserves it on refresh. Use top left, top right, bottom left or bottom right. Preserve letters, font, size, colors and other annotations. One GUI undo step; no source save. For moving panel letters use this instead of deleting them or adding ordinary corner labels, which auto-lettering can replace. Letters OUTSIDE the panels (one per row, in a left margin) are set_panel_letter_layout(letter_layout="row"), not a placement."""
    return call_live('bulk_letters', {'action': 'style', 'placement': placement})


@mcp.tool()
def inspect_panel_letters() -> dict:
    """Inspect actual panel letter text, position, font, foreground, background and per-panel IDs after GUI refresh. Distinguishes hidden letters from other annotations."""
    return call_live('letter_state')


def _is_colour(background):
    """A background that paints something ('none', 'transparent' and the like clear it)."""
    if background is None:
        return False
    return str(background).strip().lower() not in ('', 'none', 'transparent', 'no', 'null', 'clear')


def _names_letters(request):
    """The user's own words say the letter / label (not the panel) is meant."""
    import re
    return bool(re.search(r'\b(letters?|lettering|labels?|lettre\w*)\b', str(request or '').lower()))


def _asks_for_type_style(request, font_family=None):
    """The user's own words ask for bold / italic / underline, another font or another size."""
    import re
    words = str(request or '').lower()
    if font_family and str(font_family).lower() in words:
        return True
    return bool(re.search(r'\b(bold\w*|gras|italic\w*|italique\w*|underlin\w*|soulign\w*|fonts?|police|typeface|'
                          r'sizes?|taille|bigger|larger|smaller|tiny|huge|plus\s+(?:grand|petit)\w*|\d+\s*pt|'
                          r'points?|serif|sans|helvetica|arial|times|calibri|verdana)\b', words))


@mcp.tool()
def edit_panel_letters(action: Literal['style','remove','restore','renumber'] = 'style', scope: Literal['auto','all','group','panels','selection'] = 'auto', group_path: list[int] | None = None,
                       panel_ids: list[str] | None = None, placement: str | None = None,
                       font_family: str | None = None, font_size: float | None = None,
                       color: str | int | None = None, background: str | int | None = None,
                       start_letter: str | None = None, replace_overrides: bool = False,
                       removal_request: str | None = None, background_request: str | None = None,
                       color_request: str | None = None, text: str | list[str] | None = None,
                       bold: bool | None = None, italic: bool | None = None, underline: bool | None = None,
                       only_these_letters_request: str | None = None, style_request: str | None = None) -> dict:
    """text gives panels their own letter ("rename g to G'": action=style, scope=panels, panel_ids=[that panel], text="G'"; several in ONE call: panel_ids=["0/0","0/1"], text=["1","2"]); automatic sequences are alphabetic only, so "numbers instead of letters" or roman numerals = one call with every panel's text. Letters OUTSIDE each image are not available: placement is a corner or the centre INSIDE the panel; the only outside lettering is one letter per ROW (set_panel_letter_layout letter_layout="row"): say so and offer it, do not search. A colour for the letter of named panels (panel_ids) needs color_request quoting the user's words, and those must name the letter/label: "change the colour of a to red" may be the letter, a channel or a border of panel a, so ask. A coloured background needs background_request quoting the user's words, and those must name the letter/label: "black background for g" or "add a black bg to g" means the PANEL g (the area behind the image, seen once it is rotated or transparent: set_image_property fill_color), not its letter; when the words do not say which, ask. Scope rules: use scope=all for all panel letters and omit panel_ids/group_path. scope=panels requires a nonempty panel_ids list; scope=selection uses the current selection. Pass ONLY changed fields, never the full letter_styles readback: opacity is not accepted. Letters stay CONSISTENT in a figure: a style (placement, font, size, bold, italic, underline, background box) given for some panels is applied to EVERY letter ("I can't see the letter b" = make all letters more readable, never b alone); only the letter text and colour stay per panel. Only when the user explicitly asks for some letters to differ ("only b bold", "bold letters on the rotated panels only") pass scope=panels, panel_ids=[those panels] and only_these_letters_request quoting those words. Preferred ONE-CALL bulk operation for panel-letter placement, font family/size, bold/italic/underline, color/background, removal and restoration. placement accepts center/centre/middle or a corner (inside the panel); letters OUTSIDE the panels = set_panel_letter_layout(letter_layout="row"). action=style preserves existing text; renumber scope=all creates a complete unique sequence for a newly constructed figure when asked to letter the panels; partial restore preserves existing IDs and is not a whole-figure renumber; remove requires removal_request quoting an explicit user request to remove/hide letters (never a swap), and hides panel letters persistently without deleting captions/scale bars; restore without start_letter preserves an existing or hidden panel text and otherwise uses its automatic position; explicit start_letter sets a new sequence; renumber changes sequence. scope=auto infers panels from panel_ids, group from group_path, otherwise all; explicit panels/group/selection/all are supported. Supplying panel_ids can never broaden to all panels. A letter hard to read: a contrasting background box and letter colour, never bold, italic, another font or size unless the user asks (style_request quotes them). For WHITE Arial 12 with NO background use color="white", font_family="Arial", font_size=12, background="none". Black is a color, NOT transparent. Unspecified appearance is preserved. Per-panel overrides survive whole-figure style changes unless replace_overrides=true. One undo step. Returns actual styles, changed/skipped counts, and recovery status. Do not loop over individual annotations for figure/group requests. With one letter per row (letter_layout row) the row letters share the figure letter style: action=style scope=all restyles them (font, size, color, background; row_letters_restyled lists them, outcome VERIFIED_CHANGE)."""
    if scope == 'panels' and not panel_ids:
        raise ValueError('scope=panels requires a nonempty panel_ids list. For an explicit all-panel lettering request use scope=all and omit panel_ids; otherwise inspect and provide the intended panel IDs. No edit was submitted.')
    if _is_colour(background) and not _names_letters(background_request):
        # "add a black bg to g" coloured the letter's box, not the panel (2026-11-10)
        raise ValueError('CLARIFICATION_REQUIRED: a background colour here is the LETTER\'s box. The user\'s words '
                         '(quote them in background_request) must name the letter or label for that. '
                         '"A black background for panel g" is the panel\'s own background, the area behind the '
                         'image (visible once it is rotated): use_pyfigures_tool set_image_property with '
                         'property_name="fill_color" and the colour (black is "0", white "16777215"). If the words '
                         'do not say which one, ask the user: the letter\'s background or the panel\'s. No edit performed.')
    if color is not None and panel_ids and not _names_letters(color_request):
        # "change the colour of a to red" recoloured the letter without asking (2026-11-10)
        raise ValueError('CLARIFICATION_REQUIRED: a colour here is the LETTER\'s colour. The user\'s words (quote them '
                         'in color_request) must name the letter or label for that. "The colour of a" may also be a '
                         'channel colour of panel a (set_lut / channel tools), its border (set_image_property '
                         'border_color) or its background (fill_color). If the words do not say which one, ask the '
                         'user which they mean. No edit performed.')
    import re
    only_these = False
    if only_these_letters_request is not None:
        words = only_these_letters_request.lower()
        if not (re.search(r"\b(?:only|just|alone|except|but\s+not|not\s+the\s+others?|differ\w*|unlike)\b|"
                          r"\bon\s+(?:the\s+|every\s+|all\s+|each\s+)?\w+\s+(?:panels?|images?)\b", words)
                and re.search(r"\b(?:bold|italic|underlin\w*|fonts?|size|bigger|larger|smaller|box|background|corner|style)\b", words)):
            raise ValueError('only_these_letters_request must quote the user asking for SOME letters styled differently '
                             '("only b bold", "bold letters on the rotated panels"). Otherwise the style goes to every '
                             'letter: call again without only_these_letters_request. No edit performed.')
        only_these = True
    restyle = [k for k, v in (('bold', bold), ('italic', italic), ('underline', underline)) if v] \
        + (['font_family'] if font_family else []) + (['font_size'] if font_size is not None else [])
    if action == 'style' and restyle and not (_asks_for_type_style(style_request, font_family)
                                             or _asks_for_type_style(only_these_letters_request, font_family)):
        # "l is not well visible, fix it": the chat made every letter bold and recoloured them
        # (user, 2026-11-23: "it should just have changed the bg first and make sure the font colour
        # contrasts well on the bg rather than changing font or making text bold")
        raise ValueError('STYLE_NOT_ASKED: ' + ', '.join(restyle) + ' change the letters\' type, which the user did '
                         'not ask for. A letter hard to read is fixed with a box behind it (background, '
                         'background_request quoting the user) and a letter colour that contrasts with that box '
                         '(color, color_request), keeping the font, size and weight. If the user did ask for it, '
                         'quote their words in style_request. No edit performed.')
    if panel_ids and scope in ('auto', 'all'):
        scope = 'panels'
    elif group_path is not None and scope == 'auto':
        scope = 'group'
    elif scope == 'auto':
        scope = 'all'
    result = call_live('bulk_letters', dict(action=action, scope=scope, group_path=group_path,
        panel_ids=panel_ids, placement=placement, font_family=font_family, font_size=font_size,
        color_value=color, background=background, start_letter=start_letter,
        replace_overrides=replace_overrides, removal_request=removal_request,
        **({} if text is None else {'text': text}),
        **({'only_these_panels': True} if only_these else {}),
        **{k: bool(v) for k, v in (('bold', bold), ('italic', italic), ('underline', underline)) if v is not None}))

    from .result_evidence import with_font_evidence
    return with_font_evidence(result, font_family)


@mcp.tool()
def swap_live_panels(first: str, second: str, target: str = 'images') -> dict:
    """Swap IMAGE PANELS in one verified undo step. first/second identify unique visible letters or panel IDs; target=images is the default, including put b in place of a and a in place of b. Letter TEXT swaps (target=letters) require an explicit swap the letters/labels request. Do not ask images-versus-letters for ordinary panel swaps. If either reference is missing or non-unique, STOP and ask: never substitute an existing panel or retry with other references. A uniquely named panel wins over a positional/visual description; act on the named panel and mention the discrepancy. Never edit then undo to ask. Images mode keeps slot lettering and swaps image content with its other annotations. Never remove/recreate letters to swap. Reports actual identities and letter counts; rolls back if verification fails."""
    return call_live('swap_panels', dict(first=first, second=second, target=target))


@mcp.tool()
def reverse_selected_row(expected_selection_token: str | None = None) -> dict:
    """Reverse/invert panel order in the CURRENT selected horizontal row, or the single row containing selected image(s), in one verified undo step. Read inspect_figure.selection first; do not ask the row number if it identifies one row. Letters/styles move with their images. Reject absent, stale or multi-row selections. Optionally pass the inspected selection token to reject selection changes before dispatch."""
    current = request('inspect')
    return request('reverse_selected_row', current['session_id'], current['revision'],
                   {'expected_selection_token': expected_selection_token or current['selection']['token']})


@mcp.tool()
def delete_last_rows(count: int = 2) -> dict:
    """Delete the last N horizontal image rows in ONE atomic undo step. If N exceeds available rows, delete all available rows and report rows_deleted as the actual count, plus rows_requested. An already empty figure is a verified no-op. Prefer for 'delete/remove last two rows'; never loop over shifting remove_group indices. Resolves target rows from one current snapshot, verifies exact removed images and retained rows/styles. Rejects ambiguous nested/free-canvas/text structures without editing. completion_verified must be true before claiming success; returns before/after counts and original row indices."""
    return call_live('delete_last_rows', {'count': count})


@mcp.tool()
def ungroup_all_images() -> dict:
    """Ungroup ALL images onto free canvas in ONE verified undo step, using native automatic layout and canvas refresh. Use for 'ungroup all', 'all images as single images'. Verify grouped_images_after=0 and automatic_layout_applied. Report actual groups removed. ALREADY_UNGROUPED means no change; LAYOUT_REFRESHED means structure was flat but stale layout was refreshed. Never claim groups removed in either case. Preserves image content/order, annotations and actual letters. No delete/recreate or per-image move loops."""
    return call_live('ungroup_all_images', {})


@mcp.tool()
def remove_scale_bar_all() -> dict:
    """Remove ALL scale bars throughout the open figure in ONE verified, undoable operation. Prefer this for 'remove all scale bars'; never loop over remove_scale_bar on every image. Recurses nested panels and reports actual before/after bar counts. Preserves image data, panel letters and other annotations. No calibration required for removal. For only one specific panel use the original remove_scale_bar."""
    return call_live('remove_scale_bars_all', {})


@mcp.tool()
def run_procedure_here(procedure_path: str, keep_going: bool = False) -> dict:
    """Run every step of a saved procedure (a .json saved from a chat: save_chat_procedure,
    Tools > Replay a chat… > Save as procedure…) on the OPEN figure: "do the same as in
    wing_procedure.json", "apply my procedure to this figure". Stops at the first failed
    step unless keep_going; the steps done stay (each is undoable). Panels are named by
    their letters as in the recorded chat. Returns done / total / failed steps."""
    import threading
    from .chat_replay import Runner, load_procedure
    try:
        steps = load_procedure(procedure_path)
    except (OSError, ValueError) as exc:
        raise ValueError(f'Cannot read the procedure: {exc}') from exc
    document = (request('inspect').get('document') or {})
    runner = Runner((document.get('folder'), document.get('name')))
    done, failed = 0, []
    for number, step in enumerate(steps, 1):
        box = {}

        def work(step=step):
            try:
                box['out'] = runner.run(step)
            except Exception as exc:        # reported per step
                box['error'] = exc
        worker = threading.Thread(target=work)  # the dispatcher runs its own event loop
        worker.start()
        worker.join()
        if 'error' in box:
            failed.append({'step': number, 'request': step.request, 'operation': step.tool,
                           'error': str(box['error'])[:400]})
            if not keep_going:
                break
        else:
            done += 1
    return {'done': done, 'total': len(steps), 'failed': failed, 'document_changed': done > 0,
            'note': 'Ctrl+Z undoes the steps one by one.' if done else 'Nothing was changed.'}


@mcp.tool()
def save_live_figure(path: str | None = None, overwrite: bool = False) -> dict:
    """Save the live figure as a .pyf (what "save" means; export_figure makes pictures). Omit path for a timestamped file in saved_figures. Does not overwrite the original source. Recovery snapshots happen automatically; this operation is an explicit save. Existing files require overwrite=true."""
    return call_live('save_copy', {'path': path, 'overwrite': overwrite})


@mcp.tool()
def list_recovery_snapshots() -> dict:
    """List automatic recoverable figure versions from earlier live sessions. Recovery copies differ from an explicit saved source file."""
    root = runtime_dir() / 'recovery'
    snapshots = []
    for manifest in root.glob('*/latest.json'):
        try:
            snapshots.append(json.loads(manifest.read_text(encoding='utf-8')))
        except (OSError, ValueError):
            continue
    return {'snapshots': sorted(snapshots, key=lambda s: s['created_at'], reverse=True)[:30]}


@mcp.tool()
def restore_recovery_snapshot(snapshot: str) -> dict:
    """Restore a .pyf snapshot reported by list_recovery_snapshots into the live GUI as unsaved work. Original source untouched; undoable."""
    return call_live('recover', {'snapshot': snapshot})


from .original_registry import register_all
ORIGINAL_TOOL_COUNT = register_all(mcp, request)



@mcp.tool()
def swap_rows(first_row: int, second_row: int) -> dict:
    """Swap two complete horizontal rows in ONE atomic verified undo step. Use visible human row numbers starting at 1: row 1 and row 2 means first_row=1, second_row=2. Preserve image order within rows, annotations and letter styles. With automatic lettering enabled, letters follow their NEW positions, matching native keyboard rearrangement; do not preserve old letter text. With automatic lettering disabled, retain existing text. Prefer this over individual move_image operations. Reject ambiguous non-row canvases."""
    return call_live('swap_rows', dict(first_row=first_row, second_row=second_row))



@mcp.tool()
def select_live_objects(panel_refs: list[str] | None = None, group_paths: list[list[int]] | None = None,
                        row_numbers: list[int] | None = None, clear: bool = False) -> dict:
    """Select OR clear GUI objects. clear=true clears the selection and needs no panel_refs. A selection change, not a document edit. Use ONE selector: panel_refs are visible letters or panel IDs, group_paths from inspection can select rows/columns/nested groups, row_numbers are visible top-level row numbers starting at 1. Multiple targets supported. clear=true clears selection. Returns verified live selection. For reverse last row, select its row_number then reverse_selected_row; never swap individual images repeatedly."""
    return call_live('select_live_objects', dict(panel_refs=panel_refs, group_paths=group_paths, row_numbers=row_numbers, clear=clear))

@mcp.tool()
def open_annotation_editor(panel_ref: str | None = None, tab: str | None = None) -> dict:
    """Select a named panel and open its NATIVE annotation editor, just like GUI double-click, FOR THE USER to work in. tab: the tab it opens on, matching what the user wants to do there: 'crop' or 'rotate' (Rotate + Crop), 'text' (Texts), 'scale' (File Infos + Scale: pixel size, channels and their colours / LUTs, Reset all LUTs), 'script', 'export' (Export style), 'layers'; default 'annotations' (drawing ROIs, arrows). Only when the user asks for the editor: it blocks every other tool until the user presses OK/Cancel, and no tool can close it. Never open it to make an edit yourself (inset where the user clicked: roi_to_inset; ROIs, arrows, text: their tools). Omit panel_ref only when one panel is already selected. Does not invent/add annotations; human uses native OK/Cancel. Result scheduled means opening requested, not annotation completed. For a vague annotate-panel request first ask what annotation to add or offer this editor. Never add placeholder text like Panel o."""
    return call_live('open_annotation_editor', dict(panel_ref=panel_ref, tab=tab))


@mcp.tool()
def show_me_where(routes: list[list[str]] | None = None, where: str = 'menu', panel_ref: str | None = None,
                  level: str = 'image', editor_tab: str | None = None, controls: list[str] | None = None,
                  note: str | None = None, open_menus: bool = False, stop: bool = False) -> dict:
    """TEACH the user where to click instead of doing it: outlines in orange EVERY entry on the given routes at once, so the user can follow whichever route they like and try things; every highlight disappears as soon as the figure changes (it worked). Nothing is clicked or edited and the mouse pointer never moves.
    routes: one list of entry titles per possible route, e.g. [["Edit", "Arrange all images in rows…"]] (where='menu', the menu bar, checked against the real menus: a wrong title returns what that level offers), or [["Crop & size", "Reset crop only"], ["Crop & size", "Reset crop and rotation"]] (where='context', the right-click menu of the object panel_ref selects at *level*: 'image' or its whole 'row'; the yellow outline shows it). where='editor': the panel editor's editor_tab (e.g. 'File Infos + Scale') and controls (button titles, e.g. ['Reset all LUTs']) are outlined when the user opens the editor (double-click the panel).
    open_menus=True opens the menus for the user down to where the routes split (where='editor': opens the panel editor of panel_ref on editor_tab, its buttons outlined): ONLY when the user explicitly asks ("show me the right-click menu", "open it for me"). stop=True removes the highlights. Offer this as a choice whenever you list options for a change; the user learns the GUI.
    Follow-ups to a how-to answer: "highlight where to click" = every route, open_menus=False; "open it for me" = the same routes with open_menus=True. Never perform the edit itself."""
    return call_live('show_me_where', dict(routes=routes or [], where=where, panel_ref=panel_ref, level=level,
                                           editor_tab=editor_tab, controls=controls, note=note,
                                           open_menus=open_menus, stop=stop))


@mcp.tool()
def preview_panel(panel_ref: str, brighten: bool = True, region: list[float] | None = None,
                  view: str = 'source', letters: bool = True, texts: bool = True, scale_bar: bool = True,
                  rois: bool = True, insets: bool = True) -> list:
    """See ONE panel, magnified, in one of two views.
    view='figure': the panel AS THE READER SEES IT in the figure (crop, colours, and its panel letter, text labels, scale bar, ROIs/arrows, insets drawn as they are), so judge appearance there: "the scale bar does not read well", "is the letter visible", "is the label readable", "does the arrow point at the cell", "what colour is it now". letters/texts/scale_bar/rois/insets=False leave that kind out of THIS preview only (the figure is unchanged): e.g. rois=False to see the image under the boxes, or the plain picture with every overlay off. region works here too. No rulers in this view.
    view='source' (default): its own pixels: its whole source image, uncropped, with pixel rulers, its current crop as a dashed yellow box and its ROIs in magenta (labelled with their annotation_index). The rulers are the source pixels that crops, ROIs and arrows use. Use it, NOT preview_figure (the whole figure, each panel small, rulers in figure units), whenever coordinates come from what the image shows: BEFORE transform_image crops ("crop to the nuclei", "hide the burnt-in scale bar"), BEFORE add_roi_rect / add_roi_ellipse / add_arrow on objects ("a box around each cell", "point at the nucleus"), and AFTER them to check where they landed. region=[x0, y0, x1, y1] in source pixels shows only that part, magnified: look closer at small objects or at the ROIs you placed. Crop once: crop_left=x0, crop_top=y0, crop_right=width-x1, crop_bottom=height-y1. Never remove a crop just to look at the whole image: this shows it. brighten stretches the contrast of this preview only (dim fluorescence); the figure is unchanged. Read-only."""
    from mcp.server.fastmcp import Image
    result = call_live('panel_source', dict(panel_ref=panel_ref, brighten=brighten, region=region, view=view,
                                            letters=letters, texts=texts, scale_bar=scale_bar, rois=rois,
                                            insets=insets))
    return [result['description'], Image(path=result['path'])]


@mcp.tool()
def roi_to_inset(panel_ref: str, annotation_index: int | None = None, box_size: float = 120) -> dict:
    """Magnify a region of a panel in an inset from the SAME panel source, matching native Rect ROI --> Inset. Use it for "magnify/zoom where I clicked": when the panel has no rectangular ROI, a square ROI of box_size raw pixels CENTRED on the user's last canvas click on that panel is drawn and converted (no coordinates, no editor). With exactly one rectangle, omit annotation_index; with several, inspect get_annotations and give its index. No external image filename needed. panel_ref is a visible letter or panel ID. Keeps the source ROI, other annotations, letter styles, channels/LUTs and source. One verified undo transaction."""
    return call_live('roi_to_inset', dict(panel_ref=panel_ref, annotation_index=annotation_index, box_size=box_size))


@mcp.tool()
def explain_live_interaction(topic: str = 'overview') -> dict:
    """Human manual instructions for native arrow-key rearrangement and internal drag-and-drop choices. topic shortcuts/drag_and_drop/split/overview, or the user's words. Read-only: never rearranges the figure. Explains the current right-click Split > Channel split (Gray mode) path, selection level, figure focus, Left/Right and Up/Down, Swap, To row, To column, Join as block versus panel by panel, Extrude and cancelling. Exact availability depends on source/target. Reports needs_review if native code changed; never invent shortcuts or modifiers."""
    from .manual_help import explain
    return explain(topic)


@mcp.tool()
def inspect_native_gui(query: str = '', scope: str = 'active', limit: int = 40, offset: int = 0) -> dict:
    """Discover REAL native menu actions and visible controls, including dialogs/editors. Query labels/path/tooltip; scopes active/main/all. Returns control_id, exact choices/values/enabled state, shortcuts and asynchronous job status. No document edit. Covers native GUI features not yet having dedicated tools. Prefer dedicated tools for common edits; do not invent menu/control IDs."""
    return request('inspect_native_gui', arguments=dict(query=query,scope=scope,limit=limit,offset=offset))

@mcp.tool()
def use_native_gui(control_id: str, operation: str = 'activate', value: object = None) -> dict:
    """Invoke an INSPECTED native control. operation activate (menu/button), set (text/number/toggle/exact choice), accept/reject (dialog). Uses native signals and validations. Returns QUEUED job, not edit success. Inspect jobs/active controls next; fill any modal dialog and accept/cancel according to user intent. Verify document state before claiming changes. No arbitrary Python/method calls. Interactive native controls are not preview-draft operations."""
    return call_live('use_native_gui',dict(control_id=control_id,operation=operation,value=value))

@mcp.tool()
def open_native_menu(source: str | None = None, target: str | None = None) -> dict:
    """Open native right-click or drag/drop context menu. source is panel letter/ID, row:2 (one-based top-level row), group:0/1 (zero-based group path), or omit for current single selection. With target set, open the REAL native drop choices for source onto target. Then inspect_native_gui and activate one actual menu choice (Swap, Join, To row/column, Extrude...) or cancel. No assumed universal drag menu. Opening the menu alone does not commit a layout edit. Same-row drops may offer no choices: native Left/Right or the dedicated swap tool handles that."""
    return call_live('open_native_menu',dict(source=source,target=target))

@mcp.tool()
def native_gui_keys(control_id: str, sequence: str) -> dict:
    """Send native keyboard shortcut to inspected control, e.g. Left/Right on figure canvas. Respect exact shortcut returned by inspect_native_gui and platform modifiers. Uses native keyboard behaviour and undo; verify job/document after. Avoid sending figure shortcuts to chat/text fields."""
    return call_live('native_keys',dict(control_id=control_id,sequence=sequence))

@mcp.tool()
def native_gui_gesture(control_id: str, points: list[list[float]], kind: str = 'drag',
                       coordinate_system: str = 'widget', button: str = 'left') -> dict:
    """Use the currently selected NATIVE canvas/editor tool with actual click/double_click/drag points. Widget coordinates are logical pixels; scene coordinates divide out the reported scene_zoom. Neither implies raw-image coordinates for rotated/cropped images. Inspect native tool/geometry first. Useful for native drawing tools missing dedicated MCP operations. Returns queued job; verify annotations/state afterward."""
    return call_live('native_gesture',dict(control_id=control_id,points=points,kind=kind,coordinate_system=coordinate_system,button=button))

@mcp.tool()
def native_gui_drop_files(control_id: str, paths: list[str]) -> dict:
    """Drop existing local files onto an INSPECTED native drop target. Uses original drag-enter/drop handlers; rejection is reported, not guessed as success. Inspect target and verify resulting files/panels. Existing native dialogs may require more input. Does not invent external drag MIME behaviours."""
    return call_live('native_drop_files',dict(control_id=control_id,paths=paths))


@mcp.tool()
def review_submission_readiness(pyf_path: str = 'live', journal: str | None = None,
                                column: str = 'single', width_mm: float | None = None,
                                min_dpi: int = 300) -> dict:
    """Read-only technical readiness review: runs BOTH native resolution and journal compliance checks on actual current state. Returns measured blockers, pass/incomplete statuses and raw evidence. Use for ready/submission/publication questions; audit_figure inventories labels/bars but cannot establish readiness. Omit journal/width to use stored target; no valid target means incomplete, never ready. Does not certify scientific content or statistical assumptions."""
    arguments=dict(journal=journal,column=column,width_mm=width_mm,min_dpi=min_dpi)
    if pyf_path=='live':return call_live('submission_review',arguments)
    from .submission_review import review_file
    return review_file(Path(pyf_path),arguments)

@mcp.tool()
def inspect_annotation_objects(panel_ref: str | None = None, offset: int = 0, limit: int = 12, include_panel_letters: bool = False) -> dict:
    """Inspect ordinary rich-text annotations and ROI geometry with per-object stale-check tokens. panel_ref is a visible letter or panel ID. Read actual HTML/text, geometry and properties before advanced edits. Automatic panel letters are flagged; use scoped letter tools for those."""
    return call_live('inspect_annotation_objects', dict(panel_ref=panel_ref,offset=offset,limit=limit,include_panel_letters=include_panel_letters))

@mcp.tool()
def edit_annotation_properties(panel_ref: str, annotation_index: int, token: str, changes: dict, substring: str | None = None, occurrence: int | str | None = None) -> dict:
    """Advanced ordinary text or ROI edit, one undo transaction. First inspect_annotation_objects for index/token. Every successful edit returns next_token; replace the old token with next_token for subsequent edits on that object. Never reuse the pre-edit token. Text changes: literal text replacement, bold/italic/underline booleans, font_family, font_size, color, background (none clears), vertical_alignment normal/subscript/superscript, placement named corner or center for the whole annotation. substring optionally limits formatting/replacement to literal text; repeated matches require 1-based occurrence, or occurrence="all" when the user asks for every match ("everything containing treated", inside longer words too); a word found once as a whole word needs none. Preserves unrequested formatting. ROI changes: color, fill_color (none clears), stroke, opacity, geometry [x,y,width,height] for Rect2D/Ellipse2D or endpoints [x1,y1,x2,y2] for Line2D; source-image pixels. INSET changes (an Image2D on the panel; "make the inset larger/smaller"): size_fraction = inset width as a share of the panel width (0-1; larger = a bigger value than its current fraction_of_parent_image_width_if_image_is_inset), border_size, border_color; never add a second inset to enlarge one. Unsupported shapes use native annotation editor controls. When the editor is open for this panel, this edits its current draft using editor_draft_objects tokens; native OK/Cancel still decides whether it reaches the figure. Returns actual before/after; NO_CHANGE is not success."""
    return call_live('edit_annotation_properties', dict(panel_ref=panel_ref,annotation_index=annotation_index,token=token,changes=changes,substring=substring,occurrence=occurrence))

@mcp.tool()
def open_annotation_properties(panel_ref: str, annotation_index: int, token: str) -> dict:
    """Open and select an existing annotation using the actual native property editor. First inspect_annotation_objects. If the native editor is already open for that panel, use the current draft annotation index/token; its edits are retained. Text, scale bars and insets open the same dialog as double-click; other ROI types are selected with native controls. Scheduled is not applied. Inspect_native_gui to use exact control IDs; native OK/Cancel remains in effect, including the outer annotation editor."""
    return call_live('open_annotation_properties', dict(panel_ref=panel_ref,annotation_index=annotation_index,token=token))


def main():
    """Serve the live figure over stdio: ``python -m pyfigures.assistant.live_mcp``,
    or ``PyFigures --live-mcp`` in the standalone apps (no python to run -m)."""
    from pyfigures.mcp_server import run_stdio
    if os.environ.get('PYFIGURES_MCP_SURFACE', 'categories') == 'all':
        active_server = mcp
    else:
        from pyfigures.assistant.categorized_mcp import build_server
        active_server = build_server(mcp, request)
    run_stdio(active_server)


if __name__ == '__main__':
    main()





