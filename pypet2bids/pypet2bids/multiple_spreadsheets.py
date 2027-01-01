import copy
from json_maj.main import JsonMAJ
import pathlib
import pandas
import typing
import os
import argparse

from numpy.lib.recfunctions import require_fields

try:
    import pypet2bids.helper_functions as helper_functions
    import pypet2bids.pet_metadata as pet_metadata
except ModuleNotFoundError:
    import helper_functions
    import pet_metadata


def read_multi_subject_spreadsheets(
    general_metadata_spreadsheet: pathlib.Path,
    multiple_subject_spreadsheet: pathlib.Path,
    **kwargs,
) -> dict:
    """
    Reads in two spreadsheets as formatted in PET2BIDS/spreadsheet_conversion/many_subject_sheets,
    generic (scanner or subject independent data is supplied via the first argument and subject
    specific data is supplied via the second argument.

    :param general_metadata_spreadsheet: path to a metadata spreadsheet containing bids fields as columns
        with values below
    :type general_metadata_spreadsheet: file path
    :param multiple_subject_spreadsheet: path to multi subject spreadsheet containing a subject id, participant id,
        subject, or participant column consisting of paths to subject folders/files.
    :type multiple_subject_spreadsheet: file path
    :param kwargs: additional key pair arguments to pass on, these get applied generally
        just like the first spreadsheet. e.g. TimeZero=12:12:12, SpecificRadioactivity=3
    :type kwargs: string or dict
    :return: dictionary of subject data extracted from each spreadsheet along with any additional
        kwargs supplied, the keys are the subject ids, followed by the session ids if there are any,
        e.g. sub-01 or sub-01_ses-01
    :rtype: dict

    Anthony Galassi
    Copyright Open NeuroPET team

    """

    required_fields = pet_metadata.PET_metadata

    if (
        general_metadata_spreadsheet.is_file()
        and multiple_subject_spreadsheet.is_file()
    ):
        general_metadata = helper_functions.single_spreadsheet_reader(
            general_metadata_spreadsheet
        )
        multiple_subject_metadata = helper_functions.open_meta_data(
            multiple_subject_spreadsheet
        )

        column_set = set(
            list(general_metadata.keys()) + list(multiple_subject_metadata.columns)
        )

        column_set = list(column_set)

        # assert required columns are in input spreadsheets
        for k in required_fields.keys():
            for field in required_fields[k]:
                field_exists = field in column_set
                if k == "mandatory" and not field_exists:
                    helper_functions.logging.warning(
                        f"Input spreadsheet(s) {general_metadata_spreadsheet} and "
                        f"{multiple_subject_spreadsheet} are missing required column {field}"
                    )
                elif k == "recommended" and not field_exists:
                    helper_functions.logging.info(
                        f"Input spreadsheet(s) {general_metadata_spreadsheet} and "
                        f"{multiple_subject_spreadsheet} are missing recommended column {field}"
                    )
                elif k == "optional":
                    helper_functions.logging.info(
                        f"Input spreadsheet(s) {general_metadata_spreadsheet} and "
                        f"{multiple_subject_spreadsheet} are missing optional column {field}"
                    )

        # check to see if there's a subject column in the multi subject data
        accepted_column_names = [
            "participant_id",
            "participant",
            "subject",
            "subject_id",
        ]
        found_column_names = []
        for acceptable in accepted_column_names:
            if acceptable in multiple_subject_metadata.columns:
                found_column_names.append(acceptable)

        if len(found_column_names) != 1:
            error_message = (
                f"multi-subject_spreadsheet: {multiple_subject_spreadsheet} must contain only one column "
                f"of the following names: "
            )
            for name in accepted_column_names:
                error_message += name + " "
            error_message += f"\nContains these instead {found_column_names}."
            raise Exception(error_message)
        else:
            subject_column = found_column_names[0]

        # collect all subject id's
        subject_metadata = {}
        for row, subject in enumerate(multiple_subject_metadata[subject_column]):
            subject_id = helper_functions.collect_bids_part("sub", subject)
            session_id = helper_functions.collect_bids_part("ses", subject)
            if subject_id:
                # each subject needs its own copy, otherwise its values are replaced by those of the next subjects
                fields = copy.deepcopy(general_metadata)
                if session_id:
                    fields["session_id"] = session_id
                if kwargs:
                    fields.update(**kwargs)

                subject_data_from_row = helper_functions.transform_row_to_dict(
                    row, multiple_subject_metadata
                )
                for k, v in subject_data_from_row.items():
                    # the general value is used if the cell is empty
                    is_empty = pandas.api.types.is_scalar(v) and pandas.isna(v)
                    if k != subject_column and not is_empty:
                        fields[k] = v

                key = subject_id
                if fields.get("session_id", None):
                    key += f"_{fields['session_id']}"
                if key in subject_metadata:
                    raise ValueError(
                        f"{key} is present in several rows of {multiple_subject_spreadsheet}"
                    )
                subject_metadata[key] = fields

        return subject_metadata

    else:
        missing_files = [
            missing
            for missing in (general_metadata_spreadsheet, multiple_subject_spreadsheet)
            if not missing.is_file()
        ]
        error_message = f"Missing "
        for m in missing_files:
            error_message += f"{m=}".split("=")[0]
            error_message += f" {m}"
        raise Exception(error_message)


