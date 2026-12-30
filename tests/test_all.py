# Licensed to the Apache Software Foundation (ASF) under one
# or more contributor license agreements.  See the NOTICE file
# distributed with this work for additional information
# regarding copyright ownership.  The ASF licenses this file
# to you under the Apache License, Version 2.0 (the
# "License"); you may not use this file except in compliance
# with the License.  You may obtain a copy of the License at
#
#   http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing,
# software distributed under the License is distributed on an
# "AS IS" BASIS, WITHOUT WARRANTIES OR CONDITIONS OF ANY
# KIND, either express or implied.  See the License for the
# specific language governing permissions and limitations
# under the License.

# TODO: Use transcript style script testing

from __future__ import annotations

import json
import os
import pathlib
import re
import shlex
import shutil
import socket
import tempfile
import threading
import time
import types
import urllib.error
import urllib.parse
import urllib.request
from typing import TYPE_CHECKING, Any, Final

import aioresponses
import jwt as pyjwt
import openpgp
import pytest

import atrclient.client as client
import atrclient.config as config
import atrclient.login as login
import atrclient.models as models
import atrclient.sign as sign

if TYPE_CHECKING:
    import pytest_console_scripts


CERTIFIED_SECRET_KEY_ASC: Final[str] = """\
-----BEGIN PGP PRIVATE KEY BLOCK-----

lFgEal52nhYJKwYBBAHaRw8BAQdAkkyLnkBjDoWMkWAOZgW/ggtUPB5EYQcFOsnA
hHDuvGEAAP9iXlQwqx0sDxCiaSu8rWwHeKIEUqbGTfiJoMMh/OhhJQ8AtB1BbGlj
ZSA8YWxpY2VAZXhhbXBsZS5pbnZhbGlkPoiQBBMWCAA4FiEEdjj6xEQPMWWn0AbX
uzSFmcgEU/0FAmpedp4CGwMFCwkIBwIGFQoJCAsCBBYCAwECHgECF4AACgkQuzSF
mcgEU/0I7gD/X8+cr1OcDd4aq4F1Fh+Vjis2wLDeUh65ozvbywaeTVsBAKrikfA/
qP2PaDurpAjx+CGMgHxtnWbiol9CvfXZmo4EiHQEERYIAB0WIQS3KMiD+CtJ50tI
5iSMOJ4FbDCjtwUCal52ngAKCRCMOJ4FbDCjtwPPAQDjs0Ptl7XjVDAyWTX5Im5L
7coufi7tb/mG9llbfp6chgD4r/jDimQNcN181fTDF5d04fca+BxTPDlScYDI8s8P
AA==
=XTpr
-----END PGP PRIVATE KEY BLOCK-----
"""

DUMMY_PRIMARY_SECRET_KEY_ASC: Final[str] = """\
-----BEGIN PGP PRIVATE KEY BLOCK-----

lDsEal5umhYJKwYBBAHaRw8BAQdAF5a2S+aOa7/sm1lhY0FOVSJ4TjQqXm9P7KDi
dYDlDG//AGUAR05VAbQXRkQgPGZkQGV4YW1wbGUuaW52YWxpZD6IkAQTFggAOBYh
BMYv9i9tw9g1xSUzTiXecOxBJcJkBQJqXm6aAhsDBQsJCAcCBhUKCQgLAgQWAgMB
Ah4BAheAAAoJECXecOxBJcJk2y0BAObde4WvVaYeJm6bixj2s5dowpoZUb3ToYjw
hFjKrnTeAP0WdVS7VVb6qj4yzq8aXt1AzPB5eRw2E0GxBe+Ec54dBpxdBGpebpoS
CisGAQQBl1UBBQEBB0AcSfuYUVcjmZajYSBT6AcSqOIoN3r1HFNKDW8KSl3cMAMB
CAcAAP94NDF2qJMMpmXhcha9vyxZylBuReaZhPQyNxyFc+sluBAXiHgEGBYIACAW
IQTGL/YvbcPYNcUlM04l3nDsQSXCZAUCal5umgIbDAAKCRAl3nDsQSXCZInWAQDc
kAdZj4IXUa+30atAjSfMK81+ke1XSbr1eem2OzTOMAD7Btg0rRAMkdcXQI2yDJd3
KrEwHstx97v6jH998XgUGgU=
=MgWQ
-----END PGP PRIVATE KEY BLOCK-----
"""

EXPIRED_PRIMARY_SECRET_KEY_ASC: Final[str] = """\
-----BEGIN PGP PRIVATE KEY BLOCK-----

lFgEal5mOhYJKwYBBAHaRw8BAQdAHMf234eTQDt5MZoxwkodFKpxI6mZSlplWZxt
30WD46AAAQDumEWie6PcRjc++M6OLJjwh/17TckxANk/mBiZg+W9HBETtClFeHBp
cmVkIFByaW1hcnkgPGV4cHByaW1AZXhhbXBsZS5pbnZhbGlkPoiWBBMWCAA+FiEE
DPkLRMVwc4/nZooo/tLW2VJVHXsFAmpeZjoCGwEFCQAAAAEFCwkIBwIGFQoJCAsC
BBYCAwECHgECF4AACgkQ/tLW2VJVHXufMwEA5WwbOWYPAMSBYvB53JEdUrYsqmIk
6h7x3XPiRSi62xYBAKqhnAK3gCWJcM7wZasVG3T4RwLDtL48N7vLyMN5opIDnFgE
al5mOhYJKwYBBAHaRw8BAQdAJlNciJRHYs22Uw5/g8+9EBpYQbY9mxU+1wZ5bZcI
qrMAAP9KAb0pddNBKhVDAGGxePZLCLNTMzFS0C8ntng3HRKwVQyJiO8EGBYIACAW
IQQM+QtExXBzj+dmiij+0tbZUlUdewUCal5mOgIbAgCBCRD+0tbZUlUde3YgBBkW
CAAdFiEEnWrHDsQl8472wz2KigISX+VECOsFAmpeZjoACgkQigISX+VECOuG6AEA
7gGdZVbpK0RnL34fV+WHZ3yzI33DmkHQZcjPfmiTed8BANQ1CDFyhSqonazlfNxL
waMPM6zJwdGtgMkY47hViI8G1usA/R79INPTrCjQXlrsoSjhMLGsr4ARVsNZW3pL
ecRF1e4jAP40el4/GJbSc0gwWfYAWbb3BE4yCE10rHQBY4D54ndMCg==
=e1Li
-----END PGP PRIVATE KEY BLOCK-----
"""

EXPIRED_SUBKEY_SECRET_KEY_ASC: Final[str] = """\
-----BEGIN PGP PRIVATE KEY BLOCK-----

lFgEal5mOhYJKwYBBAHaRw8BAQdAf4dBOvR5O8RB6lcaqGOEbb9aPkfN2VurCUc1
N1Te1A4AAQDeo+xFVCGr99W/XgJwE0Kileo2m5xDCU7/BTeUvxRz2A+YtCdFeHBp
cmVkIFN1YmtleSA8ZXhwc3ViQGV4YW1wbGUuaW52YWxpZD6IkAQTFggAOBYhBKv5
FOypNmunfJ9yPuSuK79fYsd3BQJqXmY6AhsBBQsJCAcCBhUKCQgLAgQWAgMBAh4B
AheAAAoJEOSuK79fYsd3AX8A/jQ1bt0sgD5ZHVIEuyrfM0COrcCodHCODBkVlJmQ
nfnUAP9clEuFA0i1UZHw9EfplE9lhGokm/CJsZ1kha44qDU8A5xYBGpeZjoWCSsG
AQQB2kcPAQEHQJu+Gb+blzPd7QNuva4McunlmPXPqTSTN65j9FY0N4fSAAD/Yj2s
UwDKFQWiM73XkFCChlbKRqBzC5Sy5NANfgMcHu8PB4j1BBgWCAAmFiEEq/kU7Kk2
a6d8n3I+5K4rv19ix3cFAmpeZjoCGwIFCQAAAAEAgQkQ5K4rv19ix3d2IAQZFggA
HRYhBMHOXgBI+zwsDhwJ9spD+1SUuTqbBQJqXmY6AAoJEMpD+1SUuTqbFckBAMAG
5UyadtXZQmt/uEs/+dfFHhQPm4Dh3xA/z1jkYWabAQD14c62mz+GMEq2oNtyr1Of
ahi0v4AqMjnQ6X6I+C5lBr1MAQCOj3exuuRsHl65gq2zk/Te6Mof3ao7YCUm7n7p
oNN5UgD7By/sRoo0u9VDkQgUEvFj+GoL2QJ0s2PrR6IWwtnKJAQ=
=iXpF
-----END PGP PRIVATE KEY BLOCK-----
"""

FILES: Final[pathlib.Path] = pathlib.Path(__file__).parent / "files"

REVISION_00004: Final[dict[str, str | int]] = {
    "key": "test-project-2.3.1 00004",
    "release_key": "test-project-2.3.1",
    "seq": 4,
    "number": "00004",
    "asfuid": "test_asf_uid",
    "phase": "release_candidate_draft",
}

REVOKED_PRIMARY_UID_SECRET_KEY_ASC: Final[str] = """\
-----BEGIN PGP PRIVATE KEY BLOCK-----

lFgEal57BBYJKwYBBAHaRw8BAQdATc1jLyFqpUYCaoqbC8xo0ndcHd3mQIyIkpz4
G1Z/eYsAAPwOsmg/OyG5oFb9m8KP+0AkEaIHZTQ2+2FEVyVggJsYiA52tB1Qcmlt
ZSA8cHJpbWVAZXhhbXBsZS5pbnZhbGlkPoh4BDAWCAAgFiEE5xtcHLwTVrZEl01q
scciku2LdwoFAmpeewYCHSAACgkQscciku2LdwpsoAEA3dTlkvqJtkTv75MQky+a
drBgwGCuUl+ReEyrdUNXGtMA/iVpsA+Qqo7QhsMwzJ2WFSWAgY1hFs25lW67Bpf+
aEQMiJMEExYIADsCGwMFCwkIBwIGFQoJCAsCBBYCAwECHgECF4AWIQTnG1wcvBNW
tkSXTWqxxyKS7Yt3CgUCal57BQIZAQAKCRCxxyKS7Yt3Cn/hAP9JDI5LkpszUr4F
hP00fzn8YqdBumZ+pmu2Qh5E4A2wPwEAqQUoTKpx1tQfuvJPrr3eN9juDvt2O2Bp
/YBn1064VgS0H1NlY29uZCA8c2Vjb25kQGV4YW1wbGUuaW52YWxpZD6IkAQTFggA
OBYhBOcbXBy8E1a2RJdNarHHIpLti3cKBQJqXnsEAhsDBQsJCAcCBhUKCQgLAgQW
AgMBAh4BAheAAAoJELHHIpLti3cKl0oA/2sqrnXuiZXkRJzyjSkOLmjxtRdW8jzU
mK9k50aR8YhPAQCOdowxbu7q8e2DKYnnuh6Zg/1A8FnedW391g+uxf+CDA==
=O3vw
-----END PGP PRIVATE KEY BLOCK-----
"""

