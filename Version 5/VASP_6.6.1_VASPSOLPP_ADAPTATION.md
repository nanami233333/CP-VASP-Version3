# VASP 6.6.1 Adaptation & Physics Guide — Version 5 (VASPsol++ + CP-VASP v5)

This document details both the **three Version 5 physical, control-flow, and multi-SCF reliability fixes** and the **eight core VASP 6.6.1 + VASPsol++ architectural adaptations** implemented in `Version 5/`.

---

## 1. Version 5 Physics, Control-Flow, & Multi-SCF Reliability Upgrades

### 1.1 Exact Variational Grand-Canonical Free Energy (`GCE` / $\Omega$) & Flash-Solvation Reference Consistency

#### Why VASPsol++ Differs Fundamentally from Classic VASPsol on the $\mathbf{G}=\mathbf{0}$ Reference
In **classic VASPsol** (`Version 1`–`Version 3`), the reciprocal-space electrostatic correction enforces `Vcorr(G=0) = 0`. Consequently, `Ediel_sol` omits the $\mathbf{G}=\mathbf{0}$ charging energy $+q_{\mathrm{sol}} V_{\mathrm{shift}} = -(N_e - N_0)\,\text{FERMISHIFT}$, requiring both `EFERMI` to be shifted by `+\text{FERMISHIFT}` and `TOTEN` to be shifted by `+(N_e - N_0)\,\text{FERMISHIFT}` in order to satisfy $\partial F/\partial N_e = \mu_e$.

In **VASPsol++** (`Version 5`), the $\mathbf{G}=\mathbf{0}$ bulk-electrolyte reference is solved **directly and variationally inside the SCF Hamiltonian and `TOTEN`**:
1. In VASP's `POTION_` (`pot.F`), `CVPS(G=0) = 0` and `E%PSCENC = N_0 \alpha_{\mathrm{PS}}$, so `CVHAR = POTHAR + POTION` equals $\phi_{\mathrm{sol}}(\mathbf{r}) = \phi_{\mathrm{Coul},\mathbf{G}\neq\mathbf{0}}(\mathbf{r}) - \alpha_{\mathrm{PS}}$.
2. When electrolyte screening is enabled (`LION = .TRUE.`, i.e., `C_MOLAR > 0` for `ISOL = 2` or `LAMBDA_D_K > 0` for `ISOL = 1, 2`), both `NLPCM_solver` (`ISOL = 2`) and `LPCM_solver` (`ISOL = 1`) solve for $\phi_{\mathrm{solv}}(\mathbf{G}=\mathbf{0})$ such that the total electrostatic potential vanishes in the bulk electrolyte:
   $$\phi(\mathbf{r}_{\mathrm{bulk}}) = \phi_{\mathrm{sol}}(\mathbf{r}_{\mathrm{bulk}}) + \phi_{\mathrm{solv}}(\mathbf{r}_{\mathrm{bulk}}) = 0\;\mathrm{V}.$$
