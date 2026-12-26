from main import ffmpeg_status, ready


def test_ffmpeg_status_is_ok_or_unavailable() -> None:
    assert ffmpeg_status() in {"ok", "unavailable"}


def test_ready_report_does_not_claim_media_jobs() -> None:
    report = ready()
    assert report["service"] == "worker-cpu"
    assert "not enabled until M2" in str(report["note"])