REVOKED_UID_SECRET_KEY_ASC: Final[str] = """\
-----BEGIN PGP PRIVATE KEY BLOCK-----

lFgEal52nhYJKwYBBAHaRw8BAQdAkkyLnkBjDoWMkWAOZgW/ggtUPB5EYQcFOsnA
hHDuvGEAAP9iXlQwqx0sDxCiaSu8rWwHeKIEUqbGTfiJoMMh/OhhJQ8AtB1BbGlj
ZSA8YWxpY2VAZXhhbXBsZS5pbnZhbGlkPoh4BDAWCAAgFiEEdjj6xEQPMWWn0AbX
uzSFmcgEU/0FAmpedp8CHSAACgkQuzSFmcgEU/2BRwEAuOHOq9mjGVcKrYVZt8wT
wqhbuMer7k0cHSBybIJLZTwBAKyS2P6CEC2d8O/3hw0pyGZGv+XOQWeiCv5t3qwC
8uEAiJAEExYIADgWIQR2OPrERA8xZafQBte7NIWZyART/QUCal52ngIbAwULCQgH
AgYVCgkICwIEFgIDAQIeAQIXgAAKCRC7NIWZyART/QjuAP9fz5yvU5wN3hqrgXUW
H5WOKzbAsN5SHrmjO9vLBp5NWwEAquKR8D+o/Y9oO6ukCPH4IYyAfG2dZuKiX0K9
9dmajgSIdAQRFggAHRYhBLcoyIP4K0nnS0jmJIw4ngVsMKO3BQJqXnaeAAoJEIw4
ngVsMKO3A88BAOOzQ+2XteNUMDJZNfkibkvtyi5+Lu1v+Yb2WVt+npyGAPiv+MOK
ZA1w3XzV9MMXl3Th9xr4HFM8OVJxgMjyzw8AtCJBbGljZSBUd28gPGFsaWNlMkBl
eGFtcGxlLmludmFsaWQ+iJAEExYIADgWIQR2OPrERA8xZafQBte7NIWZyART/QUC
al52ngIbAwULCQgHAgYVCgkICwIEFgIDAQIeAQIXgAAKCRC7NIWZyART/TgPAP9b
deb72kiY7T2RChhU+zzpPtmeUNpK1bqZ+lfaFuKA6QEA4oOo/eiK0j7aHYsxTDz8
wzzaeijzmkorgOs2bIVmRA0=
=sWcV
-----END PGP PRIVATE KEY BLOCK-----
"""

REGEX_CAPTURE: Final[re.Pattern[str]] = re.compile(r"<\?([A-Za-z_]+)\?>|<.(skip).>|(.+?)")
REGEX_COMMENT: Final[re.Pattern[str]] = re.compile(r"<#.*?#>")
REGEX_USE: Final[re.Pattern[str]] = re.compile(r"<!([A-Za-z_]+)!>")
RETRY_INTERVAL_SECONDS: Final[float] = 0.5
RETRY_TIMEOUT_SECONDS: Final[float] = 60


def decorator_transcript_file_paths() -> list[pathlib.Path]:
    parent = pathlib.Path(__file__).parent
    paths = list(parent.glob("*.t"))
    return paths


def test_app_checks_status_non_draft_phase(
    capsys: pytest.CaptureFixture[str], fixture_config_env: pathlib.Path
) -> None:
    client.app_set("atr.host", "example.invalid")
    client.app_set("tokens.jwt", "dummy_jwt_token")

    releases_url = "https://example.invalid/api/release/get/test-project/2.3.0"

    with aioresponses.aioresponses() as mock:
        mock.get(
            releases_url,
            status=200,
            payload={
                "endpoint": "/release/get",
                "release": {
                    "name": "test-project-2.3.0",
                    "project_name": "test-project",
                    "version": "2.3.0",
                    "phase": "release",
                    "created": "2024-07-04T00:00:00.000000Z",
                    "latest_revision_number": "00001",
                    "package_managers": [],
                    "sboms": [],
                    "votes": [],
                    "vote_manual": False,
                },
            },
        )

        client.app_check_status("test-project", "2.3.0", "00001")

        captured = capsys.readouterr()
        assert "Checks are not applicable for this release phase." in captured.out
        assert "Checks are only performed during the draft phase." in captured.out


def test_app_announce_serializes_template_default_and_bodies(
    capsys: pytest.CaptureFixture[str], fixture_config_env: pathlib.Path, tmp_path: pathlib.Path
) -> None:
    config.write(
        {
            "atr": {"host": "example.invalid"},
            "output": {"json": True},
            "tokens": {"jwt": "dummy_jwt_token"},
        }
    )
    announce_url = "https://example.invalid/api/release/announce"
    captured_requests: list[dict[str, Any]] = []
    response_payload = {"endpoint": "/release/announce", "success": True}

    def capture_request(_url: Any, **kwargs: Any) -> aioresponses.CallbackResult:
        captured_requests.append(kwargs["json"])
        return aioresponses.CallbackResult(status=201, payload=response_payload)

    body_path = tmp_path / "announce-body.txt"
    body_path.write_text("Announcement body from file\n", encoding="utf-8")

    with aioresponses.aioresponses() as mock:
        mock.post(announce_url, callback=capture_request)
        mock.post(announce_url, callback=capture_request)
        mock.post(announce_url, callback=capture_request)
        client.app_announce("test-project", "2.3.1", mailing_list="announce@example.apache.org")
        default_record = json.loads(capsys.readouterr().out)
        client.APP(
            "announce test-project 2.3.1 -m announce@example.apache.org -b 'Custom announcement body' "
            "--cc dev@example.apache.org --cc user@example.apache.org "
            "--bcc private@example.apache.org --bcc announce@apache.org",
            result_action="return_value",
        )
        custom_record = json.loads(capsys.readouterr().out)
        client.app_announce(
            "test-project",
            "2.3.1",
            mailing_list="announce@example.apache.org",
            body_file=str(body_path),
        )
        file_record = json.loads(capsys.readouterr().out)

    assert captured_requests[0]["body"] is None
    assert (captured_requests[0]["email_cc"], captured_requests[0]["email_bcc"]) == ([], [])
    assert default_record["body"] is None
    assert default_record["body_rendered_by_server"] is True
    assert captured_requests[1]["body"] == "Custom announcement body"
    assert captured_requests[1]["email_cc"] == ["dev@example.apache.org", "user@example.apache.org"]
    assert captured_requests[1]["email_bcc"] == ["private@example.apache.org", "announce@apache.org"]
    assert custom_record["body"] == "Custom announcement body"
    assert "body_rendered_by_server" not in custom_record
    assert captured_requests[2]["body"] == "Announcement body from file\n"
    assert file_record["body"] == "Announcement body from file\n"
    assert "body_rendered_by_server" not in file_record


def test_app_announce_rejects_body_and_body_file(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit):
        client.app_announce(
            "test-project",
            "2.3.1",
            mailing_list="announce@example.apache.org",
            body="Literal body",
            body_file="body.txt",
        )

    assert capsys.readouterr().err == "atr: error: Cannot use both --body and --body-file.\n"


def test_app_checks_status_verbose(capsys: pytest.CaptureFixture[str], fixture_config_env: pathlib.Path) -> None:
    client.app_set("atr.host", "example.invalid")
    client.app_set("tokens.jwt", "dummy_jwt_token")

    release_url = "https://example.invalid/api/release/get/test-project/2.3.1"
    checks_url = "https://example.invalid/api/checks/list/test-project/2.3.1/00003"

    release_payload = {
        "endpoint": "/release/get",
        "release": {
            "name": "test-project-2.3.1",
            "project_name": "test-project",
            "version": "2.3.1",
            "phase": "release_candidate_draft",
            "created": "2025-01-01T00:00:00.000000Z",
            "latest_revision_number": "00003",
            "package_managers": [],
            "sboms": [],
            "votes": [],
            "vote_manual": False,
        },
    }

    checks_payload = {
        "endpoint": "/checks/list",
        "checks_revision": "00003",
        "current_phase": "release_candidate_draft",
        "count": 3,
        "checks": [
            {
                "release_name": "test-project-2.3.1",
                "revision_number": "00003",
                "created": "2025-01-01T00:00:00Z",
                "status": "blocker",
                "checker": "test_checker1",
                "primary_rel_path": "file1.txt",
                "member_rel_path": None,
                "message": "Test blocker 1",
                "data": None,
            },
            {
                "release_name": "test-project-2.3.1",
                "revision_number": "00003",
                "created": "2025-01-01T00:00:00Z",
                "status": "blocker",
                "checker": "test_checker2",
                "primary_rel_path": "file2.txt",
                "member_rel_path": "inner.txt",
                "message": "Test blocker 2",
                "data": None,
            },
            {
                "release_name": "test-project-2.3.1",
                "revision_number": "00003",
                "created": "2025-01-01T00:00:00Z",
                "status": "note",
                "checker": "test_checker3",
                "primary_rel_path": "file3.txt",
                "member_rel_path": None,
                "message": "Test note",
                "data": None,
            },
        ],
    }

    with aioresponses.aioresponses() as mock:
        mock.get(release_url, status=200, payload=release_payload)
        mock.get(checks_url, status=200, payload=checks_payload)

        client.app_check_status("test-project", "2.3.1", "00003", verbose=True)

        captured = capsys.readouterr()
        assert "(top-level" in captured.out
        assert "blocker: 2 (top-level 1, inner 1)" in captured.out
        assert "  note: 1\n" in captured.out
        assert "test_checker1 → file1.txt : Test blocker 1" in captured.out


def test_app_check_bucket_commands_list_results(
    capsys: pytest.CaptureFixture[str], fixture_config_env: pathlib.Path
) -> None:
    client.app_set("atr.host", "example.invalid")
    client.app_set("tokens.jwt", "dummy_jwt_token")

    def check(status: str, checker: str, path: str, message: str) -> dict[str, Any]:
        return {
            "release_name": "test-project-2.3.1",
            "revision_number": "00003",
            "created": "2025-01-01T00:00:00Z",
            "status": status,
            "checker": checker,
            "primary_rel_path": path,
            "member_rel_path": None,
            "message": message,
            "data": None,
        }

    checks_payload = {
        "endpoint": "/checks/list",
        "checks_revision": "00003",
        "current_phase": "release_candidate_draft",
        "count": 5,
        "checks": [
            check("blocker", "rat", "blocker.txt", "A blocking problem"),
            check("concern", "rat", "concern.txt", "A concern"),
            check("exception", "rat", "exception.txt", "An exception"),
            check("suggestion", "rat", "suggestion.txt", "A suggestion"),
            check("note", "rat", "note.txt", "Just a note"),
        ],
    }

    cases = [
        (client.app_check_blockers, "blocker.txt", "A blocking problem"),
        (client.app_check_concerns, "concern.txt", "A concern"),
        (client.app_check_exceptions, "exception.txt", "An exception"),
        (client.app_check_suggestions, "suggestion.txt", "A suggestion"),
        (client.app_check_notes, "note.txt", "Just a note"),
    ]
    for command, expected_path, expected_message in cases:
        for revision, suffix in [(None, ""), ("00003", "/00003")]:
            checks_url = f"https://example.invalid/api/checks/list/test-project/2.3.1{suffix}"
            with aioresponses.aioresponses() as mock:
                mock.get(checks_url, status=200, payload=checks_payload)
                if revision is None:
                    command("test-project", "2.3.1")
                else:
                    command("test-project", "2.3.1", revision)
            out = capsys.readouterr().out
            assert expected_path in out
            assert expected_message in out
            other_messages = [m for _, _, m in cases if m != expected_message]
            for other in other_messages:
                assert other not in out


