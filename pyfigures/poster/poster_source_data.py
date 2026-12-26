"""Poster/album "Source Data" consolidation bundle.

Mirrors pyfigures.mcp_server.export_source_data's role for a .pyf figure,
but for a whole poster/album: copies every page's background/image files
into out_dir/images (renamed by page + shape index so nothing collides) and
writes a portable copy of the document whose paths point at those copies —
the bundle reopens standalone, without depending on the original external
image files still being at their original location.

If a PosterImage was flattened from a .pyf (dropped in as a figure — see
poster_canvas._render_pyf_to_png / PosterImage.source_pyf), that .pyf's own
Source Data bundle is additionally nested inside the corresponding images/
entry (as out_dir/images/<name>_pyf_bundle/) — a bundle inside a bundle, so
the figure behind a photo stays traceable all the way to its own
panels/scripts/CSVs, not just the flattened PNG that's actually on the page.

Kept in its own module rather than folded into poster_headless.py since
it's the one place anything in pyfigures/poster/ reaches outside the
package (into pyfigures.mcp_server, itself Qt-free — see its own module
docstring) — everything else in this package stays self-contained.
"""
import hashlib
import json
import os
import shutil


def _unique_name(used, base):
    if base not in used:
        used.add(base)
        return base
    root, ext = os.path.splitext(base)
    k = 1
    candidate = f'{root}_{k}{ext}'
    while candidate in used:
        k += 1
        candidate = f'{root}_{k}{ext}'
    used.add(candidate)
    return candidate


def _poster_id(poster_path):
    """Which poster a bundle was made from (its manifest says it)."""
    where = os.path.normcase(os.path.realpath(poster_path))
    return hashlib.sha256(where.encode('utf-8', 'surrogatepass')).hexdigest()[:16]


def _can_hold_bundle(folder, doc_name, poster_path):
    """True when writing the bundle in *folder* replaces nothing but an earlier bundle of
    the same poster."""
    held = [n for n in (doc_name, 'manifest.json', 'MANIFEST.txt') if os.path.exists(os.path.join(folder, n))]
    if not held:
        return True
    try:
        with open(os.path.join(folder, 'manifest.json'), encoding='utf-8') as f:
            manifest = json.load(f)
        return manifest.get('poster_id') == _poster_id(poster_path) \
            and (doc_name not in held or manifest.get('document') == doc_name)
    except (OSError, ValueError, AttributeError):
        return False


def _bundle_folder(out_dir, stem, doc_name, poster_path):
    own = os.path.normcase(os.path.realpath(out_dir)) == \
        os.path.normcase(os.path.realpath(os.path.dirname(os.path.abspath(poster_path))))
    if not own and _can_hold_bundle(out_dir, doc_name, poster_path):
        return out_dir
    base = folder = os.path.join(out_dir, f'{stem}_source_data')
    k = 1
    while not _can_hold_bundle(folder, doc_name, poster_path):
        k += 1
        folder = f'{base}_{k}'
    return folder


