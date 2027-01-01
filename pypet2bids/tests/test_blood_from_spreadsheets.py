import pandas
import pytest

from pypet2bids.pet_metadata import PET_metadata
from pypet2bids.update_json_pet_file import check_json, get_metadata_from_spreadsheet

nan = float("nan")

# the metabolites are measured less often than the radioactivity
BLOOD = pandas.DataFrame(
    {
        "time": [0, 30, 60, 120, 300, 600],
        "plasma_radioactivity": [0.0, 20.1, 35.2, 18.3, 9.4, 6.5],
        "metabolite_parent_fraction": [nan, nan, 0.95, nan, 0.8, 0.6],
        "whole_blood_radioactivity": [0.0, 15.0, 28.0, 14.0, 7.0, 5.0],
    }
)
PLASMA = pandas.DataFrame(
    {"time": [10, 30, 60], "plasma_radioactivity": [5.0, 20.1, 35.2]}
)
METABOLITES = pandas.DataFrame(
    {"time": [30, 60, 300], "metabolite_parent_fraction": [0.99, 0.95, 0.8]}
)
PLASMA_AND_METABOLITES = pandas.DataFrame(
    {
        "time": [10, 30, 60, 300],
        "plasma_radioactivity": [5.0, 20.1, 35.2, nan],
        "metabolite_parent_fraction": [nan, 0.99, 0.95, 0.8],
    }
)


def write_sheets(path, *sheets):
    with pandas.ExcelWriter(path) as writer:
        for index, sheet in enumerate(sheets):
            sheet.to_excel(writer, sheet_name=f"sheet{index}", index=False)
    return path


def read_blood(path, **kwargs):
    metadata = get_metadata_from_spreadsheet(path, path.parent, **kwargs)
    return pandas.DataFrame(metadata["blood_tsv"])


def assert_same_samples(result, expected):
    pandas.testing.assert_frame_equal(
        result[list(expected.columns)], expected, check_dtype=False
    )


@pytest.mark.parametrize("extension", ["xlsx", "tsv", "csv"])
def test_blood_values_stay_with_their_time(tmp_path, extension):
    path = tmp_path / f"blood.{extension}"
    if extension == "xlsx":
        write_sheets(path, BLOOD)
    else:
        BLOOD.to_csv(path, sep="\t" if extension == "tsv" else ",", index=False)

    assert_same_samples(read_blood(path), BLOOD)


def test_empty_rows_are_ignored(tmp_path):
    # the other columns of a spreadsheet can be longer than the blood columns
    sheet = BLOOD.reindex(range(10))
    sheet["FrameDuration"] = 60

    assert_same_samples(read_blood(write_sheets(tmp_path / "a.xlsx", sheet)), BLOOD)


def test_single_blood_sample(tmp_path):
    path = write_sheets(tmp_path / "a.xlsx", PLASMA.iloc[:1])

    assert_same_samples(read_blood(path), PLASMA.iloc[:1])


@pytest.mark.parametrize("n_rows", [1, 3, 10])
def test_sheets_of_different_lengths(tmp_path, n_rows):
    scan = pandas.DataFrame({"FrameDuration": [60] * n_rows})
    for sheets in ((scan, BLOOD), (BLOOD, scan)):
        path = write_sheets(tmp_path / "a.xlsx", *sheets)
        metadata = get_metadata_from_spreadsheet(path, tmp_path)

        assert_same_samples(pandas.DataFrame(metadata["blood_tsv"]), BLOOD)
        expected = [60] * n_rows if n_rows > 1 else 60
        assert metadata["nifti_json"]["FrameDuration"] == expected


def test_blood_sheets_with_different_times(tmp_path):
    path = write_sheets(tmp_path / "a.xlsx", PLASMA, METABOLITES)

    assert_same_samples(read_blood(path), PLASMA_AND_METABOLITES)


def test_blood_files_with_different_times(tmp_path):
    PLASMA.to_csv(tmp_path / "plasma_pet.tsv", sep="\t", index=False)
    METABOLITES.to_csv(tmp_path / "metabolites_pet.tsv", sep="\t", index=False)

    metadata = get_metadata_from_spreadsheet(tmp_path, tmp_path)

    assert_same_samples(pandas.DataFrame(metadata["blood_tsv"]), PLASMA_AND_METABOLITES)


def test_blood_sheets_with_the_same_time_column(tmp_path):
    path = write_sheets(
        tmp_path / "a.xlsx",
        BLOOD[["time", "plasma_radioactivity"]],
        BLOOD[["time", "metabolite_parent_fraction", "whole_blood_radioactivity"]],
    )

    assert_same_samples(read_blood(path), BLOOD)


def test_blood_sheets_with_the_same_times_in_different_rows(tmp_path):
    # the first row of the second sheet doesn't contain blood data
    shifted = METABOLITES.assign(time=PLASMA["time"]).reindex(range(4)).shift(1)
    shifted["FrameDuration"] = 60
    path = write_sheets(tmp_path / "a.xlsx", PLASMA, shifted)

    expected = PLASMA.assign(metabolite_parent_fraction=[0.99, 0.95, 0.8])
    assert_same_samples(read_blood(path), expected)


def test_measurement_in_several_blood_sheets(tmp_path):
    # the values of the last sheet are used, without adding samples that are only in the first one
    corrected = pandas.DataFrame(
        {"time": [10, 60], "plasma_radioactivity": [6.0, 36.0]}
    )
    path = write_sheets(tmp_path / "a.xlsx", PLASMA, corrected)

    assert_same_samples(read_blood(path), corrected)


@pytest.mark.parametrize(
    "table, message",
    [
        (METABOLITES.assign(time=[30, 30, 300]), "not unique"),
        (METABOLITES.assign(time=[30, None, 300]), "don't have a time"),
        (METABOLITES.drop(columns="time"), "don't have a time"),
    ],
)
def test_blood_sheets_that_cannot_be_matched(tmp_path, table, message):
    whole_blood = pandas.DataFrame(
        {"time": [5, 15], "whole_blood_radioactivity": [1, 2]}
    )
    path = write_sheets(tmp_path / "a.xlsx", PLASMA, whole_blood, table)

    with pytest.raises(ValueError, match=message):
        read_blood(path)


def test_blood_files_without_a_time_column(tmp_path):
    # there is no way to know which samples are missing in the second file
    PLASMA.to_csv(tmp_path / "plasma_pet.tsv", sep="\t", index=False)
    METABOLITES[["metabolite_parent_fraction"]].iloc[:2].to_csv(
        tmp_path / "metabolites_pet.tsv", sep="\t", index=False
    )

    with pytest.raises(ValueError, match="must have the same length"):
        get_metadata_from_spreadsheet(tmp_path, tmp_path)


def test_blood_columns_of_different_lengths(tmp_path):
    path = write_sheets(tmp_path / "a.xlsx", PLASMA)

    with pytest.raises(ValueError, match="must have the same length"):
        read_blood(path, whole_blood_radioactivity=[1.0, 2.0])


def test_check_json_keeps_blood_fields(tmp_path):
    json_file = tmp_path / "sub-01_pet.json"
    json_file.write_text("{}")
    path = write_sheets(tmp_path / "a.xlsx", BLOOD)

    missing = check_json(json_file, silent=True)

    assert "plasma_radioactivity" not in missing
    assert "blood_recording_fields" in PET_metadata
    assert_same_samples(read_blood(path), BLOOD)