@pytest.fixture
def fixture_concern_checks() -> dict[str, Any]:
    checks = []
    for checker, member in [
        ("atr.tasks.checks.license.headers", None),
        ("atr.tasks.checks.license.headers", "inner.sh"),
        ("atr.tasks.checks.paths", None),
    ]:
        checks.append(
            {
                "release_name": "test-project-2.3.1",
                "revision_number": "00003",
                "created": "2025-01-01T00:00:00Z",
                "status": "concern",
                "checker": checker,
                "primary_rel_path": "a.tar.gz",
                "member_rel_path": member,
                "message": "A concern",
                "data": None,
            }
        )
    return {
        "endpoint": "/checks/list",
        "checks_revision": "00003",
        "current_phase": "release_candidate_draft",
        "count": len(checks),
        "checks": checks,
    }


@pytest.mark.parametrize(("revision", "page_size"), [(None, 1), ("00003", 2), ("00003", 3)])
def test_app_check_concerns_group_summary(
    capsys: pytest.CaptureFixture[str],
    fixture_config_env: pathlib.Path,
    fixture_concern_checks: dict[str, Any],
    revision: str | None,
    page_size: int,
) -> None:
    client.app_set("atr.host", "example.invalid")
    checks_url = "https://example.invalid/api/checks/list/test-project/2.3.1"
    first_url = f"{checks_url}/{revision}" if revision else checks_url
    checks = fixture_concern_checks["checks"]
    with aioresponses.aioresponses() as mock:
        mock.get(first_url, payload={**fixture_concern_checks, "checks": checks[:page_size]})
        for offset in range(page_size, len(checks), page_size):
            page = {**fixture_concern_checks, "checks": checks[offset : offset + page_size]}
            mock.get(f"{checks_url}/00003?offset={offset}", payload=page)
        client.app_check_concerns("test-project", "2.3.1", revision)
    out, err = capsys.readouterr()
    assert not err
    assert "Concern groups (keys for vote start --concerns-noted):" in out
    assert " - atr.tasks.checks.license.headers (2)" in out
    assert " - atr.tasks.checks.paths (1)" in out


@pytest.mark.parametrize(
    ("change", "error"),
    [
        ({"checks": []}, "Expected 3 checks, received 2"),
        ({"count": 4}, "Check results changed"),
        ({"checks_revision": "00004"}, "Check results changed"),
    ],
)
def test_app_check_concerns_rejects_inconsistent_pages(
    capsys: pytest.CaptureFixture[str],
    fixture_config_env: pathlib.Path,
    fixture_concern_checks: dict[str, Any],
    change: dict[str, Any],
    error: str,
) -> None:
    client.app_set("atr.host", "example.invalid")
    checks_url = "https://example.invalid/api/checks/list/test-project/2.3.1/00003"
    checks = fixture_concern_checks["checks"]
    with aioresponses.aioresponses() as mock:
        mock.get(checks_url, payload={**fixture_concern_checks, "checks": checks[:2]})
        mock.get(f"{checks_url}?offset=2", payload={**fixture_concern_checks, "checks": checks[2:], **change})
        with pytest.raises(SystemExit):
            client.app_check_concerns("test-project", "2.3.1", "00003")
    captured = capsys.readouterr()
    assert error in captured.err
    assert "Concern groups" not in captured.out


def test_app_check_bucket_commands_acknowledge_no_matching_results(
    capsys: pytest.CaptureFixture[str], fixture_config_env: pathlib.Path
) -> None:
    client.app_set("atr.host", "example.invalid")
    client.app_set("tokens.jwt", "dummy_jwt_token")
    capsys.readouterr()

    checks_url = "https://example.invalid/api/checks/list/test-project/2.3.1/00003"
    cases = [
        (client.app_check_blockers, "blocker", "note"),
        (client.app_check_concerns, "concern", "note"),
        (client.app_check_exceptions, "exception", "note"),
        (client.app_check_notes, "note", "suggestion"),
        (client.app_check_suggestions, "suggestion", "note"),
    ]

    for command, requested_status, other_status in cases:
        checks_payload = {
            "endpoint": "/checks/list",
            "checks_revision": "00003",
            "current_phase": "release_candidate_draft",
            "count": 1,
            "checks": [
                {
                    "release_name": "test-project-2.3.1",
                    "revision_number": "00003",
                    "created": "2025-01-01T00:00:00Z",
                    "status": other_status,
                    "checker": "rat",
                    "primary_rel_path": "other.txt",
                    "member_rel_path": None,
                    "message": "A different result",
                    "data": None,
                }
            ],
        }
        with aioresponses.aioresponses() as mock:
            mock.get(checks_url, status=200, payload=checks_payload)
            command("test-project", "2.3.1", "00003")

        out = capsys.readouterr().out
        assert out == f"No {requested_status} check results found for revision 00003.\n"


def test_app_check_concerns_reports_no_check_results(
    capsys: pytest.CaptureFixture[str], fixture_config_env: pathlib.Path
) -> None:
    client.app_set("atr.host", "example.invalid")
    client.app_set("tokens.jwt", "dummy_jwt_token")
    capsys.readouterr()

    checks_url = "https://example.invalid/api/checks/list/test-project/2.3.1/00003"
    checks_payload = {
        "endpoint": "/checks/list",
        "checks_revision": "00003",
        "current_phase": "release_candidate_draft",
        "count": 0,
        "checks": [],
    }
    with aioresponses.aioresponses() as mock:
        mock.get(checks_url, status=200, payload=checks_payload)
        client.app_check_concerns("test-project", "2.3.1", "00003")

    assert capsys.readouterr().out == "No check results found for revision 00003.\n"


def test_app_check_concerns_reports_hidden_member_results(
    capsys: pytest.CaptureFixture[str], fixture_config_env: pathlib.Path
) -> None:
    client.app_set("atr.host", "example.invalid")
    client.app_set("tokens.jwt", "dummy_jwt_token")

    checks_url = "https://example.invalid/api/checks/list/test-project/2.3.1/00003"
    checks_payload = {
        "endpoint": "/checks/list",
        "checks_revision": "00003",
        "current_phase": "release_candidate_draft",
        "count": 1,
        "checks": [
            {
                "release_name": "test-project-2.3.1",
                "revision_number": "00003",
                "created": "2025-01-01T00:00:00Z",
                "status": "concern",
                "checker": "atr.tasks.checks.rat.check",
                "primary_rel_path": "source.tar.gz",
                "member_rel_path": "src/example.py",
                "message": "A member concern",
                "data": None,
            }
        ],
    }
    with aioresponses.aioresponses() as mock:
        mock.get(checks_url, status=200, payload=checks_payload)
        client.app_check_concerns("test-project", "2.3.1", "00003")

    out = capsys.readouterr().out
    assert "No visible concern check results found for revision 00003." in out
    assert "1 archive-member check result hidden; use --members to show them." in out
    assert "Concern groups (keys for vote start --concerns-noted):" in out


def test_app_check_concerns_displays_release_level_results(
    capsys: pytest.CaptureFixture[str], fixture_config_env: pathlib.Path
) -> None:
    client.app_set("atr.host", "example.invalid")
    client.app_set("tokens.jwt", "dummy_jwt_token")

    checks_url = "https://example.invalid/api/checks/list/test-project/2.3.1/00003"

    def concern(path: str | None, message: str) -> dict[str, Any]:
        return {
            "release_name": "test-project-2.3.1",
            "revision_number": "00003",
            "created": "2025-01-01T00:00:00Z",
            "status": "concern",
            "checker": "atr.tasks.checks.rat.check",
            "primary_rel_path": path,
            "member_rel_path": None,
            "message": message,
            "data": None,
        }

    checks_payload = {
        "endpoint": "/checks/list",
        "checks_revision": "00003",
        "current_phase": "release_candidate_draft",
        "count": 2,
        "checks": [concern(None, "A release concern"), concern("source.tar.gz", "A file concern")],
    }
    with aioresponses.aioresponses() as mock:
        mock.get(checks_url, status=200, payload=checks_payload)
        client.app_check_concerns("test-project", "2.3.1", "00003")

    out = capsys.readouterr().out
    assert "(release)\n - A release concern (rat.check)" in out
    assert "source.tar.gz\n - A file concern (rat.check)" in out


def test_app_download_writes_file(
    capsys: pytest.CaptureFixture[str], fixture_config_env: pathlib.Path, tmp_path: pathlib.Path
) -> None:
    config.write({"atr": {"host": "example.invalid"}})
    download_url = "https://example.invalid/download/path/test-project/2.3.0/artifact.tar.gz"

    with aioresponses.aioresponses() as mock:
        mock.get(download_url, status=200, body=b"artifact bytes", content_type="application/octet-stream")
        client.app_download("test-project", "2.3.0", "artifact.tar.gz", str(tmp_path))

    saved = tmp_path / "artifact.tar.gz"
    assert saved.read_bytes() == b"artifact bytes"
    assert str(saved) in capsys.readouterr().out


def test_app_download_refuses_existing_target(
    capsys: pytest.CaptureFixture[str], fixture_config_env: pathlib.Path, tmp_path: pathlib.Path
) -> None:
    config.write({"atr": {"host": "example.invalid"}})
    existing = tmp_path / "artifact.tar.gz"
    existing.write_bytes(b"already here")

    with pytest.raises(SystemExit):
        client.app_download("test-project", "2.3.0", "artifact.tar.gz", str(tmp_path))

    assert existing.read_bytes() == b"already here"


def test_app_download_rejects_redirect(
    capsys: pytest.CaptureFixture[str], fixture_config_env: pathlib.Path, tmp_path: pathlib.Path
) -> None:
    config.write({"atr": {"host": "example.invalid"}})
    download_url = "https://example.invalid/download/path/test-project/2.3.0/missing.tar.gz"

    with aioresponses.aioresponses() as mock:
        mock.get(download_url, status=302, headers={"Location": "https://example.invalid/"})
        with pytest.raises(SystemExit):
            client.app_download("test-project", "2.3.0", "missing.tar.gz", str(tmp_path))

    assert not (tmp_path / "missing.tar.gz").exists()


def test_app_download_rejects_non_file_response(
    capsys: pytest.CaptureFixture[str], fixture_config_env: pathlib.Path, tmp_path: pathlib.Path
) -> None:
    config.write({"atr": {"host": "example.invalid"}})
    download_url = "https://example.invalid/download/path/test-project/2.3.0/somedir"

    with aioresponses.aioresponses() as mock:
        mock.get(download_url, status=200, body=b"<html>listing</html>", content_type="text/html")
        with pytest.raises(SystemExit):
            client.app_download("test-project", "2.3.0", "somedir", str(tmp_path))

    assert not (tmp_path / "somedir").exists()


