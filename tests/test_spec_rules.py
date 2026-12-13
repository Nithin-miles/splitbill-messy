import os

import pytest
from fastapi.testclient import TestClient

from app import config, currency_utils, demo, models, notifications
from app.main import create_app
from app.settlement_engine import balances_for, settle, split_paise


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("SPLITBILL_DB", os.path.join(tmp_path, "test.db"))
    return TestClient(create_app())


def make_group(client, participants=("Dev", "Rhea", "Asha"), name="Trip"):
    response = client.post("/groups", json={"name": name, "participants": list(participants)})
    return response.json()["id"]


def add(client, group_id, payer, amount, participants=None, description="x"):
    body = {"payer": payer, "amount": amount, "description": description}
    if participants is not None:
        body["participants"] = participants
    return client.post(f"/groups/{group_id}/expenses", json=body)


def transfers(client, group_id):
    return client.get(f"/groups/{group_id}/settlement").json()["transfers"]


def test_group_roundtrip(client):
    group_id = make_group(client)
    body = client.get(f"/groups/{group_id}").json()
    assert body == {"id": group_id, "name": "Trip", "participants": ["Dev", "Rhea", "Asha"]}


def test_apostrophe_names_are_stored_as_given(client):
    group_id = make_group(client, ["O'Brien", "Asha"])
    assert client.get(f"/groups/{group_id}").json()["participants"] == ["O'Brien", "Asha"]
    assert add(client, group_id, "O'Brien", "10.00", description="it's").status_code == 201


def test_dinner_split_gives_leftover_rupee_to_earliest_name(client):
    group_id = make_group(client)
    add(client, group_id, "Asha", "100.00", ["Dev", "Rhea", "Asha"])
    assert transfers(client, group_id) == [
        {"from": "Dev", "to": "Asha", "amount": "34.00"},
        {"from": "Rhea", "to": "Asha", "amount": "33.00"},
    ]


def test_omitted_participants_means_whole_group_in_order(client):
    group_id = make_group(client)
    assert add(client, group_id, "Asha", "100.00").json()["participants"] == ["Dev", "Rhea", "Asha"]
    assert transfers(client, group_id)[0] == {"from": "Dev", "to": "Asha", "amount": "34.00"}


def test_paying_only_for_yourself_creates_no_transfer(client):
    group_id = make_group(client, ["Asha", "Dev"])
    add(client, group_id, "Asha", "40.00", ["Asha"])
    assert transfers(client, group_id) == []


def test_several_expenses_net_out(client):
    group_id = make_group(client)
    add(client, group_id, "Asha", "100.00")
    add(client, group_id, "Dev", "101.00")
    assert transfers(client, group_id) == [
        {"from": "Rhea", "to": "Dev", "amount": "33.00"},
        {"from": "Rhea", "to": "Asha", "amount": "34.00"},
    ]


def test_missing_group_is_404(client):
    assert client.get("/groups/999").status_code == 404
    assert client.get("/groups/999/settlement").status_code == 404
    assert client.get("/groups/999/summary").status_code == 404
    assert add(client, 999, "Asha", "1.00").status_code == 404
    assert client.get(f"/groups/{10**30}").status_code == 404


@pytest.mark.parametrize(
    "body",
    [
        {"name": "  ", "participants": ["A"]},
        {"name": "G", "participants": []},
        {"name": "G", "participants": ["A", " "]},
        {"name": "G", "participants": ["A", "A"]},
        {"name": 5, "participants": ["A"]},
        {"name": "G"},
    ],
)
def test_bad_group_is_rejected(client, body):
    assert client.post("/groups", json=body).status_code in (400, 422)


def test_non_object_bodies_are_rejected(client):
    group_id = make_group(client)
    assert client.post("/groups", json=["x"]).status_code in (400, 422)
    assert client.post(f"/groups/{group_id}/expenses", json=["x"]).status_code in (400, 422)


@pytest.mark.parametrize("amount", ["abc", "-5.00", "0.00", "nan", "1e3", "", None, 50, ["1"]])
def test_bad_amount_is_a_refusal_not_a_crash(client, amount):
    group_id = make_group(client)
    assert add(client, group_id, "Asha", amount).status_code in (400, 422)


