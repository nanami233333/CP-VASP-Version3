![CP-VASP image](https://github.com/yuanyue-liu-group/CP-VASP/blob/main/CP-VASP.jpg?raw=true)

# CP-VASP
Thank you for taking interest in CP-VASP! CP-VASP is a patch to the Vienna Ab-Initio Simulation Package (VASP) to enable DFT calculations under constant electrode potential. This is essential for accurately simulating the electrochemical interface, where the Fermi level is controlled by external electrode potential. CP-VASP enables fixed-structure calculation, structural relaxation, and molecular dynamics (**MD**) simulations under a given electrode potential.

As shown in the lefthand figure above, the supercell for CP-VASP is made of an explicit region with atoms of interest and an implicit region that models the solution as a dielectric continuum containing point charges (where the dielectric continuum represents the solvent, and the point charges represent the electrolyte ions). The supercell is connected to an “electrode” with potential U<sub>ext</sub>. CP-VASP tunes the number of electrons in the explicit region to change the average Fermi level to a target value set by U<sub>ext</sub>. These net electronic charges are balanced by the ionic charges in the implicit region to keep the system charge neutral.

CP-VASP has various algorithms to tune the electron number. Particularly, for MD simulations, it can emulate the **“true”** grand-canonical ensemble of electrons to produce the correct Fermi level fluctuation (see the righthand figure above). Moreover, it implements **“flash solvation”** technique which avoids the **“flying solvent”** problem at the explicit-implicit interface (see section 6 in the manual). This technique also **significantly accelerates** the MD simulation.

<p>The first version of CP-VASP was developed by Xunhua Zhao and Yuanyue Liu in 2020. Subsequent versions were developed by Zachary Levell*, Ruoyu Wang*, Saerom Yu*, Xunhua Zhao, and Yuanyue Liu. (* These authors contributed equally)</p>

---

# VASP 6.6.1 Support (Version 3 — VASPsol + CP-VASP)

Full compatibility with **VASP 6.6.1** (working together with **VASPsol**) is provided in [`vasp.6.6.1/`](vasp.6.6.1/) (see [`vasp.6.6.1/VASP_6.6.1_ADAPTATION.md`](vasp.6.6.1/VASP_6.6.1_ADAPTATION.md) for complete technical details).

### Key VASP 6.6.1 Highlights
- **Zero-fuzz (`--fuzz=0`) patching** across `main.F`, `mpi.F`, `pot.F`, `reader.F`, and `solvation.F` (no `.objects` edits required).
- **VASP 6.6.1 `#ifdef PLUGINS` & GPU Offload safe**: Places `GET_FERMISHIFT` prior to `#ifdef PLUGINS` (which overwrites `CWORK` in VASP 6.6.1) and adds OpenACC (`GPACC`) / OpenMP Target (`GPOMP`) host-device synchronization around CPU solvation routines inside `POTLOK`.
- **Native VASP 6.6.1 `reader_tags` (`INCAR_F`) integration**: All VASPsol and CP-VASP `INCAR` tags are parsed through `PROCESS_INCAR`, eliminating `UNUSED_INCAR_TAGS` warnings and supporting HDF5 (`vaspin.h5` / `vaspout.h5`) and `vasprun.xml`.
- **Automatic `ERRFC` C-interface binding**: Recognizes VASP 6's standard `-Dvasp6` flag automatically (as well as `-Dsol_compat`).

### Installing on VASP 6.6.1

**Option A — Automated script (Linux / WSL):**
```bash
bash /path/to/CP-VASP-Version3/vasp.6.6.1/apply_vasp661_patch.sh /path/to/vasp.6.6.1
```

**Option B — Manual one-step patch:**
```bash
cp /path/to/CP-VASP-Version3/vasp.6.6.1/solvation.F /path/to/vasp.6.6.1/src/solvation.F
cd /path/to/vasp.6.6.1/src
patch --fuzz=0 -p0 < /path/to/CP-VASP-Version3/vasp.6.6.1/vasp6.6.1_vaspsol_cpm.patch
```

**Option C — Modular two-step patch (VASPsol 6.6.1 first, then CP-VASP 6.6.1):**
```bash
cp /path/to/CP-VASP-Version3/vasp.6.6.1/vaspsol/solvation.F /path/to/vasp.6.6.1/src/solvation.F
cd /path/to/vasp.6.6.1/src
patch --fuzz=0 -p0 < /path/to/CP-VASP-Version3/vasp.6.6.1/VASPsol_VASP661.patch
patch --fuzz=0 -p0 < /path/to/CP-VASP-Version3/vasp.6.6.1/vasp6.6.1_cpm.patch
```

Then configure `makefile.include` and compile VASP 6.6.1 as usual:
```bash
cd /path/to/vasp.6.6.1
make veryclean
make DEPS=1 -j$(nproc) std gam ncl
```

Ready-to-run VASP 6.6.1 + VASPsol + CP-VASP example inputs (`Fixed_Structure`, `Ionic_Relaxation`, `MD_Exact_Potential`, `MD_Dynamic_Potentiostat`) are provided in [`vasp.6.6.1/examples/`](vasp.6.6.1/examples/).

---

# Legacy VASP Versions (VASP 6.1.x – 6.4.x)

- **Legacy patches for VASP 6.1/6.2 and VASP 6.3/6.4**: Retained in [`legacy/`](legacy/) (`VASPsol_VASP630.patch`, `vasp6.4_6.3_cpm.patch`, `vasp6.2_6.1_cpm.patch`); see [`legacy/README.md`](legacy/README.md).
- **Manuals & Documentation**:
  - [`Version 1/`](Version%201/): CP-VASP v1 Manual and Examples (`NESCHEME = 1..4`, `Pn`, `Mn`, VASPsol).
  - [`Version 2/`](Version%202/): CP-VASP v2 Manual, Examples, and Example Inputs (VASP 6.3.2 / 6.4.2, VASPsol & VASPsol++).
  - [`vasp.6.6.1/`](vasp.6.6.1/): VASP 6.6.1 Adaptation Guide, patches, adapted Apache-2.0 `solvation.F`, installer/verifier scripts, and VASPsol+CP-VASP examples.

---

# Key Features

1. Flash solvation method to avoid flying water problem in MD
2. Dynamic potentiostat and grand-canonical ensemble support for electron dynamics
3. Full compatibility across VASP 6.1–6.4 (`legacy/`) and **VASP 6.6.1** (`vasp.6.6.1/`)

# Troubleshooting & Discussion
<p>If you encounter issues using CP-VASP or have questions/comments, please check the issues tab on the upstream GitHub repository. If you don't see your issue or question, please make a post and we will assist you.</p>

# How to Cite
<p>Please cite the following publications when using CP-VASP in your research:<br>
<ul>
    <li>Zhao, X.; Liu, Y. Origin of Selective Production of Hydrogen Peroxide by Electrochemical Oxygen Reduction. <em>Journal of the American Chemical Society</em> <strong>2021</strong>, <em>143</em> (25), 9423-9428.</li>
    <li>Yu, S.; Levell, Z.; Jiang, Z.; Zhao, X.; Liu, Y. What Is the Rate-Limiting Step of Oxygen Reduction Reaction on Fe–N–C Catalysts? <em>Journal of the American Chemical Society</em> <strong>2023</strong>, <em>145</em> (46), 25352-25356.</li>
</ul>
When using VASPsol, please also cite:<br>
<ul>
    <li>Mathew, K.; Sundararaman, R.; Letchworth-Weaver, K.; Arias, T. A.; Hennig, R. G. Implicit solvation model for density-functional study of nanocrystal surfaces and reaction pathways. <em>J. Chem. Phys.</em> <strong>2014</strong>, <em>140</em>, 084106.</li>
    <li>Mathew, K.; Kolluru, V. S. C.; Mula, S.; Steinmann, S. N.; Hennig, R. G. Implicit self-consistent electrolyte model in plane-wave density-functional theory. <em>J. Chem. Phys.</em> <strong>2019</strong>, <em>151</em>, 234101.</li>
</ul></p>
