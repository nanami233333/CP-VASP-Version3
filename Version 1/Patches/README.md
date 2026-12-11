# Legacy Patches for VASP 6.1.x – 6.4.x

This directory archives the original CP-VASP v1 and VASPsol patch files for earlier VASP 6 releases (VASP 6.1.x – 6.4.x).

**Do NOT apply these legacy patches to VASP 6.6.1** — VASP 6.6.1 has major line shifts and architectural updates (`#ifdef PLUGINS` overwriting `CWORK` in `pot.F`, OpenACC/OpenMP target offloading in `POTLOK` and `FORCE_AND_STRESS`, `incar_reader.F` / `UNUSED_INCAR_TAGS`, and new arguments in `READER`) that cause hard rejects and silent mis-patching under GNU `patch` default fuzz.

For **VASP 6.6.1**, use:
- [`../../Version 3/`](../../Version%203/) for **VASP 6.6.1 + VASPsol + CP-VASP**
- [`../../Version 4/`](../../Version%204/) for **VASP 6.6.1 + VASPsol++ + CP-VASP**

## Patch Matrix

| VASP Version | Solvation Model | Step 1: Solvation Patch | Step 2: CP-VASP Patch |
| :--- | :--- | :--- | :--- |
| **VASP 6.1.x / 6.2.x** | VASPsol | Upstream VASPsol `src/solvation.F` + `patches/pbz_patch_610` | `vasp6.2_6.1_cpm.patch` |
| **VASP 6.3.x / 6.4.x** | VASPsol | Upstream VASPsol `src/solvation.F` + `VASPsol_VASP630.patch` | `vasp6.4_6.3_cpm.patch` |
| **VASP 6.6.1** | VASPsol | [`../../Version 3/VASPsol_VASP661.patch`](../../Version%203/VASPsol_VASP661.patch) | [`../../Version 3/vasp6.6.1_cpm.patch`](../../Version%203/vasp6.6.1_cpm.patch) (or 1-step `vasp6.6.1_vaspsol_cpm.patch`) |
| **VASP 6.6.1** | VASPsol++ | [`../../Version 4/VASPsolpp_VASP661.patch`](../../Version%204/VASPsolpp_VASP661.patch) | [`../../Version 4/vasp6.6.1_cpm_vaspsolpp.patch`](../../Version%204/vasp6.6.1_cpm_vaspsolpp.patch) (or 1-step `vasp6.6.1_vaspsolpp_cpm.patch`) |

## Legacy Usage (VASP 6.3.x / 6.4.x)

1. Copy upstream `VASPsol/src/solvation.F` into `vasp.6.3.x/src/solvation.F`.
2. Add `-Dsol_compat` to `CPP_OPTIONS` in `makefile.include`.
3. From inside `vasp.6.3.x/src/`:
   ```bash
   patch -p0 < "/path/to/Version 1/Patches/VASPsol_VASP630.patch"
   patch -p0 < "/path/to/Version 1/Patches/vasp6.4_6.3_cpm.patch"
   ```
4. Compile VASP (`make DEPS=1 std gam ncl`).
