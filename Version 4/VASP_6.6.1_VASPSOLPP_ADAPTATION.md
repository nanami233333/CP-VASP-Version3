# VASP 6.6.1 Adaptation Guide — Version 4 (VASPsol++ + CP-VASP)

This document details the engineering adaptations and bug fixes in `Version 4/` for running **VASPsol++** (`VASPsol/VASPsol` / `cplaisance/vaspsol_pp`, Apache-2.0) together with **CP-VASP** (complete v2 + backward-compatible v1 engine) on **VASP 6.6.1**.

---

## 1. Critical VASP 6.6.1 & VASPsol++ Fixes

Upstream VASPsol++ (`patches/vaspsol++_VASP6.5.1.patch` and `src/solvation.F`) targets older CPU-only / Intel-compiler / VTST-patched VASP trees and cannot compile or run safely across all VASP 6.6.1 targets (`vasp_std`, `vasp_gam`, `vasp_ncl`, `-DVASP_HDF5`, `-DPLUGINS`, OpenACC, OpenMP Target) without the following 8 fixes implemented in `Version 4/`:

### 1.1 `vasp_ncl` Heap Buffer Overflow & `UNPACK_C2R` Export Fix in `SOL_VCORRECTION`
- In VASP's `symbol.inc`, `vasp_std` and `vasp_gam` define `-DNGZhalf` / `-DNGXhalf` (`#define realmode`, where `RGRID` is `REAL(q)` and `DIMREAL(MPLWV) = 2*MPLWV`), whereas `vasp_ncl` compiles under `#ifndef realmode`, where `RGRID` is `COMPLEX(q)` (`16 * MPLWV` bytes) and `DIMREAL(MPLWV) = MPLWV`.
- Upstream `SOL_VCORRECTION` allocated `REAL(q) :: RWORK(DIMREAL(GRIDC%MPLWV))` (`8 * MPLWV` bytes in `vasp_ncl`) and called `CALL RL_ADD(DENCOR(1), 1.0_q, DENCOR(1), 0.0_q, RWORK(1), GRIDC)`, writing `COMPLEX(q)` elements (`16 * GRIDC%RL%NP` bytes) past the end of `RWORK` and corrupting the heap in `vasp_ncl`.
- **Fix**: Under `#ifdef realmode` (`vasp_std`, `vasp_gam`), `RL_ADD` copies directly into `RWORK`; under `#else` (`vasp_ncl`), `RL_ADD` copies `DENCOR` into `COMPLEX(q) :: CWORK(GRIDC%MPLWV)` and unpacks the real part safely into `RWORK` via `CALL UNPACK_C2R(CWORK, RWORK)`, with `PACK_R2C` and `UNPACK_C2R` exported `PUBLIC` from `MODULE solvation_grid`. Work arrays (`n_val, n_e, phi_sol, CWORK, RWORK`) are also explicitly deallocated on exit.

### 1.2 `vasp_std` & `vasp_gam` (`#ifdef realmode`) Compile Error in `WRITE_TO_FILE_RL`
- `MODULE solvation_grid` imports `USE fileio, ONLY : OUTPOT`, bringing an explicit Fortran module interface `OUTPOT(GRIDC, IU, LLONG, CVTOT)` where `CVTOT` is `RGRID` (`REAL(q)` in `vasp_std` and `vasp_gam`, `COMPLEX(q)` in `vasp_ncl`).
- Upstream `WRITE_TO_FILE_RL` unconditionally passed `COMPLEX(q) :: CWORK` to `OUTPOT`, causing a hard type-mismatch compile failure on `vasp_std` and `vasp_gam` whenever `gfortran`, `ifort`/`ifx`, or `nvfortran` checked explicit module interfaces.
- **Fix**: Under `#ifdef realmode`, `WRITE_TO_FILE_RL` passes `RWORK` directly to `OUTPOT(GRIDC, IU, .TRUE., RWORK)`; under `#else` (`vasp_ncl`), it calls `PACK_R2C(RWORK, CWORK)` and passes `CWORK`.

