# Legacy Patches for VASP 6.1.x – 6.4.x

This directory retains the original patch files for earlier VASP 6 releases.
**Do NOT apply these legacy patches to VASP 6.6.1** — VASP 6.6.1 has major line shifts and architectural changes (`#ifdef PLUGINS` overwriting `CWORK` in `pot.F`, OpenACC/OpenMP target offloading in `POTLOK`, `incar_reader.F` / `UNUSED_INCAR_TAGS`, and new arguments in `READER`) that cause hard rejects and silent mis-patching under GNU `patch` default fuzz. For **VASP 6.6.1**, use [`../vasp.6.6.1/`](../vasp.6.6.1/).

## Patch Matrix

| VASP Version | Step 1: VASPsol Patch | Step 2: CP-VASP Patch |
| :--- | :--- | :--- |
| **VASP 6.1.x / 6.2.x** | Upstream VASPsol `src/solvation.F` + `patches/pbz_patch_610` | `vasp6.2_6.1_cpm.patch` |
| **VASP 6.3.x / 6.4.x** | Upstream VASPsol `src/solvation.F` + `VASPsol_VASP630.patch` | `vasp6.4_6.3_cpm.patch` |
| **VASP 6.6.1** | Use [`../vasp.6.6.1/`](../vasp.6.6.1/) (`apply_vasp661_patch.sh` or `vasp6.6.1_vaspsol_cpm.patch`) | Included in [`../vasp.6.6.1/`](../vasp.6.6.1/) |

## Legacy Usage (VASP 6.3.x / 6.4.x)

1. Copy upstream `VASPsol/src/solvation.F` into `vasp.6.3.x/src/solvation.F`.
2. Add `-Dsol_compat` to `CPP_OPTIONS` in `makefile.include`.
3. From inside `vasp.6.3.x/src/`:
   ```bash
   patch -p0 < /path/to/legacy/VASPsol_VASP630.patch
   patch -p0 < /path/to/legacy/vasp6.4_6.3_cpm.patch
   ```
4. Compile VASP (`make DEPS=1 std gam ncl`).