@pytest.mark.parametrize(
    "payer, participants, description",
    [
        ("Zed", None, "x"),
        ("", None, "x"),
        (None, None, "x"),
        ("Asha", ["Zed"], "x"),
        ("Asha", [], "x"),
        ("Asha", "Dev", "x"),
        ("Asha", [7], "x"),
        ("Asha", ["Dev", "Dev"], "x"),
        ("Asha", None, 5),
    ],
)
def test_bad_expense_is_rejected(client, payer, participants, description):
    group_id = make_group(client)
    assert add(client, group_id, payer, "10.00", participants, description).status_code in (400, 422)


def test_expense_without_description_is_allowed(client):
    group_id = make_group(client)
    response = client.post(f"/groups/{group_id}/expenses", json={"payer": "Asha", "amount": "10"})
    assert response.status_code == 201
    assert response.json()["amount"] == "10.00"


def test_summary_endpoint(client, monkeypatch):
    group_id = make_group(client)
    assert client.get(f"/groups/{group_id}/summary").json() == {"summary": "Trip is settled"}
    add(client, group_id, "Asha", "100.00")
    monkeypatch.setenv("CURRENCY", "INR")
    text = client.get(f"/groups/{group_id}/summary").json()["summary"]
    assert text == "Trip | Dev pays Asha INR 34.00 | Rhea pays Asha INR 33.00"


def test_split_paise_whole_rupees_and_leftovers():
    assert split_paise(10000, 3) == [3400, 3300, 3300]
    assert split_paise(10200, 3) == [3400, 3400, 3400]
    assert split_paise(10100, 3) == [3400, 3400, 3300]
    assert split_paise(10050, 3) == [3450, 3300, 3300]
    assert sum(split_paise(99999, 7)) == 99999


def test_engine_directly_uses_members_when_no_participants():
    expenses = [{"payer": "A", "amount": "10.00", "participants": []}]
    assert balances_for(expenses, ["A", "B"]) == {"A": 500, "B": -500}
    assert settle(expenses, ["A", "B"]) == [{"from": "B", "to": "A", "amount": "5.00"}]


def test_money_helpers():
    assert currency_utils.to_paise("100.5") == 10050
    assert currency_utils.format_paise(5) == "0.05"
    assert currency_utils.to_float("Rs 12.5") == 12.5
    assert currency_utils.round_rupees("₹1.234") == 1.23
    assert currency_utils.as_money("3") == "3.00"
    assert currency_utils.as_money(2.345) == 2.35
    with pytest.raises(ValueError):
        currency_utils.to_paise(5)


def test_payload_builders_and_config(monkeypatch):
    assert models.group_payload(1, "G", ("A",)) == {"id": 1, "name": "G", "participants": ["A"]}
    assert models.transfer_payload("A", "B", "1.00") == {"from": "A", "to": "B", "amount": "1.00"}
    assert models.expense_payload(1, "A", "1.00", "d", ("A",))["participants"] == ["A"]
    monkeypatch.delenv("SPLITBILL_DB", raising=False)
    monkeypatch.delenv("SPLITBILL_CURRENCY", raising=False)
    assert config.database_path() == "splitbill.db"
    assert config.currency_label() == "Rs"
    assert notifications.format_summary("G", []) == "G is settled"


def test_unexpected_errors_still_become_500(client, monkeypatch):
    def boom(*args, **kwargs):
        raise RuntimeError("boom")

    monkeypatch.setattr("app.routes_groups.insert_group", boom)
    assert client.post("/groups", json={"name": "G", "participants": ["A"]}).status_code == 500


def test_demo_prints_the_dinner(capsys):
    demo.main()
    out = capsys.readouterr().out
    assert "Dev pays Asha" in out
    assert "34.00" in out


def test_validators_reject_non_objects_directly():
    from app.routes_expenses import _check_expense
    from app.routes_groups import _require_name

    with pytest.raises(ValueError):
        _check_expense("not a dict", ["A"])
    with pytest.raises(ValueError):
        _require_name("not a dict")
