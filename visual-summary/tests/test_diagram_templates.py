"""flowchart, mindmap, sequence, wireframe (MZY-411 to MZY-414).

Each builds from its schema example and from a worst-case spec without overlaps or arrows
crossing shapes; text stays bound to its shape and arrows stay bound to what they join.
"""

import importlib.util
import sys
from pathlib import Path

import pytest

SCRIPT_PATH = Path(__file__).resolve().parents[1] / 'visual_summary.py'


def load_script():
    spec = importlib.util.spec_from_file_location('visual_summary_diagrams', SCRIPT_PATH)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod  # dataclasses look the module up while it loads
    spec.loader.exec_module(mod)
    return mod


vs = load_script()
NEW = ('flowchart', 'mindmap', 'sequence', 'wireframe')


def build(spec):
    errors, _ = vs.check_spec(spec)
    assert errors == []
    sc = vs.Scene()
    vs.TEMPLATES[spec['template']].build(sc, spec)
    return sc


def width(sc):
    xs = [x for e in sc.elements for x in vs.extent(e)[::2]]
    return max(xs) - min(xs)


def assert_clean(sc):
    assert vs.check_overlaps(sc.elements) == []
    assert vs.check_crossings(sc.elements) == []


def assert_attached(sc):
    """Every label is bound to a live container and every arrow end to a live shape."""
    for e in sc.elements:
        if e['type'] == 'text' and e.get('containerId'):
            owner = sc.byid[e['containerId']]
            assert {'type': 'text', 'id': e['id']} in owner['boundElements']
        if e['type'] == 'arrow':
            for k in ('startBinding', 'endBinding'):
                target = sc.byid[e[k]['elementId']]
                assert {'type': 'arrow', 'id': e['id']} in target['boundElements']


@pytest.mark.parametrize('name', NEW)
def test_example_builds_clean(name):
    sc = build(vs.TEMPLATES[name].example)
    assert_clean(sc)
    assert_attached(sc)


def flow(nodes, edges):
    return {'template': 'flowchart', 'page': 'p', 'title': 't', 'nodes': nodes, 'edges': edges}


def n(i, kind='step', label=None):
    return {'id': i, 'label': label or f'Node {i}', 'kind': kind}


def test_flowchart_eight_nodes_with_a_skipped_row_stays_clean_and_narrow():
    nodes = [
        n('s', 'start'),
        n('d1', 'decision', 'Check one?'),
        n('a'),
        n('d2', 'decision', 'Check two?'),
        n('b'),
        n('c'),
        n('e', 'end'),
        n('f'),
    ]
    edges = [
        {'from': 's', 'to': 'd1'},
        {'from': 'd1', 'to': 'a', 'label': 'yes'},
        {'from': 'd1', 'to': 'f', 'label': 'no'},
        {'from': 'a', 'to': 'd2'},
        {'from': 'd2', 'to': 'b', 'label': 'yes'},
        {'from': 'd2', 'to': 'c', 'label': 'no'},
        {'from': 'b', 'to': 'e'},
        {'from': 'c', 'to': 'e'},
        {'from': 'f', 'to': 'e'},  # f is two rows above e's row: detours round a, d2, b, c
    ]
    sc = build(flow(nodes, edges))
    assert width(sc) <= vs.FLOW_MAX_WIDTH
    assert_clean(sc)
    assert_attached(sc)


def test_flowchart_uses_a_diamond_for_a_decision_and_binds_its_label():
    sc = build(vs.TEMPLATES['flowchart'].example)
    diamonds = [e for e in sc.elements if e['type'] == 'diamond']
    assert len(diamonds) == 1
    assert any(b['type'] == 'text' for b in diamonds[0]['boundElements'])


@pytest.mark.parametrize(
    'nodes, edges, message',
    [
        ([n('a'), n('b')], [], '3–8 nodes'),
        (
            [n('a'), n('b', 'decision'), n('c')],
            [{'from': 'a', 'to': 'b'}, {'from': 'b', 'to': 'c', 'label': 'yes'}],
            'needs 2\\+ outgoing edges',
        ),
        (
            [n('a'), n('b', 'decision'), n('c'), n('d')],
            [
                {'from': 'a', 'to': 'b'},
                {'from': 'b', 'to': 'c', 'label': 'y'},
                {'from': 'b', 'to': 'd'},
            ],
            'each labelled',
        ),
        (
            [n('a'), n('b'), n('c')],
            [{'from': 'a', 'to': 'b'}, {'from': 'b', 'to': 'c'}, {'from': 'c', 'to': 'a'}],
            'loop',
        ),
        ([n('a'), n('b', 'end'), n('c')], [{'from': 'b', 'to': 'c'}], 'outgoing edge'),
        ([n('a'), n('b'), n('c')], [{'from': 'a', 'to': 'zz'}], 'not a node id'),
    ],
)
def test_flowchart_rejects_bad_specs(nodes, edges, message):
    sc = vs.Scene()
    with pytest.raises(vs.SpecError, match=message):
        vs.TEMPLATES['flowchart'].build(sc, flow(nodes, edges))


