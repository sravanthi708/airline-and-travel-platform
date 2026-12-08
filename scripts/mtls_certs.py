"""Certificates for client-to-gateway mutual TLS (partners calling Kong with a client certificate).

    python scripts/mtls_certs.py ca                        # once: create the SkyLink partner CA
    python scripts/mtls_certs.py issue travel-partner      # client certificate for a partner
    python scripts/mtls_certs.py issue travel-partner --self-signed   # NOT signed by our CA (Kong must reject it)

The certificate's CN must be the partner's Kong consumer username: Kong's mtls-auth plugin
maps the certificate to that consumer, so the partner's rate limit and data rules apply.

Private keys never enter the repo: they are written to <state>/mtls (default
C:/skylink-poc-state/mtls). Only the CA *certificate* (public) is copied to
kong/mtls/partner-ca.pem, which Kong uses to verify client certificates.

Files per partner: <name>.crt + <name>.key (PEM: curl, Postman, Python) and <name>.p12
(no password; for Windows curl.exe: --cert-type P12 --cert <name>.p12).
"""
import argparse
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STATE = Path(os.getenv("SKYLINK_STATE_DIR", "C:/skylink-poc-state")) / "mtls"
REPO_CA = ROOT / "kong" / "mtls" / "partner-ca.pem"
CLIENT_EXT = ("basicConstraints=CA:FALSE\n"
              "keyUsage=critical,digitalSignature,keyEncipherment\n"
              "extendedKeyUsage=clientAuth\n")


def openssl(*args: str) -> None:
    exe = shutil.which("openssl") or next(
        (p for p in ("C:/Program Files/Git/usr/bin/openssl.exe", "C:/Program Files/Git/mingw64/bin/openssl.exe")
         if Path(p).exists()), None)
    if not exe:
        raise SystemExit("openssl not found (it ships with Git for Windows)")
    # Git's openssl would rewrite "/CN=..." into a Windows path without these.
    env = {**os.environ, "MSYS_NO_PATHCONV": "1", "MSYS2_ARG_CONV_EXCL": "*"}
    subprocess.run([exe, *args], check=True, env=env, capture_output=True)


def make_ca() -> None:
    key, crt = STATE / "partner-ca.key", STATE / "partner-ca.pem"
    if key.exists():
        print("CA already exists:", crt)
    else:
        openssl("req", "-x509", "-new", "-newkey", "rsa:2048", "-nodes", "-sha256", "-days", "825",
                "-keyout", str(key), "-out", str(crt), "-subj", "/O=SkyLink Air/CN=SkyLink Partner CA",
                "-addext", "basicConstraints=critical,CA:TRUE",
                "-addext", "keyUsage=critical,keyCertSign,cRLSign")
        print("created CA:", crt)
    REPO_CA.parent.mkdir(parents=True, exist_ok=True)
    REPO_CA.write_text(crt.read_text())
    print("public CA certificate for Kong:", REPO_CA)


def issue(name: str, self_signed: bool) -> None:
    ca_key, ca_crt = STATE / "partner-ca.key", STATE / "partner-ca.pem"
    stem = f"{name}-selfsigned" if self_signed else name
    key, crt, p12 = (STATE / f"{stem}.{ext}" for ext in ("key", "crt", "p12"))
    subj = f"/O=SkyLink partners/CN={name}"
    with tempfile.TemporaryDirectory() as tmp:
        ext = Path(tmp) / "client.ext"
        ext.write_text(CLIENT_EXT)
        if self_signed:
            openssl("req", "-x509", "-new", "-newkey", "rsa:2048", "-nodes", "-sha256", "-days", "365",
                    "-keyout", str(key), "-out", str(crt), "-subj", subj)
        else:
            if not ca_key.exists():
                raise SystemExit("no CA yet: run  python scripts/mtls_certs.py ca")
            csr = Path(tmp) / "client.csr"
            openssl("req", "-new", "-newkey", "rsa:2048", "-nodes", "-sha256",
                    "-keyout", str(key), "-out", str(csr), "-subj", subj)
            openssl("x509", "-req", "-in", str(csr), "-CA", str(ca_crt), "-CAkey", str(ca_key),
                    "-CAcreateserial", "-sha256", "-days", "365", "-out", str(crt), "-extfile", str(ext))
    openssl("pkcs12", "-export", "-in", str(crt), "-inkey", str(key), "-out", str(p12),
            "-name", name, "-passout", "pass:")
    print(f"issued {'self-signed ' if self_signed else ''}client certificate CN={name}:")
    for f in (crt, key, p12):
        print("  ", f)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("ca")
    i = sub.add_parser("issue")
    i.add_argument("name", help="Kong consumer username, e.g. travel-partner")
    i.add_argument("--self-signed", action="store_true", help="not signed by the SkyLink CA (negative test)")
    args = ap.parse_args()
    STATE.mkdir(parents=True, exist_ok=True)
    make_ca() if args.cmd == "ca" else issue(args.name, args.self_signed)


if __name__ == "__main__":
    main()
