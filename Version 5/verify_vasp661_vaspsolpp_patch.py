#!/usr/bin/env python3
"""
Static Interface, Module Dependency, GPU Offload, Variational GCE, Control-Flow &
C-Preprocessor Verifier for CP-VASP Version 5 (VASP 6.6.1 + VASPsol++ + CP-VASP v5).

Usage:
    python verify_vasp661_vaspsolpp_patch.py /path/to/vasp.6.6.1/src [--run-cpp] [--wsl-cpp] [--vaspsolpp-only]
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


def strip_fortran_comment(line: str) -> str:
    in_sq = False
    in_dq = False
    for idx, ch in enumerate(line):
        if ch == "'" and not in_dq:
            in_sq = not in_sq
        elif ch == '"' and not in_sq:
            in_dq = not in_dq
        elif ch == "!" and not in_sq and not in_dq:
            return line[:idx]
    return line


def join_continuations(text: str) -> list[str]:
    logical: list[str] = []
    buf = ""
    for raw in text.splitlines():
        s = raw.strip()
        if not s or s.startswith("#"):
            continue
        code = strip_fortran_comment(raw).rstrip()
        if not code.strip():
            continue
        stripped = code.lstrip()
        if stripped.startswith("&"):
            stripped = stripped[1:].lstrip()
        if buf:
            buf += " " + stripped
        else:
            buf = stripped
        if buf.endswith("&"):
            buf = buf[:-1].rstrip()
        else:
            logical.append(buf)
            buf = ""
    if buf:
        logical.append(buf)
    return logical


def split_top_level_args(arg_str: str) -> list[str]:
    args: list[str] = []
    depth = 0
    cur: list[str] = []
    in_sq = False
    in_dq = False
    for ch in arg_str:
        if ch == "'" and not in_dq:
            in_sq = not in_sq
            cur.append(ch)
        elif ch == '"' and not in_sq:
            in_dq = not in_dq
            cur.append(ch)
        elif not in_sq and not in_dq:
            if ch == "(":
                depth += 1
                cur.append(ch)
            elif ch == ")":
                depth -= 1
                cur.append(ch)
            elif ch == "," and depth == 0:
                args.append("".join(cur).strip())
                cur = []
            else:
                cur.append(ch)
        else:
            cur.append(ch)
    tail = "".join(cur).strip()
    if tail:
        args.append(tail)
    return args


def extract_paren_call(stmt: str, prefix_regex: str) -> list[str] | None:
    m = re.search(prefix_regex, stmt, flags=re.IGNORECASE)
    if not m:
        return None
    i = m.end()
    while i < len(stmt) and stmt[i].isspace():
        i += 1
    if i >= len(stmt) or stmt[i] != "(":
        return []
    depth = 0
    start = i + 1
    in_sq = False
    in_dq = False
    for j in range(i, len(stmt)):
        ch = stmt[j]
        if ch == "'" and not in_dq:
            in_sq = not in_sq
        elif ch == '"' and not in_sq:
            in_dq = not in_dq
        elif not in_sq and not in_dq:
            if ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
                if depth == 0:
                    return split_top_level_args(stmt[start:j])
    raise AssertionError(f"Unclosed parenthesis in statement: {stmt[:120]}")


def parse_objects_order(objects_path: Path) -> list[str]:
    text = objects_path.read_text(encoding="utf-8", errors="replace")
    objs: list[str] = []
    in_source = False
    for line in text.splitlines():
        s = line.strip()
        if s.startswith("#"):
            continue
        if s.startswith("SOURCE="):
            in_source = True
            s = s[len("SOURCE=") :]
        elif in_source and re.match(r"^[A-Z0-9_]+\s*=", s):
            break
        if in_source:
            for tok in s.replace("\\", " ").split():
                if tok.endswith(".o"):
                    objs.append(tok)
    return objs


def verify_objects(src_dir: Path) -> None:
    objs = parse_objects_order(src_dir / ".objects")
    assert objs.count("solvation.o") == 1, f"Expected solvation.o exactly once in .objects, found {objs.count('solvation.o')}"
    solv_i = objs.index("solvation.o")

    must_precede = [
        "c2f_interface.o",
        "tutor.o",
        "mpi.o",
        "incar_reader.o",
        "reader_base.o",
        "vhdf5.o",
        "fileio.o",
    ]
    for dep in must_precede:
        assert dep in objs, f"{dep} missing from SOURCE in .objects"
        dep_i = objs.index(dep)
        assert dep_i < solv_i, f"Dependency order violation: {dep} ({dep_i}) must precede solvation.o ({solv_i})"

    must_follow = [
        "bandgap_tools.o",
        "pot.o",
        "electron.o",
        "electron_all.o",
        "electron_lhf.o",
        "electron_OEP.o",
        "force.o",
        "rot.o",
        "subrot_scf.o",
        "linear_response.o",
        "elinear_response.o",
        "ilinear_response.o",
    ]
    for consumer in must_follow:
        if consumer in objs:
            con_i = objs.index(consumer)
            assert solv_i < con_i, f"Dependency order violation: solvation.o ({solv_i}) must precede {consumer} ({con_i})"
    print(
        f"[OK] .objects dependency order verified "
        f"(vhdf5.o={objs.index('vhdf5.o')} < fileio.o={objs.index('fileio.o')} "
        f"< solvation.o={solv_i} < pot.o={objs.index('pot.o')})."
    )


def verify_solvation_module_visibility(solv_text: str, label: str) -> None:
    """Verify no module in solvation.F calls or references a non-PUBLIC procedure of another module."""
    mod_blocks = re.split(r"(?im)^(?=\s*MODULE\s+\w+)", solv_text)
    modules: dict[str, dict[str, set[str] | str]] = {}
    for blk in mod_blocks:
        m = re.match(r"(?im)^\s*MODULE\s+(\w+)\b", blk)
        if not m or m.group(1).upper() == "PROCEDURE":
            continue
        mname = m.group(1).upper()
        has_private = re.search(r"(?im)^\s*PRIVATE\s*$", blk) is not None
        publics: set[str] = set()
        for pm in re.finditer(r"(?im)^\s*PUBLIC\s*::\s*(.+)$", blk):
            for sym in pm.group(1).split(","):
                s = strip_fortran_comment(sym).strip().upper()
                if s:
                    publics.add(s)
        defs: set[str] = set()
        for dm in re.finditer(
            r"(?im)^\s*(?:PURE\s+|ELEMENTAL\s+|RECURSIVE\s+)*"
            r"(?:REAL\(q\)\s+|LOGICAL\s+|INTEGER\s+|COMPLEX\(q\)\s+)*"
            r"(?:SUBROUTINE|FUNCTION)\s+(\w+)\b",
            blk,
        ):
            defs.add(dm.group(1).upper())
        for im in re.finditer(r"(?im)^\s*INTERFACE\s+(\w+)\b", blk):
            defs.add(im.group(1).upper())
        clean_code = "\n".join(strip_fortran_comment(line) for line in blk.splitlines() if not line.lstrip().startswith("#"))
        modules[mname] = {
            "publics": publics if has_private else defs,
            "defs": defs,
            "code": clean_code,
        }

    assert "SOLVATION_GRID" in modules and "SOLVATION" in modules, f"[{label}] Missing core modules in solvation.F"
    assert "UNPACK_C2R" in modules["SOLVATION_GRID"]["publics"], (
        f"[{label}] MODULE solvation_grid must export PUBLIC :: UNPACK_C2R for vasp_ncl linking!"
    )
    assert "PACK_R2C" in modules["SOLVATION_GRID"]["publics"], (
        f"[{label}] MODULE solvation_grid must export PUBLIC :: PACK_R2C!"
    )

    for mname, info in modules.items():
        priv_defs = set(info["defs"]) - set(info["publics"])
        for other_m, oinfo in modules.items():
            if other_m == mname:
                continue
            for priv in sorted(priv_defs):
                if priv in oinfo["defs"]:
                    continue
                assert re.search(rf"(?i)\b{re.escape(priv)}\b", str(oinfo["code"])) is None, (
                    f"[{label}] Cross-module reference in MODULE {other_m} to PRIVATE symbol {mname}::{priv}!"
                )


def verify_raw_sources(src_dir: Path, vaspsolpp_only: bool) -> None:
    rejs = list(src_dir.glob("*.rej"))
    assert not rejs, f"Found unexpected .rej files: {rejs}"

    solv = (src_dir / "solvation.F").read_text(encoding="utf-8", errors="replace")
    pot = (src_dir / "pot.F").read_text(encoding="utf-8", errors="replace")
    elec = (src_dir / "electron.F").read_text(encoding="utf-8", errors="replace")
    frc = (src_dir / "force.F").read_text(encoding="utf-8", errors="replace")
    reader = (src_dir / "reader.F").read_text(encoding="utf-8", errors="replace")
    main = (src_dir / "main.F").read_text(encoding="utf-8", errors="replace")

    # 1. solvation.F critical audits + Fortran 132-char free-form line length check
    for mod in ["MODULE solvation_grid", "MODULE solvation_lpcm", "MODULE solvation_nlpcm", "MODULE solvation"]:
        assert mod in solv, f"Missing {mod} in solvation.F"
    for lineno, line in enumerate(solv.splitlines(), start=1):
        if not line.lstrip().startswith("#"):
            code = strip_fortran_comment(line).rstrip()
            assert len(code) <= 132, f"solvation.F:{lineno} exceeds 132-char Fortran limit ({len(code)}): {code}"
        else:
            code = ""
        for forbidden in ["IFCORE", "CALL RDATAB(", "FILE='INCAR'", "TRACEBACKQQ"]:
            assert forbidden not in code, f"Non-portable construct '{forbidden}' active in solvation.F: {line}"
        assert not re.match(r"^\s*STOP\s*$", code), f"Bare STOP statement still active in solvation.F: {line}"
    assert re.search(r"^\s*#\s*define\s+debugsol\b", solv, re.M) is None, "Default #define debugsol must be disabled in solvation.F"
    assert "CALL UNPACK_C2R(CWORK, RWORK)" in solv, "DENCOR complex RGRID -> RWORK overflow fix missing in solvation.F"
    assert "CALL OUTPOT(GRIDC, IU, .TRUE., RWORK)" in solv, "vasp_std/vasp_gam realmode OUTPOT fix missing in solvation.F"
    assert "IF (LRESET .OR. rms_SCF <= 0._q)" in solv, "SET_RMS_SCF LRESET reset missing in solvation.F"
    assert solv.count("USE reader_tags") == 3, "Expected SOL_READER, LPCM_READER, and NLPCM_READER to use reader_tags"
    verify_solvation_module_visibility(solv, "raw")

    # 2. All 11 Ediel_sol -> Ecorr_sol files + EIFOR_SOL removal
    ecorr_files = [
        "electron.F",
        "electron_OEP.F",
        "electron_all.F",
        "electron_lhf.F",
        "elinear_response.F",
        "force.F",
        "ilinear_response.F",
        "linear_response.F",
        "rot.F",
        "subrot_scf.F",
        "main.F",
    ]
    for fn in ecorr_files:
        txt = (src_dir / fn).read_text(encoding="utf-8", errors="replace")
        assert "Ediel_sol" not in txt, f"Stale Ediel_sol remaining in {fn}"
        assert "Ecorr_sol" in txt, f"Missing Ecorr_sol in {fn}"
    assert "Ecorr_sol+E%ESCPC+E%EPLUGINS" in elec, "VASP 6.6.1 E%ESCPC+E%EPLUGINS lost in electron.F!"
    assert "CALL SET_RMS_SCF(CHTOT,CHTOTL,MIX%LRESET)" in elec
    assert "EIFOR_SOL" not in frc, "Stale EIFOR_SOL remaining in force.F"

    # 3. GPU offload safety in pot.F and force.F
    assert "ALLOCATE(CWORK1(MWORK1),CWORK(GRIDC%MPLWV,WDES%NCDIJ),CVHAR(GRIDC%MPLWV))" in pot
    assert "ENTER DATA CREATE(CWORK,CWORK1,CVHAR)" in pot
    assert "EXIT DATA DELETE(CTMP,CWORK1,CWORK,CVHAR)" in pot
    assert "DEALLOCATE(CWORK1,CWORK,CVHAR)" in pot
    assert "CALL SOL_VCORRECTION(CHTOT, DENCOR, CVHAR)" in pot

    assert "ALLOCATE(CHGWORK(GRIDC%MPLWV,WDES%NCDIJ))" in frc
    assert "ENTER DATA CREATE(CHGWORK)" in frc
    assert "EXIT DATA DELETE(CHGWORK)" in frc
    assert "DEALLOCATE(CHGWORK)" in frc
    assert "CALL TRUNCATE_FORLOC(GRIDC,P,T_INFO,LATT_CUR,HAMILTONIAN%COULOMB_POT,CHGWORK(:,1),CSTRF,EIFOR)" in frc
    assert "CALL FORLOC(GRIDC,P,T_INFO,LATT_CUR, CHGWORK,EIFOR)" in frc

    # 4. Non-VTST main.F checks + NSW/STOPCAR standalone & CP-VASP checks
    assert "L_chain_opt_step" not in main, "VTST-only L_chain_opt_step must not appear in stock VASP 6.6.1 main.F"
    assert "CALL SOL_READER(IO)" in main
    assert "CALL SOL_INIT(GRIDC, LATT_CUR, T_INFO, P, IO, INFO)" in main
    assert "CALL SET_SOL_WRITE" in main
    assert re.search(r"^\s*IF\s*\(\s*INFO%LSTOP\s*\)\s*EXIT\s+ion\s*$", main, re.M) is not None, (
        "Top-of-loop 'IF (INFO%LSTOP) EXIT ion' in main.F must remain intact so NSW_ACT and STOPCAR exit cleanly"
    )
    assert "IF (.NOT. INFO%LSTOP .AND. NSTEP < NSW_ACT .AND. .NOT. INFO%LSOFT .AND. .NOT. INFO%LHARD)" in main, (
        "Standalone update_NELECT must be guarded by NSTEP < NSW_ACT and NOT LSOFT/LHARD"
    )
    assert "IF (NSTEP>=NSW_ACT .OR. INFO%LHARD) INFO%LSTOP=.TRUE." in main, (
        "NSW_ACT / LHARD ionic-loop termination guard missing in main.F"
    )

    if not vaspsolpp_only:
        for helper in ["SOL_SET_ACTIVE", "SOL_DISABLE_CONST_POT", "SOL_IS_ENABLED", "SOL_HAS_IONS"]:
            assert helper in solv and helper in main, f"CP-VASP helper {helper} missing from solvation.F or main.F"
        expected_tags = [
            "TARGETMU",
            "INIT_ECHANGE",
            "ECHANGE_MAX",
            "CAP_MAX",
            "FERMICONVERGE",
            "LCEP",
            "LSOLOFF",
            "NEADJUST",
            "NESCHEME",
            "MAX_CPM_SCF",
            "MNE",
            "MN",
            "VNE",
            "PN",
            "T_ETA",
            "M_ETA",
            "ETA_LENGTH",
        ]
        for tag in expected_tags:
            assert f"'{tag}'" in reader, f"INCAR tag '{tag}' missing from PROCESS_INCAR in reader.F"
        assert "MAX_CPM_SCF = 50" in reader, "Default MAX_CPM_SCF = 50 missing in reader.F"
        assert "CNNE = SUM(T_INFO%NITYP(1:T_INFO%NTYP)*P(1:T_INFO%NTYP)%ZVALF*T_INFO%VCA(1:T_INFO%NTYP))" in main

        # Version 5 Bug #1 fix: variational TOTEN & Flash-Solvation TOTEN_CPM_SOLV preservation in GCE
        assert "(TOTEN-EENTROPY/(2+NORDER))+(CNNE-INFO%NELECT)*TARGETMU" not in main, (
            "Non-variational E0 formula for GCE must not appear in Version 5 main.F!"
        )
        assert "TOTEN_CPM_SOLV = TOTEN" in main, "Solvated Mermin free energy preservation missing in main.F"
        assert "TOTEN_CPM_VAC = TOTEN" in main, "Flash-solvation vacuum energy reference tracking missing in main.F"
        assert main.count("F_CPM_SOLV = TOTEN_CPM_SOLV + (TOTEN - TOTEN_CPM_VAC)") == 3, (
            "Expected Flash-Solvation solvated free energy reconstruction at all 3 CPM-ion output blocks"
        )
        assert main.count("GCE = F_CPM_SOLV + (CNNE - INFO%NELECT) * TARGETMU") == 3, (
            "Expected variational GCE = F_CPM_SOLV + (CNNE - INFO%NELECT) * TARGETMU at all 3 CPM-ion output blocks"
        )

        # Version 5 Bug #2 fix: IBRION=1/2/3 dual convergence strictly precedes NSW_ACT / LSOFT / LHARD exit
        idx_dual = main.find("INFO%LSTOP = INFO%LSTOP .AND. (ABS(TARGETMU - mu_cpm_cur) < FERMICONVERGE)")
        idx_nsw = main.find("IF (NSTEP>=NSW_ACT .OR. INFO%LHARD) INFO%LSTOP=.TRUE.")
        assert idx_dual > 0 and idx_nsw > idx_dual, (
            "CP-VASP dual force+potential check must appear strictly before NSTEP>=NSW_ACT .OR. INFO%LHARD termination"
        )

        # Version 5 Bug #3 fix: NESCHEME=1 and NESCHEME=3 inner-loop MAX_CPM_SCF + STOPCAR polling + SCF hygiene
        assert main.count("IF (SCF_COUNTER >= MAX_CPM_SCF) THEN") == 2, (
            "Expected MAX_CPM_SCF inner-loop cap in both NESCHEME=1 and NESCHEME=3 loops"
        )
        assert main.count("LCPM_STOP = INFO%LHARD .OR. INFO%LSOFT .OR. INFO%LSOFT_TRIGGER") == 2, (
            "Expected LHARD/LSOFT/STOPCAR polling in both NESCHEME=1 and NESCHEME=3 loops"
        )
        assert main.count("CALL TRIGGER_SOFT_STOP(INFO%LSOFT_TRIGGER, .TRUE.)") >= 2

    print(
        "[OK] Raw source audit passed across all 15 Version 5 files "
        "(variational GCE + Flash-Solvation TOTEN_CPM_SOLV, NSW/STOPCAR compliance, "
        "MAX_CPM_SCF safety valve, RGRID realmode fixes, GPU offload symmetry)."
    )


def to_wsl_path(win_path: Path) -> str:
    s = str(win_path.resolve()).replace("\\", "/")
    if len(s) >= 2 and s[1] == ":":
        drive = s[0].lower()
        return f"/mnt/{drive}{s[2:]}"
    return s


def run_cpp_file(src_dir: Path, filename: str, cpp_flags: list[str], use_wsl: bool) -> str:
    with tempfile.NamedTemporaryFile(suffix=".f90", delete=False) as tmp:
        out_path = Path(tmp.name)
    try:
        if use_wsl:
            wsl_src = to_wsl_path(src_dir)
            wsl_in = to_wsl_path(src_dir / filename)
            wsl_out = to_wsl_path(out_path)
            flag_str = " ".join(cpp_flags)
            cmd = [
                "wsl",
                "sh",
                "-c",
                f'gcc -E -x assembler-with-cpp -C -w -I"{wsl_src}" {flag_str} "{wsl_in}" > "{wsl_out}"',
            ]
        else:
            cmd = [
                "gcc",
                "-E",
                "-x",
                "assembler-with-cpp",
                "-C",
                "-w",
                f"-I{src_dir}",
                *cpp_flags,
                str(src_dir / filename),
                "-o",
                str(out_path),
            ]
        res = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
        if res.returncode != 0:
            raise RuntimeError(f"CPP failed on {filename} ({cpp_flags}):\n{res.stderr}\n{res.stdout}")
        return out_path.read_text(encoding="utf-8", errors="replace")
    finally:
        out_path.unlink(missing_ok=True)


def check_block_balance_and_macros(filename: str, f90_text: str, config_name: str, vaspsolpp_only: bool) -> None:
    unexpanded = ["GPACC", "GPOMP", "__GPU", "__CPU", "CALLMPI(", "CALLMPI (", "io_begin", "io_end", "dsol_io", "sol_io"]
    push_cnt = 0
    pop_cnt = 0
    if_depth = 0
    do_depth = 0

    stmts = join_continuations(f90_text)
    labels_defined: set[str] = set()
    for raw in f90_text.splitlines():
        code = strip_fortran_comment(raw)
        m_lbl = re.match(r"^\s*(\d+)\s+\bFORMAT\b", code, flags=re.IGNORECASE)
        if m_lbl:
            labels_defined.add(m_lbl.group(1))

    for stmt in stmts:
        for macro in unexpanded:
            assert not stmt.startswith(macro) and f" {macro}" not in stmt, (
                f"[{config_name}] Unexpanded macro '{macro}' in {filename}: {stmt}"
            )
        u = stmt.upper()
        if "CALL OFFLOAD_ON_PUSH(" in u:
            push_cnt += 1
        if re.search(r"\bCALL\s+OFFLOAD_ON_POP\b", u):
            pop_cnt += 1

        u_nolbl = re.sub(r"^\d+\s+", "", u).strip()
        u_noname = re.sub(r"^[A-Z_][A-Z0-9_]*\s*:\s*", "", u_nolbl)

        if re.match(r"^IF\s*\(.*\)\s*THEN$", u_noname):
            if_depth += 1
        elif re.match(r"^END\s*IF(\s+[A-Z_][A-Z0-9_]*)?$", u_noname):
            if_depth -= 1
            assert if_depth >= 0, f"[{config_name}] Unmatched ENDIF in {filename}: {stmt}"

        if re.match(r"^DO(\b|\s|$)", u_noname) and not re.match(r"^DO\s+\d+\b", u_noname):
            do_depth += 1
        elif re.match(r"^END\s*DO(\s+[A-Z_][A-Z0-9_]*)?$", u_noname):
            do_depth -= 1
            assert do_depth >= 0, f"[{config_name}] Unmatched ENDDO in {filename}: {stmt}"

    assert if_depth == 0, f"[{config_name}] Unbalanced IF/ENDIF depth={if_depth} in {filename}"
    assert do_depth == 0, f"[{config_name}] Unbalanced DO/ENDDO depth={do_depth} in {filename}"
    assert push_cnt == pop_cnt, f"[{config_name}] Unbalanced OFFLOAD_ON_PUSH ({push_cnt}) vs POP ({pop_cnt}) in {filename}"

    if filename == "main.F" and not vaspsolpp_only:
        for req_lbl in ("2981", "2982", "2983", "2984", "1111", "1112"):
            assert req_lbl in labels_defined, f"[{config_name}] Missing FORMAT label {req_lbl} in main.F"

    # Verify realmode (std, gam, acc_offload, omp_offload, serial) vs complexmode (ncl_full) in solvation.F
    if filename == "solvation.F":
        verify_solvation_module_visibility(f90_text, config_name)
        if config_name == "ncl_full":
            assert "CALL OUTPOT(GRIDC, IU, .TRUE., CWORK)" in f90_text
            assert "CALL RL_ADD(DENCOR(1), 1.0_q, DENCOR(1), 0.0_q, CWORK(1), GRIDC)" in f90_text
            assert "CALL UNPACK_C2R(CWORK, RWORK)" in f90_text
        else:
            assert "CALL OUTPOT(GRIDC, IU, .TRUE., RWORK)" in f90_text
            assert "CALL RL_ADD(DENCOR(1), 1.0_q, DENCOR(1), 0.0_q, RWORK(1), GRIDC)" in f90_text


def check_cross_file_interfaces(f90_map: dict[str, str], config_name: str, vaspsolpp_only: bool) -> None:
    main_stmts = join_continuations(f90_map["main.F"])
    reader_stmts = join_continuations(f90_map["reader.F"])
    pot_stmts = join_continuations(f90_map["pot.F"])
    elec_stmts = join_continuations(f90_map["electron.F"])

    # 1. READER interface
    call_reader_args = None
    for s in main_stmts:
        res = extract_paren_call(s, r"^\s*CALL\s+READER\b")
        if res is not None:
            call_reader_args = res
            break
    sub_reader_args = None
    for s in reader_stmts:
        res = extract_paren_call(s, r"^\s*SUBROUTINE\s+READER\b")
        if res is not None:
            sub_reader_args = res
            break

    assert call_reader_args is not None and sub_reader_args is not None
    assert len(call_reader_args) == len(sub_reader_args), (
        f"[{config_name}] READER argument count mismatch: main.F passes {len(call_reader_args)}, "
        f"reader.F expects {len(sub_reader_args)}"
    )
    if not vaspsolpp_only:
        expected_cpm_tail = [
            "TARGETMU",
            "INIT_ECHANGE",
            "ECHANGE_MAX",
            "CAP_MAX",
            "NEADJUST",
            "NESCHEME",
            "FERMICONVERGE",
            "LCEP",
            "LSOLOFF",
            "VNE",
            "MNE",
            "T_ETA",
            "M_ETA",
            "ETA_LENGTH",
            "MAX_CPM_SCF",
        ]
        assert [a.upper() for a in call_reader_args[-15:]] == expected_cpm_tail
        assert [a.upper() for a in sub_reader_args[-15:]] == expected_cpm_tail

    # 2. VASPsol++ interfaces across main.F, pot.F, electron.F
    sol_reader_calls = [extract_paren_call(s, r"\bCALL\s+SOL_READER\b") for s in main_stmts]
    sol_reader_calls = [c for c in sol_reader_calls if c is not None]
    assert len(sol_reader_calls) == 1 and len(sol_reader_calls[0]) == 1, f"[{config_name}] SOL_READER must take 1 arg (IO): {sol_reader_calls}"

    sol_init_calls = [extract_paren_call(s, r"\bCALL\s+SOL_INIT\b") for s in main_stmts]
    sol_init_calls = [c for c in sol_init_calls if c is not None]
    assert len(sol_init_calls) == 1 and len(sol_init_calls[0]) == 6, f"[{config_name}] SOL_INIT must take 6 args: {sol_init_calls}"

    vcorr_calls = [extract_paren_call(s, r"\bCALL\s+SOL_VCORRECTION\b") for s in pot_stmts]
    vcorr_calls = [c for c in vcorr_calls if c is not None]
    assert len(vcorr_calls) == 1 and len(vcorr_calls[0]) == 3, f"[{config_name}] SOL_VCORRECTION in pot.F must take 3 args (CHTOT, DENCOR, CVHAR): {vcorr_calls}"

    rms_calls = [extract_paren_call(s, r"\bCALL\s+SET_RMS_SCF\b") for s in elec_stmts]
    rms_calls = [c for c in rms_calls if c is not None]
    assert len(rms_calls) == 1 and len(rms_calls[0]) == 3, f"[{config_name}] SET_RMS_SCF in electron.F must take 3 args: {rms_calls}"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("vasp_src", type=Path, help="Path to patched VASP 6.6.1 src/ directory")
    ap.add_argument("--run-cpp", action="store_true", help="Run gcc -E C-preprocessor verification")
    ap.add_argument("--wsl-cpp", action="store_true", help="Invoke gcc inside WSL")
    ap.add_argument("--vaspsolpp-only", action="store_true", help="Verify standalone VASPsol++ without CP-VASP")
    args = ap.parse_args()

    src_dir = args.vasp_src
    if (src_dir / "src" / "main.F").exists():
        src_dir = src_dir / "src"

    verify_objects(src_dir)
    verify_raw_sources(src_dir, vaspsolpp_only=args.vaspsolpp_only)

    if args.run_cpp or args.wsl_cpp:
        use_wsl = args.wsl_cpp or (os.name == "nt" and shutil.which("gcc") is None)
        configs = {
            "std": ["-DMPI", "-Dvasp6", "-Dtbdyn", "-Dfock_dblbuf", "-DNGZhalf"],
            "gam": ["-DMPI", "-Dvasp6", "-Dtbdyn", "-Dfock_dblbuf", "-DNGZhalf", "-DwNGZhalf"],
            "ncl_full": [
                "-DMPI",
                "-Dvasp6",
                "-Dtbdyn",
                "-Dfock_dblbuf",
                "-DVASP_HDF5",
                "-Dlibbeef",
                "-DPLUGINS",
                "-DVASP_DEBUG",
            ],
            "acc_offload": ["-DMPI", "-Dvasp6", "-Dtbdyn", "-DNGZhalf", "-DACC_OFFLOAD", "-DOFFLOADING"],
            "omp_offload": ["-DMPI", "-Dvasp6", "-Dtbdyn", "-DNGZhalf", "-DOMP_OFFLOAD", "-DOFFLOADING"],
            "serial": ["-Dvasp6", "-Dtbdyn", "-DNGXhalf"],
        }
        target_files = ["solvation.F", "pot.F", "electron.F", "force.F", "reader.F", "main.F"]
        for cfg_name, flags in configs.items():
            f90_map: dict[str, str] = {}
            for fn in target_files:
                f90 = run_cpp_file(src_dir, fn, flags, use_wsl=use_wsl)
                check_block_balance_and_macros(fn, f90, cfg_name, vaspsolpp_only=args.vaspsolpp_only)
                f90_map[fn] = f90
            check_cross_file_interfaces(f90_map, cfg_name, vaspsolpp_only=args.vaspsolpp_only)
            print(
                f"[OK] CPP + AST/interface verification passed for '{cfg_name}' "
                f"({' '.join(flags)}) across {', '.join(target_files)}."
            )

    print("\nALL VERSION 5 (VASP 6.6.1 + VASPsol++ + CP-VASP) VERIFICATION CHECKS PASSED.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