def test_flowchart_too_wide_is_refused():
    nodes = [n('s', 'start'), n('d', 'decision', 'Pick?')] + [n(f'k{i}') for i in range(5)]
    edges = [{'from': 's', 'to': 'd'}] + [
        {'from': 'd', 'to': f'k{i}', 'label': 'x'} for i in range(5)
    ]
    with pytest.raises(vs.SpecError, match='wide'):
        vs.TEMPLATES['flowchart'].build(vs.Scene(), flow(nodes, edges))


def test_mindmap_six_branches_two_leaves_each_is_clean_and_narrow():
    branches = [
        {'label': f'Branch {k}', 'children': [{'label': f'Leaf {k}1'}, {'label': f'Leaf {k}2'}]}
        for k in 'ABCDEF'
    ]
    spec = {
        'template': 'mindmap',
        'page': 'p',
        'title': 't',
        'center': 'Topic',
        'branches': branches,
    }
    sc = vs.Scene()
    vs.TEMPLATES['mindmap'].build(sc, spec)
    assert width(sc) <= 1000
    assert_clean(sc)
    assert_attached(sc)


def test_mindmap_wrapped_labels_do_not_collide():
    branches = [
        {
            'label': 'A rather long branch name',
            'children': [{'label': 'A long leaf label here'}, {'label': 'Another long leaf'}],
        }
        for _ in range(6)
    ]
    spec = {
        'template': 'mindmap',
        'page': 'p',
        'title': 't',
        'center': 'Topic',
        'branches': branches,
    }
    sc = vs.Scene()
    vs.TEMPLATES['mindmap'].build(sc, spec)
    assert_clean(sc)


@pytest.mark.parametrize(
    'branches, message',
    [
        ([{'label': 'a'}, {'label': 'b'}], '3–6 branches'),
        (
            [{'label': 'a', 'children': [{'label': 'x'}] * 3}, {'label': 'b'}, {'label': 'c'}],
            'at most 2 leaves',
        ),
    ],
)
def test_mindmap_rejects_bad_specs(branches, message):
    spec = {'template': 'mindmap', 'page': 'p', 'title': 't', 'center': 'c', 'branches': branches}
    with pytest.raises(vs.SpecError, match=message):
        vs.TEMPLATES['mindmap'].build(vs.Scene(), spec)


def seq(actors, messages):
    return {
        'template': 'sequence',
        'page': 'p',
        'title': 't',
        'actors': [{'id': a, 'label': a.upper()} for a in actors],
        'messages': messages,
    }


def test_sequence_five_actors_ten_messages_is_clean_and_has_no_label_overlap():
    ids = ['a', 'b', 'c', 'd', 'e']
    msgs = [{'from': ids[k % 4], 'to': ids[k % 4 + 1], 'label': 'short label'} for k in range(10)]
    sc = vs.Scene()
    vs.TEMPLATES['sequence'].build(sc, seq(ids, msgs))
    assert width(sc) <= vs.SEQ_MAX_WIDTH
    assert_clean(sc)
    assert_attached(sc)


def test_sequence_messages_are_bound_to_lifelines_that_move_with_their_actor():
    sc = vs.Scene()
    spec = seq(['a', 'b'], [{'from': 'a', 'to': 'b', 'label': 'go'}])
    vs.TEMPLATES['sequence'].build(sc, spec)
    arrow = next(e for e in sc.elements if e['type'] == 'arrow')
    start, end = (sc.byid[arrow[k]['elementId']] for k in ('startBinding', 'endBinding'))
    heads = [e for e in sc.elements if e['type'] == 'rectangle' and e['groupIds']]
    for life in (start, end):
        assert any(set(life['groupIds']) & set(h['groupIds']) for h in heads if h is not life)


