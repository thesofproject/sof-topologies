# SPDX-License-Identifier: BSD-3-Clause
#
# Copyright(c) 2026 Intel Corporation. All rights reserved.

"""Integration tests against real topology2 sources and a kernel tree.

ALSATPLG selects the alsatplg binary (default: workspace tools/bin or PATH),
SOF_ABI_HEADER / SOF_ROOT selects the ABI header (default: repo include/kernel/abi.h),
KERNEL_TREE a Linux tree for the token schema drift check.
"""

import os
import pathlib
import shutil
import subprocess
import sys

import pytest

import checks
from tplgparse import model

VALIDATOR = pathlib.Path(__file__).resolve().parents[1]
REPO_ROOT = VALIDATOR.parent
TOPOLOGY2 = REPO_ROOT / "topology2"


def alsatplg():
    workspace = os.environ.get("SOF_WORKSPACE")
    candidates = [
        os.environ.get("ALSATPLG"),
        os.environ.get("ALSATPLG_CMD"),
        pathlib.Path(workspace) / "tools/bin/alsatplg" if workspace else None,
        REPO_ROOT.parent / "tools/bin/alsatplg",
        shutil.which("alsatplg"),
    ]
    for cand in candidates:
        if cand and os.access(cand, os.X_OK):
            return str(cand)
    return None


def abi_source():
    for candidate in (os.environ.get("SOF_ABI_HEADER"), os.environ.get("SOF_ROOT")):
        if candidate and pathlib.Path(candidate).exists():
            return candidate
    sib_sof = REPO_ROOT.parent / "sof"
    if (sib_sof / "src/include/kernel/abi.h").is_file():
        return str(sib_sof)
    return str(REPO_ROOT)


def build_topology(tmp_path, conf, defines):
    tool = alsatplg()
    if tool is None:
        pytest.skip("alsatplg not found")
    abi = subprocess.run(["bash", str(TOPOLOGY2 / "get_abi.sh"), abi_source(), "ipc4"],
                         check=True, capture_output=True).stdout
    src = tmp_path / "in.conf"
    src.write_bytes(abi + (TOPOLOGY2 / conf).read_bytes())
    out = tmp_path / "out.tplg"
    env = dict(os.environ, ALSA_CONFIG_DIR=str(TOPOLOGY2))
    lib_dir = pathlib.Path(tool).resolve().parent.parent / "lib"
    if lib_dir.is_dir():
        ld_prev = env.get("LD_LIBRARY_PATH", "")
        env["LD_LIBRARY_PATH"] = f"{lib_dir}:{ld_prev}" if ld_prev else str(lib_dir)
        env.setdefault("ALSA_TOPOLOGY_PLUGIN_DIR", str(lib_dir / "alsa-topology"))
    subprocess.run([tool, "-I", str(TOPOLOGY2) + "/", "-D", defines, "-p", "-c", str(src),
                    "-o", str(out)], env=env, check=True, capture_output=True, cwd=tmp_path)
    return out


# defines of real targets in topology2/*/tplg-targets*.cmake
MTL_NOCODEC = ("PLATFORM=mtl,NUM_DMICS=4,PDM1_MIC_A_ENABLE=1,PDM1_MIC_B_ENABLE=1,"
               "PREPROCESS_PLUGINS=nhlt,NHLT_BIN=nhlt.bin")


@pytest.mark.parametrize("conf,defines", [
    ("cavs-nocodec.conf", MTL_NOCODEC),
    ("sof-hda-generic.conf", "HDA_CONFIG=mix,NUM_HDMIS=3"),
])
def test_real_topology_has_no_errors(tmp_path, conf, defines):
    out = build_topology(tmp_path, conf, defines)
    findings = checks.run(model.load(out), checks.Options())
    errors = [f.format() for f in findings if f.severity == checks.ERROR]
    assert errors == []


def test_cli_exit_status(tmp_path):
    out = build_topology(tmp_path, "cavs-nocodec.conf", MTL_NOCODEC)
    res = subprocess.run([sys.executable, str(VALIDATOR / "tplg_validate.py"), "-q", str(out)],
                         capture_output=True, text=True, check=False)
    assert res.returncode == 0, res.stdout + res.stderr


def test_siggen_echo_reference_pin_formats(tmp_path):
    out = build_topology(
        tmp_path, "cavs-sdw.conf",
        "PLATFORM=mtl,NUM_SDW_AMP_LINKS=1,SDW_DMIC=1,SDW_AMP_FEEDBACK=false,"
        "SDW_SPK_STREAM=Playback-SmartAmp,SDW_DMIC_STREAM=Capture-SmartMic,"
        "SDW_JACK_OUT_STREAM=Playback-SimpleJack,SDW_JACK_IN_STREAM=Capture-SimpleJack,"
        "COMPRESSED=true,SDW_JACK_ECHO_REF=true,SDW_ECHO_REF_DAI=true")
    t = model.load(out)
    assert t.widget("siggen.12.1") is not None
    findings = checks.run(t, checks.Options(), selected={"F003"})
    assert not [f.format() for f in findings if f.severity != checks.INFO]


def test_kernel_schema_is_current():
    kernel = os.environ.get("KERNEL_TREE")
    if not kernel:
        pytest.skip("KERNEL_TREE not set")
    res = subprocess.run([sys.executable, str(VALIDATOR / "schema/gen_kernel_tokens.py"),
                          "--kernel", kernel, "--check"], capture_output=True, text=True,
                         check=False)
    assert res.returncode == 0, res.stderr
