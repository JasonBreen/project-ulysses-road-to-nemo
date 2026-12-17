"""Remove the writing pass's flavour-only UCW news events before the immutable picture-fit proof.

Writing pass 1 (docs/WRITING_STYLE.md) adds ac_ucw.80-82: news events with one
effect-free option, fired once by existing stage and outcome effects. They are
new nodes, not edits, so only the exact registered ASTs may be removed. Runs after
the reviewed news pictures are restored; the caller still compares the complete
remaining AST against the unchanged historical capture.
"""
import copy
from usea_expansion.script import get, parse

# number: (restored country picture, trigger). ac_ucw.80 is delivered 21 days after the retreat,
# so it is dropped if an armistice has already ended the war.
FLAVOUR = {80: ('GFX_report_event_bad_news_2', 'ac_ucw_war_running = yes'),
           81: ('GFX_report_event_treaty_2', 'always = yes'),
           82: ('GFX_report_event_treaty_2', 'always = yes')}


def expected(number, picture, trigger):
    key = 'ac_ucw.%d' % number
    return parse('id = %s title = %s.t desc = %s.d picture = %s is_triggered_only = yes major = yes '
                 'trigger = { %s } option = { name = %s.a ai_chance = { factor = 100 } }' % (key, key, key, picture, trigger, key))


def strip_flavour(nodes):
    result = copy.deepcopy(nodes)
    for number, (picture, trigger) in FLAVOUR.items():
        ident = 'ac_ucw.%d' % number
        positions = [i for i, (kind, _, body) in enumerate(result) if kind == 'news_event' and get(body, 'id') == ident]
        if len(positions) != 1:
            raise ValueError('Flavour news event missing/duplicated: ' + ident)
        if result[positions[0]][2] != expected(number, picture, trigger):
            raise ValueError('Flavour news event is not effect-free as registered: ' + ident)
        del result[positions[0]]
    return result
