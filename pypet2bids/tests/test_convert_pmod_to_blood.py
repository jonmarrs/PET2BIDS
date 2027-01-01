import json
import tempfile

import pandas
import pytest
import pathlib
import os
from unittest.mock import Mock, patch
from pypet2bids.convert_pmod_to_blood import PmodToBlood, type_cast_cli_input
from pypet2bids.helper_functions import open_meta_data

# resolving paths for the opening of test data, for this module test data is contained in the spreadsheet_conversion
# folder at the top level of the project repository
this_files_parent_dir = os.path.dirname(os.path.abspath(__file__))
project_dir = pathlib.Path(this_files_parent_dir).parent.parent


def test_type_cast_cli_input():
    assert True == type_cast_cli_input("true")
    assert True == type_cast_cli_input("t")
    assert True == type_cast_cli_input("True")
    assert False == type_cast_cli_input("f")
    assert False == type_cast_cli_input("false")
    assert False == type_cast_cli_input("False")
    assert [1, 2, 3] == type_cast_cli_input("[1, 2, 3]")
    assert [1.0, 2, 3] == type_cast_cli_input("[1.0, 2, 3]")
    assert [1.0, 2.0, 3.0] == type_cast_cli_input("[1.0, 2.0, 3.0]")
    assert ["a", "b"] == type_cast_cli_input("['a', 'b']")
    assert {"a": "b"} == type_cast_cli_input("{'a': 'b'}")
    assert 1 == type_cast_cli_input("1")
    assert 1.0 == type_cast_cli_input("1.0")
    assert "string" == type_cast_cli_input("string")


@pytest.fixture()
def Ex_bld_whole_blood_only_files():
    """
    Only collects blood and plasma files from the folder Ex_bld_whole_blood_only_files as they are all that exist there.
    :return: two files
    :rtype: dict
    """
    pmod_blood_dir = os.path.join(
        project_dir,
        "spreadsheet_conversion",
        "blood",
        "pmod",
        "Ex_bld_wholeblood_and_plasma_only",
    )
    bld_files = [
        os.path.join(pmod_blood_dir, bld)
        for bld in os.listdir(pmod_blood_dir)
        if pathlib.Path(bld).suffix == ".bld"
    ]
    blood_files = {"plasma": [], "whole": []}
    for index, bld_file in enumerate(bld_files):
        for key in blood_files.keys():
            if key in pathlib.Path(bld_file).name:
                blood_files[key].append(bld_file)

    yield blood_files


@pytest.fixture()
def Ex_bld_manual_and_autosampled_mixed():
    """
    Collects parent fraction, plasma activity, and whole blood activity from folder Ex_bld_manual_and_autosampled_mixed
    :return: three bld files
    :rtype: dict
    """
    pmod_blood_dir = os.path.join(
        project_dir,
        "spreadsheet_conversion",
        "blood",
        "pmod",
        "Ex_bld_manual_and_autosampled_mixed",
    )
    bld_files = [
        os.path.join(pmod_blood_dir, bld)
        for bld in os.listdir(pmod_blood_dir)
        if pathlib.Path(bld).suffix == ".bld"
    ]

    pop_indexes = []
    for f in bld_files:
        if "ratio" in str(f).lower():
            pop_indexes.append(f)

    for pop in pop_indexes:
        bld_files.remove(pop)

    blood_files = {"plasma": [], "whole": [], "parent": []}
    for index, bld_file in enumerate(bld_files):
        for key in blood_files.keys():
            if key in str(pathlib.Path(bld_file).name).lower():
                blood_files[key].append(bld_file)

    yield blood_files


@pytest.fixture()
def Ex_txt_manual_and_autosampled_mixed():
    """
    Collects parent fraction, plasma activity, and whole blood activity from folder Ex_bld_manual_and_autosampled_mixed
    :return: three bld files
    :rtype: dict
    """
    pmod_blood_dir = os.path.join(
        project_dir,
        "spreadsheet_conversion",
        "blood",
        "pmod",
        "Ex_txt_manual_and_autosampled_mixed",
    )

    bld_files = [
        os.path.join(pmod_blood_dir, bld)
        for bld in os.listdir(pmod_blood_dir)
        if pathlib.Path(bld).suffix == ".txt"
    ]

    blood_files = {"plasma": [], "whole": [], "parent": []}
    for index, bld_file in enumerate(bld_files):
        for key in blood_files.keys():
            # the name of each file starts with its content, PlasmaWholeBloodRatio.txt isn't a whole blood file
            if str(pathlib.Path(bld_file).name).lower().startswith(key):
                blood_files[key].append(bld_file)

    yield blood_files


