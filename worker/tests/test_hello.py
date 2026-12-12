from flowforge_worker.hello import describe, main
from flowforge_worker.workflows import HELLO_WORKFLOW_NAME


def test_describe_not_connected() -> None:
    info = describe()
    assert info.name == "flowforge-worker"
    assert info.temporal_connected is False


def test_workflow_name_placeholder() -> None:
    assert HELLO_WORKFLOW_NAME == "FlowforgeHelloStub"


def test_main_prints(capsys) -> None:
    main()
    out = capsys.readouterr().out
    assert "flowforge-worker" in out
    assert "temporal_connected=False" in out