def write_multi_subject_spreadsheets(
    subjects: dict,
    output_path: typing.Union[str, pathlib.Path],
    create_bids_tree: bool = False,
) -> None:
    """
    Writes out a dictionary of subjects to a series of json files, if files exist updates
    them with new values obtained from spreadsheets.

    :param subjects: subject dictionary with subject id (and session id if there is one) as primary keys and all
        bids fields as values, see read_multi_subject_spreadsheets
    :type subjects: dict
    :param output_path: path to write out files to, very much required
    :type output_path: str or pathlib.Path object
    :param create_bids_tree: boolean flag to create a bids tree, function will do it's best
        to create subject folders and session folders along w/ pet modality folder if this option is
        specified. Works on existing bids trees so long as session and subject id can be parsed from
        multi subject input sheet.
    :type create_bids_tree: bool
    :return: None
    :rtype: None
    """
    for key, fields in subjects.items():
        # there is a key for each session of a subject, see read_multi_subject_spreadsheets
        entities = [key.split("_")[0]]
        if fields.get("session_id", None):
            entities.append(str(fields["session_id"]))

        json_out_path = pathlib.Path(output_path)
        if create_bids_tree:
            json_out_path = json_out_path.joinpath(*entities, "pet")
            json_out_path.mkdir(parents=True, exist_ok=True)
        json_out_path = json_out_path / ("_".join(entities) + "_pet.json")

        JsonMAJ(json_path=str(json_out_path), update_values=fields).update()


def cli():
    """
    Instantiates a command line interface with which allows reading and writing of
    2 spreadsheets following the format specified in PET2BIDS/spreadsheet_conversion/many_subjects_sheet
    :return: a dictionary version of the subject sidecar json's that get written out
    :rtype: dict
    """
    parser = argparse.ArgumentParser(
        description="allows reading and writing of 2 spreadsheets following the format "
        "specified in PET2BIDS/spreadsheet_conversion/many_subjects_sheet"
    )
    parser.add_argument(
        "--general-spreadsheet",
        "-g",
        type=pathlib.Path,
        help="Path to a spreadsheet with data applicable to multiple subjects",
    )
    parser.add_argument(
        "--many-subjects-spreadsheet",
        "-m",
        type=pathlib.Path,
        help="Path to spreadsheet containing multiple subjects",
    )
    parser.add_argument("--output-path", "-o", type=pathlib.Path)
    parser.add_argument("--bids-tree", "-b", action="store_true")
    args = parser.parse_args()
    subjects = read_multi_subject_spreadsheets(
        general_metadata_spreadsheet=args.general_spreadsheet,
        multiple_subject_spreadsheet=args.many_subjects_spreadsheet,
    )
    if args.output_path:
        output_path = args.output_path
    else:
        output_path = os.getcwd()

    write_multi_subject_spreadsheets(
        output_path=output_path, subjects=subjects, create_bids_tree=args.bids_tree
    )

    return subjects


if __name__ == "__main__":
    x = cli()
