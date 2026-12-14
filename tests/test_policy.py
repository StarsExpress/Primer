"""The policy loader: defaults, inheritance, and every way a wrong policy must stop the run."""

from __future__ import annotations

import pytest
from helpers import MINIMAL_POLICY, make_project, write_policy

from primer.policy import (
    REQUIRED,
    PolicyError,
    PolicyNotFound,
    load_policy,
    validate_required,
    validate_table,
)


def test_defaults_fill_every_key_the_policy_leaves_out(tmp_path):
    root = make_project(tmp_path)
    policy = load_policy(root)

    assert policy.root == root.resolve()
    assert policy.section("leak")["window_lines"] == 8
    assert policy.section("leak")["detectors"] == [
        "canary",
        "file_hash",
        "window",
        "long_line",
    ]
    # Reserved tables are carried through only when written, never invented here.
    assert "hooks" not in policy.data
    assert "canvas" not in policy.data


def test_a_policy_is_found_from_a_folder_below_it(tmp_path):
    root = make_project(tmp_path)
    deep = root / "content" / "deeper"
    deep.mkdir(parents=True)

    assert load_policy(deep).root == root.resolve()


def test_nearest_policy_wins_key_by_key_and_farther_ones_are_defaults(tmp_path):
    write_policy(tmp_path, "[leak]\nwindow_lines = 30\nwindow_min_distinct = 6\n")
    root = make_project(
        tmp_path, MINIMAL_POLICY + "\n[leak]\nwindow_min_distinct = 8\n"
    )
    policy = load_policy(root)

    assert policy.section("leak")["window_lines"] == 30
    assert policy.section("leak")["window_min_distinct"] == 8
    assert policy.root == root.resolve()
    assert len(policy.files) == 2


def test_no_policy_anywhere_is_an_error_not_a_pass(tmp_path):
    with pytest.raises(PolicyNotFound):
        load_policy(tmp_path)


def test_a_misspelled_key_is_refused_instead_of_ignored(tmp_path):
    root = make_project(tmp_path, MINIMAL_POLICY + "\n[leak]\nwindow_line = 30\n")

    with pytest.raises(PolicyError, match="leak.window_line"):
        load_policy(root)


def test_an_unknown_section_is_refused(tmp_path):
    root = make_project(tmp_path, MINIMAL_POLICY + "\n[leek]\nwindow_lines = 30\n")

    with pytest.raises(PolicyError, match="leek"):
        load_policy(root)


@pytest.mark.parametrize("bad_value", ['"8"', "true", "8.5"])
def test_a_value_of_the_wrong_type_is_refused(tmp_path, bad_value):
    root = make_project(
        tmp_path, MINIMAL_POLICY + f"\n[leak]\nwindow_lines = {bad_value}\n"
    )

    with pytest.raises(PolicyError, match="window_lines"):
        load_policy(root)


def test_a_list_must_hold_strings(tmp_path):
    root = make_project(tmp_path, MINIMAL_POLICY + "\n[leak]\ndetectors = [1, 2]\n")

    with pytest.raises(PolicyError, match="detectors"):
        load_policy(root)


def test_a_required_key_must_be_written(tmp_path):
    root = make_project(tmp_path, '[delivery]\nid = "T"\n')

    with pytest.raises(PolicyError, match="delivery.zip"):
        load_policy(root)


def test_an_unknown_detector_is_refused(tmp_path):
    root = make_project(
        tmp_path, MINIMAL_POLICY + '\n[leak]\ndetectors = ["canary", "magic"]\n'
    )

    with pytest.raises(PolicyError, match="magic"):
        load_policy(root)


def test_min_distinct_cannot_exceed_the_window(tmp_path):
    body = "\n[leak]\nwindow_lines = 4\nwindow_min_distinct = 5\n"
    root = make_project(tmp_path, MINIMAL_POLICY + body)

    with pytest.raises(PolicyError, match="window_min_distinct"):
        load_policy(root)


