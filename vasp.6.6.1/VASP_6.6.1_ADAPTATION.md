# VASP 6.6.1 Adaptation Guide (VASPsol + CP-VASP)

This folder provides a complete, zero-fuzz adaptation of **VASPsol** (`henniggroup/VASPsol`, Apache-2.0) and **CP-VASP** (Constant-Potential VASP) for **VASP 6.6.1**.

---

## 1. Quick Start (Recommended One-Step Installation)

### Linux / WSL (Bash)
```bash
# Optional dry-run check first (0 files modified):
bash /path/to/CP-VASP-Version3/vasp.6.6.1/apply_vasp661_patch.sh /path/to/vasp.6.6.1 --dry-run

# Apply VASPsol + CP-VASP to VASP 6.6.1:
bash /path/to/CP-VASP-Version3/vasp.6.6.1/apply_vasp661_patch.sh /path/to/vasp.6.6.1
```

Or manually with `cp` + `patch --fuzz=0`:
```bash
cp /path/to/CP-VASP-Version3/vasp.6.6.1/solvation.F /path/to/vasp.6.6.1/src/solvation.F
cd /path/to/vasp.6.6.1/src
patch --fuzz=0 -p0 < /path/to/CP-VASP-Version3/vasp.6.6.1/vasp6.6.1_vaspsol_cpm.patch
```

### Windows (PowerShell)
```powershell
# Optional dry-run check first:
.\vasp.6.6.1\apply_vasp661_patch.ps1 -VaspRoot "D:\path\to\vasp.6.6.1" -DryRun

# Apply VASPsol + CP-VASP to VASP 6.6.1:
.\vasp.6.6.1\apply_vasp661_patch.ps1 -VaspRoot "D:\path\to\vasp.6.6.1"
```

---

## 2. Two-Step Modular Installation (VASPsol First, CP-VASP Second)

If you prefer applying standalone VASPsol 6.6.1 first and layering CP-VASP 6.6.1 on top (producing the **exact byte-for-byte identical** result as the one-step install):

```bash
cp /path/to/CP-VASP-Version3/vasp.6.6.1/vaspsol/solvation.F /path/to/vasp.6.6.1/src/solvation.F
cd /path/to/vasp.6.6.1/src
patch --fuzz=0 -p0 < /path/to/CP-VASP-Version3/vasp.6.6.1/VASPsol_VASP661.patch
patch --fuzz=0 -p0 < /path/to/CP-VASP-Version3/vasp.6.6.1/vasp6.6.1_cpm.patch
```

To install **standalone VASPsol 6.6.1 only** (without CP-VASP):
```bash
bash /path/to/CP-VASP-Version3/vasp.6.6.1/apply_vasp661_patch.sh /path/to/vasp.6.6.1 --vaspsol-only
```

---

## 3. Compiling VASP 6.6.1

1. Configure `makefile.include` in your VASP 6.6.1 root directory from one of `arch/makefile.include.*` (e.g., `cp arch/makefile.include.gnu makefile.include`).
2. **Precompiler flags (`CPP_OPTIONS`)**:
   - Standard VASP 6 `makefile.include` files already define `-Dvasp6`, which our adapted `solvation.F` automatically recognizes to bind `ERRFC` from `c2f_interface` (`bind(c, name="erfc")`).
   - Adding `CPP_OPTIONS += -Dsol_compat` remains supported and optional.
3. **`.objects` order**:
   - No edit to `src/.objects` is needed in VASP 6.6.1 (`c2f_interface.o`, `mpi.o`, `incar_reader.o`, and `reader_base.o` already appear at lines 2–19 before `solvation.o` at line 153, which precedes `pot.o` at line 166).
4. Build VASP:
   ```bash
   cd /path/to/vasp.6.6.1
   make veryclean
   make DEPS=1 -j$(nproc) std gam ncl
   ```

---

## 4. Summary of VASP 6.6.1 Interface Changes & Resolved Conflicts

Directly applying legacy `VASPsol_VASP630.patch` (for VASP 6.3.0) and `vasp6.4_6.3_cpm.patch` (for VASP 6.3/6.4) to VASP 6.6.1 fails with hard rejects and dangerous silent mis-patching under GNU `patch` default fuzz (`fuzz 2`). All conflicts and VASP 6.6.1 architectural updates resolved in this release are summarized below:

1. **`pot.F` — `#ifdef PLUGINS` Overwriting `CWORK` Before `POT_FLIP`**:
   - VASP 6.6.1 inserted `#ifdef PLUGINS` (`pot.F:678–731`) prior to `CALL POT_FLIP` (`pot.F:739`), which overwrites `CWORK` with the real-space total charge density (`pot.F:699–701`).
   - Legacy `VASPsol_VASP630.patch` called `GET_FERMISHIFT(..., CWORK, CHTOT)` *after* `POT_FLIP`, where `GET_FERMISHIFT` requires `CWORK` to contain the reciprocal-space local ionic pseudopotential `CVPSP` from `POTION`.
   - **Fix**: Placed `GET_FERMISHIFT` immediately after `! bexternal__` (`pot.F:676`) and strictly *before* `#ifdef PLUGINS`.