class TestPmodToBlood:
    def test_load_bld_files_blood_only(self, Ex_bld_whole_blood_only_files):
        kwargs_input = {
            "whole_blood_activity_collection_method": "automatic",
            "parent_fraction_collection_method": "automatic",
            "plasma_activity_collection_method": "automatic",
        }
        with tempfile.TemporaryDirectory() as tempdir:
            pmod_to_blood = PmodToBlood(
                whole_blood_activity=pathlib.Path(
                    Ex_bld_whole_blood_only_files["whole"][0]
                ),
                plasma_activity=pathlib.Path(
                    Ex_bld_whole_blood_only_files["plasma"][0]
                ),
                output_path=pathlib.Path(tempdir),
                **kwargs_input,
            )

    def test_load_bld_files_mixed(self, Ex_bld_manual_and_autosampled_mixed):
        kwargs_input = {
            "whole_blood_activity_collection_method": "automatic",
            "parent_fraction_collection_method": "manual",
            "plasma_activity_collection_method": "automatic",
        }

        with tempfile.TemporaryDirectory() as tempdir:
            pmod_to_blood = PmodToBlood(
                whole_blood_activity=pathlib.Path(
                    Ex_bld_manual_and_autosampled_mixed["whole"][0]
                ),
                plasma_activity=pathlib.Path(
                    Ex_bld_manual_and_autosampled_mixed["plasma"][0]
                ),
                parent_fraction=pathlib.Path(
                    Ex_bld_manual_and_autosampled_mixed["parent"][0]
                ),
                output_path=tempdir,
                **kwargs_input,
            )

    def test_bld_output_manual_popped_values(self, Ex_bld_manual_and_autosampled_mixed):
        kwargs_input = {
            "whole_blood_activity_collection_method": "automatic",
            "parent_fraction_collection_method": "manual",
            "plasma_activity_collection_method": "automatic",
        }

        # test bld (pmod files first)
        with tempfile.TemporaryDirectory() as tempdir:
            pmod_to_blood = PmodToBlood(
                whole_blood_activity=pathlib.Path(
                    Ex_bld_manual_and_autosampled_mixed["whole"][0]
                ),
                plasma_activity=pathlib.Path(
                    Ex_bld_manual_and_autosampled_mixed["plasma"][0]
                ),
                parent_fraction=pathlib.Path(
                    Ex_bld_manual_and_autosampled_mixed["parent"][0]
                ),
                output_path=tempdir,
                **kwargs_input,
            )

            created_files = [
                pathlib.Path(os.path.join(tempdir, created))
                for created in os.listdir(pathlib.Path(tempdir))
            ]
            assert (
                len(
                    [
                        created
                        for created in created_files
                        if "automatic" in created.name
                    ]
                )
                >= 1
            )
            assert (
                len([created for created in created_files if "manual" in created.name])
                >= 1
            )

            for f in created_files:
                if "manual" in f.name and f.suffix == ".tsv":
                    manual_df = pandas.read_csv(f, sep="\t")

                    assert "plasma_radioactivity" in manual_df.columns
                    assert "whole_blood_radioactivity" in manual_df.columns

    def test_load_txt_files_mixed(self, Ex_txt_manual_and_autosampled_mixed):
        kwargs_input = {
            "whole_blood_activity_collection_method": "automatic",
            "parent_fraction_collection_method": "manual",
            "plasma_activity_collection_method": "manual",
        }
        with tempfile.TemporaryDirectory() as tempdir:
            pmod_to_blood = PmodToBlood(
                whole_blood_activity=pathlib.Path(
                    Ex_txt_manual_and_autosampled_mixed["whole"][0]
                ),
                plasma_activity=pathlib.Path(
                    Ex_txt_manual_and_autosampled_mixed["plasma"][0]
                ),
                parent_fraction=pathlib.Path(
                    Ex_txt_manual_and_autosampled_mixed["parent"][0]
                ),
                output_path=tempdir,
                **kwargs_input,
            )

    def test_txt_output_manual_popped_values(self, Ex_txt_manual_and_autosampled_mixed):
        kwargs_input = {
            "whole_blood_activity_collection_method": "automatic",
            "parent_fraction_collection_method": "manual",
            "plasma_activity_collection_method": "manual",
        }
        # next test txt files
        with tempfile.TemporaryDirectory() as tempdir:
            pmod_to_blood = PmodToBlood(
                whole_blood_activity=pathlib.Path(
                    Ex_txt_manual_and_autosampled_mixed["whole"][0]
                ),
                plasma_activity=pathlib.Path(
                    Ex_txt_manual_and_autosampled_mixed["plasma"][0]
                ),
                parent_fraction=pathlib.Path(
                    Ex_txt_manual_and_autosampled_mixed["parent"][0]
                ),
                output_path=tempdir,
                **kwargs_input,
            )

            created_files = [
                pathlib.Path(os.path.join(tempdir, created))
                # the manual file has to be read before the automatic one
                for created in sorted(os.listdir(tempdir), reverse=True)
            ]
            assert (
                len(
                    [
                        created
                        for created in created_files
                        if "automatic" in created.name
                    ]
                )
                >= 1
            )
            assert (
                len([created for created in created_files if "manual" in created.name])
                >= 1
            )

            for f in created_files:
                if "manual" in f.name and f.suffix == ".tsv":
                    manual_df = pandas.read_csv(f, sep="\t")

                    # we want to calculate plasma radioactivity if we have whole blood and parent fraction, for the
                    # manual blood file at least
                    assert "plasma_radioactivity" in manual_df.columns
                    assert "whole_blood_radioactivity" in manual_df.columns
                    assert "metabolite_parent_fraction" in manual_df.columns
                    assert len(manual_df["plasma_radioactivity"]) == len(
                        manual_df["metabolite_parent_fraction"]
                    )

                if "auto" in f.name and f.suffix == ".tsv":
                    automatic_df = pandas.read_csv(f, sep="\t")
                    original_whole_blood = open_meta_data(
                        Ex_txt_manual_and_autosampled_mixed["whole"][0]
                    )
                    assert "whole_blood_radioactivity" in automatic_df.columns
                    assert len(automatic_df) + len(manual_df) == len(
                        original_whole_blood
                    )