3. `SOL_VCORRECTION` includes `V_corr(G=0) = \phi_{\mathrm{solv}}(\mathbf{G}=\mathbf{0}) + V_{\mathrm{solv,shape}}(\mathbf{G}=\mathbf{0})` directly in `CVHAR -> CVTOT(:,1)` (`pot.F`), so the Kohn–Sham eigenvalues and `EFERMI` are already referenced to the bulk electrolyte ($\mu_e = E_{\mathrm{Fermi}}$ with `EFERMI_ref = 0`, enforced automatically by `SOL_DISABLE_CONST_POT` when `LCEP = .TRUE.`).
4. Simultaneously, the solvation free energy `A_corr -> Ecorr_sol` added directly into `TOTEN` includes the exact $\mathbf{G}=\mathbf{0}$ charging work:
   - **`ISOL = 2` (`Update_NLPB`)**: explicitly adds `+q_sol * phi_solv(G=0)` (`-(N_e - N_0)\,\phi_{\mathrm{solv}}(\mathbf{G}=\mathbf{0})`, minus double-counting cancels `(EBANDSTR - DENC)`'s internal $-N_e V_{\mathrm{corr}}(\mathbf{G}=\mathbf{0})$ cleanly to leave $+(N_0 - N_e)\phi_{\mathrm{solv}}(\mathbf{G}=\mathbf{0})$).
   - **`ISOL = 1` (`LPCM_solver`)**: includes $+\frac{1}{2}\langle \phi_{\mathrm{solv}}, n_{\mathrm{sol}}\rangle = \frac{1}{2}\langle n_{\mathrm{sol}}, L^{-1} n_{\mathrm{sol}}\rangle$, whose exact functional derivative with respect to $q_{\mathrm{sol}}$ via the self-adjoint inverse PB operator $L^{-1}$ is $(L^{-1}n_{\mathrm{sol}})(\mathbf{G}=\mathbf{0}) = \phi_{\mathrm{solv}}(\mathbf{G}=\mathbf{0})$.

Therefore, in VASPsol++ (`LION = .TRUE.`, `EFERMI_ref = 0`), the Mermin free energy `TOTEN` ($F = E - TS + A_{\mathrm{solv}}$) satisfies the exact variational derivative:
$$\left.\frac{\partial \text{TOTEN}}{\partial N_e}\right|_{\mathbf{R}} = E_{\mathrm{Fermi}} = \mu_e.$$

#### Two `GCE` Defects Fixed in `Version 5`
1. **Variational Mermin Free Energy `TOTEN` vs. Extrapolated `E0`**:
   - Earlier CP-VASP patches computed `GCE = (TOTEN - EENTROPY/(2+NORDER)) + (CNNE - INFO%NELECT)*TARGETMU`, substituting the non-variational $\sigma \to 0$ extrapolated energy $E_0$ for the variational Mermin free energy $F = E - TS = \text{TOTEN}$. Because electronic forces $-\partial F/\partial\mathbf{R}_I$ and Fermi level $\partial F/\partial N_e = E_{\mathrm{Fermi}}$ are exact derivatives of `TOTEN` (not $E_0$), using $E_0$ violated both $-\partial\Omega/\partial\mu_e = N_e - N_0$ (under finite smearing $\sigma > 0$, e.g., Methfessel–Paxton `ISMEAR = 1` or Fermi–Dirac `ISMEAR = -1`) and force-energy consistency.
2. **Flash Solvation (`LSOLOFF = .TRUE.`) Vacuum Overwrite**:
   - Under Flash Solvation (`LSOLOFF = .TRUE.`, default for `IBRION = 0`), `CALL SOL_SET_ACTIVE(.FALSE.)` zeros `Ecorr_sol`, `V_corr`, and `n_solv` and runs a second vacuum `ELECTRONIC_OPTIMIZATION` for drift-free MD forces, overwriting `TOTEN` with the unscreened vacuum energy (`TOTEN_CPM_VAC`). Computing `GCE` after the vacuum SCF previously fed unscreened vacuum `TOTEN` into `GCE`.
   - **Fix**: `Version 5` captures `TOTEN_CPM_SOLV = TOTEN` and `mu_cpm_cur = EFERMI` immediately after the solvated SCF (prior to `SOL_SET_ACTIVE(.FALSE.)`), records `TOTEN_CPM_VAC = TOTEN` after the vacuum SCF, and reconstructs
     $$F_{\mathrm{CPM,solv}} = \text{TOTEN}_{\mathrm{CPM,solv}} + (\text{TOTEN} - \text{TOTEN}_{\mathrm{CPM,vac}})$$
     (preserving any post-SCF additive enthalpy/plugin terms such as `PSTRESS * OMEGA`), so
     $$\Omega = \text{GCE} = F_{\mathrm{CPM,solv}} + (\text{CNNE} - \text{NELECT})\,\text{TARGETMU}$$
     is always the exact variational grand-canonical free energy:
     $$-\left.\frac{\partial \Omega}{\partial \mu_{\mathrm{target}}}\right|_{\mathbf{R}} = N_e - N_0, \qquad -\left.\frac{\partial \Omega}{\partial \mathbf{R}_I}\right|_{\mu_{\mathrm{target}}} = \mathbf{F}_I.$$

---

### 1.2 `IBRION = 1, 2, 3` Ionic Relaxation Termination (`NSW` & `STOPCAR` Compliance)

- **Root Cause in Legacy Control Flow**: In VASP 6.6.1, `INFO%LSTOP` plays a dual role inside `ion: DO`:
  1. At `main.F:4880`–`4891`, `INFO%LSTOP` indicates whether structural convergence (`EDIFFG`) has been met (printing `'reached required accuracy - stopping structural energy minimisation'`).
  2. Fifty lines later (`main.F:4931`), `IF (NSTEP>=NSW_ACT) INFO%LSTOP=.TRUE.` reuses `INFO%LSTOP` to enforce `NSW` exhaustion and `STOPCAR` (`LSTOP = .TRUE.`, which sets `INFO%LSOFT = .TRUE.` and `NSW_ACT = NSTEP` at `main.F:3889`), followed by `IF (INFO%LSTOP) EXIT ion` at `main.F:3580`.
  If any modification overrides `IF (INFO%LSTOP) EXIT ion` at `main.F:3580` with `ABS(TARGETMU - mu_e) < FERMICONVERGE`, or mutates `INFO%LSTOP` *after* line 4931, VASP ignores both `NSW` and `STOPCAR` whenever $\mu_e$ has not converged, burning walltime until SLURM/PBS timeout without writing final post-loop outputs.
- **Version 5 Fix**:
  - `IF (INFO%LSTOP) EXIT ion` at `main.F:3580` is kept 100% untouched.
  - At `main.F:4880` (strictly *before* `'reached required accuracy'` and *before* line 4931), `Version 5` evaluates:
    ```fortran
    LCPM_EDIFFG_MET = INFO%LSTOP
    INFO%LSTOP = INFO%LSTOP .AND. (ABS(TARGETMU - mu_cpm_cur) < FERMICONVERGE)
    CALLMPI_C(and_chain(INFO%LSTOP))
    ```
  - If `EDIFFG` was satisfied (`LCPM_EDIFFG_MET == .TRUE.`) while $|\mu_{\mathrm{target}} - \mu_e| \ge \text{FERMICONVERGE}$, and the run is stopping at this step due to `NSW_ACT` or `STOPCAR` (`NSTEP >= NSW_ACT .OR. INFO%LSOFT .OR. INFO%LHARD`), `Version 5` suppresses the misleading `'reached required accuracy'` banner and prints an explicit `NOTE (CP-VASP)` (`FORMAT 2983`) to `OUTCAR` and stdout reporting `mu_cpm_cur`, `TARGETMU`, and `|dmu|`.
  - Line 4931 is hardened to `IF (NSTEP>=NSW_ACT .OR. INFO%LHARD) INFO%LSTOP=.TRUE.`, ensuring `STOPCAR` `LABORT = .TRUE.` (`INFO%LHARD`) also terminates immediately at the end of the step.
  - For standalone VASPsol++ (`LCEP = .FALSE.`, `EFERMI_REF < 0`), `CALL update_NELECT(INFO%NELECT, EFERMI)` is guarded by `NSTEP < NSW_ACT .AND. .NOT. INFO%LSOFT .AND. .NOT. INFO%LHARD` so `INFO%NELECT` is never desynchronized from `CHTOT` on the final ionic step.

---

### 1.3 `NESCHEME = 1 / 3` Inner-Loop Safety Valve (`MAX_CPM_SCF`), `STOPCAR` Polling, & Multi-SCF State Hygiene

- **`MAX_CPM_SCF` Safety Valve**: Added native `INCAR` tag `MAX_CPM_SCF` (`INTEGER`, default `50`, clamped $\ge 1$) via `PROCESS_INCAR` in `reader.F` (full `vasprun.xml`, `vaspout.h5`, and `UNUSED_INCAR_TAGS` integration). Both `NESCHEME = 1` (`NSTEP == 1`) and `NESCHEME = 3` inner `DO` loops exit cleanly with `WARNING (CP-VASP)` (`FORMAT 2982`) if `SCF_COUNTER >= MAX_CPM_SCF`, preventing infinite outer SCF oscillations on pathological capacitance landscapes (e.g., spin flips, band-edge crossings, or unscreened cavities).
- **Inner-Loop `STOPCAR` Polling**: Inside `ELMIN`, stock VASP only polls `STOPCAR` for `LABORT = .TRUE.` (`INFO%LHARD`) and does not check `LSTOP = .TRUE.` until `ELECTRONIC_OPTIMIZATION` returns to `main.F:3856`. `Version 5` polls `INFO%LHARD .OR. INFO%LSOFT .OR. INFO%LSOFT_TRIGGER` as well as `STOPCAR` (`LSTOP` and `LABORT` via `RDATAB` + `CALLMPI(M_sum_i(COMM_WORLD, ITMP, 1))` + `CALL TRIGGER_SOFT_STOP(INFO%LSOFT_TRIGGER, .TRUE.)`) after every outer `CPM-scf` iteration, logs `NOTE (CP-VASP)` (`FORMAT 2984`), exits the inner loop immediately, and skips the Flash-Solvation second SCF when `INFO%LHARD` is set.
- **Multi-SCF State Hygiene (`INFO%LPOTOK`, `MIX%LRESET`, `INFO%NELMDL`)**:
  - In VASP 6.6.1, `ELMIN` (`electron.F:792, 809`) returns with `INFO%LPOTOK = .TRUE.` whenever `INFO%LCORR = .TRUE.`. Whenever `Version 5` updates `INFO%NELECT` & `CHTOT` or switches `SOL_SET_ACTIVE(.FALSE.)` for the Flash-Solvation vacuum SCF, it explicitly sets `INFO%LPOTOK = .FALSE.` and `MIX%LRESET = .TRUE.`, forcing `POTLOK` + `SETDIJ` on `N = 1`, resetting Broyden mixing history across charge/Hamiltonian changes, and resetting VASPsol++'s `rms_SCF` threshold via `SET_RMS_SCF`.
  - Immediately after the first `ELECTRONIC_OPTIMIZATION`, `IF (INFO%NELMDL < 0) INFO%NELMDL = 0` clears initial non-self-consistent delay iterations so `SCF_COUNTER >= 2` and the `NSTEP == 1` Flash-Solvation vacuum SCF converge directly from the updated orbitals without wasting 5–12 frozen-density steps.

---

## 2. Core VASP 6.6.1 & VASPsol++ Porting Fixes (Inherited & Verified from Version 4)

1. **`vasp_ncl` (`#ifndef realmode`) Heap Buffer Overflow & `UNPACK_C2R` Symbol Export Fix**:
   - In `symbol.inc`, `vasp_std` and `vasp_gam` define `#define realmode` (`RGRID` is `REAL(q)`), whereas `vasp_ncl` compiles under `#ifndef realmode` (`RGRID` is `COMPLEX(q)` while `RWORK(DIMREAL(GRIDC%MPLWV))` holds only `MPLWV` `REAL(q)` elements). `SOL_VCORRECTION` copies `DENCOR` directly into `RWORK` under `#ifdef realmode` (`vasp_std`/`vasp_gam`) and safely routes `DENCOR -> COMPLEX(q) CWORK -> UNPACK_C2R(CWORK, RWORK)` under `#else` (`vasp_ncl`), with `PACK_R2C` and `UNPACK_C2R` explicitly exported `PUBLIC` from `MODULE solvation_grid` so `vasp_ncl` links cleanly without falling back to an unresolved external `unpack_c2r_` symbol.
2. **`vasp_std` / `vasp_gam` (`#ifdef realmode`) `OUTPOT` Interface Fix in `WRITE_TO_FILE_RL`**:
   - Passes `RWORK` directly to `MODULE fileio::OUTPOT(GRIDC, IU, .TRUE., RWORK)` under `#ifdef realmode` (`vasp_std`/`vasp_gam`) and `CWORK` via `PACK_R2C` under `#else` (`vasp_ncl`).
3. **`src/.objects` Dependency Order for `-DVASP_HDF5`**:
   - Places `solvation.o` immediately after `fileio.o` (and `vhdf5.o`) and before `bandgap_tools.o` and `pot.o`.
4. **OpenACC (`GPACC`) & OpenMP Target (`GPOMP`) GPU Offload Safety**:
   - Balanced device data mappings and host-device transfers for `CVHAR` in `pot.F`, `CHGWORK` and `n_solv` in `force.F` (fixing host/GPU memory leak after `IF (LSTRESS)`), and `OFFLOAD_ON_PUSH(.FALSE.)`/`OFFLOAD_ON_POP` around `SET_RMS_SCF` in `electron.F`.
5. **Stock Non-VTST VASP 6.6.1 `main.F` Compatibility**:
   - No dependency on VTST `L_chain_opt_step()`.
6. **11-File `Ediel_sol -> Ecorr_sol` & `EIFOR_SOL` Migration**:
   - Preserves VASP 6.6.1 `+E%ESCPC+E%EPLUGINS` in `electron.F`, `electron_all.F`, `electron_lhf.F`, `electron_OEP.F`, `rot.F`, `subrot_scf.F`, `force.F`, `linear_response.F`, `elinear_response.F`, `ilinear_response.F`, and `main.F`.
7. **Native `reader_tags` (`PROCESS_INCAR`) Migration & `capacitance_init` `'F'` Fix**:
   - Full `INCAR_F`, `UNUSED_INCAR_TAGS`, `vasprun.xml`, and `vaspin.h5` / `vaspout.h5` support across `SOL_READER`, `LPCM_READER`, `NLPCM_READER`, and CP-VASP `READER`.
8. **Multi-Compiler Fortran 2003/2008 Portability**:
   - Removed Intel-only `USE IFCORE`, `#define debugsol`, recursive `#define ABORT`, and bare `STOP` calls (using MPI-safe `vtutor%error`); promoted `ELEMENTAL FUNCTION F_floc` to module scope; enforced $\le 132$-character free-form Fortran lines across `solvation.F`, `main.F`, and `reader.F`.

---

## 3. Verification

Run the bundled static AST, variational GCE, control-flow, cross-file interface, `.objects`, GPU-offload, and 6-configuration C-preprocessor verifier on a patched VASP 6.6.1 tree:

```bash
python3 "/path/to/CP-VASP/Version 5/verify_vasp661_vaspsolpp_patch.py" /path/to/vasp.6.6.1/src --run-cpp
```
