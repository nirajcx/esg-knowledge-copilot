"""Synthetic routing and evidence checks, independent of the evaluation pack."""

from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest

from backend.app.api import chat
from backend.app.services import retrieval
from backend.app.services.calculations import CannotAnswer, calculate
from backend.app.services.followups import resolve
from backend.app.services.questions import numeric_intent, parse_calculation
from backend.app.workers.ingest import run_one
from backend.tests.test_calculations import grid, row
from backend.tests.test_conversations import create
from backend.tests.test_postgres import dataset, signin
from backend.tests.test_postgres import platform as platform
from backend.tests.test_postgres import pytestmark as db_only


@pytest.mark.parametrize(
    "question",
    [
        "Which diesel emission factor should we apply?",
        "What evidence is required for grid factors?",
        "How are electricity emissions calculated in 2024?",
        "Explain the difference between market and location factors.",
        "How many calibration checks are required?",
        "What is an emission factor?",
        "What is CO2e?",
        "What does CO2e stand for?",
        "How should I document 300 kWh under our policy?",
    ],
)
def test_prose(question):
    assert not numeric_intent(question)


@pytest.mark.parametrize(
    "question",
    [
        "What is the 2024 location-based grid factor for Canada?",
        "Calculate diesel emissions for 18 litres",
        "Which emission factor should we apply?",
        "What conversion factor should I use for my purchase?",
        "How much CO2e was emitted in 2023?",
        "How much CO2e for 30 kWh?",
        "Compute electricity emissions using the policy factor for 45 kWh",
    ],
)
def test_numeric(question):
    assert numeric_intent(question)


def test_switch_and_recompute():
    rows = [
        grid(),
        row(facility_code="SX", name="South Annex", region="IN"),
        row(facility_code="NX", name="North Annex", region="IN"),
        row(facility_code="NX", month="2024-09", electricity_kwh="10000"),
    ]
    q = "Calculate location-based electricity emissions for South Annex in April 2024"
    first = parse_calculation(q, rows)
    _, second = resolve("What about North Annex in September?", q, first.model_dump())
    assert calculate(second, rows).value == "5.55"
    _, third = resolve("Same for SX, same month?", q, second.model_dump())
    assert third.facility.casefold() == "sx" and third.months == ["2024-09"]
    with pytest.raises(CannotAnswer):
        calculate(third, rows)
    assert first.months == ["2024-04"]
    _, fourth = resolve(
        "Now do the same for North Annex with the same method and period", q, second.model_dump()
    )
    assert calculate(fourth, rows).value == "5.55"
    changed = [rows[0], rows[1], row(facility_code="NX", name="North Annex", region="CA"), rows[3]]
    with pytest.raises(CannotAnswer, match="emission factor"):
        calculate(fourth, changed)
    with pytest.raises(CannotAnswer, match="facility activity"):
        calculate(fourth, rows[:3])


def test_safe_evidence_before_cutoff_and_after_failed_draft(monkeypatch):
    quotes = [
        "Turbine inspection [S1]",
        "Turbine inspection [S2]",
        "Turbine inspection requires gloves.",
        "Turbine inspection requires goggles.",
    ]
    sources = [row().source.model_copy(update={"row": None, "page": 1, "quote": q}) for q in quotes]
    monkeypatch.setattr(retrieval, "shared_library", lambda: {s.passage_id: s for s in sources})
    for source in sources:
        source.shared = True
    settings = SimpleNamespace(
        enable_inference=True,
        enable_embeddings=False,
        enable_shared=True,
        enable_citation_repair=False,
    )
    state = SimpleNamespace(
        settings=settings,
        limits=SimpleNamespace(check=lambda *_: None),
        generate=Mock(return_value="Turbine inspection is optional. [S1]"),
    )
    request = SimpleNamespace(
        app=SimpleNamespace(state=state), state=SimpleNamespace(request_id=uuid4())
    )
    reply = chat.grounded(
        chat.Chat(question="Turbine inspection?", scope="shared"),
        request,
        None,
        SimpleNamespace(id=1),
    )
    state.generate.assert_called_once()
    assert reply.status == "partial" and reply.sources == sources[2:]
    assert "optional" not in reply.answer


