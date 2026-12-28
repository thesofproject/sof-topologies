#!/bin/bash
# SPDX-License-Identifier: BSD-3-Clause
# Copyright(c) 2026 Intel Corporation. All rights reserved.
#
# Synchronize or verify the standalone ABI header (include/kernel/abi.h)
# against the canonical header in the `sof` repository
# (src/include/kernel/abi.h).
#
# Topology sources now live exclusively in sof-topologies; only the
# standalone fallback ABI header needs to stay in sync with sof.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
SOF_TOPOLOGY_REPO="$(dirname "$SCRIPT_DIR")"

if [[ -n "${SOF_REPO:-}" && -d "${SOF_REPO}" ]]; then
	SOF_SRC="${SOF_REPO}"
elif [[ -n "${SOF_WORKSPACE:-}" && -d "${SOF_WORKSPACE}/sof" ]]; then
	SOF_SRC="${SOF_WORKSPACE}/sof"
elif command -v west >/dev/null 2>&1 && \
     _west_sof="$(cd "$SOF_TOPOLOGY_REPO" && west list -f "{abspath}" sof 2>/dev/null)" && \
     [[ -d "${_west_sof}" ]]; then
	SOF_SRC="${_west_sof}"
elif [[ -d "$(dirname "$SOF_TOPOLOGY_REPO")/sof" ]]; then
	SOF_SRC="$(dirname "$SOF_TOPOLOGY_REPO")/sof"
else
	echo "ERROR: Cannot locate 'sof' repository. Set SOF_REPO=/path/to/sof" >&2
	exit 1
fi

DRY_RUN=false
CHECK_ONLY=false

usage()
{
	cat <<EOF
Usage: $(basename "$0") [options]

Synchronize or check include/kernel/abi.h against sof/src/include/kernel/abi.h.

Options:
  --sof-repo <dir>   Path to sof repository (default: $SOF_SRC)
  --pull             Copy sof/src/include/kernel/abi.h into include/kernel/abi.h (default)
  --dry-run          Show differences without modifying files
  --check            Exit with non-zero status if include/kernel/abi.h is out of sync
  -h, --help         Display this help message
EOF
}

while [[ $# -gt 0 ]]; do
	case "$1" in
	--sof-repo)
		SOF_SRC="$2"
		shift 2
		;;
	--pull)
		shift
		;;
	--dry-run)
		DRY_RUN=true
		shift
		;;
	--check)
		CHECK_ONLY=true
		DRY_RUN=true
		shift
		;;
	-h|--help)
		usage
		exit 0
		;;
	*)
		echo "Unknown option: $1" >&2
		usage
		exit 1
		;;
	esac
done

SRC_ABI="${SOF_SRC}/src/include/kernel/abi.h"
DST_ABI="${SOF_TOPOLOGY_REPO}/include/kernel/abi.h"

if [[ ! -f "$SRC_ABI" ]]; then
	echo "ERROR: SOF ABI header not found: $SRC_ABI" >&2
	exit 1
fi

if cmp -s "$SRC_ABI" "$DST_ABI"; then
	echo "ABI header include/kernel/abi.h is in sync with $SRC_ABI."
	exit 0
fi

if "$DRY_RUN"; then
	diff -u "$DST_ABI" "$SRC_ABI" || true
	if "$CHECK_ONLY"; then
		echo "ERROR: include/kernel/abi.h is out of sync with $SRC_ABI" >&2
		exit 1
	fi
else
	cp "$SRC_ABI" "$DST_ABI"
	echo "Updated $DST_ABI from $SRC_ABI."
fi
