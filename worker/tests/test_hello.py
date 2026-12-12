from flowforge_worker.hello import describe


def test_describe_not_connected() -> None:
    """AC: Worker hello stub is runnable without Temporal."""
    info = describe()
    assert info.name == "flowforge-worker"
    assert info.temporal_connected is False