def test_forbidden_terms_are_refused_until_they_are_implemented(tmp_path):
    body = '\n[leak.forbidden_terms]\npatterns = ["private/"]\n'
    root = make_project(tmp_path, MINIMAL_POLICY + body)

    with pytest.raises(PolicyError, match="forbidden_terms"):
        load_policy(root)


def test_a_broken_toml_file_is_an_error(tmp_path):
    root = make_project(tmp_path, "[delivery\nid = ")

    with pytest.raises(PolicyError, match="cannot read policy"):
        load_policy(root)


def test_build_mode_must_be_known(tmp_path):
    root = make_project(tmp_path, MINIMAL_POLICY + '\n[build]\nmode = "zip"\n')

    with pytest.raises(PolicyError, match="build.mode"):
        load_policy(root)


@pytest.mark.parametrize(
    "requirement, passes",
    [
        (">=0.1", True),
        (">=0.1.0", True),
        (">= 0.1", True),
        (">=99.0", False),
        ("==0.1.0", False),
    ],
)
def test_the_engine_version_requirement(tmp_path, requirement, passes):
    body = f'[delivery]\nid = "T"\nzip = "T.zip"\nengine = "{requirement}"\n'
    root = make_project(tmp_path, body)

    if passes:
        assert load_policy(root).section("delivery")["engine"] == requirement

    else:
        with pytest.raises(PolicyError, match="engine"):
            load_policy(root)


# ---- the split: reserved tables ----------------------------------------------------------------


def test_a_reserved_table_is_carried_through_untouched(tmp_path):
    body = (
        MINIMAL_POLICY
        + '\n[sandbox]\nprovider = "local"\n\n[canvas]\ntheme = "light"\n'
    )
    root = make_project(tmp_path, body)
    policy = load_policy(root)

    assert policy.section("sandbox") == {"provider": "local"}
    assert policy.section("canvas") == {"theme": "light"}


def test_a_reserved_table_is_not_validated_here(tmp_path):
    root = make_project(tmp_path, MINIMAL_POLICY + "\n[sandbox]\nnot_our_business = [1, 2]\n")

    assert load_policy(root).section("sandbox")["not_our_business"] == [1, 2]


def test_a_reserved_name_must_still_be_a_table(tmp_path):
    root = make_project(tmp_path, 'sandbox = "local"\n' + MINIMAL_POLICY)

    with pytest.raises(PolicyError, match="must be a table"):
        load_policy(root)


def test_sandbox_is_no_longer_a_gate_check(tmp_path):
    root = make_project(
        tmp_path, MINIMAL_POLICY + '\n[gate]\nchecks = ["pytest", "sandbox"]\n'
    )

    with pytest.raises(PolicyError, match="gate.checks entry 'sandbox'"):
        load_policy(root)


@pytest.mark.parametrize("name", ["format", "style", "names"])
def test_the_appearance_checks_are_no_longer_gate_checks(tmp_path, name):
    root = make_project(
        tmp_path, MINIMAL_POLICY + f'\n[gate]\nchecks = ["pytest", "{name}"]\n'
    )

    with pytest.raises(PolicyError, match=f"gate.checks entry '{name}'"):
        load_policy(root)


def test_validate_table_is_public_for_a_companion_schema(tmp_path):
    schema = {"provider": "local", "timeout_seconds": 1}
    source = tmp_path / "policy.toml"

    validate_table({"provider": "example", "timeout_seconds": 5}, schema, "sandbox", source)

    with pytest.raises(PolicyError, match="sandbox.timeout_seconds"):
        validate_table({"provider": "example", "timeout_seconds": "5"}, schema, "sandbox", source)


def test_validate_required_is_public_for_a_companion_schema():
    schema = {"provider": REQUIRED}

    validate_required({"provider": "local"}, schema, "sandbox")

    with pytest.raises(PolicyError, match="sandbox.provider"):
        validate_required({"provider": ""}, schema, "sandbox")