AUTOMATIC_TIMES = [0, 10, 20, 30, 60, 90, 120, 300, 600, 1800]


def whole_blood_at(time):
    # a different value for each time
    return 1000.0 - time / 2


@pytest.fixture()
def convert(tmp_path):
    """
    Writes PMOD files, converts them and returns the automatic and manual tsv files
    """

    def _convert(
        whole,
        plasma,
        parent,
        whole_method="automatic",
        plasma_method="manual",
        ratio=False,
    ):
        columns = {
            "whole": "whole-blood[kBq/cc]",
            "ratio" if ratio else "plasma": "plasma[kBq/cc]",
            "parent": "parent-fraction[1/1]",
        }
        paths = []
        for (name, column), samples in zip(columns.items(), (whole, plasma, parent)):
            name = "plasma_whole_blood_ratio" if name == "ratio" else name
            paths.append(tmp_path / f"{name}.bld")
            pandas.DataFrame(
                {"time[seconds]": samples.keys(), column: samples.values()}
            ).to_csv(paths[-1], sep="\t", index=False)

        PmodToBlood(
            whole_blood_activity=paths[0],
            plasma_activity=paths[1],
            parent_fraction=paths[2],
            output_path=tmp_path,
            output_json=True,
            DispersionCorrected="false",
            whole_blood_activity_collection_method=whole_method,
            plasma_activity_collection_method=plasma_method,
            parent_fraction_collection_method="manual",
        )
        return [
            pandas.read_csv(path, sep="\t")
            for path in sorted(tmp_path.glob("recording-*_blood.tsv"))
        ]

    return _convert


def samples(dataframe, column):
    # returns the values that were measured, for each time
    return dataframe.set_index("time")[column].dropna().to_dict()