### 1.3 `src/.objects` Module Dependency Ordering for `-DVASP_HDF5`
- Stock VASP 6.6.1 places `solvation.o` at line 153 of `src/.objects`, *before* `vhdf5.o` (line 162) and `fileio.o` (line 164), and `pot.o` at line 166.
- Because VASPsol++ `MODULE solvation_grid` imports `USE fileio, ONLY : OUTPOT` (and `fileio.F` depends on `vhdf5.o` under `-DVASP_HDF5`), keeping `solvation.o` at line 153 breaks parallel and sequential builds (`Fatal Error: Cannot open module file 'fileio.mod'`).
- **Fix**: Moved `solvation.o` in `src/.objects` to immediately follow `fileio.o` (before `bandgap_tools.o` and `pot.o`), satisfying `c2f_interface.o -> tutor.o -> mpi.o -> incar_reader.o -> reader_base.o -> vhdf5.o -> fileio.o -> solvation.o -> pot.o`.

### 1.4 OpenACC (`GPACC`) & OpenMP Target (`GPOMP`) GPU Offload Safety & Leak Fixes
- **`pot.F`**: Mapped `CVHAR(GRIDC%MPLWV)` onto the GPU device alongside `CWORK` and `CWORK1` (`ENTER DATA CREATE` / `MAP(ALLOC:...)`), accumulated the Hartree (`POTHAR`) and local ionic (`POTION`) potentials on device into `CVHAR`, synchronized `(CHTOT, DENCOR, CVHAR)` to host with `OFFLOAD_ON_PUSH(.FALSE.)` / `OFFLOAD_ON_POP` when `LDO_SOL .AND. ALLOCATED(V_corr)`, updated `CVHAR` back to device, added `CVHAR` into `CVTOT(:,1)` on device, and cleanly released/deallocated `CVHAR` (`EXIT DATA DELETE` / `MAP(RELEASE:...)` + `DEALLOCATE`).
- **`force.F`**: Mapped `CHGWORK(GRIDC%MPLWV, WDES%NCDIJ)` on device, copied `CHTOT` via GPU-aware `RC_ADD`, temporarily mapped `n_solv` when allocated to accumulate the bound + counter-ion solvent charge density into `CHGWORK(:,1)`, passed `CHGWORK` to both `TRUNCATE_FORLOC`/`FORLOC` and `STRELO`, and explicitly released and deallocated `CHGWORK` after `IF (LSTRESS) ... ENDIF` (fixing a per-step host + GPU memory leak).
- **`electron.F`**: Wrapped `CALL SET_RMS_SCF(CHTOT, CHTOTL, MIX%LRESET)` in `__GPU CALL OFFLOAD_ON_PUSH(.FALSE.)` / `__GPU CALL OFFLOAD_ON_POP` at a point where `CHTOT` and `CHTOTL` are already synchronized on the host prior to charge mixing.

### 1.5 Stock VASP 6.6.1 Non-VTST `main.F` Compatibility
- Removed the upstream patch's hard dependency on VTST's `L_chain_opt_step()` in `main.F` so `Version 4` compiles cleanly on stock VASP 6.6.1.
- Added `CALL SOL_READER(IO)`, `CALL SOL_INIT(GRIDC, LATT_CUR, T_INFO, P, IO, INFO)`, force-only `IONCGR` guard `LHYPER_NUDGE() .OR. L_const_pot() .OR. LCEP`, `SET_SOL_WRITE` prior to `WRITE_POTENTIAL`, and clean dispatch between CP-VASP (`LCEP = .TRUE.`) and standalone VASPsol++ (`EFERMI_REF < 0`).

