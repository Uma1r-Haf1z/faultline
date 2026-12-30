from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient

from faultline.api.app import app
from faultline.core.csv_import import parse_telemetry_csv, template_csv
from faultline.core.scm_engine import InvertibleCyberPhysicalSCM
from faultline.core.topology import NODE_ORDER, generate_calibration_envelope, simulate_cyber_physical_series
from faultline.db.database import DB


def to_csv(columns: dict[str, list], rows: int = 40) -> str:
    return "\n".join([",".join(columns), *(",".join(str(v[i]) for v in columns.values()) for i in range(rows))])


FLOW = [40.0 + i % 3 for i in range(40)]


def test_template_reads_back_with_every_signal() -> None:
    parsed = parse_telemetry_csv("\ufeff" + template_csv())
    assert list(parsed["series"]) == NODE_ORDER
    assert parsed["estimated"] == [] and parsed["ignored_columns"] == []
    assert len(parsed["timestamps"]) == 60


def test_labels_work_as_headers_and_other_columns_are_reported() -> None:
    parsed = parse_telemetry_csv(to_csv({"Cold-Aisle Intake Temp": FLOW, "operator": ["Sam"] * 40}))
    assert parsed["series"] == {"ambient_intake_temp": FLOW}
    assert parsed["ignored_columns"] == ["operator"]
    assert "valve_pos_rack04b" in parsed["estimated"] and parsed["timestamps"] is None


def test_short_gaps_repeat_the_last_reading() -> None:
    values: list = list(FLOW)
    values[0] = values[5] = ""
    series = parse_telemetry_csv(to_csv({"ambient_intake_temp": values, "note": ["x"] * 40}))["series"]["ambient_intake_temp"]
    assert series[0] == FLOW[1] and series[5] == FLOW[4]


@pytest.mark.parametrize("text,message", [
    ("", "empty"),
    (to_csv({"ambient_intake_temp": FLOW}, rows=19), "between 20 and 2000"),
    (to_csv({"speed": FLOW}), "No column matches"),
    (to_csv({"ambient_intake_temp": [*FLOW[:39], "nan"]}), "Row 41.*not a number"),
    (to_csv({"ambient_intake_temp": FLOW}) + ",7", "Row 41 has 2 values"),
    (to_csv({"ambient_intake_temp": [""] * 40, "x": FLOW}), "missing more than"),
    (to_csv({"ambient_intake_temp": FLOW, "Ambient Intake Temp": FLOW}), "Two columns"),
    (to_csv({"time": ["2026-01-01"] * 40, "ambient_intake_temp": FLOW}), "time order"),
    (to_csv({"time": ["noon"] * 40, "ambient_intake_temp": FLOW}), "ISO dates"),
])
def test_unusable_files_say_what_is_wrong(text: str, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        parse_telemetry_csv(text)


def test_an_uploaded_fault_is_traced_to_its_cause(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(DB, "db_path", tmp_path / "csv.db")
    DB._initialized_path = None
    fault = simulate_cyber_physical_series(n_steps=40, seed=77, exogenous_shocks={"optical_rx_power_04b": (10, -5.9)})
    names = ["optical_rx_power_04b", "nvlink_crc_err_rate", "nccl_allreduce_lat", "worker_pool_sat", "gateway_p99_lat", "sla_error_rate"]
    times = [f"2026-12-30T10:00:{i:02d}+00:00" for i in range(40)]
    body = {"title": "Link fault on rack 4", "severity": "high", "csv_text": to_csv({"time": times} | {n: fault["series"][n] for n in names})}
    with TestClient(app) as client:
        assert client.post("/api/v1/incidents/import-csv", json=body).status_code == 403
        operator = {"X-Faultline-Role": "operator"}
        response = client.post("/api/v1/incidents/import-csv", json=body, headers=operator)
        assert response.status_code == 200, response.text
        result = response.json()
        assert result["incident"]["root_cause_node"] == "optical_rx_power_04b"
        assert result["incident"]["timestamps"] == times
        assert len(result["estimated"]) == len(NODE_ORDER) - len(names)
        bad = client.post("/api/v1/incidents/import-csv", json={**body, "csv_text": "a,b"}, headers=operator)
        assert bad.status_code == 400 and "rows of readings" in bad.json()["detail"]
        assert client.get("/api/v1/telemetry/template.csv").headers["content-type"].startswith("text/csv")


def fitted() -> InvertibleCyberPhysicalSCM:
    scm = InvertibleCyberPhysicalSCM()
    scm.fit(generate_calibration_envelope())
    return scm


def record(cause: str, value: float, names: list[str]) -> dict[str, list[float]]:
    fault = simulate_cyber_physical_series(n_steps=60, seed=5, exogenous_shocks={cause: (20, value)})["series"]
    return {name: fault[name] for name in names}


@pytest.mark.parametrize("cause,value,names", [
    ("valve_pos_rack04b", 38.0, ["valve_pos_rack04b", "ambient_intake_temp"]),
    ("valve_pos_rack04b", 38.0, ["valve_pos_rack04b", "gpu_junc_temp_04b", "sla_error_rate"]),
    ("optical_rx_power_04b", -5.4, ["optical_rx_power_04b", "gateway_p99_lat"]),
    ("kv_cache_evict_rate", 85.0, ["kv_cache_evict_rate", "worker_pool_sat"]),
    ("grid_pdu_phase_b", 207.0, ["grid_pdu_phase_b"]),
])
def test_missing_signals_follow_the_recorded_fault_instead_of_hiding_it(cause: str, value: float, names: list[str]) -> None:
    scm, recorded = fitted(), record(cause, value, names)
    nominal = simulate_cyber_physical_series(n_steps=60, seed=99)["series"]
    full = scm.estimate_missing(recorded, nominal)
    assert list(full) == NODE_ORDER and all(full[name] == recorded[name] for name in names)
    assert scm.beyond_calibration(recorded) == []
    _, shock = scm._raw_residuals({name: np.asarray(values) for name, values in full.items()})
    assert max(shock, key=shock.get) == cause


def test_readings_the_model_never_learned_from_are_flagged() -> None:
    assert fitted().beyond_calibration(record("valve_pos_rack04b", 15.0, ["valve_pos_rack04b", "ambient_intake_temp"])) == ["valve_pos_rack04b"]
