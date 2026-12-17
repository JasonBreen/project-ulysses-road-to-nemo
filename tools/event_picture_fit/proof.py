"""Restore enumerated picture bindings and registered gameplay migrations.

The historical capture is immutable. New gameplay owners supply exact ordered
node restoration, followed by comparison of the complete original event AST.
"""
import copy,hashlib,json
from pathlib import Path
from event_picture_fit.fit import ROOT,MOD
from event_picture_fit.ucw import SCENES,FAMILIES
from usea_expansion.script import parse,get

HERE=Path(__file__).resolve().parent
def digest(path):
    raw=path.read_bytes()
    if path.suffix in ('.py','.txt','.gui','.gfx','.json','.md'):raw=raw.replace(b'\r\n',b'\n')
    return hashlib.sha256(raw).hexdigest()
def reviewed(relative):
    if relative=='events/ac_anea.txt':
        return {'ac_anea.'+str(n):('GFX_ac_anea_event_emm_4','GFX_ac_anea_news_emm_4') for n in (10,11,12)}
    if relative=='events/ac_ucw.txt':
        return {'ac_ucw.'+str(n):(FAMILIES[f][0],'GFX_ac_ucw_news_'+f) for n,(f,_) in SCENES.items()}
    raise ValueError('No reviewed picture exception for '+relative)

def restore(relative,nodes):
    result=copy.deepcopy(nodes);allowed=reviewed(relative);seen=set()
    if relative=='events/ac_ucw.txt':
        from ac_campaigns.event_migration import restore_reviewed
        from usea_depth.npt.event_migration import restore_hosting
        result=restore_hosting(restore_reviewed(result))
    for kind,_,body in result:
        if kind not in ('country_event','news_event'):continue
        ident=get(body,'id')
        if ident not in allowed:continue
        old,new=allowed[ident]
        if kind!='news_event' or ident in seen or get(body,'picture')!=new:
            raise ValueError('Reviewed news picture contract differs: '+str(ident))
        picture=[row for row in body if row[0]=='picture']
        if len(picture)!=1:raise ValueError('Missing/duplicate reviewed picture control')
        picture[0][2]=old;seen.add(ident)
    if seen!=set(allowed):raise ValueError('Missing reviewed news event: '+str(set(allowed)-seen))
    if relative=='events/ac_ucw.txt':
        from event_picture_fit.flavour import strip_flavour
        result=strip_flavour(result)
    return result

def assert_picture_only(relative,nodes):
    contract=json.loads((HERE/'contract.json').read_text())
    original=parse(contract['original_event_sources'][relative])
    if restore(relative,nodes)!=original:
        raise ValueError('Non-picture event AST changed: '+relative)

def preserved():
    c=json.loads((HERE/'contract.json').read_text())
    for name,expected in c['protected_sources'].items():
        if digest(ROOT/name)!=expected:raise ValueError('Protected original changed: '+name)
    if digest(MOD/'interface/eventwindow.gui')!=c['protected_gui_sha256']:
        # Separate reviewed owner: strict 23-field lexical AND whole-AST restoration.
        # This does not refresh or exempt the historical fit capture.
        from event_style.migration import assert_preserved,sha
        restored=assert_preserved((MOD/'interface/eventwindow.gui').read_text(encoding='utf-8-sig'))
        if sha(restored)!=c['protected_gui_sha256']:raise ValueError('Unregistered event GUI change')
    for name,expected in c['original_anea_focus_sha256'].items():
        if digest(MOD/name)!=expected:raise ValueError('Original Anea focus DDS changed: '+name)
    for name,row in c['military_captures'].items():
        if digest(ROOT/name)!=row['sha256']:raise ValueError('Original military capture changed: '+name)
    for name in c['original_event_sources']:
        assert_picture_only(name,parse((MOD/name).read_text(encoding='utf-8-sig')))
    return c

def report():
    c=preserved();files={}
    for relative,text in c['original_event_sources'].items():
        original=parse(text);current=parse((MOD/relative).read_text(encoding='utf-8-sig'));restored=restore(relative,current)
        ast_hash=lambda value:hashlib.sha256(json.dumps(value,separators=(',',':')).encode()).hexdigest()
        files[relative]=dict(old_normalized_sha256=hashlib.sha256(text.replace('\r\n','\n').encode()).hexdigest(),
            new_normalized_sha256=digest(MOD/relative),original_ast_sha256=ast_hash(original),
            restored_ast_sha256=ast_hash(restored),whole_ast_preserved=original==restored,
            reviewed_bindings={key:dict(old=old,new=new) for key,(old,new) in reviewed(relative).items()})
    from ac_campaigns.event_migration import MIGRATIONS
    return dict(schema=1,scope='Enumerated news-picture assignments, two registered Megalith edits and the North Point hosting hook restore to the complete unchanged historical capture; all other gameplay/options/text/IDs remain preserved',
        reviewed_gameplay_migrations=[dict(event=row['event'],owner='tools/ac_campaigns/event_migration.py',approval='Private AC04/AC5 campaign plan, 2026-11-05') for row in MIGRATIONS]+[dict(event='ac_ucw.32',owner='tools/usea_depth/npt/event_migration.py',approval='PR #79 review discussion_r4498543648, 2026-11-06')],
        files=files,protected_original_files=len(c['protected_sources']),unchanged_anea_focus_DDS=len(c['original_anea_focus_sha256']),
        original_military_captures=c['military_captures'],native='No native or save-serialization acceptance')