def jwt_refresh_mock(mock: aioresponses.aioresponses, claims: dict[str, Any]) -> str:
    token = pyjwt.encode(
        {"sub": "alice", "iat": 1713545400, "exp": int(time.time()) + 1800, **claims},
        "test-secret-key-of-at-least-32-bytes",
        algorithm="HS256",
    )
    payload = {"endpoint": "/jwt/create", "asfuid": "alice", "jwt": token, "expires": int(time.time()) + 1800}
    mock.post("https://example.invalid/api/jwt/create", status=200, payload=payload)
    return token


@pytest.mark.parametrize(
    ("claims", "scope"),
    [
        ({}, "Scope: every project that alice can act on"),
        ({"atr_prj": "tooling"}, "Scope: project tooling only"),
        ({"atr_sys": True}, "Scope: system token"),
    ],
)
def test_app_jwt_refresh_prints_summary_without_token(
    capsys: pytest.CaptureFixture[str], fixture_config_env: pathlib.Path, claims: dict[str, Any], scope: str
) -> None:
    config.write({"atr": {"host": "example.invalid"}, "asf": {"uid": "alice"}, "tokens": {"pat": "pat"}})

    with aioresponses.aioresponses() as mock:
        token = jwt_refresh_mock(mock, claims)
        client.app_jwt_refresh()

    out = capsys.readouterr().out
    assert token not in out
    assert out.startswith("JWT refreshed for alice on example.invalid.\n")
    assert scope in out
    assert "Issued: 19 Apr 2024 at 16:50:00 UTC" in out
    assert re.search(r"Expires: .+ UTC \(in (29|30) minutes\)", out)
    assert f"Stored in: {fixture_config_env}" in out
    assert config.read()["tokens"]["jwt"] == token


def test_app_jwt_refresh_show_token_prints_only_token(
    capsys: pytest.CaptureFixture[str], fixture_config_env: pathlib.Path
) -> None:
    config.write({"atr": {"host": "example.invalid"}, "asf": {"uid": "alice"}, "tokens": {"pat": "pat"}})

    with aioresponses.aioresponses() as mock:
        token = jwt_refresh_mock(mock, {})
        client.app_jwt_refresh(show_token=True)

    assert capsys.readouterr().out == f"{token}\n"


LOGIN_CODE: Final[str] = "c" * 43


def login_browser(monkeypatch: pytest.MonkeyPatch, code: str = LOGIN_CODE) -> dict[str, str]:
    """Stand in for the browser and ATR's approval page: go straight to the callback with a code."""
    seen: dict[str, str] = {}

    def open_url(url: str) -> bool:
        query = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)
        seen.update({"url": url} | {key: values[0] for key, values in query.items()})
        callback = urllib.parse.urlencode({"code": code, "state": seen["state"]})
        target = f"http://127.0.0.1:{seen['port']}/callback?{callback}"
        threading.Thread(target=lambda: urllib.request.urlopen(target).read(), daemon=True).start()
        return True

    monkeypatch.setattr(client.webbrowser, "open", open_url)
    return seen


def login_exchange_mock(mock: aioresponses.aioresponses, asf_uid: str = "alice") -> tuple[str, dict[str, Any]]:
    """Have the exchange succeed as asf_uid. Returns the JWT, and what the client will have sent."""
    token = login_jwt(asf_uid)
    payload = {"endpoint": "/client/login", "asfuid": asf_uid, "pat": "new-pat", "jwt": token, "expires": 1713547200}
    exchanged: dict[str, Any] = {}

    def exchange(_url: Any, **kwargs: Any) -> aioresponses.CallbackResult:
        exchanged.update(kwargs["json"])
        return aioresponses.CallbackResult(status=200, payload=payload)

    mock.post("https://example.invalid/api/client/login", callback=exchange)
    return token, exchanged


def login_get(listener: login.Listener, path: str, host: str | None = None) -> int:
    """Send one request to a listener that serves it on another thread, and return the status."""
    server = threading.Thread(target=listener.handle_request)
    server.start()
    request = urllib.request.Request(f"http://127.0.0.1:{listener.server_port}{path}")
    if host is not None:
        request.add_header("Host", host)
    try:
        with urllib.request.urlopen(request) as response:
            return response.status
    except urllib.error.HTTPError as e:
        return e.code
    finally:
        server.join()


def login_jwt(asf_uid: str, host: str = "example.invalid") -> str:
    claims = {"sub": asf_uid, "iss": f"https://{host}/", "iat": 1713545400, "exp": 1713547200}
    return pyjwt.encode(claims, "test-secret-key-of-at-least-32-bytes", algorithm="HS256")


