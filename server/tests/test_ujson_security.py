"""Cover the ujson recursive-default leak and supported JSON response inputs."""

import weakref

import pytest
import ujson
from fastapi.responses import UJSONResponse


def test_recursive_default_releases_unserializable_objects():
    class Unsupported:
        pass

    references = []

    def default(_value):
        result = Unsupported()
        references.append(weakref.ref(result))
        return result

    with pytest.raises(TypeError):
        ujson.dumps(Unsupported(), default=default)
    assert references
    assert all(reference() is None for reference in references)


@pytest.mark.parametrize("encode", [str.encode, lambda text: bytearray(text.encode())])
def test_supported_bytes_inputs_and_fastapi_response_round_trip(encode):
    payload = {"message": "hello 🟢", "values": [1, -2.5, None, True]}
    assert ujson.loads(encode(ujson.dumps(payload))) == payload
    assert ujson.loads(UJSONResponse(payload).body) == payload


def test_overlong_utf8_is_rejected():
    with pytest.raises(ValueError, match="Overlong"):
        ujson.loads(b'"\xc0\xa2"')
