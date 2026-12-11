![CP-VASP image](https://github.com/yuanyue-liu-group/CP-VASP/blob/main/CP-VASP.jpg?raw=true)

# CP-VASP
Thank you for taking interest in CP-VASP! CP-VASP is a patch to the Vienna Ab-Initio Simulation Package (VASP) to enable DFT calculations under constant electrode potential. This is essential for accurately simulating the electrochemical interface, where the Fermi level is controlled by external electrode potential. CP-VASP enables fixed-structure calculation, structural relaxation, and molecular dynamics (**MD**) simulations under a given electrode potential.

As shown in the lefthand figure above, the supercell for CP-VASP is made of an explicit region with atoms of interest and an implicit region that models the solution as a dielectric continuum containing point charges (where the dielectric continuum represents the solvent, and the point charges represent the electrolyte ions). The supercell is connected to an “electrode” with potential U<sub>ext</sub>. CP-VASP tunes the number of electrons in the explicit region to change the average Fermi level to a target value set by U<sub>ext</sub>. These net electronic charges are balanced by the ionic charges in the implicit region to keep the system charge neutral.

CP-VASP has various algorithms to tune the electron number. Particularly, for MD simulations, it can emulate the **“true”** grand-canonical ensemble of electrons to produce the correct Fermi level fluctuation (see the righthand figure above). Moreover, it implements **“flash solvation”** technique which avoids the **“flying solvent”** problem at the explicit-implicit interface (see section 6 in the manual). This technique also **significantly accelerates** the MD simulation.

<p>The first version of CP-VASP was developed by Xunhua Zhao and Yuanyue Liu in 2020. Subsequent versions were developed by Zachary Levell*, Ruoyu Wang*, Saerom Yu*, Xunhua Zhao, and Yuanyue Liu. (* These authors contributed equally)</p>

---

# Repository Versions Overview

| Folder | Target VASP | Implicit Electrolyte Model | Capabilities & Contents |
| :--- | :--- | :--- | :--- |
| **[`Version 1/`](Version%201/)** | VASP 6.1.x – 6.4.x | **VASPsol** (Linear PB) | Original CP-VASP v1 Manual, Examples, and [`Version 1/Patches/`](Version%201/Patches/) (`NESCHEME = 1..4`, `Pn`, `Mn`) |
| **[`Version 2/`](Version%202/)** | VASP 6.3.2 / 6.4.2 | **VASPsol** & **VASPsol++** | CP-VASP v2 Manual, Examples, and Example Inputs (`NESCHEME = 1..5`, Nosé–Hoover Chain grand-canonical MD, Flash Solvation `LSOLOFF`) |
| **[`Version 3/`](Version%203/)** | **VASP 6.6.1** | **VASPsol** (Linear PB, Apache-2.0) | Zero-fuzz VASP 6.6.1 + VASPsol + CP-VASP (full v2 + backward-compatible v1 engine), GPU offload & `#ifdef PLUGINS` safe, native `PROCESS_INCAR` / HDF5 support, installers, verifier, and Example Inputs |
| **[`Version 4/`](Version%204/)** | **VASP 6.6.1** | **VASPsol++** (Nonlocal / Nonlinear / Steric PB, Apache-2.0) | Zero-fuzz VASP 6.6.1 + VASPsol++ + CP-VASP (full v2 + backward-compatible v1 engine), `vasp_std`/`vasp_gam`/`vasp_ncl` `RGRID` fixes, `-DVASP_HDF5` `.objects` ordering, OpenACC/OpenMP GPU offload support, installers, verifier, and Example Inputs |
| **[`Version 5/`](Version%205/)** | **VASP 6.6.1** | **VASPsol++** (Nonlocal / Nonlinear / Steric PB, Apache-2.0) | **Recommended for VASPsol++**: All `Version 4` capabilities plus exact variational Grand-Canonical Free Energy (`GCE` from solvated Mermin `TOTEN` with Flash-Solvation `TOTEN_CPM_SOLV` preservation), strict `NSW` & `STOPCAR` compliance during `IBRION = 1..3` relaxations, `MAX_CPM_SCF` inner-loop cap + `STOPCAR` polling in `NESCHEME = 1, 3`, and multi-SCF `LPOTOK`/`LRESET`/`NELMDL` hygiene |

---

# Quick Start for VASP 6.6.1

## Version 5 (Recommended for VASPsol++) — VASP 6.6.1 + VASPsol++ + CP-VASP v5

See [`Version 5/README.md`](Version%205/README.md) and [`Version 5/VASP_6.6.1_VASPSOLPP_ADAPTATION.md`](Version%205/VASP_6.6.1_VASPSOLPP_ADAPTATION.md) for full documentation.

```bash
# Automated installation (supports --dry-run, --two-step, --vaspsolpp-only):
bash "/path/to/CP-VASP/Version 5/apply_vasp661_vaspsolpp_patch.sh" /path/to/vasp.6.6.1

# Or manual one-step installation:
cp "/path/to/CP-VASP/Version 5/solvation.F" /path/to/vasp.6.6.1/src/solvation.F
cd /path/to/vasp.6.6.1/src
patch --fuzz=0 -p0 < "/path/to/CP-VASP/Version 5/vasp6.6.1_vaspsolpp_cpm.patch"
```

## Version 3 — VASP 6.6.1 + VASPsol + CP-VASP

See [`Version 3/README.md`](Version%203/README.md) and [`Version 3/VASP_6.6.1_ADAPTATION.md`](Version%203/VASP_6.6.1_ADAPTATION.md) for full documentation.

```bash
# Automated installation (supports --dry-run, --two-step, --vaspsol-only):
bash "/path/to/CP-VASP/Version 3/apply_vasp661_patch.sh" /path/to/vasp.6.6.1

# Or manual one-step installation:
cp "/path/to/CP-VASP/Version 3/solvation.F" /path/to/vasp.6.6.1/src/solvation.F
cd /path/to/vasp.6.6.1/src
patch --fuzz=0 -p0 < "/path/to/CP-VASP/Version 3/vasp6.6.1_vaspsol_cpm.patch"
```

## Version 4 — VASP 6.6.1 + VASPsol++ + CP-VASP (Initial Port)

See [`Version 4/README.md`](Version%204/README.md) and [`Version 4/VASP_6.6.1_VASPSOLPP_ADAPTATION.md`](Version%204/VASP_6.6.1_VASPSOLPP_ADAPTATION.md) for full documentation.

```bash
# Automated installation (supports --dry-run, --two-step, --vaspsolpp-only):
bash "/path/to/CP-VASP/Version 4/apply_vasp661_vaspsolpp_patch.sh" /path/to/vasp.6.6.1

# Or manual one-step installation:
cp "/path/to/CP-VASP/Version 4/solvation.F" /path/to/vasp.6.6.1/src/solvation.F
cd /path/to/vasp.6.6.1/src
patch --fuzz=0 -p0 < "/path/to/CP-VASP/Version 4/vasp6.6.1_vaspsolpp_cpm.patch"
```

Then configure `makefile.include` and compile VASP 6.6.1:
```bash
cd /path/to/vasp.6.6.1
make veryclean
make DEPS=1 -j$(nproc) std gam ncl
```

---

# Key Features

1. **Flash Solvation (`LSOLOFF`)** to eliminate the "flying solvent" problem and accelerate constant-potential AIMD.
2. **Grand-Canonical Electron Dynamics (`NESCHEME = 1..5`)**, including secant potential controllers (`1..3`), Velocity-Verlet dynamic potentiostat (`4`), and Nosé–Hoover Chain grand-canonical AIMD (`5`).
3. **Full VASP 6.6.1 Support** for both **VASPsol** ([`Version 3/`](Version%203/)) and **VASPsol++** ([`Version 5/`](Version%205/), [`Version 4/`](Version%204/)), alongside archived VASP 6.1–6.4 patches ([`Version 1/Patches/`](Version%201/Patches/)) and manuals ([`Version 1/`](Version%201/), [`Version 2/`](Version%202/)).

# Troubleshooting & Discussion
<p>If you encounter issues using CP-VASP or have questions/comments, please check the issues tab on the upstream GitHub repository. If you don't see your issue or question, please make a post and we will assist you.</p>

# How to Cite
<p>Please cite the following publications when using CP-VASP in your research:<br>
<ul>
    <li>Zhao, X.; Liu, Y. Origin of Selective Production of Hydrogen Peroxide by Electrochemical Oxygen Reduction. <em>Journal of the American Chemical Society</em> <strong>2021</strong>, <em>143</em> (25), 9423-9428.</li>
    <li>Yu, S.; Levell, Z.; Jiang, Z.; Zhao, X.; Liu, Y. What Is the Rate-Limiting Step of Oxygen Reduction Reaction on Fe–N–C Catalysts? <em>Journal of the American Chemical Society</em> <strong>2023</strong>, <em>145</em> (46), 25352-25356.</li>
</ul>
When using VASPsol (Version 1–3), please also cite:<br>
<ul>
    <li>Mathew, K.; Sundararaman, R.; Letchworth-Weaver, K.; Arias, T. A.; Hennig, R. G. Implicit solvation model for density-functional study of nanocrystal surfaces and reaction pathways. <em>J. Chem. Phys.</em> <strong>2014</strong>, <em>140</em>, 084106.</li>
    <li>Mathew, K.; Kolluru, V. S. C.; Mula, S.; Steinmann, S. N.; Hennig, R. G. Implicit self-consistent electrolyte model in plane-wave density-functional theory. <em>J. Chem. Phys.</em> <strong>2019</strong>, <em>151</em>, 234101.</li>
</ul>
When using VASPsol++ (Version 2 / Version 4 / Version 5), please also cite:<br>
<ul>
    <li>Islam, S. M.; Khezeli, F.; Ringe, S.; Plaisance, C. An implicit electrolyte model for plane wave density functional theory exhibiting nonlinear response and a nonlocal cavity definition. <em>J. Chem. Phys.</em> <strong>2023</strong>, <em>159</em>, 234117.</li>
</ul></p>
