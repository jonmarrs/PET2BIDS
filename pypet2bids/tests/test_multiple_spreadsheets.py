import json
import pathlib

import pandas
import pytest

from pypet2bids.helper_functions import transform_row_to_dict
from pypet2bids.multiple_spreadsheets import (
    read_multi_subject_spreadsheets,
    write_multi_subject_spreadsheets,
)

EXAMPLES = (
    pathlib.Path(__file__).parents[2] / "spreadsheet_conversion" / "many_subjects_sheet"
)


@pytest.fixture
def read_subjects(tmp_path):
    """Writes the general and the subjects spreadsheets, and reads them"""

    def _read_subjects(subjects, **general):
        general_path = tmp_path / "general.xlsx"
        subjects_path = tmp_path / "subjects.xlsx"
        pandas.DataFrame({"TracerName": ["PIB"], **general}).to_excel(
            general_path, index=False
        )
        pandas.DataFrame(subjects).to_excel(subjects_path, index=False)
        return read_multi_subject_spreadsheets(general_path, subjects_path)

    return _read_subjects


def test_example_spreadsheets():
    general_path = EXAMPLES / "scanner_metadata_example.xlsx"
    subjects_path = EXAMPLES / "subjects_metadata_example.xlsx"
    table = pandas.read_excel(subjects_path)

    subjects = read_multi_subject_spreadsheets(general_path, subjects_path)

    assert list(subjects) == [f"sub-0{i}" for i in range(1, 10)]
    for row, fields in enumerate(subjects.values()):
        expected = transform_row_to_dict(row, table)
        for column in ("InjectedRadioactivity", "InjectedMass", "TimeZero"):
            assert fields[column] == expected[column]

    # see the README of the examples: the frames are different for sub-01, and the decay correction factors are only
    # available for sub-03
    assert (
        subjects["sub-01"]["FrameTimesStart"] != subjects["sub-02"]["FrameTimesStart"]
    )
    assert (
        subjects["sub-02"]["FrameTimesStart"] == subjects["sub-09"]["FrameTimesStart"]
    )
    assert [s for s in subjects if "DecayCorrectionFactor" in subjects[s]] == ["sub-03"]


def test_subject_ids_that_contain_each_other(read_subjects):
    subjects = read_subjects(
        {"participant_id": ["sub-10", "sub-1"], "InjectedRadioactivity": [410, 401]}
    )

    assert subjects["sub-10"]["InjectedRadioactivity"] == 410
    assert subjects["sub-1"]["InjectedRadioactivity"] == 401


def test_empty_cells_and_zeros(read_subjects):
    subjects = read_subjects(
        {
            "participant_id": ["sub-01", "sub-02", "sub-03"],
            "InjectionStart": [None, 0, 5],
        },
        InjectionStart=[10],
    )

    # the general value is only used if the cell is empty
    assert [s["InjectionStart"] for s in subjects.values()] == [10, 0, 5]


@pytest.mark.parametrize(
    "create_bids_tree, folder", [(True, "sub-01/{session}/pet/"), (False, "")]
)
@pytest.mark.parametrize(
    "columns",
    [
        {"participant_id": ["sub-01/ses-a", "sub-01/ses-b"]},
        {"participant_id": ["sub-01", "sub-01"], "session_id": ["ses-a", "ses-b"]},
    ],
)
def test_several_sessions(tmp_path, read_subjects, columns, create_bids_tree, folder):
    subjects = read_subjects({**columns, "InjectedRadioactivity": [401, 402]})
    write_multi_subject_spreadsheets(subjects, tmp_path, create_bids_tree)

    for session, expected in {"ses-a": 401, "ses-b": 402}.items():
        path = tmp_path / folder.format(session=session) / f"sub-01_{session}_pet.json"
        assert json.loads(path.read_text())["InjectedRadioactivity"] == expected


def test_write_session_from_fields(tmp_path):
    fields = {"session_id": "ses-a", "InjectedRadioactivity": 401}
    write_multi_subject_spreadsheets({"sub-01": fields}, tmp_path, True)

    assert (tmp_path / "sub-01" / "ses-a" / "pet" / "sub-01_ses-a_pet.json").is_file()


def test_duplicated_subject(read_subjects):
    with pytest.raises(ValueError, match="sub-01 is present in several rows"):
        read_subjects(
            {"participant_id": ["sub-01", "sub-01"], "InjectedRadioactivity": [1, 2]}
        )
