#!/usr/bin/env bash
# ==============================================================================
# CP-VASP + VASPsol Installer for VASP 6.6.1
# ==============================================================================
# Usage:
#   bash apply_vasp661_patch.sh /path/to/vasp.6.6.1 [--dry-run] [--two-step] [--vaspsol-only]
#
# Modes:
#   Default         : Copy full VASPsol+CP-VASP solvation.F and apply
#                     vasp6.6.1_vaspsol_cpm.patch with strict --fuzz=0.
#   --two-step      : Step 1: Copy vaspsol/solvation.F + VASPsol_VASP661.patch
#                     Step 2: Apply vasp6.6.1_cpm.patch with strict --fuzz=0.
#   --vaspsol-only  : Install standalone VASPsol for VASP 6.6.1 without CP-VASP.
#   --dry-run       : Validate patch applicability (--dry-run --fuzz=0) without
#                     modifying any file in the target VASP tree.
# ==============================================================================
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

if [[ $# -lt 1 ]]; then
    echo "Usage: bash $(basename "$0") /path/to/vasp.6.6.1 [--dry-run] [--two-step] [--vaspsol-only]" >&2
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
        --vaspsol-only)
            MODE="vaspsol-only"
            ;;
        -h|--help)
            echo "Usage: bash $(basename "$0") /path/to/vasp.6.6.1 [--dry-run] [--two-step] [--vaspsol-only]"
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

for req in main.F mpi.F pot.F reader.F solvation.F .objects; do
    if [[ ! -f "$VASP_SRC/$req" ]]; then
        echo "Error: Missing required file '$VASP_SRC/$req'" >&2
        exit 1
    fi
done

# Verify .objects dependency ordering (solvation.o must precede pot.o)
SOLV_LINE="$(grep -n -E '(^|[[:space:]])solvation\.o([[:space:]]|\\|$)' "$VASP_SRC/.objects" | head -n1 | cut -d: -f1)"
POT_LINE="$(grep -n -E '(^|[[:space:]])pot\.o([[:space:]]|\\|$)' "$VASP_SRC/.objects" | head -n1 | cut -d: -f1)"
if [[ -z "$SOLV_LINE" || -z "$POT_LINE" || "$SOLV_LINE" -ge "$POT_LINE" ]]; then
    echo "Error: In '$VASP_SRC/.objects', solvation.o (line ${SOLV_LINE:-missing}) must appear before pot.o (line ${POT_LINE:-missing})." >&2
    exit 1
fi

echo "[1/3] Verified VASP 6.6.1 source directory: $VASP_SRC"
echo "      .objects order OK: solvation.o (line $SOLV_LINE) < pot.o (line $POT_LINE)"

if [[ "$DRY_RUN" -eq 1 ]]; then
    echo "[2/3] Running strict dry-run check (patch --dry-run --fuzz=0)..."
    if [[ "$MODE" == "vaspsol-only" ]]; then
        (cd "$VASP_SRC" && patch --dry-run --fuzz=0 -s -N -p0 < "$SCRIPT_DIR/VASPsol_VASP661.patch")
    else
        (cd "$VASP_SRC" && patch --dry-run --fuzz=0 -s -N -p0 < "$SCRIPT_DIR/vasp6.6.1_vaspsol_cpm.patch")
    fi
    echo "[3/3] Dry-run succeeded with 0 fuzz and 0 rejects (no files modified)."
    exit 0
fi

BACKUP_DIR="$VASP_SRC/.backup_pre_cpvasp661"
if [[ ! -d "$BACKUP_DIR" ]]; then
    mkdir -p "$BACKUP_DIR"
    for f in main.F mpi.F pot.F reader.F solvation.F; do
        cp -p "$VASP_SRC/$f" "$BACKUP_DIR/$f"
    done
    echo "      Saved clean original backups to: $BACKUP_DIR"
fi

echo "[2/3] Applying patches in '$MODE' mode (strict --fuzz=0)..."
if [[ "$MODE" == "vaspsol-only" ]]; then
    cp "$SCRIPT_DIR/vaspsol/solvation.F" "$VASP_SRC/solvation.F"
    (cd "$VASP_SRC" && patch --fuzz=0 -N -p0 < "$SCRIPT_DIR/VASPsol_VASP661.patch")
elif [[ "$MODE" == "two-step" ]]; then
    cp "$SCRIPT_DIR/vaspsol/solvation.F" "$VASP_SRC/solvation.F"
    (cd "$VASP_SRC" && patch --fuzz=0 -N -p0 < "$SCRIPT_DIR/VASPsol_VASP661.patch")
    (cd "$VASP_SRC" && patch --fuzz=0 -N -p0 < "$SCRIPT_DIR/vasp6.6.1_cpm.patch")
else
    cp "$SCRIPT_DIR/solvation.F" "$VASP_SRC/solvation.F"
    (cd "$VASP_SRC" && patch --fuzz=0 -N -p0 < "$SCRIPT_DIR/vasp6.6.1_vaspsol_cpm.patch")
fi

# Confirm zero .rej files
if compgen -G "$VASP_SRC/*.rej" > /dev/null; then
    echo "Error: Reject files (*.rej) detected in $VASP_SRC!" >&2
    exit 1
fi

echo "[3/3] Patch applied cleanly (0 rejects, 0 fuzz)."
echo "      Next steps to compile VASP 6.6.1:"
echo "        cd \"$(dirname "$VASP_SRC")\""
echo "        # Ensure makefile.include is configured (optional: CPP_OPTIONS += -Dsol_compat)"
echo "        make veryclean"
echo "        make DEPS=1 -j\$(nproc) std gam ncl"
