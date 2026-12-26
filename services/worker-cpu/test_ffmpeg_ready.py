from main import ffmpeg_status, ready


def test_ffmpeg_status_is_ok_or_unavailable() -> None:
    assert ffmpeg_status() in {"ok", "unavailable"}


def test_ready_report_describes_m2_worker() -> None:
    report = ready()
    assert report["service"] == "worker-cpu"
    assert report["milestone"] == "M2"
    assert "FFmpeg" in str(report["note"])
