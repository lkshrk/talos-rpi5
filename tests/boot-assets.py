#!/usr/bin/env python3
"""Regression check using real extracted assets: python3 tests/boot-assets.py ROOT."""
import runpy
import struct
import sys
from pathlib import Path

check = runpy.run_path(str(Path(__file__).resolve().parents[1] / "scripts/verify-boot-assets.py"))
verify = check["verify_boot_assets"]
uboot = check["UBOOT"]
pcie = struct.pack("<3Q", 0x1800000000, 0x1800000000, 0x800000000)
narrow = struct.pack("<3Q", 0x1B80000000, 0x1B80000000, 0x80000000)


def rejects(candidate, reason, verifier=verify):
    try:
        verifier(candidate)
    except AssertionError as error:
        assert reason in str(error), str(error)
    else:
        raise AssertionError(f"accepted regression: {reason}")


def test_boot_assets(files):
    verify(files)
    assert files[uboot].count(pcie) == 1, "expected one whole-PCIe U-Boot mapping"
    rejects(files | {uboot: files[uboot].replace(pcie, narrow)}, "outside U-Boot mapping")
    rejects(files | {uboot: pcie}, "MMU table")
    d0 = files[check["D0"]]
    socs = [value for value in check["dtb_nodes"](d0)["/"]["compatible"].split(b"\0") if value.startswith(b"brcm,")]
    blind = files[uboot]
    for soc in socs:
        blind = blind.replace(soc + b"\0", b"x" * len(soc) + b"\0")
    rejects(files | {uboot: blind}, "does not recognise")
    rejects(files | {check["LEGACY_D0"]: b"stale vendor DTB"}, "alias differs")
    blob = files[check["C0"]]
    rejects(files | {check["C0"]: blob.replace(b"rp1_nexus", b"rp1_wrong")}, "RP1 nexus")
    nodes = check["dtb_nodes"](blob)
    ethernet = nodes["/aliases"]["ethernet0"].rstrip(b"\0").decode()
    rejects(nodes | {ethernet: nodes[ethernet] | {"status": b"disabled\0"}}, "disabled", check["verify_rp1"])
    rejects(nodes | {ethernet: nodes[ethernet] | {"phy-handle": b"\xff" * 4}}, "MDIO child", check["verify_rp1"])
    os_check = check["verify_firmware_os_check"]
    os_check(d0, {"os_check=0"})
    rejects(d0.replace(b"brcm,bcm2712\0", b"brcm,bcm2799\0"), "os_check", lambda dtb: os_check(dtb, set()))
    print("PASS: narrow PCIe mapping, unrelated MMU tuple, unrecognised SoC, stale alias, broken RP1/PHY bindings and os_check-failing DT rejected")


if __name__ == "__main__":
    root = Path(sys.argv[1])
    test_boot_assets({name: (root / name).read_bytes() for name in check["REQUIRED"] if (root / name).exists()})