def test_sequence_reply_is_dashed_and_a_call_is_solid():
    sc = vs.Scene()
    msgs = [
        {'from': 'a', 'to': 'b', 'label': 'ask'},
        {'from': 'b', 'to': 'a', 'label': 'answer', 'kind': 'reply'},
    ]
    vs.TEMPLATES['sequence'].build(sc, seq(['a', 'b'], msgs))
    arrows = [e for e in sc.elements if e['type'] == 'arrow']
    assert [a['strokeStyle'] for a in arrows] == ['solid', 'dashed']
    assert arrows[0]['points'][1][0] > 0 > arrows[1]['points'][1][0]  # right, then left


@pytest.mark.parametrize(
    'actors, messages, message',
    [
        (['a'], [{'from': 'a', 'to': 'a', 'label': 'x'}], '2–5 actors'),
        (['a', 'b'], [], '1–10 messages'),
        (['a', 'b'], [{'from': 'a', 'to': 'a', 'label': 'x'}], 'to itself'),
        (['a', 'b'], [{'from': 'a', 'to': 'z', 'label': 'x'}], 'not an actor id'),
        (['a', 'b'], [{'from': 'a', 'to': 'b', 'label': 'x', 'kind': 'odd'}], 'kind'),
    ],
)
def test_sequence_rejects_bad_specs(actors, messages, message):
    with pytest.raises(vs.SpecError, match=message):
        vs.TEMPLATES['sequence'].build(vs.Scene(), seq(actors, messages))


def test_sequence_label_too_long_for_five_actors_is_refused():
    ids = ['a', 'b', 'c', 'd', 'e']
    msgs = [{'from': 'a', 'to': 'b', 'label': 'x' * 40}]
    with pytest.raises(vs.SpecError, match='wide'):
        vs.TEMPLATES['sequence'].build(vs.Scene(), seq(ids, msgs))


def wire(regions, rows=3, cols=3):
    return {
        'template': 'wireframe',
        'page': 'p',
        'title': 't',
        'grid': {'rows': rows, 'cols': cols},
        'regions': regions,
    }


def test_wireframe_full_grid_with_every_kind_and_four_notes_is_clean():
    kinds = ['chart', 'table', 'text', 'image', 'filter', 'nav', 'blank', 'chart']
    regions = [
        {'label': f'Region {i}', 'row': i // 4 + 1, 'col': i % 4 + 1, 'kind': k,
         **({'note': f'note {i}'} if i < 4 else {})}
        for i, k in enumerate(kinds)
    ]  # fmt: skip
    sc = vs.Scene()
    vs.TEMPLATES['wireframe'].build(sc, wire(regions, rows=2, cols=4))
    assert width(sc) <= vs.WIRE_FRAME_W + 1
    assert_clean(sc)
    assert_attached(sc)


def test_wireframe_text_stays_bound_and_regions_group_with_their_hints():
    sc = vs.Scene()
    vs.TEMPLATES['wireframe'].build(sc, wire([
        {'label': 'Chart area', 'row': 1, 'col': 1, 'kind': 'chart', 'note': 'n'},
        {'label': 'Other', 'row': 2, 'col': 1},
    ]))  # fmt: skip
    region = next(e for e in sc.elements if e['type'] == 'rectangle' and e['boundElements'])
    assert any(b['type'] == 'text' for b in region['boundElements'])
    grouped = [e for e in sc.elements if set(e['groupIds']) & set(region['groupIds'])]
    assert len(grouped) > 2  # region, its label, hint bars, badge


@pytest.mark.parametrize(
    'regions, kw, message',
    [
        ([{'label': 'a', 'row': 1, 'col': 1}], {}, '2–8 regions'),
        (
            [{'label': 'a', 'row': 1, 'col': 1}, {'label': 'b', 'row': 4, 'col': 1}],
            {},
            'outside',
        ),
        (
            [{'label': 'a', 'row': 1, 'col': 1, 'cols': 2}, {'label': 'b', 'row': 1, 'col': 2}],
            {},
            'overlap',
        ),
        (
            [{'label': 'a', 'row': 1, 'col': 1, 'kind': 'odd'}, {'label': 'b', 'row': 1, 'col': 2}],
            {},
            'kind',
        ),
        (
            [{'label': str(i), 'row': i // 3 + 1, 'col': i % 3 + 1, 'note': 'n'} for i in range(5)],
            {'rows': 2},
            'at most 4 notes',
        ),
        (
            [{'label': 'a', 'row': 1, 'col': 1}, {'label': 'b', 'row': 1, 'col': 2}],
            {'rows': 9},
            'grid is',
        ),
    ],
)
def test_wireframe_rejects_bad_specs(regions, kw, message):
    with pytest.raises(vs.SpecError, match=message):
        vs.TEMPLATES['wireframe'].build(vs.Scene(), wire(regions, **kw))