def export_poster_source_data(canvas, poster_path, out_dir, dpi=300):
    """Consolidate *canvas* (already loaded from *poster_path*) into
    *out_dir*. Mutates the given canvas's shape/background paths in place
    (it's expected to be a throwaway instance created just for this export,
    never saved back over the original poster/album file). Returns a dict
    summarising what was written. When *out_dir* is the poster's own folder,
    or holds another poster of that name or another bundle, the bundle goes in
    a <name>_source_data folder inside it: it replaced them."""
    doc_ext = 'pyfalbum' if canvas.suggested_filetype() == 'pyfalbum' else 'pyfposter'
    stem = os.path.splitext(os.path.basename(poster_path))[0]
    doc_name = f'{stem}.{doc_ext}'
    out_dir = _bundle_folder(out_dir, stem, doc_name, poster_path)
    images_dir = os.path.join(out_dir, 'images')
    os.makedirs(images_dir, exist_ok=True)
    used_names = set()
    manifest = []
    warnings = []

    for pi, page in enumerate(canvas.pages):
        bg = page.background
        if bg is not None and bg.path and os.path.isfile(bg.path):
            base = _unique_name(used_names, f'p{pi + 1:02d}_background__{os.path.basename(bg.path)}')
            dest = os.path.join(images_dir, base)
            shutil.copy2(bg.path, dest)
            manifest.append({'page': pi, 'kind': page.kind, 'role': 'background',
                             'file': f'images/{base}'})
            bg.path = dest

        for si, shape in enumerate(page.shapes_to_draw):
            path = getattr(shape, 'path', None)
            if not path or not os.path.isfile(path):
                continue
            base = _unique_name(used_names, f'p{pi + 1:02d}_s{si:02d}__{os.path.basename(path)}')
            dest = os.path.join(images_dir, base)
            shutil.copy2(path, dest)
            entry = {'page': pi, 'kind': page.kind, 'shape_index': si, 'role': 'image',
                     'file': f'images/{base}'}

            source_pyf = getattr(shape, 'source_pyf', None)
            if source_pyf and os.path.isfile(source_pyf):
                # Inception: this image is a flattened .pyf — bundle that
                # figure's own source data too, nested right next to its
                # flattened copy, not just the PNG that's actually on the page.
                bundle_name = os.path.splitext(base)[0] + '_pyf_bundle'
                bundle_dir = os.path.join(images_dir, bundle_name)
                entry['source_pyf'] = os.path.basename(source_pyf)
                try:
                    from pyfigures.poster.poster_canvas import require_scripts_allowed
                    require_scripts_allowed(source_pyf)      # the bundle draws the figure
                    from pyfigures.mcp_server import export_source_data
                    nested = export_source_data(source_pyf, bundle_dir, dpi=dpi)
                    if isinstance(nested, str) and nested.startswith('ERROR'):
                        entry['source_pyf_bundle_error'] = nested
                    else:
                        entry['source_pyf_bundle'] = f'images/{bundle_name}'
                except PermissionError as exc:
                    entry['source_pyf_bundle_error'] = str(exc)
                except Exception as exc:
                    entry['source_pyf_bundle_error'] = f'{type(exc).__name__}: {exc}'
            elif source_pyf:
                entry['source_pyf'] = os.path.basename(source_pyf)
                entry['source_pyf_bundle_error'] = 'the figure file was not found'
            if 'source_pyf_bundle_error' in entry:
                warnings.append(f"{entry['source_pyf']}: its own source data is not in the bundle "
                                f"({entry['source_pyf_bundle_error']})")

            shape.path = dest
            manifest.append(entry)

    doc_path = os.path.join(out_dir, doc_name)
    canvas.file_path = None
    canvas.save(doc_path, filetype=doc_ext)

    with open(os.path.join(out_dir, 'manifest.json'), 'w', encoding='utf-8') as f:
        json.dump({
            'source_poster': os.path.basename(poster_path),
            'poster_id': _poster_id(poster_path),
            'document': doc_name,
            'page_count': len(canvas.pages),
            'files': manifest,
        }, f, ensure_ascii=False, indent=2)

    lines = [f'Source data for: {os.path.basename(poster_path)}', '']
    for e in manifest:
        line = f"Page {e['page'] + 1} ({e['kind']})"
        if 'shape_index' in e:
            line += f", shape {e['shape_index']}"
        line += f": {e['file']}"
        if e.get('source_pyf'):
            line += f' (flattened from {e["source_pyf"]}'
            if e.get('source_pyf_bundle'):
                line += f', bundled at {e["source_pyf_bundle"]}'
            elif e.get('source_pyf_bundle_error'):
                line += f', bundling failed: {e["source_pyf_bundle_error"]}'
            line += ')'
        lines.append(line)
    with open(os.path.join(out_dir, 'MANIFEST.txt'), 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines) + '\n')

    return {
        'output_dir': out_dir,
        'document': doc_path,
        'page_count': len(canvas.pages),
        'n_files': len(manifest),
        'nested_pyf_bundles': sum(1 for e in manifest if e.get('source_pyf_bundle')),
        **({'warnings': warnings} if warnings else {}),
    }
