"""ClamAV INSTREAM scanning for private evidence uploads."""
import socket
import struct
from django.conf import settings

class EvidenceScannerError(Exception):
    """Scanner unavailable or protocol error."""

class EvidenceInfectedError(EvidenceScannerError):
    """Malware was detected."""

def scan_uploaded_file(uploaded):
    uploaded.seek(0)
    response = bytearray()
    try:
        with socket.create_connection((settings.EVIDENCE_SCAN_HOST, settings.EVIDENCE_SCAN_PORT), timeout=settings.EVIDENCE_SCAN_TIMEOUT) as sock:
            sock.settimeout(settings.EVIDENCE_SCAN_TIMEOUT)
            sock.sendall(b"zINSTREAM\\0")
            for chunk in uploaded.chunks():
                if chunk:
                    sock.sendall(struct.pack("!I", len(chunk)))
                    sock.sendall(chunk)
            sock.sendall(struct.pack("!I", 0))
            while len(response) < 4096:
                part = sock.recv(4096)
                if not part:
                    break
                response.extend(part)
                if b"\\0" in part:
                    break
    except (OSError, socket.timeout) as exc:
        raise EvidenceScannerError("Malware scanner unavailable.") from exc
    finally:
        uploaded.seek(0)
    result = bytes(response).strip(b"\\0\\r\\n ")
    if result.endswith(b"FOUND"):
        raise EvidenceInfectedError("File rejected: malware detected.")
    if not result.endswith(b"OK"):
        raise EvidenceScannerError("Scanner returned an invalid response.")
    return True