### 1.6 Complete `Ediel_sol -> Ecorr_sol` & `EIFOR_SOL` Migration Across All 11 VASP 6.6.1 Files
- Updated `electron.F` (preserving VASP 6.6.1's `+E%ESCPC+E%EPLUGINS` terms in `TOTEN`), `electron_all.F`, `electron_lhf.F`, `electron_OEP.F`, `elinear_response.F`, `ilinear_response.F`, `linear_response.F`, `rot.F`, `subrot_scf.F`, `force.F` (also removing obsolete `EIFOR_SOL` additions since VASPsol++ computes solvation forces self-consistently via `CHGWORK = CHTOT + n_solv` in `FORLOC`), and `main.F`.

### 1.7 VASP 6.6.1 `reader_tags` (`PROCESS_INCAR`) Migration & `capacitance_init` Type Fix
- Migrated `SOL_READER`, `LPCM_READER`, and `NLPCM_READER` from raw `OPEN(UNIT=IU5, FILE='INCAR')` + `RDATAB` calls to `USE reader_tags` (`OPEN_INCAR_IF_FOUND`, `PROCESS_INCAR`, `CLOSE_INCAR_IF_FOUND`), providing full `UNUSED_INCAR_TAGS`, `vasprun.xml`, and `vaspin.h5` / `vaspout.h5` support.
- Fixed upstream `SOL_READER` bug where `REAL(q) :: capacitance_init` was parsed with `'I'` (integer flag) in `RDATAB`, silently ignoring floating-point `CAPACITANCE_INIT` values.

### 1.8 Multi-Compiler Fortran Portability & Multi-Step `SET_RMS_SCF` Stability
- Removed Intel-only `USE IFCORE`, verbose default `#define debugsol`, and recursive `#define ABORT` (`CALL TRACEBACKQQ; ...; CALL ABORT`), and replaced all bare `STOP` statements with MPI-safe `CALL vtutor%error(...)`.
- Promoted internal `ELEMENTAL REAL(q) FUNCTION F_floc` out of `CONTAINS` to module scope in `MODULE solvation_nlpcm` and called it directly in `fzero_vec` (passing an internal procedure as an actual dummy procedure argument violates Fortran 2003 and is rejected by several HPC compilers; explicit `DEALLOCATE` was also added to `SOLVE_E_LOC` and `fzero_vec`).
- Reset `rms_SCF = rms_SCF_new` whenever `LRESET` is `.TRUE.` in `SET_RMS_SCF` (preventing `rms_SCF = min(rms_SCF, rms_SCF_new)` from clamping the NLPB outer-loop tolerance to $10^{-8}$ at the start of subsequent ionic, MD, or CP-VASP steps), and added `IF (.NOT. LSOL) RETURN` in `SET_SOL_WRITE`.

---

## 2. CP-VASP + VASPsol++ Coupling Architecture

- **Direct Electrolyte Potential Reference**: When electrolyte ions are present (`C_MOLAR > 0` or `LAMBDA_D_K > 0`), VASPsol++ solves the Poisson–Boltzmann equation with $\phi_{\text{bulk}} = 0\;\mathrm{V}$ directly in reciprocal/real space (`IND_G0` neutralization + electrolyte screening), so the Kohn–Sham Fermi level `EFERMI` is directly referenced to the bulk electrolyte ($\mu_e = E_{\mathrm{Fermi}}$).
- **Flash Solvation (`LSOLOFF`) via `SOL_SET_ACTIVE`**:
  - `CALL SOL_SET_ACTIVE(.TRUE.)` restores `LDO_SOL = LSOL_SCF` and resets `rms_SCF = 0` for the solvated potential-sensing SCF(s) on adjusted steps (`NSTEP == 1` or `MOD(NSTEP, NEADJUST) == 0`).
  - `CALL SOL_SET_ACTIVE(.FALSE.)` sets `LDO_SOL = .FALSE.`, `Ecorr_sol = 0`, and zeros `V_corr` and `n_solv`, allowing the subsequent vacuum force/MD SCF (and intermediate non-adjusted MD steps) to run at native vacuum speed without "flying solvent" drift.
- **Full CP-VASP v2/v1 Engine**: Supports `NESCHEME = 1..5` (including Velocity-Verlet `NESCHEME = 4` and MTTK Nosé–Hoover Chain grand-canonical AIMD `NESCHEME = 5`), `NEADJUST`, `FERMICONVERGE`, `INIT_ECHANGE`, `ECHANGE_MAX`, `CAP_MAX`, `Mne`/`Mn`, `Vne`/`Pn`, `T_eta`, `M_eta`, and `eta_length`.

---

## 3. Verification

Run the bundled static AST, interface, `.objects`, GPU-offload, and 6-configuration C-preprocessor verifier on a patched VASP 6.6.1 tree:

```bash
python3 "/path/to/CP-VASP/Version 4/verify_vasp661_vaspsolpp_patch.py" /path/to/vasp.6.6.1/src --run-cpp
```
