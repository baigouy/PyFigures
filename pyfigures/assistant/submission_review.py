"""Read-only technical readiness evidence from the original native checks."""
import hashlib,re
import xml.etree.ElementTree as ET
from pathlib import Path

def review_file(path,arguments):
    from .original_registry import registry
    path=Path(path)
    before=hashlib.sha256(path.read_bytes()).hexdigest()
    allowed={'journal','column','width_mm','min_dpi'}
    if set(arguments)-allowed:raise ValueError('Unknown readiness argument')
    common={k:v for k,v in arguments.items() if v is not None}
    outputs={};checks={};blockers=[]
    for name in ('check_resolution','check_journal_compliance'):
        from .plot_lifecycle import figure_scope
        with figure_scope():text=str(registry()[name].fn(pyf_path=str(path),**common))
        outputs[name]=text
        errors=text.startswith('ERROR') or 'unknown source size' in text.lower()
        failed=bool(re.search(r'^\s*\[FAIL\]',text,re.M))
        if name=='check_journal_compliance':
            passed='VERDICT: the mechanical checks pass.' in text or 'VERDICT: READY' in text or 'VERDICT: COMPLIANT' in text or ('COMPLIANT' in text and 'NOT' not in text)
        else:
            passed=not failed and not errors and ('meet ' in text or 'No raster panels found' in text)
        checks[name]={'status':'incomplete' if errors else 'fail' if failed else 'pass' if passed else 'incomplete','report':text}
        blockers.extend(line.strip() for line in text.splitlines() if re.match(r'\s*\[FAIL\]',line))
    assert hashlib.sha256(path.read_bytes()).hexdigest()==before,'A read-only quality check changed its snapshot'
    if any(c['status']=='fail' for c in checks.values()):status='blocked'
    elif all(c['status']=='pass' for c in checks.values()):status='technical_checks_passed'
    else:status='incomplete'
    if not any(n.findtext('isText')!='True' for n in ET.parse(path).getroot().iter('Image2D')):
        status='incomplete';blockers.append('The figure has no image panels to review.')
    return {'kind':'submission_review','status':status,'checks':checks,'blockers':blockers,
        'target':common,'read_only':True,'snapshot_sha256':before,
        'scope':'Technical journal/resolution checks only; scientific content and statistical assumptions are not certified.'}

NO_TARGET=('NO_TARGET: no journal or figure width is known for this figure yet. Ask the user which '
           'journal and column (or which width) to check it against; do not guess one.')

# journals whose name is also an ordinary word ("every cell", "the nature of the signal")
ORDINARY_WORDS=('nature','science','cell','developmental cell')
_END=r'(?=\s*(?:$|[.,;:!?)"”»]|(?:please|now|again|then|journal|submission|single|double|full|s\'il|svp)\b))'
_AND=r'(?=\s*(?:$|[.,;:!?)"”»]|(?:please|now|again|then|journal|submission|single|double|full|and|or|with|as|et|ou|avec|s\'il|svp)\b))'
_RULES=r'(?:guidelines?|requirements?|specifications?|specs|standards?|rules|instructions|règles|normes)'
_IT=r'(?:\s+(?:it|this|that|them|everything|(?:the|this|my|our|la|cette|ma)\s+(?:whole\s+)?figures?))?'
# {W}: the journal's name. Clear however it is written:
_CLEAR=(r'^\W*(?:for\s+|in\s+)?{W}(?:\s+please)?\W*$',
        r'\b(?:journal|revue)\s*[:=]?\s*["“«]?{W}\b(?!-)',
        r'\b{W}\s+(?:journal|magazine)\b',
        r"\b{W}(?:'s)?\s+(?:(?:figure|authors?|artwork|journal)\s+)*(?:"+_RULES+r'|submission|paper|article|manuscript)\b',
        r'\b{W}[ -](?:ready|compliant|compatible)\b',
        r'\b{W},?\s+(?:(?:in|at|as)\s+)?(?:a\s+)?(?:single|double|one|two|one and a half|1\.5|1|2)[ -]columns?\b',
        r'\b(?:columns?|colonnes?|'+_RULES+r')\s+(?:of|for|from|in|de|pour)\s+{W}\b'+_END,
        r'\b(?:(?:re)?submi\w*|soum\w+)\b[^.;!?]{0,60}\b(?:to|for|at|in|à|a|dans|pour)\s+{W}\b'+_END,
        r'\b(?:publi\w*|appear\w*|accepted)\b[^.;!?]{0,30}\b(?:in|by|at|for|dans|par)\s+{W}\b'+_END,
        r'\b(?:fits?|ready|prepare|format|suitable|acceptable|adapt|compl\w+|conform\w*|prête?|préparer?|prépare)'
        +_IT+r'\s+(?:for|with|pour|à)\s+{W}\b'+_END)
