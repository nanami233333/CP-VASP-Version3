# CP-VASP Version 5 — VASP 6.6.1 + VASPsol++ + CP-VASP (Variational GCE & Hardened Control Flow)

`Version 5` is the hardened, thermodynamically exact **VASP 6.6.1 + VASPsol++ + CP-VASP** release. Building upon [`Version 4`](../Version%204/) ([`VASPsol/VASPsol`](https://github.com/VASPsol/VASPsol) / [`cplaisance/vaspsol_pp`](https://gitlab.com/cplaisance/vaspsol_pp), Apache-2.0 nonlocal cavity, nonlinear dielectric saturation, and steric Bikerman–Poisson–Boltzmann implicit electrolyte model), `Version 5` resolves three physical, control-flow, and multi-SCF reliability issues identified in empirical constant-potential benchmarks:

1. **Exact Variational Grand-Canonical Free Energy (`GCE` / $\Omega$) & Flash-Solvation Reference Preservation**:
   - Replaces the non-variational extrapolated energy `E0 = TOTEN - EENTROPY/(2+NORDER)` in `GCE` with the variational Mermin free energy `TOTEN` ($F = E - TS + A_{\mathrm{solv}}$, which in VASPsol++ with electrolyte screening `C_MOLAR > 0` or `LAMBDA_D_K > 0` already embeds the exact $\mathbf{G}=\mathbf{0}$ bulk-electrolyte reference $\phi_{\mathrm{bulk}} = 0\;\mathrm{V}$ so that $\partial F/\partial N_e = E_{\mathrm{Fermi}} = \mu_e$).
   - Preserves the converged solvated Mermin free energy (`TOTEN_CPM_SOLV`) and solvated chemical potential (`mu_cpm_cur`) before `SOL_SET_ACTIVE(.FALSE.)` when Flash Solvation (`LSOLOFF = .TRUE.`) executes a subsequent vacuum force-evaluation SCF (`F_CPM_SOLV = TOTEN_CPM_SOLV + (TOTEN - TOTEN_CPM_VAC)`), guaranteeing both Legendre identities $-\partial\Omega/\partial\mu_e = N_e - N_0$ and $-\partial\Omega/\partial\mathbf{R}_I = \mathbf{F}_I$.
2. **Strict `NSW` & `STOPCAR` Compliance During `IBRION = 1, 2, 3` Structural Relaxations**:
   - Enforces dual structural (`EDIFFG`) and electrochemical ($|\mu_{\mathrm{target}} - \mu_e| < \text{FERMICONVERGE}$) convergence strictly *before* VASP's `'reached required accuracy'` banner and *before* `IF (NSTEP>=NSW_ACT .OR. INFO%LHARD) INFO%LSTOP=.TRUE.`, keeping `IF (INFO%LSTOP) EXIT ion` intact so relaxations never overrun `NSW` or ignore `STOPCAR` (`LSTOP = .TRUE.` / `LABORT = .TRUE.`) when $\mu_e$ has not yet converged.
   - Emits an explicit diagnostic note in `OUTCAR`/stdout if `NSW` or `STOPCAR` terminates a relaxation after `EDIFFG` is satisfied while $|\mu_{\mathrm{target}} - \mu_e| \ge \text{FERMICONVERGE}$, and prevents standalone VASPsol++ `update_NELECT` from mutating `INFO%NELECT` on the final/aborted ionic step.
3. **`NESCHEME = 1 / 3` Inner-Loop Safety Valve (`MAX_CPM_SCF`), `STOPCAR` Polling, & Multi-SCF State Hygiene**:
   - Adds native `INCAR` parameter `MAX_CPM_SCF` (`INTEGER`, default `50`, clamped $\ge 1$) to cap outer `ELECTRONIC_OPTIMIZATION` cycles per ionic step in `NESCHEME = 1` (`NSTEP = 1`) and `NESCHEME = 3`, with MPI-synchronized `STOPCAR` (`LSTOP` and `LABORT`) polling on every outer iteration.
   - Resets `INFO%LPOTOK = .FALSE.` and `MIX%LRESET = .TRUE.` whenever `NELECT`/`CHTOT` or the Flash-Solvation state changes across back-to-back SCFs, and clears `INFO%NELMDL` after the first SCF so initial non-self-consistent delay steps are not repeated on `SCF_COUNTER >= 2` or the Flash-Solvation vacuum SCF.

- For deep mathematical derivations and VASP 6.6.1 engineering details, see [`VASP_6.6.1_VASPSOLPP_ADAPTATION.md`](VASP_6.6.1_VASPSOLPP_ADAPTATION.md).
- For standard linear **VASPsol** on VASP 6.6.1, see [`../Version 3/`](../Version%203/); for the initial VASPsol++ port, see [`../Version 4/`](../Version%204/).

---

## Directory Contents

| File / Directory | Description |
| :--- | :--- |
| `solvation.F` | VASP 6.6.1-compatible VASPsol++ + CP-VASP v5 `solvation.F` (Apache-2.0) |
| `vaspsol++/solvation.F` | Standalone VASP 6.6.1-compatible VASPsol++ `solvation.F` (without CP-VASP extensions) |
| `vasp6.6.1_vaspsolpp_cpm.patch` | **One-step** zero-fuzz unified patch (14 VASP 6.6.1 files) for VASPsol++ + CP-VASP v5 |
| `VASPsolpp_VASP661.patch` | **Step 1** modular patch (13 VASP 6.6.1 files) for standalone VASPsol++ on VASP 6.6.1 |
| `vasp6.6.1_cpm_vaspsolpp.patch` | **Step 2** modular patch (`main.F`, `reader.F`, `solvation.F`) layering CP-VASP v5 onto Step 1 |
| `apply_vasp661_vaspsolpp_patch.sh` | Automated Linux / macOS / WSL installer (`--dry-run`, `--two-step`, `--vaspsolpp-only`) |
| `apply_vasp661_vaspsolpp_patch.ps1` | Automated Windows PowerShell installer (`-DryRun`, `-TwoStep`, `-VaspSolPPOnly`) |
| `verify_vasp661_vaspsolpp_patch.py` | Static AST, variational GCE, control-flow, `.objects` order, GPU offload, and 6-mode `gcc -E` verifier |
| `LICENSE-VASPsol++.txt` | Apache License 2.0 + Section 4(b) modification notice for VASPsol++ `solvation.F` |
| `VASP_6.6.1_VASPSOLPP_ADAPTATION.md` | Detailed mathematical and engineering guide to Version 5 fixes and VASP 6.6.1 + VASPsol++ adaptations |
| `Example Inputs/` | Ready-to-run input decks (`Fixed Structure`, `Ionic Relaxation`, `Molecular Dynamics - Exact Potential`, `Molecular Dynamics - Grand Canonical`) |

---

## Installation on VASP 6.6.1

### Option A — Automated Installer (Recommended)

```bash
# Optional strict dry-run check first (0 files modified):
bash "/path/to/CP-VASP/Version 5/apply_vasp661_vaspsolpp_patch.sh" /path/to/vasp.6.6.1 --dry-run

# Apply VASPsol++ + CP-VASP Version 5 to VASP 6.6.1:
bash "/path/to/CP-VASP/Version 5/apply_vasp661_vaspsolpp_patch.sh" /path/to/vasp.6.6.1
```

### Option B — Manual One-Step Patch

```bash
cp "/path/to/CP-VASP/Version 5/solvation.F" /path/to/vasp.6.6.1/src/solvation.F
cd /path/to/vasp.6.6.1/src
patch --fuzz=0 -p0 < "/path/to/CP-VASP/Version 5/vasp6.6.1_vaspsolpp_cpm.patch"
```

### Option C — Modular Two-Step Patch (Byte-for-Byte Identical to Option B)

```bash
cp "/path/to/CP-VASP/Version 5/vaspsol++/solvation.F" /path/to/vasp.6.6.1/src/solvation.F
cd /path/to/vasp.6.6.1/src
patch --fuzz=0 -p0 < "/path/to/CP-VASP/Version 5/VASPsolpp_VASP661.patch"
patch --fuzz=0 -p0 < "/path/to/CP-VASP/Version 5/vasp6.6.1_cpm_vaspsolpp.patch"
```

### Compiling VASP 6.6.1

The patch automatically updates `src/.objects` so `solvation.o` compiles immediately after `fileio.o` and before `pot.o` (compatible with `-DVASP_HDF5`, `-DPLUGINS`, OpenACC, and OpenMP Target offloading, across `gfortran`, `ifort`/`ifx`, `nvfortran`, and `crayftn`). Build all targets as usual:

```bash
cd /path/to/vasp.6.6.1
make veryclean
make DEPS=1 -j$(nproc) std gam ncl
```

---

## Key VASPsol++ & CP-VASP v5 `INCAR` Parameters

In **VASPsol++**, when electrolyte screening is enabled (`C_MOLAR > 0` for `ISOL = 2`, or `LAMBDA_D_K > 0` for `ISOL = 1` / `ISOL = 2`), the Poisson–Boltzmann solver sets the bulk electrolyte electrostatic potential directly to $0\;\mathrm{V}$ and includes the exact $\mathbf{G}=\mathbf{0}$ charging contribution inside `Ecorr_sol -> TOTEN`, so CP-VASP controls $\mu_e = E_{\mathrm{Fermi}}$ directly against `TARGETMU` and computes the variational grand-canonical free energy $\Omega$ directly from the solvated Mermin free energy.

> **Note on `LCEP` vs. `EFERMI_REF`**: When `LCEP = .TRUE.`, CP-VASP manages `NELECT` across all `NESCHEME = 1..5` modes (including Flash Solvation `LSOLOFF` and Grand-Canonical MD) and automatically disables VASPsol++'s built-in `EFERMI_REF` if both were set. If `LCEP = .FALSE.`, standalone VASPsol++ constant-potential relaxation via `EFERMI_REF < 0` remains available (and in `Version 5` also respects `NSW` and `STOPCAR` cleanly).

### Common VASPsol++ Parameters (`ISOL = 2` NLPCM Recommended)

| Tag | Typical Value (1 M Aq.) | Description |
| :--- | :--- | :--- |
| `LSOL` | `.TRUE.` | Enable VASPsol++ solvation |
| `ISOL` | `2` | `1`: Linear PCM (VASPsol-like); `2`: Nonlocal/nonlinear VASPsol++ (`NLPCM`) |
| `LNLDIEL` | `.TRUE.` | Nonlinear rotational dielectric saturation in high interfacial fields |
| `LNLION` | `.TRUE.` | Steric (finite-size) nonlinear Bikerman–Poisson–Boltzmann ion distribution |
| `EB_K` | `78.4` | Bulk static relative permittivity of solvent |
| `EPSILON_INF` | `1.78` | Optical dielectric constant $\varepsilon_\infty$ of solvent |
| `C_MOLAR` | `1.0` | Bulk 1:1 electrolyte concentration ($\mathrm{mol/L}$) |
| `R_ION` | `4.0` | Effective solvated ion radius ($\text{\AA}$) |
| `ZION` | `1.0` | Electrolyte ion valency ($|z|$) |
| `SOLTEMP` | `298.0` | Electrolyte temperature ($\mathrm{K}$) |
| `TAU` | `5.25E-4` | Cavitation surface tension ($\mathrm{eV/\AA^2}$, default for water in NLPCM) |

### CP-VASP Version 5 Parameters

| Tag | Type | Default | Description |
| :--- | :--- | :--- | :--- |
| `LCEP` | Logical | `.FALSE.` | Master switch enabling Constant-Potential VASP |
| `TARGETMU` | Real | `-4.6` | Target electron chemical potential $\mu_e$ ($\mathrm{eV}$ vs. vacuum / bulk electrolyte $= 0\;\mathrm{V}$) |
| `NESCHEME` | Integer | `1` | `1`: Multi-SCF at `NSTEP=1`, 1-SCF secant thereafter; `2`: 1-SCF secant every adjusted step; `3`: Multi-SCF to `FERMICONVERGE` every adjusted step; `4`: Velocity-Verlet electron dynamics (`IBRION=0`); `5`: MTTK Nosé–Hoover Chain grand-canonical MD (`IBRION=0`) |
| `FERMICONVERGE` | Real | `0.05` | Convergence threshold $|\mu_{\mathrm{target}} - \mu_e|$ ($\mathrm{eV}$) for `NESCHEME = 1, 3` and `IBRION = 1, 2, 3` |
| `MAX_CPM_SCF` | Integer | `50` | **(New in Version 5)** Maximum outer `ELECTRONIC_OPTIMIZATION` iterations per ionic step in `NESCHEME = 1` (`NSTEP = 1`) and `NESCHEME = 3` (clamped $\ge 1$) |
| `LSOLOFF` | Logical | `IBRION==0 .AND. LCEP` | Flash Solvation mode: run solvated SCF to determine $\mu_e$/update $N_e$, preserve solvated free energy for `GCE`, then run fast vacuum SCF for drift-free MD forces |
| `NEADJUST` | Integer | `1` | Adjust `NELECT` every `NEADJUST` ionic/MD steps |
| `INIT_ECHANGE` | Real | `0.1` | Initial electron-number probe step $\Delta N_e$ on the first step of `NESCHEME = 1..3` |
| `CAP_MAX` | Real | `2.0` | Upper bound on estimated differential capacitance ($\mathrm{e/V}$) in secant updates |
| `ECHANGE_MAX` | Real | `0.0` | Optional cap on $|\Delta N_e|$ per update (`0.0` disables clamping) |
| `MNE` (`MN`) | Real | `660.74` | Fictitious electron-number inertia for `NESCHEME = 4, 5` (`MN` supported for v1 compatibility) |
| `VNE` (`PN`) | Real | `0.0` | Initial electron-number velocity $\dot{N}_e$ for `NESCHEME = 4, 5` (`PN` momentum supported for v1 compatibility) |
| `T_ETA` | Real | `TEBEG` | Target electronic thermostat temperature ($\mathrm{K}$) for `NESCHEME = 5` |
| `M_ETA` | Real | $k_B T_\eta \times 81.27$ | Nosé–Hoover Chain thermostat mass for `NESCHEME = 5` |
| `ETA_LENGTH` | Integer | `1` | Length of the MTTK Nosé–Hoover Chain (`>= 1`) for `NESCHEME = 5` |
