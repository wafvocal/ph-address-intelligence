import pandas as pd
import pytest

from ph_address.eval.contracts import PredictionError, validate_predictions

CASES = pd.DataFrame({"case_id": ["a", "b", "c"]})


def _predictions(**overrides: object) -> pd.DataFrame:
    frame = pd.DataFrame(
        {
            "case_id": ["a", "b", "c"],
            "pred_city_code": ["0102801000", None, "1380300000"],
            "pred_barangay_code": [None, None, None],
            "pred_province": ["Ilocos Norte", None, None],
        }
    )
    for name, values in overrides.items():
        frame[name] = values
    return frame


def test_valid_predictions_pass_and_blanks_are_normalized() -> None:
    frame = _predictions(pred_province=["Ilocos Norte", "", pd.NA])
    checked = validate_predictions(CASES, frame, provinces={"Ilocos Norte"})
    assert checked["pred_province"].tolist() == ["Ilocos Norte", None, None]


def test_a_missing_column_is_an_error() -> None:
    with pytest.raises(PredictionError, match="pred_province"):
        validate_predictions(CASES, _predictions().drop(columns="pred_province"))


def test_duplicate_and_unknown_case_ids_are_errors() -> None:
    with pytest.raises(PredictionError, match="more than once"):
        validate_predictions(CASES, _predictions(case_id=["a", "a", "c"]))
    with pytest.raises(PredictionError, match="aren't in the cases file"):
        validate_predictions(CASES, _predictions(case_id=["a", "b", "zzz"]))


def test_missing_cases_need_allow_partial() -> None:
    partial = _predictions().iloc[:2]
    with pytest.raises(PredictionError, match="have no prediction"):
        validate_predictions(CASES, partial)
    assert len(validate_predictions(CASES, partial, allow_partial=True)) == 2


def test_number_typed_codes_are_rejected() -> None:
    with pytest.raises(PredictionError, match="must hold text"):
        validate_predictions(CASES, _predictions(pred_city_code=[102801000, None, None]))


def test_codes_must_be_ten_digits_and_provinces_psgc_spelling() -> None:
    with pytest.raises(PredictionError, match="10-digit"):
        validate_predictions(CASES, _predictions(pred_city_code=["102801000", None, None]))
    with pytest.raises(PredictionError, match="spelled as in PSGC"):
        validate_predictions(
            CASES,
            _predictions(pred_province=["ILOCOS NORTE", None, None]),
            provinces={"Ilocos Norte"},
        )


def test_nullable_string_dtype_is_accepted() -> None:
    frame = _predictions().astype({"pred_city_code": "string", "pred_province": "string"})
    assert validate_predictions(CASES, frame)["pred_city_code"].tolist()[1] is None


def test_codes_must_be_ascii_digits_and_exist_in_psgc() -> None:
    from ph_address.eval.contracts import PsgcReference
    from ph_address.reference.gazetteer import load_gazetteer

    reference = PsgcReference.from_gazetteer(load_gazetteer())
    cases = pd.DataFrame({"case_id": ["a"]})

    def preds(code: str) -> pd.DataFrame:
        return pd.DataFrame(
            {
                "case_id": ["a"],
                "pred_city_code": [code],
                "pred_barangay_code": [None],
                "pred_province": [None],
            }
        )

    with pytest.raises(PredictionError, match="10-digit"):
        validate_predictions(cases, preds("\uff11" * 10), reference=reference)  # full-width 1s
    with pytest.raises(PredictionError, match="aren't PSGC towns"):
        validate_predictions(cases, preds("0000000000"), reference=reference)


def test_a_manila_district_code_counts_as_the_city_of_manila() -> None:
    from ph_address.eval.contracts import PsgcReference
    from ph_address.reference.gazetteer import load_gazetteer

    gaz = load_gazetteer()
    reference = PsgcReference.from_gazetteer(gaz)
    district = next(t for t in gaz.towns.values() if t.is_manila_district)
    manila = next(t for t in gaz.towns.values() if t.name == "City of Manila")
    predictions = pd.DataFrame(
        {
            "case_id": ["a"],
            "pred_city_code": [district.code],
            "pred_barangay_code": [None],
            "pred_province": [None],
        }
    )
    checked = validate_predictions(
        pd.DataFrame({"case_id": ["a"]}), predictions, reference=reference
    )
    assert checked["pred_city_code"].tolist() == [manila.code]


def test_blank_or_repeated_case_ids_are_rejected() -> None:
    predictions = pd.DataFrame(
        {
            "case_id": ["a"],
            "pred_city_code": [None],
            "pred_barangay_code": [None],
            "pred_province": [None],
        }
    )
    with pytest.raises(PredictionError, match="repeats"):
        validate_predictions(pd.DataFrame({"case_id": ["a", "a"]}), predictions)
    with pytest.raises(PredictionError, match="no case_id"):
        validate_predictions(pd.DataFrame({"case_id": ["a", None]}), predictions)
