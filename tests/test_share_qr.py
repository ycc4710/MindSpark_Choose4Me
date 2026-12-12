import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
from share_qr import qr_png  # noqa: E402


def test_qr_is_a_png():
    assert qr_png("https://example.com/?poll=abc").startswith(b"\x89PNG")


def test_qr_decodes_back_to_the_friend_link():
    cv2 = pytest.importorskip("cv2")
    np = pytest.importorskip("numpy")
    url = "https://mindspark-choose4me.streamlit.app/?poll=FzOqMZzR-dFu49EGWRL46fh0u9miMPpk"
    img = cv2.imdecode(np.frombuffer(qr_png(url), np.uint8), cv2.IMREAD_COLOR)
    text, _, _ = cv2.QRCodeDetector().detectAndDecode(img)
    assert text == url
