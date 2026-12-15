import hashlib

import httpx
import pytest

from understanding import config
from understanding.config import FaceSettings
from understanding.model_files import ModelFileError, ensure_model, face_model

CONTENT = b"fake model bytes"
SHA = hashlib.sha256(CONTENT).hexdigest()
URL = "https://example.test/model.onnx"


def fake_client(status=200, body=CONTENT, calls=None):
    def handler(request):
        if calls is not None:
            calls.append(str(request.url))
        return httpx.Response(status, content=body)
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_downloads_once_and_then_reuses_the_file(tmp_path):
    calls = []
    path = ensure_model("m.onnx", URL, SHA, tmp_path, fake_client(calls=calls))
    assert path.read_bytes() == CONTENT
    assert ensure_model("m.onnx", URL, SHA, tmp_path, fake_client(calls=calls)) == path
    assert calls == [URL]


def test_wrong_sha256_keeps_no_file(tmp_path):
    with pytest.raises(ModelFileError, match="sha256"):
        ensure_model("m.onnx", URL, SHA, tmp_path, fake_client(body=b"something else"))
    assert list(tmp_path.iterdir()) == []


def test_http_error_keeps_no_file(tmp_path):
    with pytest.raises(ModelFileError, match="404"):
        ensure_model("m.onnx", URL, SHA, tmp_path, fake_client(status=404))
    assert list(tmp_path.iterdir()) == []


def test_network_failure_is_a_model_file_error(tmp_path):
    def broken(request):
        raise httpx.ConnectError("offline")
    client = httpx.Client(transport=httpx.MockTransport(broken))
    with pytest.raises(ModelFileError, match="offline"):
        ensure_model("m.onnx", URL, SHA, tmp_path, client)


def test_damaged_file_is_downloaded_again(tmp_path):
    (tmp_path / "m.onnx").write_bytes(b"half a file")
    path = ensure_model("m.onnx", URL, SHA, tmp_path, fake_client())
    assert path.read_bytes() == CONTENT


def test_face_model_uses_the_settings(tmp_path):
    calls = []
    settings = FaceSettings(model_file="f.onnx", model_url=URL, model_sha256=SHA)
    assert face_model(settings, tmp_path, fake_client(calls=calls)) == tmp_path / "f.onnx"
    assert calls == [URL]


def test_tests_never_write_into_the_real_models_folder(tmp_path):
    assert config.MODELS_DIR.is_relative_to(tmp_path)
