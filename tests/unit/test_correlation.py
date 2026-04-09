"""T008 correlation ids."""

from testvllm.jobs.correlation import new_internal_job_id, new_public_request_id


def test_public_request_id_prefix() -> None:
    rid = new_public_request_id()
    assert rid.startswith("chatcmpl-")
    assert len(rid) > len("chatcmpl-")


def test_internal_job_id_hex() -> None:
    a = new_internal_job_id()
    b = new_internal_job_id()
    assert a != b
    assert len(a) == 32
