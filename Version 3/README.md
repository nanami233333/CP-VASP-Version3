# CP-VASP Version 3 — VASP 6.6.1 + VASPsol + CP-VASP

`Version 3` provides full **VASP 6.6.1** compatibility for **CP-VASP** (incorporating the complete CP-VASP v2 engine and backward-compatible v1 tags) coupled with standard **VASPsol** ([`henniggroup/VASPsol`](https://github.com/henniggroup/VASPsol), Apache-2.0 linear Poisson–Boltzmann implicit electrolyte model).

- For nonlinear dielectric saturation and finite-ion-size steric effects (**VASPsol++**), see [`../Version 4/`](../Version%204/).
- For legacy VASP 6.1.x – 6.4.x patches, see [`../Version 1/Patches/`](../Version%201/Patches/).
- For deep technical details on every VASP 6.6.1 interface adaptation, see [`VASP_6.6.1_ADAPTATION.md`](VASP_6.6.1_ADAPTATION.md).

---

## Directory Contents

| File / Directory | Description |
| :--- | :--- |
| `solvation.F` | VASP 6.6.1-compatible VASPsol + CP-VASP `solvation.F` (Apache-2.0) |
| `vaspsol/solvation.F` | Standalone VASP 6.6.1-compatible VASPsol `solvation.F` (without CP-VASP extensions) |
| `vasp6.6.1_vaspsol_cpm.patch` | **One-step** zero-fuzz unified patch (`main.F`, `mpi.F`, `pot.F`, `reader.F`) against stock VASP 6.6.1 `src/` |
| `VASPsol_VASP661.patch` | **Step 1** modular patch (`mpi.F`, `pot.F`) for standalone VASPsol on VASP 6.6.1 |
| `vasp6.6.1_cpm.patch` | **Step 2** modular patch (`main.F`, `pot.F`, `reader.F`, `solvation.F`) layering CP-VASP onto Step 1 |
| `apply_vasp661_patch.sh` | Automated Linux / macOS / WSL installer (`--dry-run`, `--two-step`, `--vaspsol-only`) |
| `apply_vasp661_patch.ps1` | Automated Windows PowerShell installer (`-DryRun`, `-TwoStep`, `-VaspSolOnly`) |
| `verify_vasp661_patch.py` | Static AST, cross-file interface, `.objects` order, and 6-mode `gcc -E` verifier |
| `LICENSE-VASPsol.txt` | Apache License 2.0 + Section 4(b) modification notice for `solvation.F` |
| `VASP_6.6.1_ADAPTATION.md` | Detailed technical guide to VASP 6.6.1 adaptations and verification |
| `Example Inputs/` | Ready-to-run input decks (`Fixed Structure`, `Ionic Relaxation`, `Molecular Dynamics - Exact Potential`, `Molecular Dynamics - Grand Canonical`) |

---

## Installation on VASP 6.6.1

### Option A — Automated Installer (Recommended)

```bash
# Optional strict dry-run check first (0 files modified):
bash "/path/to/CP-VASP/Version 3/apply_vasp661_patch.sh" /path/to/vasp.6.6.1 --dry-run

# Apply VASPsol + CP-VASP to VASP 6.6.1:
bash "/path/to/CP-VASP/Version 3/apply_vasp661_patch.sh" /path/to/vasp.6.6.1
```

### Option B — Manual One-Step Patch

```bash
cp "/path/to/CP-VASP/Version 3/solvation.F" /path/to/vasp.6.6.1/src/solvation.F
cd /path/to/vasp.6.6.1/src
patch --fuzz=0 -p0 < "/path/to/CP-VASP/Version 3/vasp6.6.1_vaspsol_cpm.patch"
```

### Option C — Modular Two-Step Patch (Byte-for-Byte Identical to Option B)

```bash
cp "/path/to/CP-VASP/Version 3/vaspsol/solvation.F" /path/to/vasp.6.6.1/src/solvation.F
cd /path/to/vasp.6.6.1/src
patch --fuzz=0 -p0 < "/path/to/CP-VASP/Version 3/VASPsol_VASP661.patch"
patch --fuzz=0 -p0 < "/path/to/CP-VASP/Version 3/vasp6.6.1_cpm.patch"
```

### Compiling VASP 6.6.1

No edits to `src/.objects` are needed. Configure `makefile.include` as usual (standard VASP 6 `-Dvasp6` is recognized automatically; optional `-Dsol_compat` is also supported) and build:

```bash
cd /path/to/vasp.6.6.1
make veryclean
make DEPS=1 -j$(nproc) std gam ncl
```

---

## CP-VASP `INCAR` Parameters

In `Version 3`, the electrochemical electron chemical potential is evaluated as $\mu_e = E_{\mathrm{Fermi}} + E_{\mathrm{Fermishift}}$ (referenced to the bulk implicit electrolyte when `LSOL = .TRUE.` and `LAMBDA_D_K > 0`).

| Tag | Default | Units | Description |
| :--- | :--- | :--- | :--- |
| `LCEP` | `.FALSE.` | — | Enable Constant-Potential VASP (`TARGETMU` control of `NELECT`) |
| `TARGETMU` | `-4.6` | $\mathrm{eV}$ | Target electron chemical potential $\mu_e = -e U_{\mathrm{abs}}$ vs. vacuum |
| `NESCHEME` | `1` | — | `1`: Hybrid secant (multi-SCF on step 1, 1-SCF thereafter); `2`: 1-SCF secant; `3`: Multi-SCF secant every adjusted step; `4`: Velocity-Verlet dynamic potentiostat (MD); `5`: Velocity-Verlet + Nosé–Hoover Chain grand-canonical potentiostat (MD) |
| `FERMICONVERGE` | `0.05` | $\mathrm{eV}$ | Convergence threshold $|\mu_e - \text{TARGETMU}| < \text{FERMICONVERGE}$ |
| `NEADJUST` | `1` | steps | Adjust `NELECT` on step 1 and every `NEADJUST` ionic/MD steps |
| `LSOLOFF` | `IBRION==0 .AND. LCEP` | — | **Flash Solvation**: evaluate $\mu_e$ with implicit solvation, then disable implicit solvation for forces/MD propagation to prevent the "flying solvent" artifact |
| `INIT_ECHANGE` | `0.1` | $e$ | Initial electron step magnitude before finite-difference capacitance is available |
| `ECHANGE_MAX` | `0.0` | $e$ | Maximum $|\Delta N_e|$ per step (`0.0` = unlimited) |
| `CAP_MAX` | `2.0` | $e/\mathrm{eV}$ | Upper bound on secant capacitance estimate |
| `Mne` (`Mn` alias) | `660.74` | $\mathrm{eV\cdot fs^2}$ | Fictitious electron-number inertia mass for `NESCHEME = 4, 5` (v1 tag `MN` is accepted automatically) |
| `Vne` (`Pn` alias) | `0.0` | $\mathrm{fs^{-1}}$ | Initial electron-number velocity $\dot{N}_e$ for `NESCHEME = 4, 5` (v1 momentum tag `PN` is converted automatically via `Vne = Pn / Mne`) |
| `T_eta` | `TEBEG` | $\mathrm{K}$ | Target temperature of the Nosé–Hoover Chain thermostat (`NESCHEME = 5`) |
| `M_eta` | $k_B T_\eta \times 81.27$ | $\mathrm{eV\cdot fs^2}$ | Thermostat mass parameter (`NESCHEME = 5`) |
| `eta_length` | `1` | — | Number of thermostats in the Nosé–Hoover Chain (`NESCHEME = 5`) |
