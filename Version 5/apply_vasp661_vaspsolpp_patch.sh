#!/usr/bin/env bash
# ==============================================================================
# CP-VASP (Version 5) + VASPsol++ Installer for VASP 6.6.1
# ==============================================================================
# Usage:
#   bash "apply_vasp661_vaspsolpp_patch.sh" /path/to/vasp.6.6.1 [--dry-run] [--two-step] [--vaspsolpp-only]
#
# Modes:
#   Default           : Copy full VASPsol++ + CP-VASP v5 solvation.F and apply
#                       vasp6.6.1_vaspsolpp_cpm.patch with strict --fuzz=0.
#   --two-step        : Step 1: Copy vaspsol++/solvation.F + VASPsolpp_VASP661.patch
#                       Step 2: Apply vasp6.6.1_cpm_vaspsolpp.patch with strict --fuzz=0.
#   --vaspsolpp-only  : Install standalone VASPsol++ for VASP 6.6.1 without CP-VASP.
#   --dry-run         : Validate patch applicability (--dry-run --fuzz=0) without
#                       modifying any file in the target VASP tree.
# ==============================================================================
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

if [[ $# -lt 1 ]]; then
    echo "Usage: bash \"$(basename "$0")\" /path/to/vasp.6.6.1 [--dry-run] [--two-step] [--vaspsolpp-only]" >&2
    exit 1
fi

VASP_ROOT=""
DRY_RUN=0
MODE="combined"

for arg in "$@"; do
    case "$arg" in
        --dry-run)
            DRY_RUN=1
            ;;
        --two-step)
            MODE="two-step"
            ;;
        --vaspsolpp-only)
            MODE="vaspsolpp-only"
            ;;
        -h|--help)
            echo "Usage: bash \"$(basename "$0")\" /path/to/vasp.6.6.1 [--dry-run] [--two-step] [--vaspsolpp-only]"
            exit 0
            ;;
        *)
            if [[ -z "$VASP_ROOT" ]]; then
                VASP_ROOT="$arg"
            else
                echo "Error: Unexpected argument '$arg'" >&2
                exit 1
            fi
            ;;
    esac
done

if [[ -d "$VASP_ROOT/src" ]]; then
    VASP_SRC="$(cd "$VASP_ROOT/src" && pwd)"
elif [[ -f "$VASP_ROOT/main.F" && -f "$VASP_ROOT/.objects" ]]; then
    VASP_SRC="$(cd "$VASP_ROOT" && pwd)"
else
    echo "Error: Could not find VASP 6.6.1 src/ directory at '$VASP_ROOT'" >&2
    exit 1
fi

TOUCHED_FILES=(
    .objects
    electron.F
    electron_OEP.F
    electron_all.F
    electron_lhf.F
    elinear_response.F
    force.F
    ilinear_response.F
    linear_response.F
    main.F
    pot.F
    reader.F
    rot.F
    solvation.F
    subrot_scf.F
)

for req in "${TOUCHED_FILES[@]}"; do
    if [[ ! -f "$VASP_SRC/$req" ]]; then
        echo "Error: Missing required VASP 6.6.1 file '$VASP_SRC/$req'" >&2
        exit 1
    fi
done

echo "[1/3] Verified VASP 6.6.1 source directory: $VASP_SRC"

if [[ "$DRY_RUN" -eq 1 ]]; then
    echo "[2/3] Running strict dry-run check (patch --dry-run --fuzz=0)..."
    if [[ "$MODE" == "vaspsolpp-only" ]]; then
        (cd "$VASP_SRC" && patch --dry-run --fuzz=0 -s -N -p0 < "$SCRIPT_DIR/VASPsolpp_VASP661.patch")
    else
        (cd "$VASP_SRC" && patch --dry-run --fuzz=0 -s -N -p0 < "$SCRIPT_DIR/vasp6.6.1_vaspsolpp_cpm.patch")
    fi
    echo "[3/3] Dry-run succeeded with 0 fuzz and 0 rejects (no files modified)."
    exit 0
fi

BACKUP_DIR="$VASP_SRC/.backup_pre_cpvasp661_v5"
if [[ ! -d "$BACKUP_DIR" ]]; then
    mkdir -p "$BACKUP_DIR"
    for f in "${TOUCHED_FILES[@]}"; do
        cp -p "$VASP_SRC/$f" "$BACKUP_DIR/$f"
    done
    echo "      Saved clean original backups to: $BACKUP_DIR"
fi

echo "[2/3] Applying Version 5 (VASPsol++ + CP-VASP) patches in '$MODE' mode (strict --fuzz=0)..."
if [[ "$MODE" == "vaspsolpp-only" ]]; then
    cp "$SCRIPT_DIR/vaspsol++/solvation.F" "$VASP_SRC/solvation.F"
    (cd "$VASP_SRC" && patch --fuzz=0 -N -p0 < "$SCRIPT_DIR/VASPsolpp_VASP661.patch")
elif [[ "$MODE" == "two-step" ]]; then
    cp "$SCRIPT_DIR/vaspsol++/solvation.F" "$VASP_SRC/solvation.F"
    (cd "$VASP_SRC" && patch --fuzz=0 -N -p0 < "$SCRIPT_DIR/VASPsolpp_VASP661.patch")
    (cd "$VASP_SRC" && patch --fuzz=0 -N -p0 < "$SCRIPT_DIR/vasp6.6.1_cpm_vaspsolpp.patch")
else
    cp "$SCRIPT_DIR/solvation.F" "$VASP_SRC/solvation.F"
    (cd "$VASP_SRC" && patch --fuzz=0 -N -p0 < "$SCRIPT_DIR/vasp6.6.1_vaspsolpp_cpm.patch")
fi

if compgen -G "$VASP_SRC/*.rej" > /dev/null; then
    echo "Error: Reject files (*.rej) detected in $VASP_SRC!" >&2
    exit 1
fi

FILEIO_LINE="$(grep -n -E '(^|[[:space:]])fileio\.o([[:space:]]|\\|$)' "$VASP_SRC/.objects" | head -n1 | cut -d: -f1)"
SOLV_LINE="$(grep -n -E '(^|[[:space:]])solvation\.o([[:space:]]|\\|$)' "$VASP_SRC/.objects" | head -n1 | cut -d: -f1)"
POT_LINE="$(grep -n -E '(^|[[:space:]])pot\.o([[:space:]]|\\|$)' "$VASP_SRC/.objects" | head -n1 | cut -d: -f1)"
if [[ -z "$FILEIO_LINE" || -z "$SOLV_LINE" || -z "$POT_LINE" || "$FILEIO_LINE" -ge "$SOLV_LINE" || "$SOLV_LINE" -ge "$POT_LINE" ]]; then
    echo "Error: In '$VASP_SRC/.objects', expected fileio.o ($FILEIO_LINE) < solvation.o ($SOLV_LINE) < pot.o ($POT_LINE)." >&2
    exit 1
fi

echo "[3/3] Version 5 (VASPsol++ + CP-VASP) applied cleanly (0 rejects, 0 fuzz)."
echo "      Verified .objects order: fileio.o (line $FILEIO_LINE) < solvation.o (line $SOLV_LINE) < pot.o (line $POT_LINE)"
echo "      Next steps to compile VASP 6.6.1:"
echo "        cd \"$(dirname "$VASP_SRC")\""
echo "        make veryclean"
echo "        make DEPS=1 -j\$(nproc) std gam ncl"
