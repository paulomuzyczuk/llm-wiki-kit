"""Word budget: 40 by default, a per-template override capped at 60 (MZY-410).

Also covers the example-text guard (MZY-366): schema examples are placeholders, and a
spec that copies one of their phrases draws a warning.
"""

import importlib.util
import json
import sys
from pathlib import Path

import pytest

SCRIPT_PATH = Path(__file__).resolve().parents[1] / 'visual_summary.py'


def load_script():
    spec = importlib.util.spec_from_file_location('visual_summary_budget', SCRIPT_PATH)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod  # dataclasses look the module up while it loads
    spec.loader.exec_module(mod)
    return mod


vs = load_script()


def template(**kw):
    return vs.Template(
        build=lambda sc, spec: None,
        texts=lambda s: ([], [], []),
        shape='',
        use_when='',
        not_when='',
        fields={},
        example={},
        **kw,
    )


def test_default_cap_is_40():
    t = template()
    assert t.max_words == 40
    assert not t.exception


def test_override_within_cap_needs_a_justification():
    t = template(max_words=60, max_words_why='the format labels every part')
    assert t.max_words == 60
    assert t.exception
    with pytest.raises(ValueError, match='max_words_why'):
        template(max_words=50)


def test_override_above_60_is_rejected():
    with pytest.raises(ValueError, match='above the 60 cap'):
        template(max_words=61, max_words_why='too many')


def test_override_below_the_default_is_rejected():
    with pytest.raises(ValueError):
        template(max_words=30, max_words_why='fewer')


def test_every_registered_override_is_justified_and_capped():
    for name, t in vs.TEMPLATES.items():
        if name == 'map':  # the page overview keeps its own budget (MZY-348)
            assert t.max_words == vs.MAP_MAX_WORDS
            continue
        assert t.max_words <= vs.OVERRIDE_MAX_WORDS, name
        if t.max_words > vs.MAX_WORDS:
            assert t.max_words_why, name


def test_no_template_but_the_map_exceeds_40():
    """The real-page spike (MZY-413, MZY-414) found 60 words unnecessary; none uses it."""
    assert {n for n, t in vs.TEMPLATES.items() if t.exception} == {'map'}


def test_build_fails_above_the_default_cap():
    spokes = [{'label': 'a b c d', 'detail': 'e f g h'} for _ in range(6)]  # 48 words
    spec = {'template': 'hub', 'page': 'p', 'title': 't', 'center': 'c', 'spokes': spokes}
    errors, _ = vs.check_spec(spec)
    assert any('limit 40' in e for e in errors)


def wide_template(monkeypatch):
    why = 'a test format that labels every part'
    wide = template(max_words=60, max_words_why=why)
    wide.texts = lambda s: (s['labels'], [], [])
    monkeypatch.setitem(vs.TEMPLATES, 'wide', wide)


def spec_of(n_labels):
    return {'template': 'wide', 'page': 'p', 'title': 't', 'labels': ['a b c d'] * n_labels}


def test_build_fails_above_an_override_cap_and_names_it(monkeypatch):
    wide_template(monkeypatch)
    errors, _ = vs.check_spec(spec_of(12))  # 48 words: over 40, within the 60 exception
    assert errors == []
    errors, _ = vs.check_spec(spec_of(16))  # 64 words
    assert any('exception cap 60' in e for e in errors)


def test_schema_prints_the_effective_cap_and_flags_exceptions(capsys, monkeypatch):
    wide_template(monkeypatch)
    assert vs.cmd_schema('pipeline') == 0
    budget = json.loads(capsys.readouterr().out)['limits']['word_budget']
    assert budget == {'default': 40, 'cap': 40, 'exception': False}
    assert vs.cmd_schema('wide') == 0
    budget = json.loads(capsys.readouterr().out)['limits']['word_budget']
    assert budget['cap'] == 60
    assert budget['exception'] is True
    assert budget['justification']


@pytest.mark.parametrize('name', list(vs.TEMPLATES))
def test_every_example_fits_its_budget(name):
    errors, _ = vs.check_spec(vs.TEMPLATES[name].example)
    assert errors == []


def example_strings(name):
    return {x for x in vs.strings(vs.TEMPLATES[name].example) if vs.words(x) > 3}


@pytest.mark.parametrize('name', list(vs.TEMPLATES))
def test_a_copied_example_phrase_warns(name):
    phrases = example_strings(name)
    if not phrases:
        pytest.skip('no phrase longer than 3 words in this example')
    errors, warnings = vs.check_spec(vs.TEMPLATES[name].example)
    assert errors == []
    assert {w for w in warnings if w.startswith('example text copied')}
    copied = vs.copied_example_text({'x': sorted(phrases)[0]}, vs.TEMPLATES[name].example)
    assert copied == [sorted(phrases)[0]]


def test_short_example_phrases_do_not_warn():
    assert vs.copied_example_text({'a': 'Stage A'}, {'x': 'Stage A'}) == []


NEUTRAL_BAD = ('adstock', 'elasticity', 'brand', 'marketing', 'campaign', 'churn', 'ansoff')


@pytest.mark.parametrize('name', list(vs.TEMPLATES))
def test_examples_hold_placeholders_not_domain_claims(name):
    text = json.dumps(vs.TEMPLATES[name].example).lower()
    assert not [w for w in NEUTRAL_BAD if w in text]
    assert vs.TEMPLATES[name].example['page'] == 'example-page'
