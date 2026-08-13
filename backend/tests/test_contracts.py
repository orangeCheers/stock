from app.contracts import AnalysisResponseDto, Availability, ErrorCode


def test_analysis_response_requires_standard_status_metadata() -> None:
    response = AnalysisResponseDto.model_validate(
        {
            "availability": "fresh",
            "lastSuccessfulAt": "2026-08-13T09:00:00Z",
            "source": {"name": "akshare", "identifier": "index_value_hist_funddb"},
            "coverage": {"start": "2020-01-01", "end": "2026-08-13", "count": 100},
            "series": [],
            "statistics": {},
        }
    )

    assert response.availability is Availability.FRESH
    assert ErrorCode.INSUFFICIENT_DATA.value == "insufficient_data"