def test_app_login_first_time_stores_credentials_without_printing_them(
    capsys: pytest.CaptureFixture[str], fixture_config_env: pathlib.Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config.write({"atr": {"host": "example.invalid"}})

    seen = login_browser(monkeypatch)
    with aioresponses.aioresponses() as mock:
        token, exchanged = login_exchange_mock(mock)
        client.app_login(timeout=10)

    # The browser is sent to ATR with the challenge, and only the exchange has the verifier
    assert seen["url"].startswith("https://example.invalid/tokens/client?port=")
    assert set(seen) == {"url", "port", "state", "challenge"}
    assert exchanged == {"code": LOGIN_CODE, "verifier": exchanged["verifier"], "replaces": None}
    assert login.challenge(exchanged["verifier"]) == seen["challenge"]
    assert exchanged["verifier"] not in seen["url"]

    assert config.read() == {
        "atr": {"host": "example.invalid"},
        "asf": {"uid": "alice"},
        "tokens": {"pat": "new-pat", "jwt": token},
    }
    captured = capsys.readouterr()
    assert seen["url"] in captured.out
    assert "Waiting for you to sign in to example.invalid and approve..." in captured.out
    assert "Signed in as alice on example.invalid." in captured.out
    # There was no account for the sign in to be held to, and the client says so
    assert "Check that this is your account" in captured.out
    assert "The JWT expires on 19 Apr 2024 at 17:20:00 UTC" in captured.out
    assert f"stored in: {fixture_config_env}" in captured.out
    for secret in ("new-pat", token, exchanged["verifier"], LOGIN_CODE):
        assert secret not in captured.out + captured.err


def test_app_login_again_expects_the_configured_account_and_replaces_its_pat(
    capsys: pytest.CaptureFixture[str], fixture_config_env: pathlib.Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config.write(
        {
            "atr": {"host": "example.invalid"},
            "asf": {"uid": "alice"},
            "tokens": {"pat": "old-pat", "jwt": login_jwt("alice")},
        }
    )

    seen = login_browser(monkeypatch)
    with aioresponses.aioresponses() as mock:
        _, exchanged = login_exchange_mock(mock)
        client.app_login(timeout=10)

    assert seen["uid"] == "alice"
    # The stored JWT shows that the stored PAT is for this host, so ATR is asked to revoke it
    assert exchanged["replaces"] == "old-pat"
    assert config.read()["tokens"]["pat"] == "new-pat"
    out = capsys.readouterr().out
    assert "Waiting for you to sign in to example.invalid as alice and approve..." in out
    assert "Signed in as alice on example.invalid." in out
    assert "Note:" not in out
    assert "Check that this is your account" not in out
    assert "old-pat" not in out


@pytest.mark.parametrize(
    "tokens",
    [
        {"pat": "old-pat"},
        {"pat": "old-pat", "jwt": "not-a-jwt"},
        {"pat": "old-pat", "jwt": login_jwt("alice", host="releases.apache.org")},
    ],
    ids=["no jwt", "bad jwt", "jwt of another host"],
)
def test_app_login_keeps_a_pat_that_may_be_for_another_host_to_itself(
    fixture_config_env: pathlib.Path, monkeypatch: pytest.MonkeyPatch, tokens: dict[str, str]
) -> None:
    config.write({"atr": {"host": "example.invalid"}, "asf": {"uid": "alice"}, "tokens": tokens})

    login_browser(monkeypatch)
    with aioresponses.aioresponses() as mock:
        _, exchanged = login_exchange_mock(mock)
        client.app_login(timeout=10)

    assert exchanged["replaces"] is None


def test_app_login_as_a_named_account_notes_the_change(
    capsys: pytest.CaptureFixture[str], fixture_config_env: pathlib.Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config.write({"atr": {"host": "example.invalid"}, "asf": {"uid": "alice"}})

    seen = login_browser(monkeypatch)
    with aioresponses.aioresponses() as mock:
        login_exchange_mock(mock, "bob")
        client.app_login("bob", timeout=10)

    assert seen["uid"] == "bob"
    assert config.read()["asf"]["uid"] == "bob"
    out = capsys.readouterr().out
    assert "Signed in as bob on example.invalid." in out
    assert "Note: this client was configured as alice before, and now acts as bob." in out


def test_app_login_refuses_an_account_that_it_did_not_expect(
    capsys: pytest.CaptureFixture[str], fixture_config_env: pathlib.Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Another user of the computer read the sign in address, changed the account in it, and approved as themselves
    before = {"atr": {"host": "example.invalid"}, "asf": {"uid": "alice"}, "tokens": {"pat": "old-pat"}}
    config.write(before)

    login_browser(monkeypatch)
    with aioresponses.aioresponses() as mock:
        token, _ = login_exchange_mock(mock, "mallory")
        with pytest.raises(SystemExit):
            client.app_login(timeout=10)

    assert config.read() == before
    captured = capsys.readouterr()
    assert "The sign in was approved as mallory, not as alice, so nothing was stored." in captured.err
    assert "Signed in as" not in captured.out
    for secret in ("new-pat", token):
        assert secret not in captured.out + captured.err


def test_app_login_no_browser_prints_the_address(
    capsys: pytest.CaptureFixture[str], fixture_config_env: pathlib.Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config.write({"atr": {"host": "example.invalid"}})
    monkeypatch.setattr(client.webbrowser, "open", lambda _url: pytest.fail("the browser was opened"))

    with pytest.raises(SystemExit):
        client.app_login(no_browser=True, timeout=0)

    captured = capsys.readouterr()
    assert "Open this address in a browser on this computer:" in captured.out
    assert "https://example.invalid/tokens/client?port=" in captured.out
    assert "Timed out waiting for the sign in to be approved" in captured.err
    assert "tokens" not in config.read()


@pytest.mark.parametrize(
    "response",
    [
        {"status": 401, "payload": {"error": "The sign in code is invalid or has expired"}},
        {"status": 302, "headers": {"Location": "https://attacker.invalid/"}},
        {"payload": {"endpoint": "/jwt/create", "asfuid": "alice", "jwt": "example-jwt", "expires": 1}},
        {"payload": {"endpoint": "/client/login", "asfuid": "alice", "pat": "example-pat", "jwt": "example-jwt"}},
    ],
    ids=["refused", "redirect", "another endpoint", "missing field"],
)
def test_app_login_stores_nothing_when_the_exchange_fails(
    capsys: pytest.CaptureFixture[str],
    fixture_config_env: pathlib.Path,
    monkeypatch: pytest.MonkeyPatch,
    response: dict[str, Any],
) -> None:
    before = {"atr": {"host": "example.invalid"}, "asf": {"uid": "alice"}, "tokens": {"pat": "old-pat"}}
    config.write(before)

    login_browser(monkeypatch)
    with aioresponses.aioresponses() as mock:
        mock.post("https://example.invalid/api/client/login", **response)
        with pytest.raises(SystemExit):
            client.app_login(timeout=10)

    assert config.read() == before
    stderr = capsys.readouterr().err
    assert "example-pat" not in stderr
    assert "example-jwt" not in stderr
    # A refused exchange, such as of an expired code, says what to do about it
    if "status" in response:
        assert f"Credential request failed: {response['status']} https://example.invalid/api/client/login" in stderr
        assert "Run 'atr login' to start a new one." in stderr


@pytest.mark.parametrize("asf_uid", ["Alice", "a", "alice smith", "alice&port=1", "../alice"])
def test_app_login_refuses_an_argument_that_is_not_an_asf_uid(
    capsys: pytest.CaptureFixture[str], fixture_config_env: pathlib.Path, monkeypatch: pytest.MonkeyPatch, asf_uid: str
) -> None:
    config.write({"atr": {"host": "example.invalid"}})
    monkeypatch.setattr(client.webbrowser, "open", lambda _url: pytest.fail("the browser was opened"))

    with pytest.raises(SystemExit):
        client.app_login(asf_uid, timeout=0)

    captured = capsys.readouterr()
    assert "Not an ASF UID: " in captured.err
    assert "tokens/client" not in captured.out


def test_app_login_sends_nothing_when_the_code_is_not_a_code(
    capsys: pytest.CaptureFixture[str], fixture_config_env: pathlib.Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config.write({"atr": {"host": "example.invalid"}})

    login_browser(monkeypatch, code="not a code")
    with aioresponses.aioresponses() as mock:
        with pytest.raises(SystemExit):
            client.app_login(timeout=10)
        assert mock.requests == {}

    assert "The browser brought something that is not a sign in code." in capsys.readouterr().err


def test_login_attempt_follows_pkce() -> None:
    # The example in RFC 7636, appendix B
    verifier = "dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk"
    assert login.challenge(verifier) == "E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM"

    first, second = login.attempt_new(), login.attempt_new()
    assert first.challenge == login.challenge(first.verifier)
    assert re.fullmatch(r"[A-Za-z0-9_-]{43}", first.challenge)
    # RFC 7636 allows a verifier of 43 to 128 characters
    assert re.fullmatch(r"[A-Za-z0-9_-]{43,128}", first.verifier)
    assert re.fullmatch(r"[A-Za-z0-9_-]{16,128}", first.state)
    assert len({first.state, first.verifier, second.state, second.verifier}) == 4
    # The models that the exchange is sent with accept what an attempt makes
    models.api.ClientLoginArgs(code=LOGIN_CODE, verifier=first.verifier)


def test_login_callback_page_does_not_say_that_the_sign_in_worked() -> None:
    attempt = login.attempt_new()
    with login.Listener(attempt) as listener:
        server = threading.Thread(target=listener.handle_request)
        server.start()
        url = f"http://127.0.0.1:{listener.server_port}/callback?code={LOGIN_CODE}&state={attempt.state}"
        with urllib.request.urlopen(url) as response:
            page = response.read().decode()
        server.join()
    # The exchange of the code is still to come, and can fail
    assert "Your approval has reached the atr client." in page
    assert "Go back to your terminal to see the result." in page


def test_login_listener_accepts_only_the_callback_of_its_own_attempt() -> None:
    attempt = login.attempt_new()
    with login.Listener(attempt) as listener:
        assert listener.server_address[0] == "127.0.0.1"
        good = f"/callback?code={LOGIN_CODE}&state={attempt.state}"
        refused = [
            (f"/?code={LOGIN_CODE}&state={attempt.state}", None, 404),
            ("/callback", None, 400),
            (f"/callback?code={LOGIN_CODE}", None, 400),
            (f"/callback?code={LOGIN_CODE}&state={login.attempt_new().state}", None, 400),
            (f"/callback?state={attempt.state}", None, 400),
            # A name that an attacker's DNS points at the loopback address
            (good, f"rebound.attacker.invalid:{listener.server_port}", 400),
        ]
        for path, host, status in refused:
            assert login_get(listener, path, host) == status
            assert listener.code is None
        assert login_get(listener, good) == 200
        assert login.code_wait(listener, timeout=0) == LOGIN_CODE


def test_login_wait_times_out_while_a_connection_sends_nothing(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(login, "REQUEST_TIMEOUT", 0.2)
    with login.Listener(login.attempt_new()) as listener:
        # Connected, and never sends a request
        with socket.create_connection(("127.0.0.1", listener.server_port)):
            started = time.monotonic()
            with pytest.raises(SystemExit):
                login.code_wait(listener, timeout=0.5)
            waited = time.monotonic() - started
    assert waited < 3
    assert "Timed out waiting for the sign in to be approved" in capsys.readouterr().err


def test_app_release_list_not_found(capsys: pytest.CaptureFixture[str], fixture_config_env: pathlib.Path) -> None:
    client.app_set("atr.host", "example.invalid")

    releases_url = "https://example.invalid/api/project/releases/nonexistent-project"

    with aioresponses.aioresponses() as mock:
        mock.get(releases_url, status=404, body="Not Found")

        with pytest.raises(SystemExit):
            client.app_release_list("nonexistent-project")


def test_app_sbom_generate_wait_polls_until_completed(
    capsys: pytest.CaptureFixture[str], fixture_config_env: pathlib.Path
) -> None:
    config.write(
        {
            "atr": {"host": "example.invalid"},
            "tokens": {"jwt": "dummy_jwt_token"},
        }
    )
    generate_url = "https://example.invalid/api/sbom/generate"
    task_url = "https://example.invalid/api/task/get/42"
    queued_task = {
        "id": 42,
        "task_type": "sbom_generate",
        "task_args": {},
        "asf_uid": "test_asf_uid",
        "status": "queued",
    }
    completed_task = dict(queued_task)
    completed_task["status"] = "completed"
    completed_task["result"] = {
        "kind": "sbom_generate",
        "path": "artifact.tar.gz.cdx.json",
        "bom_version": 2,
        "revision_number": "00002",
    }

    with aioresponses.aioresponses() as mock:
        mock.post(generate_url, status=202, payload={"endpoint": "/sbom/generate", "task": queued_task})
        mock.get(task_url, status=200, payload={"endpoint": "/task/get", "task": completed_task})
        client.app_sbom_generate("test-project", "2.3.0", "artifact.tar.gz", wait=True)

    record = json.loads(capsys.readouterr().out)
    assert record["status"] == "completed"
    assert record["result"]["revision_number"] == "00002"


def test_app_sign_default_signs_locally(
    capsys: pytest.CaptureFixture[str], fixture_config_env: pathlib.Path, tmp_path: pathlib.Path
) -> None:
    key = _ed25519_key()
    key_path = tmp_path / "signing-key.asc"
    key_path.write_text(key.to_armored(), encoding="utf-8")
    config.write({"atr": {"host": "example.invalid"}})
    download_url = "https://example.invalid/download/path/test-project/2.3.0/artifact.tar.gz.cdx.json"

    with aioresponses.aioresponses() as mock:
        mock.get(download_url, status=200, body=b"sbom bytes", content_type="application/octet-stream")
        client.app_sign("test-project", "2.3.0", "artifact.tar.gz.cdx.json", str(tmp_path), key=str(key_path))

    asc_path = tmp_path / "artifact.tar.gz.cdx.json.asc"
    assert str(asc_path) in capsys.readouterr().out
    signature, _ = openpgp.DetachedSignature.from_armor(asc_path.read_text(encoding="utf-8"))
    signature.verify(key.to_public_key(), b"sbom bytes")


def test_app_sign_uploads_detached_signature(
    capsys: pytest.CaptureFixture[str], fixture_config_env: pathlib.Path, tmp_path: pathlib.Path
) -> None:
    key = _ed25519_key()
    key_path = tmp_path / "signing-key.asc"
    key_path.write_text(key.to_armored(), encoding="utf-8")
    config.write(
        {
            "atr": {"host": "example.invalid"},
            "tokens": {"jwt": "dummy_jwt_token"},
        }
    )
    project_url = "https://example.invalid/api/project/get/test-project"
    committee_url = "https://example.invalid/api/committee/keys/test-committee"
    release_url = "https://example.invalid/api/release/get/test-project/2.3.0"
    download_url = "https://example.invalid/download/path/test-project/2.3.0/artifact.tar.gz.cdx.json"
    store_url = re.compile(r"https://example\.invalid/api/release/store\?.*")
    stored: list[dict[str, Any]] = []

    def capture_store(url: Any, **kwargs: Any) -> aioresponses.CallbackResult:
        stored.append({"query": dict(url.query), "content": kwargs["data"].read()})
        return aioresponses.CallbackResult(
            status=201,
            payload={
                "endpoint": "/release/store",
                "quarantined": False,
                "revision": {
                    "key": "test-project-2.3.0 00003",
                    "release_key": "test-project-2.3.0",
                    "seq": 3,
                    "number": "00003",
                    "asfuid": "test_asf_uid",
                    "phase": "release_candidate_draft",
                },
            },
        )

    with aioresponses.aioresponses() as mock:
        mock.get(
            project_url,
            status=200,
            payload={"endpoint": "/project/get", "project": {"key": "test-project", "committee_key": "test-committee"}},
        )
        mock.get(
            committee_url,
            status=200,
            payload={"endpoint": "/committee/keys", "keys": [{"fingerprint": key.fingerprint}]},
        )
        mock.get(
            release_url,
            status=200,
            payload={
                "endpoint": "/release/get",
                "release": {
                    "key": "test-project-2.3.0",
                    "project_key": "test-project",
                    "version": "2.3.0",
                    "phase": "release_candidate_draft",
                    "latest_revision_number": "00002",
                },
            },
        )
        mock.get(download_url, status=200, body=b"sbom bytes", content_type="application/octet-stream")
        mock.post(store_url, callback=capture_store)
        client.app_sign(
            "test-project", "2.3.0", "artifact.tar.gz.cdx.json", str(tmp_path), key=str(key_path), upload=True
        )

    record = json.loads(capsys.readouterr().out)
    assert record["number"] == "00003"
    assert stored[0]["query"]["relpath"] == "artifact.tar.gz.cdx.json.asc"
    assert stored[0]["query"]["expected_revision"] == "00002"
    armored = stored[0]["content"].decode("utf-8")
    signature, _ = openpgp.DetachedSignature.from_armor(armored)
    signature.verify(key.to_public_key(), b"sbom bytes")
    assert (tmp_path / "artifact.tar.gz.cdx.json.asc").read_text(encoding="utf-8") == armored


def test_sign_ignores_revoked_uid_certifications() -> None:
    key, _ = openpgp.SecretKey.from_armor(REVOKED_UID_SECRET_KEY_ASC)
    effective = sign._effective_self_signature(key, int(time.time()))
    assert effective is not None
    assert effective.signature_type == "cert-positive"
    assert isinstance(sign.select_signing_component(key), openpgp.SecretKey)


def test_sign_loads_certified_key(tmp_path: pathlib.Path) -> None:
    key_path = tmp_path / "certified.asc"
    key_path.write_text(CERTIFIED_SECRET_KEY_ASC, encoding="utf-8")
    key = sign.load_secret_key(key_path)
    component = sign.select_signing_component(key)
    assert isinstance(component, openpgp.SecretKey)

    armored = sign.sign_detached(b"data", component, None)

    signature, _ = openpgp.DetachedSignature.from_armor(armored)
    signature.verify(key.to_public_key(), b"data")


def test_sign_protected_primary_needs_password() -> None:
    key = _ed25519_key(passphrase="correct horse")
    component = sign.select_signing_component(key)
    assert isinstance(component, openpgp.SecretKey)
    assert sign.component_is_protected(key, component)

    armored = sign.sign_detached(b"data", component, "correct horse")

    signature, _ = openpgp.DetachedSignature.from_armor(armored)
    signature.verify(key.to_public_key(), b"data")


def test_sign_rejects_dummy_primary_export() -> None:
    key, _ = openpgp.SecretKey.from_armor(DUMMY_PRIMARY_SECRET_KEY_ASC)
    assert sign.select_signing_component(key) is None


def test_sign_rejects_expired_primary() -> None:
    key, _ = openpgp.SecretKey.from_armor(EXPIRED_PRIMARY_SECRET_KEY_ASC)
    assert sign.select_signing_component(key) is None


def test_sign_rejects_expired_subkey() -> None:
    key, _ = openpgp.SecretKey.from_armor(EXPIRED_SUBKEY_SECRET_KEY_ASC)
    assert sign.select_signing_component(key) is None


def test_sign_rejects_multi_key_file(tmp_path: pathlib.Path) -> None:
    key_path = tmp_path / "many.pgp"
    key_path.write_bytes(_ed25519_key().to_bytes() + _ed25519_key().to_bytes())

    with pytest.raises(ValueError, match="exactly one key"):
        sign.load_secret_key(key_path)


def test_sign_rejects_v6_certify_only_primary() -> None:
    key = (
        openpgp.SecretKeyParamsBuilder()
        .version(6)
        .key_type(openpgp.KeyType.ed25519())
        .can_sign(False)
        .can_certify(True)
        .primary_user_id("V6 Cert Only <v6@example.invalid>")
        .build()
        .generate()
    )
    assert sign.select_signing_component(key) is None


def test_sign_selects_primary_for_simple_key() -> None:
    key = _ed25519_key()
    component = sign.select_signing_component(key)
    assert isinstance(component, openpgp.SecretKey)
    assert not sign.component_is_protected(key, component)

    armored = sign.sign_detached(b"data", component, None)

    signature, _ = openpgp.DetachedSignature.from_armor(armored)
    assert signature.signature_info().issuer_fingerprints == [key.fingerprint]
    signature.verify(key.to_public_key(), b"data")


def test_sign_selects_signing_subkey() -> None:
    key = _ed25519_key(primary_can_sign=False, with_signing_subkey=True)
    component = sign.select_signing_component(key)
    assert isinstance(component, openpgp.SecretSubkey)
    assert component.fingerprint == key.secret_subkeys[0].fingerprint

    armored = sign.sign_detached(b"data", component, None)

    signature, _ = openpgp.DetachedSignature.from_armor(armored)
    assert signature.signature_info().issuer_fingerprints == [component.fingerprint]
    signature.verify(key.to_public_key(), b"data")


def test_sign_selects_v6_signing_subkey() -> None:
    subkey = openpgp.SubkeyParamsBuilder().version(6).key_type(openpgp.KeyType.ed25519()).can_sign(True).build()
    key = (
        openpgp.SecretKeyParamsBuilder()
        .version(6)
        .key_type(openpgp.KeyType.ed25519())
        .can_sign(False)
        .can_certify(True)
        .primary_user_id("V6 Signer <v6s@example.invalid>")
        .subkey(subkey)
        .build()
        .generate()
    )
    component = sign.select_signing_component(key)
    assert isinstance(component, openpgp.SecretSubkey)

    armored = sign.sign_detached(b"data", component, None)

    signature, _ = openpgp.DetachedSignature.from_armor(armored)
    signature.verify(key.to_public_key(), b"data")


def test_sign_survives_revoked_primary_uid() -> None:
    key, _ = openpgp.SecretKey.from_armor(REVOKED_PRIMARY_UID_SECRET_KEY_ASC)
    effective = sign._effective_self_signature(key, int(time.time()))
    assert effective is not None
    assert effective.signature_type == "cert-positive"
    assert isinstance(sign.select_signing_component(key), openpgp.SecretKey)


def _ed25519_key(
    primary_can_sign: bool = True,
    with_signing_subkey: bool = False,
    passphrase: str | None = None,
) -> openpgp.SecretKey:
    builder = (
        openpgp.SecretKeyParamsBuilder()
        .key_type(openpgp.KeyType.ed25519())
        .can_sign(primary_can_sign)
        .can_certify(True)
        .primary_user_id("Signer <signer@example.invalid>")
        .passphrase(passphrase)
    )
    if with_signing_subkey:
        subkey = openpgp.SubkeyParamsBuilder().key_type(openpgp.KeyType.ed25519()).can_sign(True).build()
        builder = builder.subkey(subkey)
    return builder.build().generate()


def test_task_wait_returns_terminal_task_from_final_poll(monkeypatch: pytest.MonkeyPatch) -> None:
    queued = models.sql.Task(
        id=42,
        task_type=models.sql.TaskType.SBOM_GENERATE,
        task_args={},
        asf_uid="test",
        status=models.sql.TaskStatus.QUEUED,
    )
    completed = models.sql.Task(
        id=42,
        task_type=models.sql.TaskType.SBOM_GENERATE,
        task_args={},
        asf_uid="test",
        status=models.sql.TaskStatus.COMPLETED,
    )

    monkeypatch.setattr(client.api, "task_get", lambda _task_id: types.SimpleNamespace(task=completed))
    monkeypatch.setattr(client.time, "sleep", lambda _seconds: None)

    result = client.task_wait(queued, 0.5)

    assert result.status == models.sql.TaskStatus.COMPLETED


def test_app_vote_start_serializes_template_defaults_and_file_body(
    capsys: pytest.CaptureFixture[str], fixture_config_env: pathlib.Path, tmp_path: pathlib.Path
) -> None:
    client.app_set("atr.host", "example.invalid")
    client.app_set("tokens.jwt", "dummy_jwt_token")
    capsys.readouterr()

    vote_url = "https://example.invalid/api/vote/start"
    captured_requests: list[dict[str, Any]] = []
    response_payload = {
        "endpoint": "/vote/start",
        "task": {
            "task_type": "vote_initiate",
            "task_args": {},
            "asf_uid": "test-user",
        },
    }

    def capture_request(_url: Any, **kwargs: Any) -> aioresponses.CallbackResult:
        captured_requests.append(kwargs["json"])
        return aioresponses.CallbackResult(status=201, payload=response_payload)

    body_path = tmp_path / "vote-body.txt"
    body_path.write_text("Custom vote body\n", encoding="utf-8")

    with aioresponses.aioresponses() as mock:
        mock.post(vote_url, callback=capture_request)
        mock.post(vote_url, callback=capture_request)
        client.app_vote_start("test-project", "2.3.1", mailing_list="dev@example.apache.org")
        client.app_vote_start(
            "test-project",
            "2.3.1",
            mailing_list="dev@example.apache.org",
            subject="[VOTE] Custom subject",
            body_file=str(body_path),
        )

    assert captured_requests[0]["subject"] is None
    assert captured_requests[0]["body"] is None
    assert captured_requests[0]["vote_duration"] is None
    assert captured_requests[1]["subject"] == "[VOTE] Custom subject"
    assert captured_requests[1]["body"] == "Custom vote body\n"


def test_app_vote_start_rejects_body_and_body_file(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit):
        client.app_vote_start(
            "test-project",
            "2.3.1",
            mailing_list="dev@example.apache.org",
            body="Literal body",
            body_file="body.txt",
        )

    assert capsys.readouterr().err == "atr: error: Cannot use both --body and --body-file.\n"


def test_app_vote_start_rejects_file_path_as_literal_body(
    capsys: pytest.CaptureFixture[str], tmp_path: pathlib.Path
) -> None:
    body_path = tmp_path / "vote-body.txt"
    body_path.write_text("Custom vote body\n", encoding="utf-8")

    with pytest.raises(SystemExit):
        client.app_vote_start("test-project", "2.3.1", mailing_list="dev@example.apache.org", body=str(body_path))

    assert capsys.readouterr().err == (
        "atr: error: The --body value names an existing file; use --body-file instead.\n"
    )


def test_app_release_list_success(capsys: pytest.CaptureFixture[str], fixture_config_env: pathlib.Path) -> None:
    client.app_set("atr.host", "example.invalid")

    releases_url = "https://example.invalid/api/project/releases/test-project"

    payload = {
        "endpoint": "/project/releases",
        "count": 2,
        "releases": [
            {
                "name": "test-project-2.3.1",
                "project_name": "test-project",
                "version": "2.3.1",
                "phase": "release_candidate_draft",
                "created": "2025-01-01T00:00:00.000000Z",
                "latest_revision_number": "00003",
                "package_managers": [],
                "sboms": [],
                "votes": [],
                "vote_manual": False,
            },
            {
                "name": "test-project-2.3.0",
                "project_name": "test-project",
                "version": "2.3.0",
                "phase": "release",
                "created": "2024-07-04T00:00:00.000000Z",
                "latest_revision_number": "00001",
                "package_managers": [],
                "sboms": [],
                "votes": [],
                "vote_manual": False,
            },
        ],
    }

    with aioresponses.aioresponses() as mock:
        mock.get(releases_url, status=200, payload=payload)

        client.app_release_list("test-project")

        captured = capsys.readouterr()
        assert "Total releases: 2" in captured.out
        assert "2.3.1" in captured.out
        assert "2.3.0" in captured.out


def test_app_distribution_list_success(capsys: pytest.CaptureFixture[str], fixture_config_env: pathlib.Path) -> None:
    client.app_set("atr.host", "example.invalid")

    distributions_url = "https://example.invalid/api/distribution/list/test-project/2.3.1"

    payload = {
        "endpoint": "/distribution/list",
        "distributions": [
            {
                "platform": "ARTIFACT_HUB",
                "owner_namespace": "acme",
                "package": "widget",
                "version": "0.0.1",
                "staging": False,
                "pending": True,
                "upload_date": "2026-06-15T12:00:00+00:00",
                "api_url": "https://api.example/x",
                "web_url": "https://web.example/x",
            },
            {
                "platform": "NPM",
                "owner_namespace": "",
                "package": "thing",
                "version": "1.2.3",
                "staging": True,
                "pending": False,
            },
        ],
    }

    with aioresponses.aioresponses() as mock:
        mock.get(distributions_url, status=200, payload=payload)

        client.app_distribution_list("test-project", "2.3.1")

        captured = capsys.readouterr()
        assert "ARTIFACT_HUB acme/widget@0.0.1 (pending)" in captured.out
        assert "NPM -/thing@1.2.3 (staging)" in captured.out


def test_app_distribution_list_empty(capsys: pytest.CaptureFixture[str], fixture_config_env: pathlib.Path) -> None:
    client.app_set("atr.host", "example.invalid")
    capsys.readouterr()

    distributions_url = "https://example.invalid/api/distribution/list/test-project/2.3.1"

    with aioresponses.aioresponses() as mock:
        mock.get(distributions_url, status=200, payload={"endpoint": "/distribution/list", "distributions": []})

        client.app_distribution_list("test-project", "2.3.1")

        assert capsys.readouterr().out == ""


@pytest.mark.parametrize(
    ("staging_args", "staging"), [([], False), (["true"], True), (["false"], False), (["--staging"], True)]
)
def test_app_distribution_record_staging(
    staging_args: list[str], staging: bool, fixture_config_env: pathlib.Path
) -> None:
    config.write({"atr": {"host": "example.invalid"}, "tokens": {"jwt": "dummy_jwt_token"}})
    record_url = "https://example.invalid/api/distribution/record"
    args = ["record", "test-project", "2.3.1", "NPM", "None", "react", "18.2.0", *staging_args]

    with aioresponses.aioresponses() as mock:
        mock.post(record_url, payload={"endpoint": "/distribution/record", "success": True})
        client.APP_DISTRIBUTION(args, result_action="return_value")
        mock.assert_called_once_with(
            record_url,
            method="POST",
            args_to_match=["json"],
            json={
                "project": "test-project",
                "version": "2.3.1",
                "platform": "NPM",
                "distribution_owner_namespace": None,
                "distribution_package": "react",
                "distribution_version": "18.2.0",
                "distribution_checksum": None,
                "staging": staging,
                "details": False,
            },
        )


def test_app_distribution_record_with_a_checksum(fixture_config_env: pathlib.Path) -> None:
    config.write({"atr": {"host": "example.invalid"}, "tokens": {"jwt": "dummy_jwt_token"}})
    record_url = "https://example.invalid/api/distribution/record"
    digest = "555BD98592883255FA00DE14F1151A917B5D77D5"
    args = ["record", "test-project", "2.3.1", "NPM", "None", "react", "18.2.0", "--checksum", f"sha1:{digest}"]

    with aioresponses.aioresponses() as mock:
        mock.post(record_url, payload={"endpoint": "/distribution/record", "success": True})
        client.APP_DISTRIBUTION(args, result_action="return_value")
        mock.assert_called_once_with(
            record_url,
            method="POST",
            args_to_match=["json"],
            json={
                "project": "test-project",
                "version": "2.3.1",
                "platform": "NPM",
                "distribution_owner_namespace": None,
                "distribution_package": "react",
                "distribution_version": "18.2.0",
                "distribution_checksum": f"sha1:{digest.lower()}",
                "staging": False,
                "details": False,
            },
        )


@pytest.mark.parametrize(
    ("checksum", "message"),
    [
        ("md5:d41d8cd98f00b204e9800998ecf8427e", "must start with its algorithm"),
        ("555bd98592883255fa00de14f1151a917b5d77d5", "must start with its algorithm"),
        ("sha1:555bd985", "must be 40 hexadecimal characters"),
        ("sha256:" + "g" * 64, "must be 64 hexadecimal characters"),
    ],
)
def test_app_distribution_record_rejects_a_bad_checksum(
    checksum: str, message: str, capsys: pytest.CaptureFixture[str], fixture_config_env: pathlib.Path
) -> None:
    config.write({"atr": {"host": "example.invalid"}, "tokens": {"jwt": "dummy_jwt_token"}})
    args = ["record", "test-project", "2.3.1", "NPM", "None", "react", "18.2.0", "--checksum", checksum]

    with aioresponses.aioresponses() as mock:
        with pytest.raises(SystemExit):
            client.APP_DISTRIBUTION(args, result_action="return_value")
        assert not mock.requests

    assert message in capsys.readouterr().err


def test_app_distribution_record_treats_a_blank_checksum_as_none(fixture_config_env: pathlib.Path) -> None:
    config.write({"atr": {"host": "example.invalid"}, "tokens": {"jwt": "dummy_jwt_token"}})
    record_url = "https://example.invalid/api/distribution/record"
    args = ["record", "test-project", "2.3.1", "NPM", "None", "react", "18.2.0", "--checksum", " "]

    with aioresponses.aioresponses() as mock:
        mock.post(record_url, payload={"endpoint": "/distribution/record", "success": True})
        client.APP_DISTRIBUTION(args, result_action="return_value")
        mock.assert_called_once_with(
            record_url,
            method="POST",
            args_to_match=["json"],
            json={
                "project": "test-project",
                "version": "2.3.1",
                "platform": "NPM",
                "distribution_owner_namespace": None,
                "distribution_package": "react",
                "distribution_version": "18.2.0",
                "distribution_checksum": None,
                "staging": False,
                "details": False,
            },
        )


def test_app_distribution_record_accepts_a_package_name_with_dots_and_underscores(
    fixture_config_env: pathlib.Path,
) -> None:
    config.write({"atr": {"host": "example.invalid"}, "tokens": {"jwt": "dummy_jwt_token"}})
    record_url = "https://example.invalid/api/distribution/record"
    args = ["record", "test-project", "2.3.1", "MAVEN", "org.apache.kafka", "kafka_2.13", "4.0.0"]

    with aioresponses.aioresponses() as mock:
        mock.post(record_url, payload={"endpoint": "/distribution/record", "success": True})
        client.APP_DISTRIBUTION(args, result_action="return_value")
        mock.assert_called_once_with(
            record_url,
            method="POST",
            args_to_match=["json"],
            json={
                "project": "test-project",
                "version": "2.3.1",
                "platform": "MAVEN",
                "distribution_owner_namespace": "org.apache.kafka",
                "distribution_package": "kafka_2.13",
                "distribution_version": "4.0.0",
                "distribution_checksum": None,
                "staging": False,
                "details": False,
            },
        )


@pytest.mark.parametrize(
    ("commit_args", "commit"),
    [(["0123456789ABCDEF0123456789ABCDEF01234567"], "0123456789abcdef0123456789abcdef01234567"), (["--clear"], None)],
)
def test_app_release_commit(
    commit_args: list[str],
    commit: str | None,
    capsys: pytest.CaptureFixture[str],
    fixture_config_env: pathlib.Path,
) -> None:
    config.write({"atr": {"host": "example.invalid"}, "tokens": {"jwt": "dummy_jwt_token"}})
    commit_url = "https://example.invalid/api/release/commit"
    release = {"key": "test-project-2.3.1", "project_key": "test-project", "version": "2.3.1"}

    with aioresponses.aioresponses() as mock:
        mock.post(commit_url, payload={"endpoint": "/release/commit", "release": release})
        client.APP_RELEASE(["commit", "test-project", "2.3.1", *commit_args], result_action="return_value")
        mock.assert_called_once_with(
            commit_url,
            method="POST",
            args_to_match=["json"],
            json={"project": "test-project", "version": "2.3.1", "commit": commit},
        )

    assert json.loads(capsys.readouterr().out)["key"] == "test-project-2.3.1"


@pytest.mark.parametrize(
    ("commit_args", "error"),
    [
        ([], "Give a commit, or --clear to remove one."),
        (["0123456789abcdef0123456789abcdef01234567", "--clear"], "Give a commit or --clear, not both."),
    ],
)
def test_app_release_commit_needs_commit_or_clear(
    commit_args: list[str], error: str, capsys: pytest.CaptureFixture[str], fixture_config_env: pathlib.Path
) -> None:
    with pytest.raises(SystemExit):
        client.APP_RELEASE(["commit", "test-project", "2.3.1", *commit_args], result_action="return_value")
    assert error in capsys.readouterr().err


def test_app_release_source(capsys: pytest.CaptureFixture[str], fixture_config_env: pathlib.Path) -> None:
    config.write({"atr": {"host": "example.invalid"}, "tokens": {"jwt": "dummy_jwt_token"}})
    source_url = "https://example.invalid/api/release/source"
    args = [
        "source",
        "test-project",
        "2.3.1",
        "test-project-2.3.1-src.tar.gz=apache/test-project@0123456789ABCDEF0123456789ABCDEF01234567",
        "test-project-ui-2.3.1-src.tar.gz=apache/test-project-ui@89abcdef0123456789abcdef0123456789abcdef",
        "--revision",
        "00003",
    ]

    with aioresponses.aioresponses() as mock:
        mock.post(source_url, status=201, payload={"endpoint": "/release/source", "revision": REVISION_00004})
        client.APP_RELEASE(args, result_action="return_value")
        mock.assert_called_once_with(
            source_url,
            method="POST",
            args_to_match=["json"],
            json={
                "project": "test-project",
                "version": "2.3.1",
                "sources": [
                    {
                        "relpath": "test-project-2.3.1-src.tar.gz",
                        "repository": "apache/test-project",
                        "commit": "0123456789abcdef0123456789abcdef01234567",
                    },
                    {
                        "relpath": "test-project-ui-2.3.1-src.tar.gz",
                        "repository": "apache/test-project-ui",
                        "commit": "89abcdef0123456789abcdef0123456789abcdef",
                    },
                ],
                "expected_revision": "00003",
            },
        )

    assert json.loads(capsys.readouterr().out)["number"] == "00004"


@pytest.mark.parametrize("source", ["test-project-2.3.1-src.tar.gz", "test-project-2.3.1-src.tar.gz=apache/test"])
def test_app_release_source_rejects_malformed_source(
    source: str, capsys: pytest.CaptureFixture[str], fixture_config_env: pathlib.Path
) -> None:
    with pytest.raises(SystemExit):
        client.APP_RELEASE(["source", "test-project", "2.3.1", source], result_action="return_value")
    assert "PATH=OWNER/REPO@COMMIT" in capsys.readouterr().err


def test_app_set_show(capsys: pytest.CaptureFixture[str], fixture_config_env: pathlib.Path) -> None:
    client.app_set("atr.host", "example.invalid")
    client.app_show("atr.host")
    assert capsys.readouterr().out == 'Set atr.host to "example.invalid".\nexample.invalid\n'


def test_app_upload_sends_source_commit(
    capsys: pytest.CaptureFixture[str], fixture_config_env: pathlib.Path, tmp_path: pathlib.Path
) -> None:
    config.write({"atr": {"host": "example.invalid"}, "tokens": {"jwt": "dummy_jwt_token"}})
    release_url = "https://example.invalid/api/release/get/test-project/2.3.1"
    store_url = re.compile(r"https://example\.invalid/api/release/store\?.*")
    queries: list[dict[str, str]] = []

    def capture_store(url: Any, **kwargs: Any) -> aioresponses.CallbackResult:
        queries.append(dict(url.query))
        return aioresponses.CallbackResult(
            status=201,
            payload={"endpoint": "/release/store", "quarantined": False, "revision": REVISION_00004},
        )

    artifact = tmp_path / "test-project-2.3.1-src.tar.gz"
    artifact.write_bytes(b"source bytes")
    release = {"key": "test-project-2.3.1", "project_key": "test-project", "version": "2.3.1"}
    with aioresponses.aioresponses() as mock:
        mock.get(release_url, payload={"endpoint": "/release/get", "release": release})
        mock.post(store_url, callback=capture_store)
        client.APP(
            [
                "upload",
                "test-project",
                "2.3.1",
                "test-project-2.3.1-src.tar.gz",
                str(artifact),
                "--source-commit",
                "0123456789ABCDEF0123456789ABCDEF01234567",
            ],
            result_action="return_value",
        )

    assert queries[0]["source_commit"] == "0123456789abcdef0123456789abcdef01234567"
    assert json.loads(capsys.readouterr().out)["number"] == "00004"


def test_app_verify_refuses_existing_target(fixture_config_env: pathlib.Path, tmp_path: pathlib.Path) -> None:
    config.write({"atr": {"host": "example.invalid"}, "tokens": {"jwt": "dummy_jwt_token"}})
    url = "https://downloads.example.invalid/test/apache-test-0.2.tar.gz"
    existing = tmp_path / "apache-test-0.2.tar.gz"
    existing.write_bytes(b"already here")

    with aioresponses.aioresponses(), pytest.raises(SystemExit):
        client.app_verify("test", "0.2", url, str(tmp_path))

    assert existing.read_bytes() == b"already here"


def test_app_verify_rejects_tampered_artifact(fixture_config_env: pathlib.Path, tmp_path: pathlib.Path) -> None:
    config.write({"atr": {"host": "example.invalid"}, "tokens": {"jwt": "dummy_jwt_token"}})
    url = "https://downloads.example.invalid/test/apache-test-0.2.tar.gz"

    with aioresponses.aioresponses() as mock:
        verify_mock(mock, url, b"tampered bytes")
        with pytest.raises(SystemExit):
            client.app_verify("test", "0.2", url, str(tmp_path))

    assert not (tmp_path / "apache-test-0.2.tar.gz").exists()


@pytest.mark.parametrize(("host", "verify_ssl"), [("downloads.example.invalid", True), ("127.0.0.1:8080", False)])
def test_app_verify_saves_verified_artifact(
    capsys: pytest.CaptureFixture[str],
    fixture_config_env: pathlib.Path,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: pathlib.Path,
    host: str,
    verify_ssl: bool,
) -> None:
    config.write({"atr": {"host": "example.invalid"}, "tokens": {"jwt": "dummy_jwt_token"}})
    url = f"https://{host}/test/apache-test-0.2.tar.gz"
    artifact = (FILES / "apache-test-0.2.tar.gz").read_bytes()
    verified: list[bool] = []
    get_url = client.web.get_url

    async def record_get_url(url: str, verify_ssl: bool = True) -> bytes:
        verified.append(verify_ssl)
        return await get_url(url, verify_ssl)

    monkeypatch.setattr(client.web, "get_url", record_get_url)
    with aioresponses.aioresponses() as mock:
        requests = verify_mock(mock, url, artifact)
        client.app_verify("test", "0.2", url, str(tmp_path))

    out = capsys.readouterr().out
    saved = tmp_path / "apache-test-0.2.tar.gz"
    assert saved.read_bytes() == artifact
    assert f"Saved to {saved}" in out
    assert "Signing key: 48EEB0ADFDA464C95C7CDE751913BD07F118B758" in out
    assert "Committee: test" in out
    assert verified == [verify_ssl, verify_ssl]
    assert (requests[0]["project_key"], requests[0]["version_key"]) == ("test", "0.2")


def test_cli_version(script_runner: pytest_console_scripts.ScriptRunner) -> None:
    result = script_runner.run(["atr", "--version"])
    assert result.returncode == 0
    assert result.stdout == f"{client.VERSION}\n"
    assert result.stderr == ""


@pytest.mark.parametrize("transcript_path", decorator_transcript_file_paths(), ids=lambda p: p.name)
def test_cli_transcripts(
    transcript_path: pathlib.Path,
    script_runner: pytest_console_scripts.ScriptRunner,
    fixture_config_env: pathlib.Path,
) -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        os.chdir(tmpdir)
        files_dir = transcript_path.parent / "files"
        for file_path in files_dir.iterdir():
            shutil.copy(file_path, tmpdir)
        return transcript_capture(transcript_path, script_runner, fixture_config_env)


@pytest.mark.parametrize(
    "response",
    [
        {"status": 307, "headers": {"Location": "https://example.invalid/elsewhere"}},
        {"status": 400, "payload": {"validation_details": [{"input": {"pat": "example-pat"}}]}},
        {"payload": {"endpoint": "/jwt/create", "asfuid": "example.uid", "jwt": "example-jwt", "expires": 1, "new": 1}},
    ],
    ids=["redirect", "echoed input", "unknown field"],
)
def test_config_jwt_refresh_keeps_credentials_private(
    capsys: pytest.CaptureFixture[str], fixture_config_env: pathlib.Path, response: dict[str, Any]
) -> None:
    config.write({"atr": {"host": "example.invalid"}, "asf": {"uid": "example.uid"}, "tokens": {"pat": "example-pat"}})

    with aioresponses.aioresponses() as mock:
        mock.post("https://example.invalid/api/jwt/create", **response)
        with pytest.raises(SystemExit):
            config.jwt_refresh()

    stderr = capsys.readouterr().err
    assert "example-pat" not in stderr
    assert "example-jwt" not in stderr


def test_config_set_get_roundtrip() -> None:
    cfg: dict[str, Any] = {}
    config.set_value(cfg, ["abc", "pqr"], 123)
    assert config.get(cfg, ["abc", "pqr"]) == 123


def test_config_signing_key_roundtrip(capsys: pytest.CaptureFixture[str], fixture_config_env: pathlib.Path) -> None:
    client.app_set("signing.key", "/home/user/signing-key.asc")
    capsys.readouterr()

    with config.lock() as cfg:
        assert config.get(cfg, ["signing", "key"]) == "/home/user/signing-key.asc"


def test_config_walk_drop() -> None:
    cfg: dict[str, Any] = {"a": {"b": 1}}
    changed, _ = config.walk(cfg, ["a", "b"], "drop")
    assert changed is True
    assert cfg == {}


def test_config_write_delete(fixture_config_env: pathlib.Path) -> None:
    config.write({"atr": {"host": "example.invalid"}})
    config_path_obj = config.path()
    assert config_path_obj.exists() is True
    cfg = {}
    config.write(cfg)
    assert config_path_obj.exists() is False


def test_config_write_empty_dict_filter(fixture_config_env: pathlib.Path) -> None:
    config.write({"atr": {}, "asf": {"uid": ""}})
    cfg = config.read()
    assert "atr" not in cfg
    assert config.get(cfg, ["asf", "uid"]) == ""


def test_timestamp_format_epoch() -> None:
    assert client.timestamp_format(0) == "01 Jan 1970 at 00:00:00 UTC"


def test_timestamp_format_none_and_bad() -> None:
    assert client.timestamp_format(None) is None
    assert client.timestamp_format("bad") == "bad"


def transcript_capture(
    transcript_path: pathlib.Path,
    script_runner: pytest_console_scripts.ScriptRunner,
    transcript_config_path: pathlib.Path,
) -> None:
    captures = {}
    actual_output = []

    env = os.environ.copy()

    env["ATR_CLIENT_CONFIG_PATH"] = str(transcript_config_path)
    with open(transcript_path, encoding="utf-8") as f:
        for line in f:
            line = line.rstrip("\n")
            if line == "<.exit.>":
                return
            if captures:
                line = REGEX_USE.sub(lambda m: captures[m.group(1)], line)
            line = REGEX_COMMENT.sub("", line)
            if line.startswith(("$ ", "! ", "* ", "~ ")):
                actual_output = transcript_execute(actual_output, line, script_runner, env)
            elif line == "<.etc.>":
                actual_output[:] = []
            elif actual_output:
                captures, actual_output = transcript_match(captures, actual_output, line)
            elif line:
                pytest.fail(f"Unexpected line: {line!r}")
        assert not actual_output


def transcript_execute(
    actual_output: list[str],
    line: str,
    script_runner: pytest_console_scripts.ScriptRunner,
    env: dict[str, str],
) -> list[str]:
    retry = False
    match line[:1]:
        case "$":
            expected_success = True
        case "!":
            expected_success = False
        case "*":
            expected_success = None
        case "~":
            expected_success = True
            retry = True
        case _:
            pytest.fail(f"Unknown line prefix: {line[:1]!r}")
    command = line[2:]
    if not command.startswith("atr"):
        pytest.fail(f"Command does not start with 'atr': {command}")
    print(f"Running: {command}")
    result = script_runner.run(shlex.split(command), env=env)
    # The server finishes some work in queued tasks, so a command that depends on one may be early
    deadline = time.monotonic() + RETRY_TIMEOUT_SECONDS
    while retry and (result.returncode != 0) and (time.monotonic() < deadline):
        time.sleep(RETRY_INTERVAL_SECONDS)
        print(f"Retrying: {command}")
        result = script_runner.run(shlex.split(command), env=env)
    if expected_success is not None:
        assert (result.returncode == 0) == expected_success, f"Command {command!r} returned {result.returncode}"
    actual_output[:] = result.stdout.splitlines()
    if result.stderr:
        actual_output.append("<.stderr.>")
        actual_output.extend(result.stderr.splitlines())
    return actual_output


def transcript_match(captures: dict[str, str], actual_output: list[str], line: str) -> tuple[dict[str, str], list[str]]:
    actual_output_line = actual_output.pop(0)

    # Replace captures with (?P<name>.*?)
    # Can't lift this, because it uses use_regex
    use_regex = False

    def substitute(m: re.Match[str]) -> str:
        nonlocal use_regex
        if m.group(1):
            use_regex = True
            return f"(?P<{m.group(1)}>.*?)"
        if m.group(2) == "skip":
            use_regex = True
            return "(.*?)"
        return re.escape(m.group(3))

    line_pattern = r"^" + REGEX_CAPTURE.sub(substitute, line) + r"$"
    if use_regex:
        success = re.match(line_pattern, actual_output_line)
        if success:
            captures.update(success.groupdict())
    else:
        success = actual_output_line == line
    if not success:
        # TODO: Improve this
        got = f"{actual_output_line!r}"
        if actual_output:
            got += f", {actual_output[:10]}"
            if len(actual_output) > 10:
                got += "..."
        pytest.fail(f"Expected {line!r} but got {got}")
    return captures, actual_output


def verify_mock(mock: aioresponses.aioresponses, url: str, artifact: bytes) -> list[Any]:
    requests: list[Any] = []

    def capture_request(url: Any, **kwargs: Any) -> aioresponses.CallbackResult:
        requests.append(kwargs["json"])
        return aioresponses.CallbackResult(
            status=200,
            payload={
                "endpoint": "/signature/provenance",
                "fingerprint": "0" * 40,
                "key_asc_text": (FILES / "ATR_Test_0x1913BD07F118B758_public.asc").read_text(encoding="utf-8"),
                "committees_with_artifact": [{"committee": "test"}],
            },
        )

    mock.get(url, status=200, body=artifact)
    mock.get(url + ".asc", status=200, body=(FILES / "apache-test-0.2.tar.gz.asc").read_bytes())
    mock.post("https://example.invalid/api/signature/provenance", callback=capture_request)
    return requests
