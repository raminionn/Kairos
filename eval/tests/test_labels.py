import pytest

from eval.labels import LABELS_PATH, Label, load_labels, match, summary


def write(tmp_path, text):
    path = tmp_path / "labels.csv"
    path.write_text(text, encoding="utf-8")
    return path


def test_the_real_labels_file_loads():
    labels = load_labels(LABELS_PATH)
    assert set(labels) == {"podcast_test", "duck_cooking_short", "nike_ad", "spiderman_edit", "rocket_league"}
    assert all(label.expected_route in ("transcript", "vision", "both") for label in labels.values())
    assert all(label.expected_genre for label in labels.values())


def test_empty_cells_mean_not_labelled(tmp_path):
    path = write(tmp_path, "video,expected_route,expected_genre\nA Video,Both,\nb,,Gaming\n")
    assert load_labels(path) == {"a_video": Label("both", ""), "b": Label("", "gaming")}


def test_missing_file_gives_no_labels(tmp_path):
    assert load_labels(tmp_path / "nope.csv") == {}


@pytest.mark.parametrize("row,problem", [("x,audio,", "expected_route"), ("x,,podcast", "unknown genre")])
def test_bad_values_are_rejected(tmp_path, row, problem):
    with pytest.raises(ValueError, match=problem):
        load_labels(write(tmp_path, f"video,expected_route,expected_genre\n{row}\n"))


@pytest.mark.parametrize("expected,actual,result", [("both", "both", "yes"), ("both", "vision", "no"),
                                                    ("", "vision", ""), ("talk", "", "")])
def test_match(expected, actual, result):
    assert match(expected, actual) == result


def test_summary_counts_only_compared_rows():
    rows = [{"match": "yes"}, {"match": "no"}, {"match": "yes"}, {"match": ""}]
    assert summary("routes", rows) == "routes: 2/3 match, 1 not compared"