2. **`pot.F` — OpenACC / OpenMP Target GPU Offloading in `POTLOK`**:
   - VASP 6.6.1 enables GPU offloading on entry to `POTLOK` (`CALL OFFLOAD_ON_PUSH(.TRUE.)`), keeping `CHTOT`, `CVTOT`, and `CWORK` on GPU device memory. Calling CPU-only `SOL_VCORRECTION` or `GET_FERMISHIFT` directly crashes in `RC_ADD` (`PRESENT`) and `FFT3D` on GPU builds (`nvhpc_acc`, `oneapi_omp_off`, `cray_omp_off`).
   - **Fix**: Wrapped both `SOL_VCORRECTION` and `GET_FERMISHIFT` in `IF (LSOL)` blocks with `GPACC !$ACC UPDATE` / `GPOMP !$OMP TARGET UPDATE` host-device synchronization and `__GPU CALL OFFLOAD_ON_PUSH(.FALSE.)` / `OFFLOAD_ON_POP`.

3. **`solvation.F` — VASP 6.6.1 In-Memory `INCAR_F` / `UNUSED_INCAR_TAGS` / HDF5 Compatibility**:
   - VASP 6.6.1 parses `INCAR` into memory (`MODULE reader_tags` / `INCAR_F`) or reads from `vaspin.h5`, and checks `UNUSED_INCAR_TAGS(INCAR_F)` at `main.F:1182`. Legacy `OPEN(FILE='INCAR', STATUS='OLD')` + `RDATAB` calls in `SOL_READER` and `SOL_INIT` caused false unused-tag alerts on every VASPsol tag, crashed on HDF5-only inputs, and failed to assign `SIGMA_RC_K` unless `-Ddebugsol` was defined.
   - **Fix**: Migrated all VASPsol INCAR parsing (`LSOL`, `SIGMA_K`, `NC_K`, `EB_K`, `TAU`, `LAMBDA_D_K`, `EDIFFSOL`, `LRHOB`, `LRHOION`, `SIGMA_NC_K`, `SIGMA_RC_K`, `CORE_C`, `LJDFTX`) into `SOL_READER` via `USE reader_tags` (`PROCESS_INCAR` / `COUNT_ELEMENTS`), eliminating SCF-time file `OPEN`/`CLOSE` in `SOL_INIT` and fixing `SIGMA_RC_K` assignment.
   - Replaced removed VASP 5 `M_sum_s` calls with `M_sum_1`, guarded `USE c2f_interface, ONLY : ERRFC` with `#if defined(sol_compat) || defined(vasp6)`, and promoted `plusorminus` in `SOL_VCORRECTION` to `REAL(q), INTENT(IN), OPTIONAL :: plusorminus` (double precision, backward-compatible with both 8-arg and 9-arg calls).

4. **`reader.F` & `main.F` — New VASP 6.6.1 Arguments, Context Shifts & Robustness Fixes**:
   - Updated `SUBROUTINE READER` and `CALL READER` across VASP 6.6.1's new HDF5/Coulomb-truncation/Ewald arguments (`IO%LH5`, `IO%WRT_POTENTIAL`, `IO%WRT_DENSITY`, `IO%LWAP`, `IO%VELOCITY`, `HAMILTONIAN%COULOMB_POT%KERNEL_TRUNCATE`, `EWALD_PARAMS%MAX_ARGUMENT`, plus `#ifdef VASP_DEBUG` `CALL DEBUG_READER`), eliminating the silent fuzz-2 mis-patch onto `CALL WRT_INCAR`.
   - Re-anchored `USE POT_K, ONLY: FERMISHIFT, FSOLV_CORR` above VASP 6.6.1's updated `USE tutor` import (`newArgument`, `CheckpointContinue`, `CheckpointSingle`), and CPM variable declarations below `CHARACTER(4) :: POTENTIALTYP`.
   - Re-anchored all three `CPM-ion:` OSZICAR/stdout output blocks (`IBRION == -1`, `IBRION == 0`, `IBRION == 1,2,3`), eliminating the silent +862-line mis-patch in `IBRION == 0`.
   - Fixed `CNNE` calculation (`CNNE = SUM(T_INFO%NITYP(1:T_INFO%NTYP)*P(1:T_INFO%NTYP)%ZVALF*T_INFO%VCA(1:T_INFO%NTYP))`) so continuation runs (`ICHARG = 0` or charged `CHGCAR` `ICHARG = 1`) always use the true charge-neutral valence electron count.
   - Fixed uninitialized `old_nele` on `NSTEP == 1` for `NESCHEME == 2` (`IBRION == -1, 1, 2, 3`), guarded secant capacitance against `0/0 = NaN` when consecutive steps have identical potential, and unified `CPM-scf:` `OSZICAR` logging across all `IBRION` modes.

---

## 5. Static & Preprocessor Verification

You can run the bundled static AST/interface and C-preprocessor verifier on any patched VASP 6.6.1 tree:

```bash
python3 /path/to/CP-VASP-Version3/vasp.6.6.1/verify_vasp661_patch.py /path/to/vasp.6.6.1/src --run-cpp
```
