# CP-VASP Version 4 — VASP 6.6.1 + VASPsol++ + CP-VASP

`Version 4` provides full **VASP 6.6.1** compatibility for **CP-VASP** (complete v2 + backward-compatible v1 engine) coupled with **VASPsol++** ([`VASPsol/VASPsol`](https://github.com/VASPsol/VASPsol) / [`cplaisance/vaspsol_pp`](https://gitlab.com/cplaisance/vaspsol_pp), Apache-2.0 nonlocal cavity, nonlinear dielectric saturation, and steric Poisson–Boltzmann implicit electrolyte model).

- For standard linear **VASPsol** on VASP 6.6.1, see [`../Version 3/`](../Version%203/).
- For deep technical details on all VASP 6.6.1 + VASPsol++ bug fixes, GPU offload adaptations, and module ordering, see [`VASP_6.6.1_VASPSOLPP_ADAPTATION.md`](VASP_6.6.1_VASPSOLPP_ADAPTATION.md).

---

## Directory Contents

| File / Directory | Description |
| :--- | :--- |
| `solvation.F` | VASP 6.6.1-compatible VASPsol++ + CP-VASP `solvation.F` (Apache-2.0) |
| `vaspsol++/solvation.F` | Standalone VASP 6.6.1-compatible VASPsol++ `solvation.F` (without CP-VASP extensions) |
| `vasp6.6.1_vaspsolpp_cpm.patch` | **One-step** zero-fuzz unified patch (14 VASP 6.6.1 files) for VASPsol++ + CP-VASP |
| `VASPsolpp_VASP661.patch` | **Step 1** modular patch (13 VASP 6.6.1 files) for standalone VASPsol++ on VASP 6.6.1 |
| `vasp6.6.1_cpm_vaspsolpp.patch` | **Step 2** modular patch (`main.F`, `reader.F`, `solvation.F`) layering CP-VASP onto Step 1 |
| `apply_vasp661_vaspsolpp_patch.sh` | Automated Linux / macOS / WSL installer (`--dry-run`, `--two-step`, `--vaspsolpp-only`) |
| `apply_vasp661_vaspsolpp_patch.ps1` | Automated Windows PowerShell installer (`-DryRun`, `-TwoStep`, `-VaspSolPPOnly`) |
| `verify_vasp661_vaspsolpp_patch.py` | Static AST, cross-file interface, `.objects` order, GPU offload, and 6-mode `gcc -E` verifier |
| `LICENSE-VASPsol++.txt` | Apache License 2.0 + Section 4(b) modification notice for VASPsol++ `solvation.F` |
| `VASP_6.6.1_VASPSOLPP_ADAPTATION.md` | Detailed technical guide to VASP 6.6.1 + VASPsol++ adaptations and bug fixes |
| `Example Inputs/` | Ready-to-run input decks (`Fixed Structure`, `Ionic Relaxation`, `Molecular Dynamics - Exact Potential`, `Molecular Dynamics - Grand Canonical`) |

---

## Installation on VASP 6.6.1

### Option A — Automated Installer (Recommended)

```bash
# Optional strict dry-run check first (0 files modified):
bash "/path/to/CP-VASP/Version 4/apply_vasp661_vaspsolpp_patch.sh" /path/to/vasp.6.6.1 --dry-run

# Apply VASPsol++ + CP-VASP to VASP 6.6.1:
bash "/path/to/CP-VASP/Version 4/apply_vasp661_vaspsolpp_patch.sh" /path/to/vasp.6.6.1
```

### Option B — Manual One-Step Patch

```bash
cp "/path/to/CP-VASP/Version 4/solvation.F" /path/to/vasp.6.6.1/src/solvation.F
cd /path/to/vasp.6.6.1/src
patch --fuzz=0 -p0 < "/path/to/CP-VASP/Version 4/vasp6.6.1_vaspsolpp_cpm.patch"
```

### Option C — Modular Two-Step Patch (Byte-for-Byte Identical to Option B)

```bash
cp "/path/to/CP-VASP/Version 4/vaspsol++/solvation.F" /path/to/vasp.6.6.1/src/solvation.F
cd /path/to/vasp.6.6.1/src
patch --fuzz=0 -p0 < "/path/to/CP-VASP/Version 4/VASPsolpp_VASP661.patch"
patch --fuzz=0 -p0 < "/path/to/CP-VASP/Version 4/vasp6.6.1_cpm_vaspsolpp.patch"
```

### Compiling VASP 6.6.1

The patch automatically updates `src/.objects` so `solvation.o` compiles immediately after `fileio.o` and before `pot.o` (compatible with `-DVASP_HDF5`, `-DPLUGINS`, OpenACC, and OpenMP Target offloading, across `gfortran`, `ifort`/`ifx`, `nvfortran`, and `crayftn`). Build all targets as usual:

```bash
cd /path/to/vasp.6.6.1
make veryclean
make DEPS=1 -j$(nproc) std gam ncl
```

---

## Key VASPsol++ & CP-VASP `INCAR` Parameters

In **VASPsol++**, when electrolyte screening is enabled (`C_MOLAR > 0` for `ISOL = 2`, or `LAMBDA_D_K > 0` for `ISOL = 1` / `ISOL = 2`), the Poisson–Boltzmann solver sets the bulk electrolyte electrostatic potential directly to $0\;\mathrm{V}$ (no separate `FERMISHIFT` post-correction is needed), so CP-VASP controls $\mu_e = E_{\mathrm{Fermi}}$ directly against `TARGETMU`.

> **Note on `LCEP` vs. `EFERMI_REF`**: When `LCEP = .TRUE.`, CP-VASP manages `NELECT` across all `NESCHEME = 1..5` modes (including Flash Solvation `LSOLOFF` and Grand-Canonical MD) and automatically disables VASPsol++'s built-in `EFERMI_REF` if both were set. If `LCEP = .FALSE.`, standalone VASPsol++ constant-potential relaxation via `EFERMI_REF < 0` remains available.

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

### CP-VASP Parameters

All CP-VASP tags in `Version 4` are identical to [`Version 3`](../Version%203/README.md):
`LCEP`, `TARGETMU`, `NESCHEME` (`1`–`5`), `FERMICONVERGE`, `NEADJUST`, `LSOLOFF` (Flash Solvation via `SOL_SET_ACTIVE`), `INIT_ECHANGE`, `ECHANGE_MAX`, `CAP_MAX`, `Mne` (`Mn`), `Vne` (`Pn`), `T_eta`, `M_eta`, and `eta_length`.
