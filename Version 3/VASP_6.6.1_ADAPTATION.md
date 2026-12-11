# VASP 6.6.1 Adaptation Guide — Version 3 (VASPsol + CP-VASP)

This document summarizes the technical adaptations in `Version 3/` for running **VASPsol** (`henniggroup/VASPsol`, Apache-2.0) and **CP-VASP** (complete v2 + backward-compatible v1 engine) on **VASP 6.6.1**.

---

## 1. Quick Start

### Linux / WSL (Bash)
```bash
# Strict zero-fuzz dry-run check (0 files modified):
bash "/path/to/CP-VASP/Version 3/apply_vasp661_patch.sh" /path/to/vasp.6.6.1 --dry-run

# Apply VASPsol + CP-VASP (one-step default):
bash "/path/to/CP-VASP/Version 3/apply_vasp661_patch.sh" /path/to/vasp.6.6.1

# Or modular two-step mode (produces byte-for-byte identical src/ tree):
bash "/path/to/CP-VASP/Version 3/apply_vasp661_patch.sh" /path/to/vasp.6.6.1 --two-step
```

### Windows (PowerShell)
```powershell
.\apply_vasp661_patch.ps1 -VaspRoot "C:\path\to\vasp.6.6.1" -DryRun
.\apply_vasp661_patch.ps1 -VaspRoot "C:\path\to\vasp.6.6.1"
```

---

## 2. Resolved VASP 6.6.1 Conflicts & Architectural Updates

Directly applying legacy `Version 1/Patches/VASPsol_VASP630.patch` and `vasp6.4_6.3_cpm.patch` to VASP 6.6.1 fails with hard rejects and silent mis-patching under GNU `patch` default fuzz (`fuzz 2`). `Version 3/` resolves all VASP 6.6.1 conflicts cleanly with `--fuzz=0`:

1. **`pot.F` — `#ifdef PLUGINS` Overwriting `CWORK` Before `POT_FLIP`**:
   - VASP 6.6.1 inserted `#ifdef PLUGINS` (`pot.F:678–731`) prior to `CALL POT_FLIP` (`pot.F:739`), overwriting `CWORK` with the real-space total charge density (`pot.F:699–701`).
   - Because `GET_FERMISHIFT(..., CWORK, CHTOT)` requires `CWORK` to hold the reciprocal-space local ionic pseudopotential `CVPSP` computed by `POTION`, calling `GET_FERMISHIFT` after `POT_FLIP` yields corrupted `FERMISHIFT` whenever `-DPLUGINS` is active.
   - **Fix**: Placed `GET_FERMISHIFT` immediately after `! bexternal__` (`pot.F:676`) and strictly *before* `#ifdef PLUGINS`.

2. **`pot.F` — OpenACC (`GPACC`) & OpenMP Target (`GPOMP`) GPU Offload Safety**:
   - VASP 6.6.1 activates GPU offloading throughout `POTLOK`, keeping `CHTOT`, `CVTOT`, and `CWORK` resident on GPU memory.
   - **Fix**: Guarded `SOL_VCORRECTION` and `GET_FERMISHIFT` inside `IF (LSOL)` blocks with `GPACC !$ACC UPDATE` / `GPOMP !$OMP TARGET UPDATE` host-device synchronization and `__GPU CALL OFFLOAD_ON_PUSH(.FALSE.)` / `OFFLOAD_ON_POP`.

3. **`solvation.F` — Native VASP 6.6.1 `reader_tags` (`INCAR_F` / `UNUSED_INCAR_TAGS` / HDF5)**:
   - Migrated all VASPsol `INCAR` tags (`LSOL`, `SIGMA_K`, `NC_K`, `EB_K`, `TAU`, `LAMBDA_D_K`, `EDIFFSOL`, `LRHOB`, `LRHOION`, `SIGMA_NC_K`, `SIGMA_RC_K`, `CORE_C`, `LJDFTX`) into `SOL_READER` via `USE reader_tags` (`OPEN_INCAR_IF_FOUND`, `PROCESS_INCAR`, `COUNT_ELEMENTS`, `CLOSE_INCAR_IF_FOUND`), eliminating false `UNUSED_INCAR_TAGS` warnings, supporting `vaspin.h5` / `vaspout.h5`, and fixing `SIGMA_RC_K` assignment without `-Ddebugsol`.
   - Replaced removed VASP 5 `M_sum_s` calls with `M_sum_1` (added cleanly to `mpi.F`), automatically enabled `USE c2f_interface, ONLY : ERRFC` under standard `-Dvasp6` as well as `-Dsol_compat`, and declared `plusorminus` in `SOL_VCORRECTION` as `REAL(q), INTENT(IN), OPTIONAL`.

4. **`reader.F` & `main.F` — Complete CP-VASP v2 + Backward-Compatible v1 Engine**:
   - Appended all 14 CP-VASP parameters (`TARGETMU, INIT_ECHANGE, ECHANGE_MAX, CAP_MAX, NEADJUST, NESCHEME, FERMICONVERGE, LCEP, LSOLOFF, Vne, Mne, T_eta, M_eta, eta_length`) cleanly after VASP 6.6.1's new HDF5/Coulomb-truncation/Ewald arguments in `READER`, with automatic fallback from v1 `MN`/`PN` tags (`Vne = Pn / Mne`).
   - Implemented all 5 electron-update schemes (`NESCHEME = 1..3` secant solvers, `NESCHEME = 4` Velocity-Verlet dynamic potentiostat, and `NESCHEME = 5` Velocity-Verlet coupled to a 3-point Suzuki–Yoshida / 4-substep RESPA MTTK Nosé–Hoover Chain grand-canonical thermostat).
   - Implemented **Flash Solvation** (`LSOLOFF`, defaulting to `.TRUE.` when `IBRION == 0 .AND. LCEP`): evaluates $\mu_e = E_{\mathrm{Fermi}} + E_{\mathrm{Fermishift}}$ and updates `NELECT` under full implicit solvation on adjusted steps (`NSTEP == 1` or `MOD(NSTEP, NEADJUST) == 0`), then removes the implicit-solvent potential (`SOL_VCORRECTION(..., -1.0_q)`, `LSOL = .FALSE.`, `Ediel_sol = 0`) and converges a vacuum SCF for forces/MD propagation.
   - Added force-only CG line-search mode (`EACC = 1E10` when `LCEP` is `.TRUE.`) and dual structural + electrochemical stopping criterion (`INFO%LSTOP = INFO%LSTOP .AND. (ABS(TARGETMU - old_phi) < FERMICONVERGE)`) prior to VASP 6.6.1's `NSTEP >= NSW_ACT` check so `NSW` is strictly respected.

---

## 3. Verification

Run the static AST, interface, `.objects` dependency, and 6-configuration C-preprocessor verifier on a patched VASP 6.6.1 tree:

```bash
python3 "/path/to/CP-VASP/Version 3/verify_vasp661_patch.py" /path/to/vasp.6.6.1/src --run-cpp
```
