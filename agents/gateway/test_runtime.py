from runtime import detect_adb_devices, observe_health, simulator_inventory


def test_simulator_inventory_is_labeled_and_has_no_fabricated_battery() -> None:
    devices = simulator_inventory()
    assert len(devices) == 1
    assert devices[0]["kind"] == "simulator"
    assert "battery_percent" not in devices[0]["metadata"]


def test_simulator_health_uses_observed_process_facts() -> None:
    result = observe_health("simulator")
    assert result["source"] == "simulator"
    assert result["device_status"] == "AVAILABLE"
    assert result["os_version"]
    assert "battery_percent" not in result


def test_adb_detection_returns_a_list() -> None:
    devices = detect_adb_devices()
    assert isinstance(devices, list)