class TestSamplingTimes:
    whole = {time: whole_blood_at(time) for time in AUTOMATIC_TIMES}
    parent = {120: 0.9, 600: 0.6, 1800: 0.3}

    @pytest.mark.parametrize(
        "plasma_times", [[60, 120, 300, 600, 1800], [60, 120, 300], [120, 1800], [600]]
    )
    def test_manual_samples_at_different_times(self, convert, plasma_times):
        plasma = {time: 5.0 + time for time in plasma_times}
        automatic, manual = convert(self.whole, plasma, self.parent)

        assert samples(manual, "plasma_radioactivity") == plasma
        assert samples(manual, "metabolite_parent_fraction") == self.parent
        whole = samples(manual, "whole_blood_radioactivity")
        assert whole == {time: whole_blood_at(time) for time in self.parent}
        whole.update(samples(automatic, "whole_blood_radioactivity"))
        assert whole == self.whole

    @pytest.mark.parametrize("first", [0, 2])
    def test_automatic_samples_at_different_times(self, convert, first):
        # plasma and whole blood have the same number of samples if first is 0
        plasma = {time: 5.0 + time for time in AUTOMATIC_TIMES[first:]}
        automatic, manual = convert(
            self.whole, plasma, self.parent, plasma_method="automatic"
        )

        for column, expected in {
            "whole_blood_radioactivity": self.whole,
            "plasma_radioactivity": plasma,
        }.items():
            manual_samples = samples(manual, column)
            automatic_samples = samples(automatic, column)
            assert set(manual_samples) == set(self.parent)
            assert {**manual_samples, **automatic_samples} == expected

    def test_radioactivity_equal_to_a_sampling_time(self, convert):
        whole = {**self.whole, 10: 120.0, 20: 600.0}
        plasma = {time: 5.0 + time for time in self.parent}
        _, manual = convert(whole, plasma, self.parent)

        assert samples(manual, "whole_blood_radioactivity") == {
            time: whole[time] for time in self.parent
        }

    def test_plasma_to_whole_blood_ratio(self, convert):
        ratio = {60: 1.5, 120: 1.25, 600: 2.0, 1800: 3.0}
        _, manual = convert(self.whole, ratio, self.parent, ratio=True)

        assert samples(manual, "plasma_radioactivity") == {
            time: value * whole_blood_at(time) for time, value in ratio.items()
        }

    def test_plasma_to_whole_blood_ratio_only_manual(self, convert):
        whole = {time: whole_blood_at(time) for time in self.parent}
        ratio = {120: 1.25, 600: 2.0, 1800: 3.0}
        (manual,) = convert(
            whole, ratio, self.parent, whole_method="manual", ratio=True
        )

        assert samples(manual, "plasma_radioactivity") == {
            time: value * whole_blood_at(time) for time, value in ratio.items()
        }

    def test_ratio_without_whole_blood_sample(self, convert):
        with pytest.raises(Exception, match="No whole blood sample was found at 200"):
            convert(
                self.whole, {200: 1.5, 600: 2.0, 1800: 3.0}, self.parent, ratio=True
            )

    @pytest.mark.parametrize("difference, rows", [(0.018, 3), (1, 4)])
    def test_similar_times(self, convert, difference, rows):
        # times are often rounded, e.g. 10.0003 minutes, but samples collected at other times are kept separate
        plasma = {120: 5.0, 600 + difference: 6.0, 1800: 7.0}
        _, manual = convert(self.whole, plasma, self.parent)

        assert len(manual) == rows
        assert manual.notna().all(axis=None) == (rows == 3)

    def test_plasma_sample_missing(self, convert):
        # there is a plasma sample at time 0, the missing one is at 600 s
        parent = {0: 1.0, **self.parent}
        plasma = {0: 2.0, 120: 5.0, 1800: 7.0}
        _, manual = convert(self.whole, plasma, parent)

        assert samples(manual, "plasma_radioactivity") == plasma
        assert samples(manual, "metabolite_parent_fraction") == parent

    def test_whole_blood_sample_missing(self, convert):
        # there is no whole blood sample at time 0 or 1700
        whole = {time: value for time, value in self.whole.items() if time > 0}
        parent = {0: 1.0, 120: 0.9, 600: 0.6, 1700: 0.3}
        _, manual = convert(whole, {time: 5.0 for time in parent}, parent)

        assert set(samples(manual, "whole_blood_radioactivity")) == {120, 600}
        assert samples(manual, "metabolite_parent_fraction") == parent

    def test_json(self, convert, tmp_path):
        plasma = {time: 5.0 + time for time in self.parent}
        _, manual = convert(self.whole, plasma, self.parent)
        sidecar = json.loads((tmp_path / "blood.json").read_text())

        assert set(manual.columns) <= set(sidecar)
        for field in ("WholeBloodAvail", "PlasmaAvail", "MetaboliteAvail"):
            assert sidecar[field] is True
        assert sidecar["DispersionCorrected"] is False
        for column in ("whole_blood_radioactivity", "plasma_radioactivity"):
            assert sidecar[column]["Units"] == "kBq/mL"