def test_consumption_is_a_record_lookup():
    rows = [
        row(facility_code="ZZ", name="Dune"),
        row(facility_code="ZZ", month="2024-09", electricity_kwh="0", diesel_litres="1.50"),
    ]
    question = "How much electricity did Dune use in September 2024?"
    assert numeric_intent(question)
    spec = parse_calculation(question, rows)
    result = calculate(spec, rows)
    assert result.value == "0" and result.unit == "kWh"
    assert result.sources == [r.source for r in rows]
    _, fuel = resolve("And diesel?", question, spec.model_dump())
    assert calculate(fuel, rows).value == "1.50"
    _, other = resolve("Repeat for Bay with the same period and fuel", question, fuel.model_dump())
    assert other.facility == "bay" and other.factor_code == "DIESEL"
    assert other.months == ["2024-09"]
    with pytest.raises(CannotAnswer):
        resolve("Same for Bay with the same fuel", question, spec.model_dump())
    for invalid in [
        rows[:1],
        rows + rows[1:],
        [rows[0], row(facility_code="ZZ", month="2024-09", electricity_kwh="")],
    ]:
        with pytest.raises(CannotAnswer):
            calculate(spec, invalid)
    for suffix in [" in MWh", " and October", " and unknown facility"]:
        with pytest.raises(CannotAnswer):
            parse_calculation(question + suffix, rows)


@db_only
def test_saved_usage_and_policy_switch(platform, monkeypatch):
    client, _, worker, _ = platform
    admin = signin(platform)
    target = dataset(client, admin, "finance")
    for name, text in [
        (
            "meters.csv",
            "facility_code,month,electricity_kwh\nRET-1,2024-03,90\nRET-2,2024-05,125\n",
        ),
        ("rules.txt", "In 2024 electricity meter evidence must include signed readings."),
        ("old.txt", "In 2023 electricity meter evidence must include photographs."),
    ]:
        upload = client.post(
            f"/api/datasets/{target}/files", headers=admin, files={"file": (name, text)}
        )
        assert upload.status_code == 202 and run_one(worker)
    monkeypatch.setitem(
        client.app.state._state, "generate", lambda _: pytest.fail("Unexpected model call")
    )
    reader = signin(platform, "northwind.finance")
    path = create(client, reader) + "/messages"

    def send(question):
        reply = client.post(path, headers=reader, json={"question": question})
        assert reply.status_code == 200
        return reply.json()

    q = "How much electricity did RET-1 use in March 2024?"
    assert send(q)["helper_calls"][0]["value"] == "90"
    switched = send("What about RET-2 in May?")
    assert switched["helper_calls"][0]["value"] == "125"
    assert switched["sources"][0]["row"] == 3
    policy = send("And what electricity meter evidence is required in 2024?")
    assert policy["status"] == "partial" and not policy["helper_calls"]
    assert [s["filename"] for s in policy["sources"]] == ["rules.txt"]
    denied = client.post(
        "/api/chat", headers=signin(platform, "northwind.analyst"), json={"question": q}
    ).json()
    assert not denied["sources"] and not denied["helper_calls"]


@pytest.mark.parametrize("deleted", [True, False])
def test_search_rechecks_authorization_and_disallows_stale_quotes(monkeypatch, deleted):
    user = object()
    access = Mock(return_value=True)
    monkeypatch.setattr(retrieval, "authorized", access)
    key = uuid4()
    second_read = [] if deleted else [(SimpleNamespace(id=key, text="Changed."), "file", "sha")]
    db = SimpleNamespace(execute=Mock(side_effect=[[(key, "Rotor speed.")], second_read]))
    assert retrieval.retrieve(db, user, "Rotor speed") == []
    assert access.call_count == 2
    access.assert_called_with(user)