# "nature" and "science" only: nobody checks a figure "for nature" in another sense
_CLEAR_NOT_CELL=(r'\b(?:fits?|ready|ok|okay|check|review|size|resize|adapt|format|target\w*|aim\w*)\b[^.;!?]{0,60}'
                 r'\b(?:for|to|at|pour)\s+{W}\b'+_END,
                 r'\b(?:does|do|will|would)\s+{W}\s+(?:accept|require|allow|ask|want|recommend)\b')
# clear only with its capital letter ("for Cell")
_CAPITAL=(r'\b(?:for|pour)\s+{W}\b'+_AND,
          r'\b(?:meets?|satisf\w+|follows?|targets?|targeting|send)\b'+_IT+r'\s*:?\s*(?:to\s+)?{W}\b'+_AND,
          r'\b(?:does|do|will|would)\s+{W}\s+(?:accept|require|allow|ask|want|recommend)\b',
          r'(?<=\w ){W}\s+(?:style|format|full[ -](?:width|page))\b')
_ONE_OF_MANY=re.compile(r'\b(?:the|a|an|each|every|this|that|these|those|per|one|any|all|la|le|une?|chaque)\s+$',re.I)

def _names_the_journal(text,name):
    """Whether *text* names the journal *name*, an ordinary word, and not the thing."""
    text=' '.join(str(text or '').replace('’',"'").split())
    shouted=text.isupper()
    word=r'(?P<name>'+re.escape(name).replace('\\ ',r'\s+')+')'
    groups=[(_CLEAR,False),(_CAPITAL,True)]
    if name in ('nature','science'):groups.append((_CLEAR_NOT_CELL,False))
    for patterns,capital_only in groups:
        for pattern in patterns:
            for m in re.finditer(pattern.replace('{W}',word),text,re.I):
                capital=m['name'][0].isupper() and not shouted
                if capital_only and not capital:continue
                # "make each cell double column": a cell, not the journal ("a Nature column" is)
                if not capital and name.endswith('cell') and _ONE_OF_MANY.search(text[:m.start('name')]):continue
                return True
    return False

def target_from_text(text):
    """The journal (and column) a person names in a request ("make it fit a
    Nature double column"), so a later "is it ready?" checks THAT target; None
    when no known journal is named."""
    from ..mcp_tools.core import _JOURNAL_PRESETS,_JOURNAL_ALIASES
    words=' '.join(re.sub(r'[^a-z0-9.]+',' ',str(text or '').lower()).split())
    names=sorted(set(_JOURNAL_PRESETS)|set(_JOURNAL_ALIASES),key=len,reverse=True)
    journal=next((n for n in names if re.search(r'(?<![a-z])'+re.escape(n)+r'(?![a-z])',words)
                  and (n not in ORDINARY_WORDS or _names_the_journal(text,n))),None)
    if journal is None:return None
    target={'journal':journal}
    column=re.search(r'\b(single|one|1|1\.5|double|two|2|triple|three|3)[ ]?columns?\b'
                     r'|\b(column and a half|one and a half columns?|full width|full page|half page)\b',words)
    if column:
        found=column[1] or column[2]
        target['column']={'one':'single','1':'single','two':'double','2':'double','three':'triple','3':'triple',
                          'column and a half':'1.5','full width':'full width','full page':'full page',
                          'half page':'half page'}.get(found,found.replace(' columns','').replace(' column',''))
        if target['column'].startswith('one and a half'):target['column']='1.5'
    return target

def review_live(session,arguments):
    import json,tempfile
    from ..mcp_tools.core import _stored_target
    session.sync()
    figure=getattr(session.window,'_document_id',None)
    if arguments:session._turn_submission_target,session._turn_submission_figure=dict(arguments),figure
    else:
        # what this turn checked, else the journal the user named in this or an
        # earlier request ("fit a Nature double column" ... "is it ready?"),
        # else what the figure was last sized for (its stored target). A journal named
        # for another figure does not count
        arguments=dict(next((getattr(session,f'_{kind}_submission_target') for kind in ('turn','named')
                             if getattr(session,f'_{kind}_submission_target',None)
                             and getattr(session,f'_{kind}_submission_figure',None)==figure),{}))
    key=(session.revision,json.dumps(arguments,sort_keys=True))
    cache=getattr(session,'_submission_review_cache',None)
    if cache and cache[0]==key:return cache[1]
    with tempfile.TemporaryDirectory(prefix='quality_',dir=session.runtime) as folder:
        target=Path(folder)/'snapshot.pyf'
        session.window._save_state_to_file(str(target))
        session.copy_sidecars_to(str(target.with_suffix('')))
        if not arguments and not _stored_target(str(target)):
            raise ValueError(NO_TARGET)
        result=review_file(target,arguments)
    result.update(review_revision=session.revision,panel_count=len(session.snapshot()['panel_references']))
    if not result['panel_count']:
        result.update(status='incomplete',blockers=['The figure has no image panels to review.'])
    session._submission_review_cache=(key,result)
    return result
